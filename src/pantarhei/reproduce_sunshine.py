"""M9: yıllık güneşlenme saati haritası ve gün örneklemesi hatası.

Kullanım:
    python -m pantarhei.reproduce_sunshine [--quick] [--config configs/m7_placement.toml]
        [--raw data/raw] [--out decisions/evidence/sunshine.json] [--map-out outputs/m9]

Bölge: M7 harita alanı (`[map]`, 100 m × 150 m, 0,5 m piksel), harita
penceresinde (yarı kenar 360 m, ≥ 250 m tampon, K-014). Güneş iki konumun
ortasında hesaplanır (M7 ile aynı). Çekirdek: Ratti–Richens (`shadow_map`,
yalnız bölge alıcıları); bkz. `sunshine.py`.

Gün örneklemesi (kullanıcı seçimi 3B, sonra K-025): 7 ofsetin (her 7. gün,
ofset 0..6) hepsi hesaplanır; birleşimleri tam yıldır (`every_day`), yani
her gün referansı ek maliyetsizdir (~10 dk). `every_7th_day` = ofset 0
(53 gün, ölçek 365/53). Raporlanan: ofset 0'ın piksel bazında her günden
farkı ve 7 ofset arasındaki yayılım. Bulgu: geometrik güneşlenme saati
seyrek örneklemeye dayanıklı, DNI ağırlıklı doz değil (bulutlu/açık gün
örneklemesi). `--quick` yalnız ofset 0'ı hesaplar (~1,5 dk; demo bunu
kullanır) ve kanıtın yalnız `every_7th_day` bölümünü yazar.

Çıktı: kanıt JSON deterministiktir (yuvarlanmış, sıralı); haritalar git
dışı `outputs/m9/sunshine.npz` (her gün: `sunlit_hours`, `beam_kwh_m2`;
ofset 0: `week_*`). Süreler yalnız ekrana basılır.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np

from pantarhei import fetch
from pantarhei.config import MAP_WINDOW_KEY, SITES
from pantarhei.irradiance import TMY_OFFSET_MINUTES
from pantarhei.loaders import pvgis
from pantarhei.loaders.ahn import Raster, load_raster
from pantarhei.paths import ensure_repo_root
from pantarhei.placement import load_config
from pantarhei.solar import tmy_solar_position
from pantarhei.sunshine import SunshineMap, sunshine_map

DAY_STRIDE = 7  # kullanıcı seçimi 3B
HEADLINE_OFFSET = 0


def _r(v: float, nd: int = 1) -> float | None:
    return None if not np.isfinite(v) else round(float(v), nd)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def map_region(dsm: Raster, x_min: float, x_max: float, y_min: float, y_max: float) -> tuple[slice, slice]:
    """Harita dikdörtgenini kapsayan piksel dilimleri (sağ/alt kenar hariç)."""
    r0, c0 = dsm.rowcol(x_min, y_max)
    r1, c1 = dsm.rowcol(x_max - 1e-6, y_min + 1e-6)
    return slice(r0, r1 + 1), slice(c0, c1 + 1)


def _stats(a: np.ndarray, nd: int = 1) -> dict:
    v = a[np.isfinite(a)]
    return {
        "mean": _r(v.mean(), nd),
        "p05": _r(np.percentile(v, 5), nd),
        "p50": _r(np.percentile(v, 50), nd),
        "p95": _r(np.percentile(v, 95), nd),
        "min": _r(v.min(), nd),
        "max": _r(v.max(), nd),
    }


def combine(maps: list[SunshineMap]) -> SunshineMap:
    """Ayrık gün kümelerinin (7 ofset) birleşimi: her gün, ağırlık 1."""
    return SunshineMap(
        sunlit_hours=sum(m.sunlit_hours / m.weight for m in maps),
        beam_kwh_m2=sum(m.beam_kwh_m2 / m.weight for m in maps),
        ground=maps[0].ground,
        sun_up_hours=sum(m.sun_up_hours / m.weight for m in maps),
        n_sun_positions=sum(m.n_sun_positions for m in maps),
        n_days=sum(m.n_days for m in maps),
        weight=1.0,
        missing_samples=sum(m.missing_samples for m in maps),
    )


def summary_block(sm: SunshineMap, dsm: Raster, region: tuple[slice, slice], stride: int, offset: int) -> dict:
    sites = {}
    for key, s in SITES.items():
        r, c = dsm.rowcol(*s.rd())
        i, j = r - region[0].start, c - region[1].start
        sites[key] = {
            "sunlit_hours": _r(sm.sunlit_hours[i, j]),
            "beam_kwh_m2": _r(sm.beam_kwh_m2[i, j]),
            "ground": bool(sm.ground[i, j]),
        }
    return {
        "day_stride": stride,
        "day_offset": offset,
        "n_days": sm.n_days,
        "weight": _r(sm.weight, 4),
        "n_sun_positions": sm.n_sun_positions,
        "sun_up_hours": _r(sm.sun_up_hours),
        "ground_pixels": int(sm.ground.sum()),
        "sunlit_hours": _stats(sm.sunlit_hours),
        "beam_kwh_m2": _stats(sm.beam_kwh_m2),
        "sites_box_centre_pixel": sites,
        "missing_dsm_samples": sm.missing_samples,
    }


def error_block(maps: list[SunshineMap], ref: SunshineMap) -> dict:
    """Ofset 0 tahmininin her gün referansından farkı ve 7 ofset arasındaki yayılım."""
    est = maps[HEADLINE_OFFSET]
    g = est.ground
    err_h = (est.sunlit_hours - ref.sunlit_hours)[g]
    with np.errstate(invalid="ignore", divide="ignore"):
        rel_b = (100.0 * (est.beam_kwh_m2 - ref.beam_kwh_m2) / ref.beam_kwh_m2)[g]
    rel_b = rel_b[np.isfinite(rel_b)]  # referansı 0 olan (hiç güneş almayan) pikseller hariç
    stack_h = np.stack([m.sunlit_hours[g] for m in maps])
    spread_h = stack_h.max(0) - stack_h.min(0)
    return {
        "reference": "her gün (7 ofsetin birleşimi)",
        "offset0_minus_every_day_hours": {
            "mean": _r(err_h.mean(), 2),
            "abs_p50": _r(np.percentile(np.abs(err_h), 50), 1),
            "abs_p95": _r(np.percentile(np.abs(err_h), 95), 1),
            "abs_max": _r(np.abs(err_h).max(), 1),
        },
        "offset0_beam_rel_error_pct": {
            "mean": _r(rel_b.mean(), 2),
            "abs_p50": _r(np.percentile(np.abs(rel_b), 50), 2),
            "abs_p95": _r(np.percentile(np.abs(rel_b), 95), 2),
            "abs_max": _r(np.abs(rel_b).max(), 2),
        },
        "offsets_map_mean_sunlit_hours": [_r(np.nanmean(m.sunlit_hours)) for m in maps],
        "offsets_map_mean_beam_kwh_m2": [_r(np.nanmean(m.beam_kwh_m2)) for m in maps],
        "offsets_pixel_spread_hours": {"p50": _r(np.percentile(spread_h, 50)), "p95": _r(np.percentile(spread_h, 95))},
    }


def main(argv: list[str] | None = None) -> None:
    ensure_repo_root()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, default=Path("configs/m7_placement.toml"))
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--out", type=Path, default=Path("decisions/evidence/sunshine.json"))
    parser.add_argument("--map-out", type=Path, default=Path("outputs/m9"))
    parser.add_argument("--quick", action="store_true", help="yalnız ofset 0 (hata analizi yok)")
    args = parser.parse_args(argv)

    m = load_config(args.config).map
    tmy_path = fetch.tmy_path(args.raw, False)
    dsm_path = fetch.ahn_path(args.raw, MAP_WINDOW_KEY, "dsm_05m", m.window_half_size_m)
    dtm_path = fetch.ahn_path(args.raw, MAP_WINDOW_KEY, "dtm_05m", m.window_half_size_m)
    missing = [p for p in (tmy_path, dsm_path, dtm_path) if not p.exists()]
    if missing:
        raise SystemExit(f"Eksik veri: {missing}. Önce: python -m pantarhei.fetch")
    tmy = pvgis.load_tmy(tmy_path).data
    dsm, dtm = load_raster(dsm_path), load_raster(dtm_path)
    wx0, wy0, wx1, wy1 = dsm.bounds
    buffer_m = min(m.x_min - wx0, wx1 - m.x_max, m.y_min - wy0, wy1 - m.y_max)
    if buffer_m < m.min_buffer_m:
        raise SystemExit(f"Tampon {buffer_m:.0f} m < {m.min_buffer_m:.0f} m (K-014)")
    region = map_region(dsm, m.x_min, m.x_max, m.y_min, m.y_max)

    lat = sum(v.lat for v in SITES.values()) / len(SITES)
    lon = sum(v.lon for v in SITES.values()) / len(SITES)
    sun = tmy_solar_position(tmy.index, lat, lon, TMY_OFFSET_MINUTES)
    args_ = (dsm, dtm, region, tmy["dni_w_m2"].to_numpy(), sun.apparent_elevation_deg, sun.azimuth_deg)

    offsets = [HEADLINE_OFFSET] if args.quick else list(range(DAY_STRIDE))
    maps = []
    for o in offsets:
        t0 = time.perf_counter()
        maps.append(sunshine_map(*args_, day_stride=DAY_STRIDE, day_offset=o))
        print(f"ofset {o}: {time.perf_counter() - t0:.0f} s")
    week = maps[offsets.index(HEADLINE_OFFSET)]

    evidence = {
        "inputs": {
            "map_rd": [m.x_min, m.x_max, m.y_min, m.y_max],
            "pixel_m": list(dsm.pixel_size_m),
            "region_shape": list(week.ground.shape),
            "window_half_size_m": m.window_half_size_m,
            "buffer_m": _r(buffer_m),
            "sun_at": [round(lat, 6), round(lon, 6)],
            "tmy_sha256": _sha(tmy_path),
            "dsm_sha256": _sha(dsm_path),
            "dtm_sha256": _sha(dtm_path),
            "kernel": "Ratti–Richens shadow_map(region), adım = piksel/2 (K-016)",
            "time": "TMY saat ortası, görünür yükseklik (K-013, K-015, K-017)",
            "sunlit_hours_definition": "h > 0 ve gölgede değil (geometrik; bulut dikkate alınmaz)",
        },
        "every_7th_day": summary_block(week, dsm, region, DAY_STRIDE, HEADLINE_OFFSET),
    }
    arrays = {"week_sunlit_hours": week.sunlit_hours, "week_beam_kwh_m2": week.beam_kwh_m2}
    if not args.quick:
        every = combine(maps)
        evidence["every_day"] = summary_block(every, dsm, region, 1, 0)
        evidence["day_sampling_error"] = error_block(maps, every)
        arrays.update(sunlit_hours=every.sunlit_hours, beam_kwh_m2=every.beam_kwh_m2)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.quick and args.out.exists():
        # Hızlı koşu mevcut hata analizini silmez; yalnız başlık ve girdiler güncellenir.
        old = json.loads(args.out.read_text(encoding="utf-8"))
        old.update(evidence)
        evidence = old
    args.out.write_text(json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    args.map_out.mkdir(parents=True, exist_ok=True)
    x0 = dsm.xy(region[0].start, region[1].start)
    np.savez_compressed(
        args.map_out / "sunshine.npz",
        **arrays,
        x0_center=x0[0], y0_center=x0[1], pixel_m=dsm.pixel_size_m[0],
    )
    h = evidence.get("every_day", evidence["every_7th_day"])
    print(f"zemin pikseli {h['ground_pixels']}, güneşlenme saati ort. {h['sunlit_hours']['mean']} "
          f"(Güneş üstte {h['sun_up_hours']} sa)")
    for k, v in h["sites_box_centre_pixel"].items():
        print(f"  {SITES[k].name}: {v['sunlit_hours']} sa, {v['beam_kwh_m2']} kWh/m²")
    if "day_sampling_error" in evidence and not args.quick:
        e = evidence["day_sampling_error"]
        print(f"ofset 0 − her gün: saat |hata| p95 {e['offset0_minus_every_day_hours']['abs_p95']}, "
              f"doz |hata| p95 %{e['offset0_beam_rel_error_pct']['abs_p95']}")
    print(f"-> {args.out}, {args.map_out / 'sunshine.npz'}")


if __name__ == "__main__":
    main()

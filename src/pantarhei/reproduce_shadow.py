"""M4 gölge çekirdeklerinin gerçek konumlardaki sayılarını üretir.

Kullanım:
    python -m pantarhei.reproduce_shadow [--raw data/raw]
        [--out decisions/evidence/shadow_validation.json]

Hesaplananlar (AHN DSM/DTM, 300 m yarı pencere; PVGIS TMY, saat ortası,
görünür Güneş yüksekliği K-017):
- TMY: her konumda kutu üst yüz merkezi (DTM + 1,5 m) için güneşli saat
  sayısı ve üst yüzün yıllık doğrudan ışınımı, gölgeli ve gölgesiz (kWh/m²).
  M5'in ön izlemesidir; "kısmen gölgeli adayda gölge gerçekten çıkıyor mu?"
- Nokta ışını tam piksel geçişidir (DDA, K-022). Yakınsama: sabit adımlı
  karşılaştırma çekirdeğinin adımı (0,5 / 0,25 / 0,125 / 0,0625 m)
  değişince DDA'dan farklı çıkan saat sayısı ve yıllık üst yüz değeri.
- Tutarlılık (K-016): iki günün (21 Haziran, 21 Aralık; 30 dk adım,
  h ≥ 5°) her karesinde, konumun 10 m yarıçapındaki piksel merkezlerinde
  sabit adımlı nokta ışını (eşleşik örnekleme) ile harita gölgesi
  karşılaştırılır; uyuşmazlıklar sayılır. DDA–harita farkı ayrıca sayılır
  (DDA haritanın üst kümesidir: "DDA güneş, harita gölge" beklenen 0).
  Kare başına konum pikselinin iki çekirdekteki sonucu da yazılır.

Çıktı deterministiktir (sayılar yuvarlanır, anahtarlar sıralı). Süre
ölçümleri makineye bağlı olduğu için JSON'a yazılmaz; ekrana basılır.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from pantarhei import fetch
from pantarhei.config import SITES
from pantarhei.irradiance import TMY_OFFSET_MINUTES
from pantarhei.loaders import pvgis
from pantarhei.loaders.ahn import Raster, load_raster
from pantarhei.paths import ensure_repo_root
from pantarhei.shadow import point_sunlit, point_sunlit_step, shadow_map
from pantarhei.solar import solar_position, tmy_solar_position

HALF_SIZE_M = 300.0
BOX_TOP_M = 1.5  # K-010: kutu yüksekliği; üst yüz merkezi DTM + 1,5 m
STEPS_M = (0.5, 0.25, 0.125, 0.0625)
DAYS = ("2025-06-21", "2025-12-21")
FRAME_MINUTES = 30
MIN_ELEVATION_DEG = 5.0
NEIGHBORHOOD_M = 10.0


def _r(value: float, ndigits: int = 1) -> float:
    return round(float(value), ndigits)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def day_frames(date: str, lat: float, lon: float) -> tuple[pd.DatetimeIndex, np.ndarray, np.ndarray]:
    times = pd.date_range(f"{date} 00:00", periods=24 * 60 // FRAME_MINUTES, freq=f"{FRAME_MINUTES}min", tz="UTC")
    sun = solar_position(times, lat, lon)
    h = sun.apparent_elevation_deg
    keep = h >= MIN_ELEVATION_DEG
    return times[keep], h[keep], sun.azimuth_deg[keep]


def neighborhood_pixels(dsm: Raster, x: float, y: float) -> list[tuple[int, int]]:
    r0, c0 = dsm.rowcol(x, y)
    k = int(np.ceil(NEIGHBORHOOD_M / min(dsm.pixel_size_m)))
    out = []
    for r in range(r0 - k, r0 + k + 1):
        for c in range(c0 - k, c0 + k + 1):
            px, py = dsm.xy(r, c)
            if np.hypot(px - x, py - y) <= NEIGHBORHOOD_M and np.isfinite(dsm.values[r, c]):
                out.append((r, c))
    return out


def site_block(raw: Path, key: str, tmy: pd.DataFrame, timings: dict) -> dict:
    site = SITES[key]
    dsm_path = fetch.ahn_path(raw, key, "dsm_05m", HALF_SIZE_M)
    dtm_path = fetch.ahn_path(raw, key, "dtm_05m", HALF_SIZE_M)
    dsm, dtm = load_raster(dsm_path), load_raster(dtm_path)
    x, y = site.rd()
    r, c = dtm.rowcol(x, y)
    z = float(dtm.values[r, c]) + BOX_TOP_M

    # --- TMY saatleri -----------------------------------------------------
    sun = tmy_solar_position(tmy.index, site.lat, site.lon, TMY_OFFSET_MINUTES)
    h = sun.apparent_elevation_deg
    up = h > 0.0
    dni = tmy["dni_w_m2"].to_numpy()
    top_unshaded = np.where(up, dni * np.sin(np.radians(h)), 0.0)

    t0 = time.perf_counter()
    point = point_sunlit(dsm, x, y, z, h, sun.azimuth_deg)  # DDA (K-022)
    timings[f"{key}_point_8760h_dda"] = time.perf_counter() - t0
    lit = point.sunlit
    convergence = {"dda": {"hours_differ_from_dda": 0, "top_kwh_m2": _r(np.sum(np.where(lit, top_unshaded, 0.0)) / 1000.0, 2)}}
    for step in sorted(STEPS_M):
        t0 = time.perf_counter()
        lit_s = point_sunlit_step(dsm, x, y, z, h, sun.azimuth_deg, step_m=step).sunlit
        timings[f"{key}_point_8760h_step{step}"] = time.perf_counter() - t0
        convergence[f"{step}"] = {
            "hours_differ_from_dda": int(np.sum(lit_s != lit)),
            "top_kwh_m2": _r(np.sum(np.where(lit_s, top_unshaded, 0.0)) / 1000.0, 2),
        }

    # --- Tutarlılık: iki çekirdek, konum çevresindeki pikseller ------------
    pixels = neighborhood_pixels(dsm, x, y)
    compared = mismatched = dda_shade_map_lit = dda_lit_map_shade = 0
    frames = []
    for date in DAYS:
        times, fh, fa = day_frames(date, site.lat, site.lon)
        for t, hh, aa in zip(times, fh, fa):
            t0 = time.perf_counter()
            m = shadow_map(dsm, float(hh), float(aa))
            timings.setdefault(f"{key}_map_frames", []).append((float(hh), m.n_shifts, time.perf_counter() - t0))
            map_lit = np.array([not m.shadow[pr, pc] for pr, pc in pixels])
            pt_lit = np.array(
                [point_sunlit_step(dsm, *dsm.xy(pr, pc), float(dsm.values[pr, pc]), hh, aa).sunlit[0] for pr, pc in pixels]
            )
            dda_lit = np.array(
                [point_sunlit(dsm, *dsm.xy(pr, pc), float(dsm.values[pr, pc]), hh, aa).sunlit[0] for pr, pc in pixels]
            )
            compared += len(pixels)
            mismatched += int(np.sum(map_lit != pt_lit))
            dda_shade_map_lit += int(np.sum(map_lit & ~dda_lit))
            dda_lit_map_shade += int(np.sum(~map_lit & dda_lit))
            frames.append(
                {
                    "time_utc": t.strftime("%Y-%m-%dT%H:%MZ"),
                    "apparent_elevation_deg": _r(hh, 2),
                    "azimuth_deg": _r(aa, 2),
                    "site_pixel_sunlit_point_step": bool(point_sunlit_step(dsm, *dsm.xy(r, c), float(dsm.values[r, c]), hh, aa).sunlit[0]),
                    "site_pixel_sunlit_map": bool(not m.shadow[r, c]),
                    "map_n_shifts": m.n_shifts,
                    "neighborhood_mismatches": int(np.sum(map_lit != pt_lit)),
                    "neighborhood_dda_shade_map_sunlit": int(np.sum(map_lit & ~dda_lit)),
                }
            )

    return {
        "input": {
            "dsm_file": dsm_path.name,
            "dsm_sha256": _sha(dsm_path),
            "dtm_file": dtm_path.name,
            "dtm_sha256": _sha(dtm_path),
            "receiver_z_nap_m": _r(z, 3),
            "dsm_missing_pct": _r(100 * dsm.missing_fraction(), 2),
        },
        "tmy": {
            "hours_sun_up": int(up.sum()),
            "hours_sunlit": int(np.sum(lit & up)),
            "sunlit_pct_of_sun_up": _r(100 * np.sum(lit & up) / up.sum(), 1),
            "top_unshaded_kwh_m2": _r(top_unshaded.sum() / 1000.0, 1),
            "top_shaded_kwh_m2": _r(np.sum(np.where(lit, top_unshaded, 0.0)) / 1000.0, 1),
            "missing_dsm_samples": point.missing_samples,
        },
        "step_convergence": convergence,
        "kernel_consistency": {
            "neighborhood_radius_m": NEIGHBORHOOD_M,
            "pixels": len(pixels),
            "comparisons": compared,
            "mismatches": mismatched,
            "point_kernel": "fixed step 0.25 m (matched sampling with the map kernel)",
            "dda_shade_map_sunlit": dda_shade_map_lit,
            "dda_sunlit_map_shade": dda_lit_map_shade,
        },
        "frames": frames,
    }


def compute(raw: Path) -> tuple[dict, dict]:
    tmy_path = fetch.tmy_path(raw, False)
    tmy = pvgis.load_tmy(tmy_path).data
    timings: dict = {}
    result = {
        "settings": {
            "half_size_m": HALF_SIZE_M,
            "box_top_m": BOX_TOP_M,
            "point_kernel": "exact pixel traversal (DDA, K-022)",
            "consistency_step_m": 0.25,
            "days": list(DAYS),
            "frame_minutes": FRAME_MINUTES,
            "min_elevation_deg": MIN_ELEVATION_DEG,
            "elevation": "apparent (K-017)",
            "tmy_file": tmy_path.name,
            "tmy_sha256": _sha(tmy_path),
        },
        "sites": {key: site_block(raw, key, tmy, timings) for key in SITES},
    }
    return result, timings


def main(argv: list[str] | None = None) -> None:
    ensure_repo_root()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--out", type=Path, default=Path("decisions/evidence/shadow_validation.json"))
    args = parser.parse_args(argv)
    needed = [fetch.tmy_path(args.raw, False)] + [
        fetch.ahn_path(args.raw, k, cov, HALF_SIZE_M) for k in SITES for cov in ("dsm_05m", "dtm_05m")
    ]
    if not all(p.exists() for p in needed):
        fetch.main(["--out", str(args.raw)])
    result, timings = compute(args.raw)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    for name, value in timings.items():
        if isinstance(value, list):
            per = sorted(value)
            print(f"{name}: {len(per)} kare, toplam {sum(v[2] for v in per):.1f} s; "
                  f"h={per[0][0]:.1f}° -> {per[0][2]:.2f} s ({per[0][1]} adım), "
                  f"h={per[-1][0]:.1f}° -> {per[-1][2]:.2f} s ({per[-1][1]} adım)")
        else:
            print(f"{name}: {value:.2f} s")
    print(f"-> {args.out}")


if __name__ == "__main__":
    main()

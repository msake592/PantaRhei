"""Aday konum seçimini destekleyen sayıları yeniden üretir (K-009, K-012).

Kullanım:
    python -m pantarhei.reproduce_site_selection [--raw data/raw]
        [--half-size 300] [--out decisions/evidence/site_selection.json]

Hesaplananlar:
- PVGIS TMY `usehorizon=0` ve `1` çıktılarının birebir aynı olup olmadığı ve
  yıllık DNI toplamı (kWh/m², Σ saatlik W/m² × 1 h / 1000).
- AHN DSM/DTM veri-yok oranları (200 m ve 2 × half-size pencerede).
- Her aday konum için 360° ufuk profili (gözlemci: DTM zemini + 1 m) ve
  kuzey/doğu/güney/batı özetleri: tek ışın ve ±22,5° dilim en büyüğü.
- Tampon duyarlılığı: 100 m ve `half-size` pencerelerin profilleri arasındaki fark.
- Karar kayıtlarında yazılı eski değerlerle fark.

Girdi dosyaları yoksa `pantarhei.fetch` ile indirilir (ağ gerekir). Çıktı
JSON'u deterministiktir: sabit girdilerle aynı dosya üretilir (zaman damgası
yok, sayılar yuvarlanır, anahtarlar sıralı). Girdilerin sha256 özetleri
yazılır; PDOK/PVGIS sunucu tarafında veriyi değiştirirse özetler değişir.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from pantarhei import fetch
from pantarhei.config import SITES
from pantarhei.horizon import HorizonProfile, horizon_profile
from pantarhei.loaders import ahn, pvgis
from pantarhei.paths import ensure_repo_root

OBSERVER_HEIGHT_M = 1.0  # K-009: gözlemci zeminden 1 m yukarıda
AZIMUTH_STEP_DEG = 1.0
SECTOR_HALF_WIDTH_DEG = 22.5
REFERENCE_HALF_SIZE_M = 100.0  # eski kayıtların kullandığı pencere (K-012)
DIRECTIONS = {"kuzey": 0.0, "dogu": 90.0, "guney": 180.0, "bati": 270.0}

# Karar kayıtlarında (git: 5220dca^ decisions/K-009, K-012) yazılı değerler.
# Bunları üreten kod repoda yoktu; yöntem ayrıntıları (ışın/dilim, adım) bilinmiyor.
RECORDED = {
    "horizon_deg": {
        "golgeli": {"kuzey": 20.0, "dogu": 15.0, "guney": 17.0, "bati": 36.0},
        "acik": {"kuzey": 33.0, "dogu": 21.0, "guney": 1.0, "bati": 2.0},
    },
    "annual_dni_kwh_m2": 963.9,
    "usehorizon_identical": True,
    "dsm_missing_pct_range": [1.9, 3.3],
    "dtm_missing_pct_range": [17.0, 23.0],
}


def _r(value: float, ndigits: int = 2) -> float | None:
    value = float(value)
    return None if not np.isfinite(value) else round(value, ndigits)


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _ensure_inputs(raw: Path, half_sizes: list[float]) -> None:
    for hs in half_sizes:
        fetch.main(["--out", str(raw), "--half-size", str(hs)])


def _profile(raw: Path, site_key: str, half_size: float) -> tuple[HorizonProfile, float, dict]:
    site = SITES[site_key]
    x, y = site.rd()
    dsm_path = fetch.ahn_path(raw, site_key, "dsm_05m", half_size)
    dtm_path = fetch.ahn_path(raw, site_key, "dtm_05m", half_size)
    dsm, dtm = ahn.load_raster(dsm_path), ahn.load_raster(dtm_path)
    ground = float(dtm.values[dtm.rowcol(x, y)])
    if not np.isfinite(ground):
        raise ValueError(f"{site_key}: DTM'de konum pikselinde veri yok; zemin belirlenemedi")
    profile = horizon_profile(dsm, x, y, ground + OBSERVER_HEIGHT_M, AZIMUTH_STEP_DEG)
    meta = {
        "dsm_missing_pct": _r(100 * dsm.missing_fraction()),
        "dtm_missing_pct": _r(100 * dtm.missing_fraction()),
        "dsm_sha256": _sha256(dsm_path),
        "dtm_sha256": _sha256(dtm_path),
    }
    return profile, ground, meta


def _summary(profile: HorizonProfile) -> dict:
    out = {}
    for name, az in DIRECTIONS.items():
        idx = int(np.flatnonzero(np.isclose(profile.azimuth_deg, az))[0])
        out[name] = {
            "ray_deg": _r(profile.at(az)),
            "ray_obstacle_distance_m": _r(profile.distance_m[idx]),
            "sector_max_deg": _r(profile.sector_max(az, SECTOR_HALF_WIDTH_DEG)),
        }
    return out


def compute(raw: Path, half_size: float) -> dict:
    tmy0 = pvgis.load_tmy(fetch.tmy_path(raw, False))
    tmy1 = pvgis.load_tmy(fetch.tmy_path(raw, True))
    identical = bool(tmy0.data.equals(tmy1.data))
    result: dict = {
        "inputs": {
            "sites": {
                k: {"osm_way": s.osm_way, "lat": s.lat, "lon": s.lon,
                    "rd_x_m": _r(s.rd()[0]), "rd_y_m": _r(s.rd()[1])}
                for k, s in SITES.items()
            },
            "half_size_m": half_size,
            "reference_half_size_m": REFERENCE_HALF_SIZE_M,
            "observer_height_above_dtm_m": OBSERVER_HEIGHT_M,
            "azimuth_step_deg": AZIMUTH_STEP_DEG,
            "sector_half_width_deg": SECTOR_HALF_WIDTH_DEG,
            "ray_step": "piksel/2 (0,25 m), en yakın piksel; kenar = açık gökyüzü (K-014)",
            "ahn_source": f"{ahn.PDOK_AHN_WCS} (dsm_05m, dtm_05m; sürüm sunucu tarafında, sabitlenemiyor)",
            "pvgis_source": pvgis.PVGIS_TMY_URL,
        },
        "pvgis": {
            "radiation_db": tmy0.radiation_db,
            "months_selected": [list(m) for m in tmy0.months_selected],
            "irradiance_time_offset_h": _r(tmy0.irradiance_time_offset_h, 4),
            "annual_dni_kwh_m2": {
                "usehorizon0": _r(tmy0.data["dni_w_m2"].sum() / 1000, 1),
                "usehorizon1": _r(tmy1.data["dni_w_m2"].sum() / 1000, 1),
            },
            "usehorizon_identical_all_columns": identical,
            "sha256": {
                "usehorizon0": _sha256(fetch.tmy_path(raw, False)),
                "usehorizon1": _sha256(fetch.tmy_path(raw, True)),
            },
        },
        "sites": {},
    }
    for key in SITES:
        main, ground, meta = _profile(raw, key, half_size)
        ref, _, ref_meta = _profile(raw, key, REFERENCE_HALF_SIZE_M)
        both = ~np.isnan(main.horizon_deg) & ~np.isnan(ref.horizon_deg)
        diff = np.abs(main.horizon_deg - ref.horizon_deg)[both]
        summary = _summary(main)
        recorded = RECORDED["horizon_deg"][key]
        result["sites"][key] = {
            "ground_dtm_m_nap": _r(ground, 3),
            "missing": {"window": meta, "reference_window": ref_meta},
            "dsm_missing_samples_on_rays": main.missing_samples,
            "horizon": summary,
            "difference_vs_recorded_deg": {
                d: {
                    "ray": _r(summary[d]["ray_deg"] - recorded[d]),
                    "sector_max": _r(summary[d]["sector_max_deg"] - recorded[d]),
                }
                for d in DIRECTIONS
            },
            "buffer_sensitivity": {
                "max_abs_profile_diff_deg": _r(diff.max() if diff.size else np.nan),
                "azimuths_changed_over_0_5_deg": int(np.sum(diff > 0.5)),
            },
            "profile_deg": [_r(v, 1) for v in main.horizon_deg],
        }
    result["recorded"] = RECORDED
    return result


def main(argv: list[str] | None = None) -> None:
    ensure_repo_root()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--half-size", type=float, default=300.0, help="AHN penceresinin yarı kenarı, metre")
    parser.add_argument("--out", type=Path, default=Path("decisions/evidence/site_selection.json"))
    args = parser.parse_args(argv)

    _ensure_inputs(args.raw, sorted({args.half_size, REFERENCE_HALF_SIZE_M}))
    result = compute(args.raw, args.half_size)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"\nYıllık DNI: {result['pvgis']['annual_dni_kwh_m2']}, "
          f"usehorizon 0/1 aynı: {result['pvgis']['usehorizon_identical_all_columns']}")
    for key, site in result["sites"].items():
        print(f"{SITES[key].name}: zemin {site['ground_dtm_m_nap']} m NAP")
        for d, s in site["horizon"].items():
            print(f"  {d:6s} ışın {s['ray_deg']:6.1f}°  dilim {s['sector_max_deg']:6.1f}°  "
                  f"kayıt {RECORDED['horizon_deg'][key][d]:5.1f}°")
        print(f"  tampon duyarlılığı (100 m vs {args.half_size:g} m): {site['buffer_sensitivity']}")
    print(f"-> {args.out}")


if __name__ == "__main__":
    main()

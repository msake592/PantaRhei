"""M2 güneş geometrisi kararlarının sayılarını yeniden üretir (K-013).

Kullanım:
    python -m pantarhei.reproduce_solar_validation [--raw data/raw]
        [--out decisions/evidence/solar_validation.json]

Hesaplananlar (PVGIS TMY, usehorizon=0, 8760 saat; referans pvlib NREL SPA):
- Algoritma karşılaştırması: Spencer (1971) ve NOAA (`pantarhei.solar`) ile SPA
  arasındaki açı farkları ve 20 m engelin gölge kenarı kayması (h ≥ 5°).
- Yıl seçiminin etkisi: her saatin kendi kaynak yılı ile sabit bir yıl.
- Eski pvlib bulguları: gölgesiz kutu yüzlerinin yıllık doğrudan ışınımı
  (kWh/m²) ve h < 5°, h < 10° saatlerin payı; zaman damgası anında ve +30 dk'da.

pvlib gerekir (dev bağımlılığı). TMY yoksa `pantarhei.fetch` ile indirilir.
Çıktı deterministiktir (sayılar yuvarlanır, anahtarlar sıralı).
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from pantarhei import fetch
from pantarhei.loaders import pvgis
from pantarhei.paths import ensure_repo_root
from pantarhei.solar import shadow_tip_shift_m, solar_position

OBSTACLE_HEIGHT_M = 20.0
MIN_ELEVATION_DEG = 5.0
# Yüz dış normalleri (doğu, kuzey, yukarı) — K-010 kutusu, ana yönlere hizalı.
FACES = {
    "ust": (0.0, 0.0, 1.0),
    "guney": (0.0, -1.0, 0.0),
    "dogu": (1.0, 0.0, 0.0),
    "bati": (-1.0, 0.0, 0.0),
    "kuzey": (0.0, 1.0, 0.0),
}
ELEVATION_BANDS = [(5, 7), (7, 10), (10, 20), (20, 90)]


def _r(value: float, ndigits: int = 3) -> float:
    return round(float(value), ndigits)


def spencer(times: pd.DatetimeIndex, lat: float, lon: float) -> tuple[np.ndarray, np.ndarray]:
    """Spencer (1971) sapma açısı ve zaman denklemi, Duffie & Beckman; tamsayı gün numarası."""
    n = times.dayofyear.to_numpy()
    g = 2 * np.pi * (n - 1) / 365.0
    dec = (
        0.006918 - 0.399912 * np.cos(g) + 0.070257 * np.sin(g) - 0.006758 * np.cos(2 * g)
        + 0.000907 * np.sin(2 * g) - 0.002697 * np.cos(3 * g) + 0.00148 * np.sin(3 * g)
    )
    eot = 229.18 * (
        0.000075 + 0.001868 * np.cos(g) - 0.032077 * np.sin(g)
        - 0.014615 * np.cos(2 * g) - 0.04089 * np.sin(2 * g)
    )
    minutes = times.hour.to_numpy() * 60.0 + times.minute.to_numpy()
    w = np.radians((minutes + 4 * lon + eot) / 4.0 - 180.0)
    phi = np.radians(lat)
    h = np.arcsin(np.sin(phi) * np.sin(dec) + np.cos(phi) * np.cos(dec) * np.cos(w))
    a = np.arctan2(np.sin(w), np.cos(w) * np.sin(phi) - np.tan(dec) * np.cos(phi))
    return np.degrees(h), np.mod(np.degrees(a) + 180.0, 360.0)


def _spa(times: pd.DatetimeIndex, lat: float, lon: float) -> tuple[np.ndarray, np.ndarray]:
    import pvlib

    sp = pvlib.solarposition.get_solarposition(times, lat, lon, method="nrel_numpy")
    return sp["elevation"].to_numpy(), sp["azimuth"].to_numpy()


def _compare(h, a, h_ref, a_ref) -> dict:
    up = h_ref >= MIN_ELEVATION_DEG
    shift = shadow_tip_shift_m(h[up], a[up], h_ref[up], a_ref[up], OBSTACLE_HEIGHT_M)
    dh = np.abs(h - h_ref)[up]
    da = np.abs((a - a_ref + 180.0) % 360.0 - 180.0)[up]
    bands = {}
    for lo, hi in ELEVATION_BANDS:
        m = (h_ref[up] >= lo) & (h_ref[up] < hi)
        bands[f"{lo}-{hi}"] = {
            "hours": int(m.sum()),
            "max_shift_m": _r(shift[m].max(), 2),
            "hours_over_1m": int((shift[m] > 1.0).sum()),
        }
    return {
        "hours_h_ge_5": int(up.sum()),
        "max_abs_elevation_diff_deg": _r(dh.max(), 4),
        "max_abs_azimuth_diff_deg": _r(da.max(), 4),
        "max_shadow_shift_m": _r(shift.max(), 2),
        "p99_shadow_shift_m": _r(np.percentile(shift, 99), 2),
        "hours_over_1m": int((shift > 1.0).sum()),
        "by_elevation_band_deg": bands,
    }


def _faces(h, a, dni_w_m2) -> dict:
    hr, ar = np.radians(h), np.radians(a)
    sun = np.stack([np.cos(hr) * np.sin(ar), np.cos(hr) * np.cos(ar), np.sin(hr)], axis=-1)
    up = h > 0
    out = {}
    for name, normal in FACES.items():
        energy_kwh = np.clip(sun @ np.array(normal), 0.0, None) * up * dni_w_m2 / 1000.0
        total = np.nansum(energy_kwh)
        out[name] = {
            "annual_kwh_m2": _r(total, 1),
            "share_h_lt_5_pct": _r(100 * np.nansum(energy_kwh[h < 5]) / total, 1),
            "share_h_lt_10_pct": _r(100 * np.nansum(energy_kwh[h < 10]) / total, 1),
        }
    return out


def _with_year(index: pd.DatetimeIndex, year: int) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(
        pd.to_datetime(
            {"year": year, "month": index.month, "day": index.day,
             "hour": index.hour, "minute": index.minute},
            utc=True,
        )
    )


def compute(raw: Path) -> dict:
    path = fetch.tmy_path(raw, False)
    tmy = pvgis.load_tmy(path)
    lat, lon = tmy.latitude, tmy.longitude
    dni = tmy.data["dni_w_m2"].to_numpy()
    mid = pd.DatetimeIndex(tmy.data.index + pd.Timedelta(minutes=30))

    h_spa, a_spa = _spa(mid, lat, lon)
    noaa = solar_position(mid, lat, lon)
    h_sp, a_sp = spencer(mid, lat, lon)
    faces_spa = _faces(h_spa, a_spa, dni)

    def face_diff(h, a):
        f = _faces(h, a, dni)
        return {k: _r(f[k]["annual_kwh_m2"] - faces_spa[k]["annual_kwh_m2"], 2) for k in f}

    year_choice = {}
    for year in (2001, 2020, 2026):
        fixed = _with_year(mid, year)
        h_y, a_y = _spa(fixed, lat, lon)
        both = (h_spa >= MIN_ELEVATION_DEG) & (h_y >= MIN_ELEVATION_DEG)
        shift = shadow_tip_shift_m(h_y[both], a_y[both], h_spa[both], a_spa[both])
        year_choice[str(year)] = {
            "max_abs_elevation_diff_deg": _r(np.abs(h_y - h_spa)[both].max(), 3),
            "max_shadow_shift_m": _r(shift.max(), 2),
            "hours_over_1m": int((shift > 1.0).sum()),
            "annual_face_diff_kwh_m2": face_diff(h_y, a_y),
        }

    stamp = pd.DatetimeIndex(tmy.data.index)
    h0, a0 = _spa(stamp, lat, lon)
    below_with_dni = (dni > 0) & (h_spa <= 0)

    return {
        "inputs": {
            "tmy": str(path.name),
            "tmy_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "latitude_deg": lat,
            "longitude_deg": lon,
            "reference": "pvlib NREL SPA (nrel_numpy), geometrik yükseklik",
            "evaluation_time": "her saatin kendi kaynak yılı; saat ortası (+30 dk) aksi belirtilmedikçe",
            "obstacle_height_m": OBSTACLE_HEIGHT_M,
            "min_elevation_deg": MIN_ELEVATION_DEG,
        },
        "algorithm_vs_spa": {
            "noaa": {**_compare(noaa.elevation_deg, noaa.azimuth_deg, h_spa, a_spa),
                     "annual_face_diff_kwh_m2": face_diff(noaa.elevation_deg, noaa.azimuth_deg)},
            "spencer_1971": {**_compare(h_sp, a_sp, h_spa, a_spa),
                             "annual_face_diff_kwh_m2": face_diff(h_sp, a_sp)},
        },
        "fixed_year_vs_source_year": year_choice,
        "unshaded_faces_spa": {
            "timestamp": _faces(h0, a0, dni),
            "plus_30_min": faces_spa,
            "plus_30_min_dni_below_horizon": {
                "hours": int(below_with_dni.sum()),
                "dni_kwh_m2": _r(dni[below_with_dni].sum() / 1000.0, 2),
            },
        },
    }


def main(argv: list[str] | None = None) -> None:
    ensure_repo_root()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--out", type=Path, default=Path("decisions/evidence/solar_validation.json"))
    args = parser.parse_args(argv)
    if not fetch.tmy_path(args.raw, False).exists():
        fetch.main(["--out", str(args.raw)])
    result = compute(args.raw)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"-> {args.out}")


if __name__ == "__main__":
    main()

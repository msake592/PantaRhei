"""M3 gölgesiz yüz ışınımının ve K-015 zamanlama kararının sayılarını üretir.

Kullanım:
    python -m pantarhei.reproduce_unshaded_irradiance [--raw data/raw]
        [--out decisions/evidence/unshaded_irradiance.json]

Hesaplananlar (PVGIS TMY, usehorizon=0, 8760 saat, iki konumun orta noktası;
iki konumda Güneş konumu pratikte aynı, K-013):
- Kutunun her yüzü için yıllık gölgesiz doğrudan ışınım (kWh/m²), Güneş
  saat ortasında tek anda (K-015).
- Aynı büyüklük, saat içinde 12 alt örnekle (5 dk) ortalanan cos θ ile:
  K-015'te reddedilen seçeneğin etkisi.
- Saat ortasında Güneş ufkun altındayken DNI > 0 olan saatler ve atılan enerji.

Çıktı deterministiktir (sayılar yuvarlanır, anahtarlar sıralı).
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from pantarhei import fetch
from pantarhei.config import SITES
from pantarhei.irradiance import BOX_FACES, below_horizon_dni_report, box_beam_w_m2, tmy_box_beam_w_m2
from pantarhei.loaders import pvgis
from pantarhei.paths import ensure_repo_root
from pantarhei.solar import tmy_solar_position

SUBSAMPLES_PER_HOUR = 12


def _r(value: float, ndigits: int = 1) -> float:
    return round(float(value), ndigits)


def compute(raw: Path) -> dict:
    path = fetch.tmy_path(raw, False)
    tmy = pvgis.load_tmy(path)
    lat = sum(s.lat for s in SITES.values()) / len(SITES)
    lon = sum(s.lon for s in SITES.values()) / len(SITES)
    dni = tmy.data["dni_w_m2"]

    midpoint, sun = tmy_box_beam_w_m2(tmy.data, lat, lon)
    # 1 saatlik adım: W/m² toplamı / 1000 = kWh/m².
    annual_mid = midpoint.sum(skipna=False) / 1000.0

    sub = None
    for i in range(SUBSAMPLES_PER_HOUR):
        offset = (i + 0.5) * 60.0 / SUBSAMPLES_PER_HOUR
        part = box_beam_w_m2(dni, tmy_solar_position(tmy.data.index, lat, lon, offset))
        sub = part if sub is None else sub + part
    annual_sub = (sub / SUBSAMPLES_PER_HOUR).sum(skipna=False) / 1000.0

    faces = {}
    for f in BOX_FACES:
        col = f"{f.key}_beam_w_m2"
        m, s = annual_mid[col], annual_sub[col]
        faces[f.key] = {
            "midpoint_kwh_m2": _r(m),
            "subsample12_kwh_m2": _r(s),
            "subsample_minus_midpoint_pct": _r(100.0 * (s - m) / m, 2) if m > 0 else None,
        }

    return {
        "input": {
            "tmy_file": path.name,
            "tmy_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "hours": len(tmy.data),
            "missing_dni_hours": int(dni.isna().sum()),
            "annual_dni_kwh_m2": _r(dni.sum() / 1000.0),
            "lat_deg": round(lat, 7),
            "lon_deg": round(lon, 7),
        },
        "annual_unshaded_beam_by_face": faces,
        "below_horizon_at_midpoint": {
            k: (_r(v, 2) if isinstance(v, float) else v) for k, v in below_horizon_dni_report(dni, sun).items()
        },
    }


def main(argv: list[str] | None = None) -> None:
    ensure_repo_root()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--out", type=Path, default=Path("decisions/evidence/unshaded_irradiance.json"))
    args = parser.parse_args(argv)
    if not fetch.tmy_path(args.raw, False).exists():
        fetch.main(["--out", str(args.raw)])
    result = compute(args.raw)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"-> {args.out}")


if __name__ == "__main__":
    main()

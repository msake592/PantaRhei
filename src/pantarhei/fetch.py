"""Pilot bölgenin ham verisini tek komutla indirir ve özetler.

Kullanım:
    python -m pantarhei.fetch [--out data/raw] [--half-size 300] [--map-half-size 360]

İndirilenler (dosya zaten varsa yeniden indirilmez):
- PVGIS TMY, iki aday konumun orta noktası için, usehorizon=0 ve 1
- Her aday konum için AHN DSM ve DTM penceresi (kenar = 2 × half-size)
- M7 yerleştirme haritası için iki konumun orta noktasında AHN DSM ve DTM
  penceresi (kenar = 2 × map-half-size; anahtar `harita`, K-023)
"""
from __future__ import annotations

import argparse
from pathlib import Path

from pantarhei.config import MAP_WINDOW_KEY, SITES, map_center_rd
from pantarhei.loaders import ahn, pvgis


def tmy_path(out: Path, use_horizon: bool) -> Path:
    return out / f"pvgis_tmy_usehorizon{int(use_horizon)}.json"


def ahn_path(out: Path, site_key: str, coverage: str, half_size_m: float) -> Path:
    return out / f"ahn_{coverage}_{site_key}_{int(half_size_m)}m.tif"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("data/raw"))
    parser.add_argument(
        "--half-size",
        type=float,
        default=300.0,
        help="AHN penceresinin yarı kenarı, metre (K-014: kenar açık gökyüzü sayıldığından ~200-300 m tampon gerekir)",
    )
    parser.add_argument(
        "--map-half-size",
        type=float,
        default=360.0,
        help="M7 harita penceresinin yarı kenarı, metre (harita alanı + ≥ 250 m tampon)",
    )
    args = parser.parse_args(argv)

    # PVGIS çözünürlüğü kilometre ölçeğinde; 85 m aralıklı iki konum için tek TMY yeterli.
    lat = sum(s.lat for s in SITES.values()) / len(SITES)
    lon = sum(s.lon for s in SITES.values()) / len(SITES)

    print(f"PVGIS TMY: enlem {lat:.5f}, boylam {lon:.5f}")
    for use_horizon in (False, True):
        path = pvgis.download_tmy(lat, lon, use_horizon, tmy_path(args.out, use_horizon))
        tmy = pvgis.load_tmy(path)
        missing = {k: v for k, v in tmy.missing_counts().items() if v}
        print(
            f"  usehorizon={int(use_horizon)}: {len(tmy.data)} saat, "
            f"kaynak {tmy.radiation_db}, eksik değer: {missing or 'yok'} -> {path}"
        )

    for site in SITES.values():
        x, y = site.rd()
        print(f"AHN, {site.name} (OSM way {site.osm_way}): RD x={x:.1f}, y={y:.1f}")
        for coverage in ahn.COVERAGES:
            path = ahn.download_window(
                coverage, x, y, args.half_size, ahn_path(args.out, site.key, coverage, args.half_size)
            )
            raster = ahn.load_raster(path)
            print(
                f"  {coverage}: {raster.values.shape[0]}×{raster.values.shape[1]} piksel, "
                f"{raster.pixel_size_m[0]} m, veri yok: %{100 * raster.missing_fraction():.1f} -> {path}"
            )


    mx, my = map_center_rd()
    print(f"AHN, M7 harita penceresi (orta nokta): RD x={mx:.1f}, y={my:.1f}")
    for coverage in ahn.COVERAGES:
        path = ahn.download_window(
            coverage, mx, my, args.map_half_size, ahn_path(args.out, MAP_WINDOW_KEY, coverage, args.map_half_size)
        )
        raster = ahn.load_raster(path)
        print(
            f"  {coverage}: {raster.values.shape[0]}×{raster.values.shape[1]} piksel, "
            f"veri yok: %{100 * raster.missing_fraction():.1f} -> {path}"
        )


if __name__ == "__main__":
    main()

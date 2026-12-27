"""Pilot bölgenin ham verisini tek komutla indirir ve özetler.

Kullanım:
    python -m pantarhei.fetch [--out data/raw] [--half-size 300] [--map-half-size 360]
    python -m pantarhei.fetch --region configs/regions/<bölge>.toml

İndirilenler (dosya zaten varsa yeniden indirilmez):
- PVGIS TMY, iki aday konumun orta noktası için, usehorizon=0 ve 1
- Her aday konum için AHN DSM ve DTM penceresi (kenar = 2 × half-size)
- M7 yerleştirme haritası için iki konumun orta noktasında AHN DSM ve DTM
  penceresi (kenar = 2 × map-half-size; anahtar `harita`, K-023)
- M10 Florida doğrulaması (K-028): Homestead için PVGIS-ERA5 2016 saatlik
  seri (yatay + iki eksenli) ve PVGIS TMY (nem, uzun dalga, basınç)

`--region` ile yalnız o bölgenin TMY'si ve AHN penceresi, bölgenin kendi
klasörüne iner (`data/raw/<bölge>/`; pilot bölgede `data/raw/`).
"""
from __future__ import annotations

import argparse
from pathlib import Path

from pantarhei.config import FLORIDA_KEY, FLORIDA_LAT, FLORIDA_LON, FLORIDA_YEAR, MAP_WINDOW_KEY, SITES, map_center_rd
from pantarhei.loaders import ahn, pvgis
from pantarhei.paths import ensure_repo_root
from pantarhei.region import Region, load_region


def tmy_path(out: Path, use_horizon: bool) -> Path:
    return out / f"pvgis_tmy_usehorizon{int(use_horizon)}.json"


def florida_tmy_path(out: Path) -> Path:
    return out / f"pvgis_tmy_{FLORIDA_KEY}_usehorizon0.json"


def florida_series_path(out: Path, mounting: str) -> Path:
    return out / f"pvgis_era5_{FLORIDA_KEY}_{FLORIDA_YEAR}_{mounting}.json"


def fetch_florida(out: Path) -> None:
    """M10 Florida doğrulama verisi (K-028)."""
    print(f"PVGIS Florida ({FLORIDA_KEY}): enlem {FLORIDA_LAT}, boylam {FLORIDA_LON}")
    for m in pvgis.SERIES_MOUNTINGS:
        path = pvgis.download_series(FLORIDA_LAT, FLORIDA_LON, FLORIDA_YEAR, FLORIDA_YEAR, m, florida_series_path(out, m))
        print(f"  ERA5 {FLORIDA_YEAR} {m} -> {path}")
    s = pvgis.load_series(florida_series_path(out, "horizontal"), florida_series_path(out, "two_axis"))
    missing = {k: int(v) for k, v in s.data.isna().sum().items() if v}
    print(f"  seri: {len(s.data)} saat, kaynak {s.radiation_db}, eksik değer: {missing or 'yok'}")
    path = pvgis.download_tmy(FLORIDA_LAT, FLORIDA_LON, False, florida_tmy_path(out))
    tmy = pvgis.load_tmy(path)
    print(f"  TMY: {len(tmy.data)} saat, kaynak {tmy.radiation_db} -> {path}")


def ahn_path(out: Path, site_key: str, coverage: str, half_size_m: float) -> Path:
    return out / f"ahn_{coverage}_{site_key}_{int(half_size_m)}m.tif"


def fetch_region(raw: Path, region: Region) -> None:
    """Bir bölgenin AHN penceresi ve PVGIS TMY'si (usehorizon=0), kendi klasörüne."""
    out = region.raw_dir(raw)
    x, y = region.center_rd
    print(f"{region.name}: RD x={x:.1f}, y={y:.1f} -> {out}")
    for coverage in ahn.COVERAGES:
        path = ahn.download_window(
            coverage, x, y, region.window_half_size_m,
            ahn_path(out, MAP_WINDOW_KEY, coverage, region.window_half_size_m),
        )
        raster = ahn.load_raster(path)
        print(f"  {coverage}: veri yok %{100 * raster.missing_fraction():.1f} (su, bina altı ya da ülke dışı) -> {path}")
    path = pvgis.download_tmy(region.lat, region.lon, False, tmy_path(out, False))
    tmy = pvgis.load_tmy(path)
    missing = {k: v for k, v in tmy.missing_counts().items() if v}
    print(f"  TMY: {len(tmy.data)} saat, kaynak {tmy.radiation_db}, eksik değer: {missing or 'yok'} -> {path}")


def main(argv: list[str] | None = None) -> None:
    ensure_repo_root()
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
    parser.add_argument("--region", type=Path, help="yalnız bu bölge dosyasının verisini indir")
    args = parser.parse_args(argv)
    if args.region:
        fetch_region(args.out, load_region(args.region))
        return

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

    fetch_florida(args.out)


if __name__ == "__main__":
    main()

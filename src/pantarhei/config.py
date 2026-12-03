"""Pilot bölgenin sabit girdileri (karar kayıtlarından).

Koordinatlar OSM'deki oyun alanı çokgeninin Overpass "center" değeridir
(çokgenin sınır kutusunun merkezi, ağırlık merkezi değil).
"""
from __future__ import annotations

from dataclasses import dataclass

from pyproj import Transformer


@dataclass(frozen=True)
class Site:
    key: str
    name: str
    osm_way: int
    lat: float  # WGS84, derece
    lon: float  # WGS84, derece

    def rd(self) -> tuple[float, float]:
        """RD New (EPSG:28992) koordinatları, metre: (x, y)."""
        return _WGS84_TO_RD.transform(self.lon, self.lat)


# always_xy=True: girdi sırası (boylam, enlem), çıktı sırası (x, y).
_WGS84_TO_RD = Transformer.from_crs("EPSG:4326", "EPSG:28992", always_xy=True)

# K-009: Utrecht, Leidsche Rijn / Grauwaart, aynı yeşil şerit.
SITES: dict[str, Site] = {
    "golgeli": Site("golgeli", "Kısmen gölgeli", 911547072, 52.0951083, 5.0599067),
    "acik": Site("acik", "Açık", 911547088, 52.0943714, 5.0602763),
}

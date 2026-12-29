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


def wgs84_to_rd(lat: float, lon: float) -> tuple[float, float]:
    """WGS84 (derece) -> RD New (metre): (x, y)."""
    return _WGS84_TO_RD.transform(lon, lat)


# K-009: Utrecht, Leidsche Rijn / Grauwaart, aynı yeşil şerit.
SITES: dict[str, Site] = {
    "golgeli": Site("golgeli", "Kısmen gölgeli", 911547072, 52.0951083, 5.0599067),
    "acik": Site("acik", "Açık", 911547088, 52.0943714, 5.0602763),
}


@dataclass(frozen=True)
class Material:
    key: str
    name: str
    solar_absorptance: float | None  # güneş spektrumu ağırlıklı α, [0, 1]; kaynak yoksa None
    source: str


# K-011: yeşil PE, α ≈ 0,80 = 1 − TSR (%20,3), tek patent numunesi
# (US 2011/0151163 A1, LDPE; opaklık belgelenmemiş, pigment NIR yansıtıcı).
# Yaklaşık değerdir; soğurulan doz da "yaklaşık" etiketlenir.
MATERIAL = Material(
    "pe_yesil",
    "Yeşil polietilen",
    0.80,
    "US 2011/0151163 A1, TSR %20,3 -> α ≈ 0,80 (K-011)",
)


# M7 (K-023): yerleştirme haritası için iki konumun RD orta noktasında ayrı bir
# AHN penceresi. Dosya adı anahtarı `MAP_WINDOW_KEY` (fetch.ahn_path).
MAP_WINDOW_KEY = "harita"


AHN_NATIVE_PIXEL_M = 0.5


def map_center_rd() -> tuple[float, float]:
    """İki aday konumun RD New orta noktası, AHN'nin 0,5 m ızgarasına yuvarlanmış (x, y).

    Yuvarlama, pencere sınırlarını AHN'nin kendi piksel ızgarasına oturtur;
    PDOK WCS hizasız bir pencereyi en yakın komşuyla yeniden örnekler (her
    piksel ≤ 0,25 m kayar). M4–M6'nın konum pencereleri hizasızdır; M7
    haritası hizalı pencereyi kullanır ve farkı raporlar (`reproduce_placement`).
    """
    pts = [s.rd() for s in SITES.values()]
    q = AHN_NATIVE_PIXEL_M
    mx = sum(p[0] for p in pts) / len(pts)
    my = sum(p[1] for p in pts) / len(pts)
    return round(mx / q) * q, round(my / q) * q


# M10 (K-028): Florida dış ortam doğrulaması. Fairbrother ve ark. 2019 yalnız
# "Homestead yakını" der; koordinat Homestead şehir merkezidir (yaklaşık). ERA5
# ızgarası ~0,25° (~28 km) olduğundan birkaç km'lik konum belirsizliği hava
# verisini değiştirmez.
FLORIDA_LAT = 25.4687
FLORIDA_LON = -80.4776
FLORIDA_YEAR = 2016
FLORIDA_KEY = "homestead"

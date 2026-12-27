"""Bölge ayarı: Hollanda'da bir harita alanını TOML dosyasından okur.

Bir bölge = merkez (WGS84, derece), harita alanı (metre) ve AHN penceresi.
Merkez RD New'a (EPSG:28992) çevrilip AHN'nin 0,5 m ızgarasına yuvarlanır;
böylece indirilen pencere yeniden örneklenmez (K-023) ve alan sınırları
piksel kenarlarına oturur.

Ham veri bölge başına ayrı klasöre iner (`raw_dir`). İndirme kodu var olan
dosyayı yeniden indirmediğinden, ortak klasör ikinci bölgede sessizce ilk
bölgenin verisini kullandırırdı.

Denetimler: pencere AHN kapsamının sınır kutusunda, tampon ≥ `min_buffer_m`
(K-014), sınırlar 0,5 m'nin katı. Sınır kutusu ülke sınırı değildir: sınıra
yakın bölgede pencerenin yurt dışında kalan kısmı NaN'dır ve engel sayılmaz.
"""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pantarhei.config import AHN_NATIVE_PIXEL_M, wgs84_to_rd

DEFAULT_REGION = Path("configs/regions/utrecht.toml")
# PDOK AHN WCS DescribeCoverage zarfı, RD New metre: (x_min, y_min, x_max, y_max).
AHN_EXTENT_RD = (10000.0, 306250.0, 280000.0, 618750.0)


@dataclass(frozen=True)
class Region:
    key: str
    name: str
    lat: float  # WGS84, derece
    lon: float
    width_m: float  # doğu-batı
    height_m: float  # kuzey-güney
    window_half_size_m: float = 360.0
    min_buffer_m: float = 250.0
    raw_subdir: str | None = None  # None: key

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-z0-9_-]+", self.key):
            raise ValueError(f"Bölge anahtarı yalnız a-z, 0-9, _ ve - içerebilir: {self.key!r}")
        if self.raw_subdir not in (None, "", self.key):
            raise ValueError("raw_subdir yalnız boş ya da bölge anahtarı olabilir")
        if self.width_m <= 0 or self.height_m <= 0:
            raise ValueError(f"{self.key}: alan boyutları pozitif olmalı")
        x, y = self.center_rd
        h = self.window_half_size_m
        ax0, ay0, ax1, ay1 = AHN_EXTENT_RD
        if not (ax0 <= x - h and x + h <= ax1 and ay0 <= y - h and y + h <= ay1):
            raise ValueError(f"{self.key}: pencere AHN kapsamının (Hollanda) dışında, RD ({x}, {y})")
        if self.buffer_m < self.min_buffer_m:
            raise ValueError(f"{self.key}: tampon {self.buffer_m:g} m < {self.min_buffer_m:g} m (K-014)")
        for v in (*self.extent_rd, h):
            if v % AHN_NATIVE_PIXEL_M:
                raise ValueError(f"{self.key}: alan ve pencere sınırları {AHN_NATIVE_PIXEL_M} m'nin katı olmalı")

    @property
    def center_rd(self) -> tuple[float, float]:
        """Merkez, RD New metre, 0,5 m ızgarasına yuvarlanmış (x, y)."""
        q = AHN_NATIVE_PIXEL_M
        x, y = wgs84_to_rd(self.lat, self.lon)
        return round(x / q) * q, round(y / q) * q

    @property
    def extent_rd(self) -> tuple[float, float, float, float]:
        """Harita alanı, RD New metre: (x_min, y_min, x_max, y_max)."""
        x, y = self.center_rd
        return x - self.width_m / 2, y - self.height_m / 2, x + self.width_m / 2, y + self.height_m / 2

    @property
    def buffer_m(self) -> float:
        """Harita sınırından pencere kenarına en az uzaklık, metre."""
        return self.window_half_size_m - max(self.width_m, self.height_m) / 2

    def contains(self, x: float, y: float) -> bool:
        """RD noktası harita alanının içinde mi (sınırlar dahil)."""
        x0, y0, x1, y1 = self.extent_rd
        return x0 <= x <= x1 and y0 <= y <= y1

    def raw_dir(self, raw: Path) -> Path:
        """Bu bölgenin ham veri klasörü."""
        return Path(raw) / (self.key if self.raw_subdir is None else self.raw_subdir)


def load_region(path: str | Path) -> Region:
    """TOML dosyasının [region] tablosu. Bilinmeyen ya da eksik alan hata verir."""
    with open(path, "rb") as f:
        r = tomllib.load(f)["region"]
    text = {"key", "name", "raw_subdir"}
    fields: dict[str, Any] = {k: str(v) if k in text else float(v) for k, v in r.items()}
    return Region(**fields)

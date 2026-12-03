"""AHN (Actueel Hoogtebestand Nederland) DSM/DTM pencerelerini indirme ve okuma.

Kaynak: PDOK WCS, 0,5 m çözünürlük, CC0 lisans.
Koordinatlar RD New (EPSG:28992), metre. Yükseklikler NAP'a göre metre.

DSM: bina ve ağaçlar dahil yüzey. DTM: çıplak zemin; binaların ve suyun
altında veri yoktur. Veri olmayan pikseller NaN olur, asla 0 olmaz.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
import requests
from rasterio.transform import Affine

PDOK_AHN_WCS = "https://service.pdok.nl/rws/ahn/wcs/v1_0"
COVERAGES = ("dsm_05m", "dtm_05m")
RD_NEW = "EPSG:28992"


@dataclass(frozen=True)
class Raster:
    values: np.ndarray  # float64, (satır, sütun); NaN = veri yok
    transform: Affine  # piksel (sütun, satır) -> RD (x, y), pikselin sol üst köşesi
    crs: str

    @property
    def pixel_size_m(self) -> tuple[float, float]:
        """Piksel boyutu (x yönü, y yönü), metre."""
        return abs(self.transform.a), abs(self.transform.e)

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        """(x_min, y_min, x_max, y_max), metre."""
        rows, cols = self.values.shape
        x0, y0 = self.transform @ (0, 0)
        x1, y1 = self.transform @ (cols, rows)
        return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)

    def rowcol(self, x: float, y: float) -> tuple[int, int]:
        """RD koordinatının düştüğü pikselin (satır, sütun) indisi."""
        col, row = ~self.transform @ (x, y)
        return int(np.floor(row)), int(np.floor(col))

    def xy(self, row: int, col: int) -> tuple[float, float]:
        """Pikselin merkezinin RD koordinatı (x, y)."""
        return self.transform @ (col + 0.5, row + 0.5)

    def missing_fraction(self) -> float:
        """Veri olmayan piksellerin oranı (0–1)."""
        return float(np.isnan(self.values).mean())


def download_window(
    coverage: str,
    x: float,
    y: float,
    half_size_m: float,
    out_path: Path,
    timeout: float = 120,
) -> Path:
    """(x, y) merkezli kare bir pencereyi GeoTIFF olarak indirir.

    Pencere kenarı 2 × half_size_m metredir. Dosya varsa yeniden indirmez.
    """
    if coverage not in COVERAGES:
        raise ValueError(f"Bilinmeyen kapsam: {coverage!r}; geçerli: {COVERAGES}")
    out_path = Path(out_path)
    if out_path.exists():
        return out_path
    params = [
        ("service", "WCS"),
        ("version", "2.0.1"),
        ("request", "GetCoverage"),
        ("coverageId", coverage),
        ("format", "image/tiff"),
        ("subset", f"x({x - half_size_m},{x + half_size_m})"),
        ("subset", f"y({y - half_size_m},{y + half_size_m})"),
    ]
    response = requests.get(PDOK_AHN_WCS, params=params, timeout=timeout)
    response.raise_for_status()
    if "tiff" not in response.headers.get("content-type", ""):
        # WCS hataları XML olarak 200 koduyla dönebilir.
        raise ValueError(f"PDOK GeoTIFF döndürmedi: {response.text[:300]}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(response.content)
    return out_path


def load_raster(path: Path) -> Raster:
    """GeoTIFF'i okur; nodata ve sonlu olmayan değerleri NaN yapar."""
    with rasterio.open(path) as ds:
        values = ds.read(1).astype("float64")
        nodata = ds.nodata
        transform = ds.transform
        crs = ds.crs.to_string() if ds.crs else ""

    if crs != RD_NEW:
        raise ValueError(f"RD New ({RD_NEW}) bekleniyordu, dosyada: {crs or 'yok'}")
    if nodata is not None:
        values[values == nodata] = np.nan
    values[~np.isfinite(values)] = np.nan
    return Raster(values=values, transform=transform, crs=crs)

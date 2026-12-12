"""DSM üzerinde ufuk açısı taraması (aday konum seçimi için tarama metriği).

Gözlemci noktasından her azimut yönünde düz bir ışın atılır; ışın boyunca
DSM yüksekliği örneklenir ve ufuk açısı

    h(az) = max_d atan2(z_dsm(d) - z_gözlemci, d)      [derece]

olarak alınır. Azimut derece, kuzeyden saat yönünde (0 = kuzey, 90 = doğu).
Mesafe ve yükseklikler metre (RD New, NAP).

Sayısal notlar:
- Örnekleme en yakın piksel (bilinear yok). Adım `step_m` piksel boyutunun
  yarısıdır (0,25 m), böylece ışın bir pikseli atlamaz.
- Azimut çözünürlüğü sonludur: 1°'de 300 m uzakta iki ışın arası ~5 m'dir;
  uzaktaki dar engeller (direk, tek ağaç) ışınlar arasında kalabilir.
- Kenar kuralı (K-014): ışın `Raster.contains` False döndürdüğünde durur;
  pencere dışı engelsiz (açık gökyüzü) sayılır. Bu yüzden sonuç pencere
  boyutuna (tampon) bağlıdır; `fetch --half-size` ile birlikte raporlanmalı.
- DSM'de veri olmayan (NaN) örnekler atlanır ve sayılır; 0 yapılmaz. Bir
  ışında hiç geçerli örnek yoksa o azimutun ufku NaN'dır.
- Bu bir güneşlenme sonucu değildir; yalnızca konum seçimini destekler.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from pantarhei.loaders.ahn import Raster


@dataclass(frozen=True)
class HorizonProfile:
    azimuth_deg: np.ndarray  # (n,), kuzeyden saat yönünde
    horizon_deg: np.ndarray  # (n,), ufuk açısı; NaN = ışında geçerli örnek yok
    distance_m: np.ndarray  # (n,), en yüksek açıyı veren engelin uzaklığı
    obstacle_height_m: np.ndarray  # (n,), o engelin DSM yüksekliği (NAP)
    ray_length_m: np.ndarray  # (n,), ışının pencere kenarına kadar uzunluğu
    missing_samples: int  # ışınlar boyunca NaN DSM örneği sayısı

    def sector_max(self, center_deg: float, half_width_deg: float) -> float:
        """[merkez − yarı genişlik, merkez + yarı genişlik] dilimindeki en büyük ufuk açısı."""
        diff = (self.azimuth_deg - center_deg + 180.0) % 360.0 - 180.0
        mask = np.abs(diff) <= half_width_deg + 1e-9
        values = self.horizon_deg[mask]
        if values.size == 0 or np.all(np.isnan(values)):
            return float("nan")
        return float(np.nanmax(values))

    def at(self, azimuth_deg: float) -> float:
        """Tam olarak verilen azimuttaki (tek ışın) ufuk açısı."""
        idx = np.flatnonzero(np.isclose(self.azimuth_deg, azimuth_deg % 360.0))
        if idx.size == 0:
            raise ValueError(f"{azimuth_deg}° profilde yok")
        return float(self.horizon_deg[idx[0]])


def horizon_profile(
    dsm: Raster,
    x: float,
    y: float,
    z_observer: float,
    azimuth_step_deg: float = 1.0,
    step_m: float | None = None,
    start_m: float | None = None,
) -> HorizonProfile:
    """(x, y, z_observer) noktasından 360° ufuk profili.

    `step_m` varsayılanı piksel boyutunun yarısı; `start_m` varsayılanı bir
    piksel boyutu, böylece gözlemcinin kendi pikseli (piksel merkezindeyse) hiçbir
    yönde örneklenmez.
    """
    if not np.isfinite(z_observer):
        raise ValueError("Gözlemci yüksekliği sonlu olmalı (DTM'de veri yok olabilir)")
    if not dsm.contains(x, y):
        raise ValueError("Gözlemci DSM penceresinin dışında")
    pixel = min(dsm.pixel_size_m)
    step = pixel / 2 if step_m is None else step_m
    start = pixel if start_m is None else start_m

    x_min, y_min, x_max, y_max = dsm.bounds
    max_len = float(np.hypot(x_max - x_min, y_max - y_min))
    distances = np.arange(start, max_len + step, step)

    azimuths = np.arange(0.0, 360.0, azimuth_step_deg)
    az_rad = np.radians(azimuths)[:, None]
    px = x + distances[None, :] * np.sin(az_rad)
    py = y + distances[None, :] * np.cos(az_rad)

    inside = dsm.contains(px, py)
    # Işın kenara ilk vardığında durur: o noktadan sonrası (geri girse bile) dışarıda.
    inside = np.cumprod(inside, axis=1).astype(bool)

    row, col = dsm._fractional_rowcol(np.where(inside, px, x), np.where(inside, py, y))
    z = dsm.values[np.floor(row).astype(int), np.floor(col).astype(int)]
    z = np.where(inside, z, np.nan)
    missing = int(np.sum(inside & np.isnan(z)))

    angle = np.degrees(np.arctan2(z - z_observer, distances[None, :]))
    valid = ~np.isnan(angle)
    any_valid = valid.any(axis=1)
    best = np.argmax(np.where(valid, angle, -np.inf), axis=1)
    rows = np.arange(len(azimuths))

    horizon = np.where(any_valid, angle[rows, best], np.nan)
    dist = np.where(any_valid, distances[best], np.nan)
    height = np.where(any_valid, z[rows, best], np.nan)
    ray_len = np.where(inside.any(axis=1), distances[np.maximum(inside.sum(axis=1) - 1, 0)], 0.0)

    return HorizonProfile(
        azimuth_deg=azimuths,
        horizon_deg=horizon,
        distance_m=dist,
        obstacle_height_m=height,
        ray_length_m=ray_len,
        missing_samples=missing,
    )

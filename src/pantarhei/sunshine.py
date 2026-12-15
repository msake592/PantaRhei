"""M9: yıllık güneşlenme saati ve yatay doğrudan doz haritası (Ratti–Richens, K-016).

Her TMY saati için (saat ortası, görünür yükseklik; K-013, K-015, K-017)
harita bölgesindeki her zemin pikselinin güneşte olup olmadığı
`shadow_map(region=...)` ile bulunur ve yıl boyunca toplanır:

- `sunlit_hours`: Güneş ufkun üstünde (h > 0) VE piksel gölgede değil;
  saat. Hava durumundan bağımsız, geometrik "olası güneşlenme" süresidir
  (bulutlu saatler de sayılır; WMO güneşlenme süresi değildir).
- `beam_kwh_m2`: yatay doğrudan doz, Σ DNI · sin h · güneşte / 1000, kWh/m²
  (alıcı yatay zemin; M6'daki zemin pikseli metriğiyle aynı tanım).

Gün örneklemesi (ayrıklaştırma, kullanıcı seçimi 3B): `day_stride` = k ise
yalnızca TMY'nin her k. günü hesaplanır ve sonuç k ile ölçeklenir
(sistematik örnekleme; 365 gün k'ya tam bölünmezse ağırlık 365 / örnek gün
sayısıdır). Hata, `day_stride` = 1 (her gün) referansıyla ölçülür;
`reproduce_sunshine` bunu raporlar.

Sınırlar: alıcı yüksekliği pikselin kendi DSM değeridir; yalnızca zemin
pikselleri (DSM − DTM < 0,5 m, M7 geçerlilik eşiği) gösterilir. Kenar kuralı
K-014: harita penceresi bölgenin her yanında ≥ 250 m tampon bırakır.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from pantarhei.loaders.ahn import Raster
from pantarhei.placement import GROUND_MAX_HEIGHT_M  # M7 geçerlilik eşiği
from pantarhei.shadow import shadow_map




@dataclass(frozen=True)
class SunshineMap:
    sunlit_hours: np.ndarray  # (satır, sütun) saat/yıl; zemin dışı NaN
    beam_kwh_m2: np.ndarray  # (satır, sütun) yatay doğrudan, kWh/m²/yıl; zemin dışı NaN
    ground: np.ndarray  # (satır, sütun) bool; zemin pikseli mi
    sun_up_hours: float  # örneklenen ve ölçeklenen h > 0 saat sayısı (engelsiz üst sınır)
    n_sun_positions: int  # hesaplanan Güneş konumu (gölge haritası) sayısı
    n_days: int  # örneklenen gün sayısı
    weight: float  # her örnek saatin ağırlığı (365 / n_days)
    missing_samples: int  # gölge testinde NaN DSM örneği sayısı (engel sayılmadı)


def ground_mask(dsm: Raster, dtm: Raster, region: tuple[slice, slice]) -> np.ndarray:
    """Zemin pikseli: DSM ve DTM var, DSM − DTM < 0,5 m."""
    s, t = dsm.values[region], dtm.values[region]
    with np.errstate(invalid="ignore"):
        return np.isfinite(s) & np.isfinite(t) & (s - t < GROUND_MAX_HEIGHT_M)


def sampled_hours(n_hours: int, day_stride: int, day_offset: int = 0) -> np.ndarray:
    """TMY satır indisleri: her `day_stride`. günün 24 saati (gün = satır // 24)."""
    if n_hours % 24:
        raise ValueError("TMY tam günlerden oluşmalı")
    if day_stride < 1 or not 0 <= day_offset < day_stride:
        raise ValueError("day_stride ≥ 1 ve 0 ≤ day_offset < day_stride olmalı")
    days = np.arange(n_hours // 24)
    keep = days[day_offset::day_stride]
    return (keep[:, None] * 24 + np.arange(24)[None, :]).ravel()


def sunshine_map(
    dsm: Raster,
    dtm: Raster,
    region: tuple[slice, slice],
    dni_w_m2: np.ndarray,
    elevation_deg: np.ndarray,
    azimuth_deg: np.ndarray,
    day_stride: int = 1,
    day_offset: int = 0,
) -> SunshineMap:
    """Bölgedeki zemin piksellerinin yıllık güneşlenme saati ve yatay doğrudan dozu.

    Girdiler TMY uzunluğunda (8760) saatlik dizilerdir; açı derece, DNI W/m².
    DNI NaN ise o saatin dozu NaN olur (0'a çevrilmez); güneşlenme saati DNI'dan
    bağımsızdır.
    """
    dni = np.asarray(dni_w_m2, dtype=float)
    h = np.asarray(elevation_deg, dtype=float)
    az = np.asarray(azimuth_deg, dtype=float)
    if not (dni.shape == h.shape == az.shape) or dni.ndim != 1:
        raise ValueError("dni, elevation, azimuth aynı uzunlukta 1B olmalı")
    if dsm.values.shape != dtm.values.shape or dsm.transform != dtm.transform:
        raise ValueError("DSM ve DTM aynı ızgarada olmalı")

    idx = sampled_hours(dni.size, day_stride, day_offset)
    n_days = idx.size // 24
    weight = (dni.size // 24) / n_days
    ground = ground_mask(dsm, dtm, region)
    hours = np.zeros(ground.shape)
    beam = np.zeros(ground.shape)
    up_hours = 0.0
    n_pos = 0
    missing = 0
    for i in idx:
        if h[i] <= 0:
            continue
        m = shadow_map(dsm, float(h[i]), float(az[i]), region=region)
        lit = ~m.shadow & m.valid
        hours += lit
        beam += lit * (dni[i] * np.sin(np.radians(h[i])))
        up_hours += 1
        n_pos += 1
        missing += m.missing_samples
    hours *= weight
    beam *= weight / 1000.0
    hours[~ground] = np.nan
    beam[~ground] = np.nan
    return SunshineMap(hours, beam, ground, up_hours * weight, n_pos, n_days, weight, missing)

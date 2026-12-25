"""Difüz gökyüzü ve yerden yansıyan ışınım: Hay–Davies (M8, K-024 1B).

Yüz (ya da yüz noktası) için gelen ışınım, W/m²:

    E = E_doğrudan·f + E_cs·f + E_iso_birim·F_gök + E_yer

- E_doğrudan = DNI·max(cos θ, 0) (`irradiance.py`, K-015), f güneşli kesir
  (DDA, K-022). Güneş ufkun altındaysa 0.
- Hay–Davies (1980): anizotropi indeksi A = DNI / I0 (I0: dış atmosfer
  normal ışınımı). Difüzün A payı Güneş çevresinden (circumsolar) gelir ve
  doğrudan ışın gibi yansıtılır: E_cs = DHI·A·R_b, R_b = max(cos θ, 0) /
  max(cos Z, 0,01745) (pvlib ile aynı kırpma; Z = 90° − h). Güneş yönünden
  geldiği için doğrudanla AYNI güneşli kesirle (f) gölgelenir.
- Kalan (1 − A) payı izotropiktir: E_iso_birim = DHI·(1 − A); yüze düşen
  pay gökyüzü görüş faktörüyle (F_gök, `sky.py`) çarpılır. Engelsiz yüzde
  F_gök = (1 + cos β)/2 ve sonuç pvlib `haydavies` ile birebir aynıdır.
- Yerden yansıma: E_yer = ρ·GHI·F_zemin, F_zemin = (1 − cos β)/2. Zemin
  gölgesi ve engellerin yansıması yok sayılır (sınırlama: gölgeli konumda
  yansıma biraz fazla, engel yansıması eksik).

Albedo ρ = 0,23: FAO-56 referans çim yüzeyi (Allen ve ark. 1998, FAO
Irrigation and Drainage Paper 56).

Uç durumlar: h ≤ 0 iken doğrudan ve circumsolar 0 (K-015); izotropik ve
yansıyan kısım sürer (alacakaranlık difüzü). NaN girdi NaN kalır.

Birimler: W/m², derece; dış atmosfer ışınımı Spencer (1971), güneş sabiti
1366,1 W/m² (pvlib `get_extra_radiation` varsayılanı ile aynı).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

SOLAR_CONSTANT_W_M2 = 1366.1
GRASS_ALBEDO = 0.23  # FAO-56 referans çim
COS_ZENITH_FLOOR = 0.01745  # cos(89°), R_b'yi ufukta sınırlar (pvlib GH 432)


def extraterrestrial_normal_w_m2(times) -> np.ndarray:
    """Dış atmosfer normal ışınımı I0 (W/m²), Spencer (1971) Dünya–Güneş uzaklığı."""
    doy = pd.DatetimeIndex(times).dayofyear.to_numpy(dtype=float)
    b = 2.0 * np.pi * (doy - 1.0) / 365.0
    r = 1.00011 + 0.034221 * np.cos(b) + 0.00128 * np.sin(b) + 0.000719 * np.cos(2 * b) + 0.000077 * np.sin(2 * b)
    return SOLAR_CONSTANT_W_M2 * r


@dataclass(frozen=True)
class SkyDiffuse:
    anisotropy: np.ndarray  # A = DNI / I0, (saat,)
    isotropic_unit_w_m2: np.ndarray  # DHI·(1 − A); yüze F_gök ile çarpılarak düşer


def hay_davies_sky(dni_w_m2, dhi_w_m2, dni_extra_w_m2) -> SkyDiffuse:
    """Yüzden bağımsız kısım: A ve izotropik birim ışınım."""
    dni = np.asarray(dni_w_m2, dtype=float)
    dhi = np.asarray(dhi_w_m2, dtype=float)
    a = dni / np.asarray(dni_extra_w_m2, dtype=float)
    iso = np.maximum(dhi * (1.0 - a), 0.0)
    iso = np.where(np.isnan(dhi) | np.isnan(dni), np.nan, iso)
    return SkyDiffuse(anisotropy=a, isotropic_unit_w_m2=iso)


def circumsolar_w_m2(dhi_w_m2, anisotropy, cos_theta, elevation_deg) -> np.ndarray:
    """Circumsolar ışınım, gölgesiz (W/m²): DHI·A·R_b; h ≤ 0 iken 0."""
    h = np.asarray(elevation_deg, dtype=float)
    cos_z = np.sin(np.radians(h))
    rb = np.maximum(np.asarray(cos_theta, dtype=float), 0.0) / np.maximum(cos_z, COS_ZENITH_FLOOR)
    cs = np.maximum(np.asarray(dhi_w_m2, dtype=float) * np.asarray(anisotropy) * rb, 0.0)
    return np.where(h > 0, cs, 0.0) * np.where(np.isnan(dhi_w_m2), np.nan, 1.0)


def ground_reflected_w_m2(ghi_w_m2, ground_view: float | np.ndarray, albedo: float = GRASS_ALBEDO) -> np.ndarray:
    """Yerden yansıyan ışınım (W/m²): ρ·GHI·F_zemin."""
    if not 0.0 <= albedo <= 1.0:
        raise ValueError("albedo [0, 1] aralığında olmalı")
    return albedo * np.asarray(ghi_w_m2, dtype=float) * ground_view

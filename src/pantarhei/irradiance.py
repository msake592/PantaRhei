"""Gölgesiz yüzey ışınımı: kutunun her yüzüne düşen doğrudan ışınım (W/m²).

Yalnızca doğrudan (beam) bileşen hesaplanır (K-004): E = DNI · cos θ, burada θ
yüzeyin dış normali ile Güneş yönü arasındaki geliş açısıdır. Difüz ve UV
payı MVP dışıdır (K-003).

Koordinat sistemi (yerel, ENU): x = doğu, y = kuzey, z = yukarı. Güneş
azimutu kuzeyden saat yönünde (`pantarhei.solar`). TMY/SolarPosition
yolunda yükseklik **görünür** (kırılmalı) yüksekliktir (K-017); düşük düzey
fonksiyonlar verilen yüksekliği olduğu gibi kullanır.

Uç durumlar:
- cos θ < 0 (yüz Güneş'e sırtını dönmüş) → 0.
- h ≤ 0 (Güneş ufkun altında) → bütün yüzler 0. Bu ayrı bir kuraldır: alt
  yüzde (normal aşağı) ufuk altı Güneş için cos θ > 0 çıkar ve kırpma bunu
  yakalamaz.
- DNI NaN ise sonuç NaN kalır (eksik veri 0'a çevrilmez). Güneş ufkun
  altındayken DNI NaN ise de NaN döner; eksik veri sayılır.

TMY zamanlaması (K-015): her saat, saat ortasında (+30 dk) tek bir anda
değerlendirilir; Güneş o anda ufkun altındaysa DNI > 0 olsa bile yüzler 0
olur ve bu enerji `below_horizon_dni_report` ile raporlanır.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from pantarhei.solar import SolarPosition, tmy_solar_position

# K-015: TMY saatlik ortalamasının temsil anı, saat başından itibaren dakika.
TMY_OFFSET_MINUTES = 30.0


@dataclass(frozen=True)
class Face:
    key: str
    normal_enu: tuple[float, float, float]  # dış birim normal (doğu, kuzey, yukarı)
    tilt_deg: float  # yataydan eğim: 0 = yukarı bakan, 90 = dikey, 180 = aşağı bakan
    azimuth_deg: float  # normalin yatay izdüşümünün yönü, kuzeyden saat yönünde


# K-010: kutu, yüzleri ana yönlere hizalı. Alt yüz zemine oturur; ufuk altı
# kuralı sayesinde doğrudan ışınım hep 0 çıkar (test için listede tutulur).
BOX_FACES: tuple[Face, ...] = (
    Face("ust", (0.0, 0.0, 1.0), 0.0, 0.0),
    Face("guney", (0.0, -1.0, 0.0), 90.0, 180.0),
    Face("kuzey", (0.0, 1.0, 0.0), 90.0, 0.0),
    Face("dogu", (1.0, 0.0, 0.0), 90.0, 90.0),
    Face("bati", (-1.0, 0.0, 0.0), 90.0, 270.0),
    Face("alt", (0.0, 0.0, -1.0), 180.0, 0.0),
)


def sun_vector_enu(elevation_deg, azimuth_deg) -> np.ndarray:
    """Güneş yönünde birim vektör(ler), son eksen (doğu, kuzey, yukarı)."""
    h = np.radians(np.asarray(elevation_deg, dtype=float))
    a = np.radians(np.asarray(azimuth_deg, dtype=float))
    return np.stack([np.cos(h) * np.sin(a), np.cos(h) * np.cos(a), np.sin(h)], axis=-1)


def cos_incidence(normal_enu, elevation_deg, azimuth_deg) -> np.ndarray:
    """Geliş açısının kosinüsü, vektör yöntemi (n · s); kırpılmamış, [-1, 1]."""
    n = np.asarray(normal_enu, dtype=float)
    return sun_vector_enu(elevation_deg, azimuth_deg) @ n


def cos_incidence_tilt_azimuth(tilt_deg: float, surface_azimuth_deg: float, elevation_deg, azimuth_deg) -> np.ndarray:
    """Aynı cos θ, klasik eğim/azimut formülüyle (vektör yöntemine çapraz kontrol).

    cos θ = cos β · sin h + sin β · cos h · cos(γ_s − γ)
    """
    b = np.radians(tilt_deg)
    h = np.radians(np.asarray(elevation_deg, dtype=float))
    da = np.radians(np.asarray(azimuth_deg, dtype=float) - surface_azimuth_deg)
    return np.cos(b) * np.sin(h) + np.sin(b) * np.cos(h) * np.cos(da)


def beam_on_surface_w_m2(dni_w_m2, normal_enu, elevation_deg, azimuth_deg) -> np.ndarray:
    """Yüzeye düşen doğrudan ışınım, W/m²: DNI · max(cos θ, 0), h ≤ 0 ise 0."""
    dni = np.asarray(dni_w_m2, dtype=float)
    elevation = np.asarray(elevation_deg, dtype=float)
    cos_theta = np.clip(cos_incidence(normal_enu, elevation, azimuth_deg), 0.0, None)
    cos_theta = np.where(elevation > 0.0, cos_theta, 0.0)
    # NaN DNI NaN kalır (NaN · 0 = NaN), eksik veri gizlenmez.
    return dni * cos_theta


def box_beam_w_m2(dni_w_m2: pd.Series, sun: SolarPosition, faces: tuple[Face, ...] = BOX_FACES) -> pd.DataFrame:
    """Her yüz için doğrudan ışınım (W/m²); sütunlar `<yüz>_beam_w_m2`, indeks DNI'ninki."""
    if len(dni_w_m2) != len(sun.elevation_deg):
        raise ValueError("DNI ve Güneş konumu uzunlukları farklı")
    return pd.DataFrame(
        {
            f"{f.key}_beam_w_m2": beam_on_surface_w_m2(
                dni_w_m2.to_numpy(), f.normal_enu, sun.apparent_elevation_deg, sun.azimuth_deg
            )
            for f in faces
        },
        index=dni_w_m2.index,
    )


def tmy_box_beam_w_m2(
    tmy_data: pd.DataFrame, latitude_deg: float, longitude_deg: float
) -> tuple[pd.DataFrame, SolarPosition]:
    """TMY saatleri için yüz ışınımları; Güneş saat ortasında (K-015)."""
    sun = tmy_solar_position(tmy_data.index, latitude_deg, longitude_deg, TMY_OFFSET_MINUTES)
    return box_beam_w_m2(tmy_data["dni_w_m2"], sun), sun


def below_horizon_dni_report(dni_w_m2: pd.Series, sun: SolarPosition) -> dict[str, float]:
    """Görünür Güneş ufkun altındayken (h ≤ 0) DNI > 0 olan saatler: sayı ve atılan enerji (kWh/m², 1 saatlik adım)."""
    mask = (sun.apparent_elevation_deg <= 0.0) & (dni_w_m2.to_numpy() > 0.0)
    return {
        "hours": int(mask.sum()),
        "dropped_dni_kwh_m2": float(dni_w_m2.to_numpy()[mask].sum() / 1000.0),
    }

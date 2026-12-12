"""Güneş konumu: yükseklik ve azimut açısı (derece), verilen UTC anlarında.

Algoritma: NOAA güneş hesaplayıcısının denklemleri (Meeus, "Astronomical
Algorithms", 1991'in sadeleştirilmiş hali). Girdi Julian yüzyılıdır, yani
günün kesirli anı ve yıl (artık yıllar dahil) doğrudan hesaba girer.

Çıktılar:
- `elevation_deg`: geometrik (kırılmasız) yükseklik, ufuktan yukarı, derece.
  Ufuk altında negatif değer döner; NaN'a ya da 0'a çevrilmez, gece/şafak
  kararı çağıranındır (M3).
- `apparent_elevation_deg`: görünür yükseklik = geometrik + atmosferik
  kırılma (`refraction_deg`, NOAA hesaplayıcısının formülü, standart
  atmosfer; K-017). Işın görünür Güneş yönünden gelir; gölge ve cos θ
  bununla hesaplanır. K-013 doğruluk ölçütü geometrik yüksekliğe aittir.
- `azimuth_deg`: kuzeyden saat yönünde, [0, 360) derece (90 = doğu).
- `declination_deg`, `equation_of_time_min`: ara büyüklükler (test için).

Zaman: girdi saat dilimi bilgili (tz-aware) olmalıdır ve UTC'ye çevrilir;
saat dilimsiz zamanlar hata verir (yerel saat/UTC karışıklığına karşı).
TMY saatlerinin hangi anda değerlendirileceği (damga, saat ortası)
çağıranın kararıdır; `tmy_solar_position` bunu `offset_minutes` ile alır.

Doğruluk (Utrecht, TMY saatleri, pvlib NREL SPA'ya göre): en büyük hata
yükseklikte ~0,008°, azimutta ~0,013° (h ≥ 5°). Kabul ölçütü K-013: 20 m'lik
engelin gölge kenarı ≤ 1 m kayar; bkz. `shadow_tip_shift_m` ve
`tests/test_solar.py`.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

JULIAN_DAY_J2000 = 2451545.0
DAYS_PER_JULIAN_CENTURY = 36525.0


@dataclass(frozen=True)
class SolarPosition:
    times_utc: pd.DatetimeIndex
    elevation_deg: np.ndarray  # geometrik, kırılmasız
    azimuth_deg: np.ndarray  # kuzeyden saat yönünde, [0, 360)
    declination_deg: np.ndarray
    equation_of_time_min: np.ndarray

    @property
    def apparent_elevation_deg(self) -> np.ndarray:
        """Kırılma eklenmiş görünür yükseklik, derece (K-017)."""
        h = np.asarray(self.elevation_deg, dtype=float)
        return h + refraction_deg(h)

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "elevation_deg": self.elevation_deg,
                "apparent_elevation_deg": self.apparent_elevation_deg,
                "azimuth_deg": self.azimuth_deg,
                "declination_deg": self.declination_deg,
                "equation_of_time_min": self.equation_of_time_min,
            },
            index=self.times_utc,
        )


def refraction_deg(elevation_deg) -> np.ndarray:
    """Atmosferik kırılma (derece), geometrik yüksekliğin fonksiyonu.

    NOAA güneş hesaplayıcısının parçalı formülü (yay saniyesi, standart
    atmosfer: ~1010 hPa, 10 °C; yerel basınç/sıcaklık ölçeklemesi yok):
      85° < h        : 0
      5° < h ≤ 85°   : 58,1/tan h − 0,07/tan³ h + 0,000086/tan⁵ h
      −0,575° < h ≤ 5°: 1735 + h(−518,2 + h(103,4 + h(−12,79 + 0,711 h)))
      h ≤ −0,575°    : −20,772 / tan h
    Parçalar sınırlarda ≤ 0,0005° sürekli. 5°'te ~0,16°, ufukta ~0,48°.
    Ufka yakın kırılma gerçekte hava durumuna göre ±%10–20 değişir; bu
    belirsizlik gölge kenarında h = 5°'te ~1 m'dir (K-017).
    """
    h = np.asarray(elevation_deg, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        te = np.tan(np.radians(h))
        high = 58.1 / te - 0.07 / te**3 + 0.000086 / te**5
        low = 1735.0 + h * (-518.2 + h * (103.4 + h * (-12.79 + h * 0.711)))
        below = -20.772 / te
    arcsec = np.where(h > 85.0, 0.0, np.where(h > 5.0, high, np.where(h > -0.575, low, below)))
    arcsec = np.where(np.isnan(h), np.nan, arcsec)
    return arcsec / 3600.0


def _to_utc(times) -> pd.DatetimeIndex:
    index = pd.DatetimeIndex(times)
    if index.tz is None:
        raise ValueError("Zamanlar saat dilimi bilgili olmalı (UTC); saat dilimsiz zaman verildi")
    return index.tz_convert("UTC")


def _julian_century(times_utc: pd.DatetimeIndex) -> np.ndarray:
    # Nanosaniye tamsayısından: kayan nokta yuvarlamasını en aza indirir.
    # 1970-01-01T00:00Z = JD 2440587.5. Zaman ölçeği UT (ΔT ihmal; ~70 s,
    # Güneş için ~0,0008° boylam ≈ gölgede milimetre mertebesi).
    seconds = times_utc.as_unit("ns").asi8.astype(np.float64) / 1e9
    julian_day = seconds / 86400.0 + 2440587.5
    return (julian_day - JULIAN_DAY_J2000) / DAYS_PER_JULIAN_CENTURY


def solar_position(times, latitude_deg: float, longitude_deg: float) -> SolarPosition:
    """Verilen anlarda Güneş'in geometrik yüksekliği ve azimutu.

    `latitude_deg` kuzey pozitif, `longitude_deg` doğu pozitif (WGS84).
    """
    if not -90.0 <= latitude_deg <= 90.0:
        raise ValueError(f"Enlem [-90, 90] dışında: {latitude_deg}")
    times_utc = _to_utc(times)
    t = _julian_century(times_utc)

    # Güneş'in ortalama boylamı ve ortalama anomalisi (derece)
    mean_long = np.mod(280.46646 + t * (36000.76983 + t * 0.0003032), 360.0)
    mean_anom = 357.52911 + t * (35999.05029 - 0.0001537 * t)
    ecc = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    m = np.radians(mean_anom)
    center = (
        np.sin(m) * (1.914602 - t * (0.004817 + 0.000014 * t))
        + np.sin(2 * m) * (0.019993 - 0.000101 * t)
        + np.sin(3 * m) * 0.000289
    )
    true_long = mean_long + center
    omega = np.radians(125.04 - 1934.136 * t)
    apparent_long = true_long - 0.00569 - 0.00478 * np.sin(omega)

    mean_obliq = 23.0 + (26.0 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60.0) / 60.0
    obliq = np.radians(mean_obliq + 0.00256 * np.cos(omega))
    declination = np.arcsin(np.sin(obliq) * np.sin(np.radians(apparent_long)))

    y = np.tan(obliq / 2.0) ** 2
    l0 = np.radians(mean_long)
    eot_min = 4.0 * np.degrees(
        y * np.sin(2 * l0)
        - 2 * ecc * np.sin(m)
        + 4 * ecc * y * np.sin(m) * np.cos(2 * l0)
        - 0.5 * y * y * np.sin(4 * l0)
        - 1.25 * ecc * ecc * np.sin(2 * m)
    )

    # Gerçek güneş zamanı (dakika) ve saat açısı (öğlen 0, öğleden sonra pozitif)
    minutes_utc = (
        times_utc.hour.to_numpy() * 60.0
        + times_utc.minute.to_numpy()
        + (times_utc.second.to_numpy() + times_utc.microsecond.to_numpy() / 1e6) / 60.0
    )
    true_solar_min = minutes_utc + eot_min + 4.0 * longitude_deg
    hour_angle = np.radians(true_solar_min / 4.0 - 180.0)

    phi = np.radians(latitude_deg)
    sin_h = np.sin(phi) * np.sin(declination) + np.cos(phi) * np.cos(declination) * np.cos(hour_angle)
    elevation = np.arcsin(np.clip(sin_h, -1.0, 1.0))
    # atan2 biçimi: arccos'un 0°/180° yakınındaki hassasiyet kaybı ve öğlen
    # öncesi/sonrası işaret ayrımı gerektirmez. Kutup noktasında (cos φ = 0)
    # azimut tanımsızdır; Utrecht için önemsiz.
    azimuth = np.arctan2(
        np.sin(hour_angle),
        np.cos(hour_angle) * np.sin(phi) - np.tan(declination) * np.cos(phi),
    )
    azimuth_deg = np.mod(np.degrees(azimuth) + 180.0, 360.0)

    return SolarPosition(
        times_utc=times_utc,
        elevation_deg=np.degrees(elevation),
        azimuth_deg=azimuth_deg,
        declination_deg=np.degrees(declination),
        equation_of_time_min=eot_min,
    )


def tmy_solar_position(
    index: pd.DatetimeIndex, latitude_deg: float, longitude_deg: float, offset_minutes: float
) -> SolarPosition:
    """TMY saatleri için Güneş konumu; her saat kendi kaynak yılında değerlendirilir.

    `offset_minutes` zaman damgasına eklenir (ör. saat ortası için 30). Sonuç
    indeksi kaydırılmış anlardır; TMY satırlarıyla sırası aynıdır.
    """
    times = _to_utc(index) + pd.Timedelta(minutes=offset_minutes)
    return solar_position(times, latitude_deg, longitude_deg)


def shadow_tip_shift_m(
    elevation_a_deg: np.ndarray,
    azimuth_a_deg: np.ndarray,
    elevation_b_deg: np.ndarray,
    azimuth_b_deg: np.ndarray,
    obstacle_height_m: float = 20.0,
) -> np.ndarray:
    """İki Güneş konumu arasında, yatay zemindeki dikey engelin gölge ucunun kayması (m).

    Gölge ucu engelin tabanından H / tan(h) uzakta, Güneş'in ters yönündedir.
    Yükseklik ve azimut farkı birlikte, metre olarak ölçülür (K-013).
    h ≤ 0 için gölge sonsuzdur; çağıran bu saatleri dışarıda bırakmalıdır.
    """

    def tip(h, a):
        length = obstacle_height_m / np.tan(np.radians(h))
        a = np.radians(a)
        return np.stack([-length * np.sin(a), -length * np.cos(a)], axis=-1)

    return np.linalg.norm(
        tip(np.asarray(elevation_a_deg), np.asarray(azimuth_a_deg))
        - tip(np.asarray(elevation_b_deg), np.asarray(azimuth_b_deg)),
        axis=-1,
    )

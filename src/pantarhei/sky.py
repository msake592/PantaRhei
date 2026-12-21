"""Gökyüzü görüş faktörü (SVF): ufuk profili + kapalı form integral (M8, K-024 2B).

Bir yüz noktası için iki adım:

1. Ufuk profili (`horizon_dda`): N azimutta, nokta ışınıyla AYNI tam piksel
   geçişi (Amanatides–Woo DDA, K-022) ve aynı "piksel = tam sütun" modeli.
   Işının yatay izdüşümünün geçtiği her pikselde engel açısı, pikselin GİRİŞ
   uzaklığından ölçülür: atan2(z_dsm − z, t_giriş). Bu sütunun noktadan
   görülen en yüksek açısıdır; böylece `shadow.point_sunlit` ile tutarlıdır:
   aynı azimutta Güneş yüksekliği ufuk açısından büyükse nokta güneş alır.
2. Görüş faktörü (`sky_view_factor`): eğik yüz için
       F = (1/π) ∫∫ max(n·s, 0) cos ε dε dφ,   ε ∈ [max(ufuk(φ), 0), 90°]
   n·s = a(φ)·cos ε + n_z·sin ε, a(φ) = n_x sin φ + n_y cos φ (ENU, φ kuzeyden
   saat yönünde). ε yönünde integral kapalı formdadır:
       ∫ (a cos ε + n_z sin ε) cos ε dε = a·(ε/2 + sin 2ε/4) + n_z·sin²ε/2
   φ yönünde her ufuk diliminin içinde `sub` alt azimutla orta nokta kuralı.

Neden doğru: DSM 2,5 boyutludur (altı boş çıkıntı yok), bu yüzden her
azimutta gökyüzü tam olarak [ufuk, 90°] aralığıdır. Tek hata kaynağı azimut
ayrıklaştırmasıdır: iki ışın arasına düşen dar engel (direk, ince gövde)
görülmez. Yakınsama 36/72/144 azimutla raporlanır.

Analitik değerler (engelsiz, düz ufuk): yatay yüz F = 1, dikey yüz F = 0,5;
genel eğimde (1 + cos β)/2. Zemin görüşü düz zeminde (1 − cos β)/2;
engellerin kapladığı pay F_engel = (1 + cos β)/2 − F.

Birimler: koordinatlar RD New metre, yükseklik NAP metre, açılar derece.
Kenar (K-014): pencere dışı açık gökyüzü. DSM NaN pikselleri engel
sayılmaz, atlanır ve sayılır. Ufuk açısı negatifse gökyüzü 0°'den başlar
(ufuk altı yön gökyüzü değildir, zemin sayılır).

Aşağı bakan eğik yüzler (n_z < 0, ör. çıkıntı altı; K-032) de desteklenir:
n·s > 0 koşulu bu kez üst sınırdır (ε < atan(a / |n_z|)). Zemine oturan
alt yüz gökyüzü görmez; çağıran onu dışarıda bırakır.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from pantarhei.loaders.ahn import Raster


@dataclass(frozen=True)
class Horizon:
    azimuth_deg: np.ndarray  # (n_az,), kuzeyden saat yönünde, dilim merkezleri
    horizon_deg: np.ndarray  # (n_az,), ufuk açısı; engel yoksa −90
    missing_samples: int  # NaN DSM pikseli sayısı


def azimuth_centers(n_azimuth: int) -> np.ndarray:
    """[0, 360) aralığını eşit dilimlere böler; dilim merkezleri (derece)."""
    if n_azimuth < 4:
        raise ValueError("En az 4 azimut gerekir")
    step = 360.0 / n_azimuth
    return (np.arange(n_azimuth) + 0.5) * step


def horizon_dda(dsm: Raster, x: float, y: float, z: float, azimuth_deg) -> Horizon:
    """(x, y, z) noktasının verilen azimutlardaki ufuk açısı (DDA, sütun modeli)."""
    if not np.isfinite(z):
        raise ValueError("Nokta yüksekliği sonlu olmalı")
    if not dsm.contains(x, y):
        raise ValueError("Nokta DSM penceresinin dışında")
    az = np.atleast_1d(np.asarray(azimuth_deg, dtype=float))
    values = dsm.values
    rows, cols = values.shape
    x_min, y_min, x_max, y_max = dsm.bounds
    reach = float(np.hypot(x_max - x_min, y_max - y_min))

    row0, col0 = (float(v) for v in dsm._fractional_rowcol(x, y))
    px_x, px_y = dsm.pixel_size_m
    sign_x = 1.0 if dsm.transform.a > 0 else -1.0
    sign_y = -1.0 if dsm.transform.e < 0 else 1.0  # kuzey -> satır azalır
    a = np.radians(az)
    dcol = sign_x * np.sin(a) / px_x
    drow = sign_y * np.cos(a) / px_y

    def crossings(p0: float, dp: np.ndarray, n: int) -> np.ndarray:
        k = np.arange(n)[None, :]
        with np.errstate(divide="ignore", invalid="ignore"):
            first = np.where(dp > 0, np.floor(p0) + 1.0, np.ceil(p0) - 1.0)[:, None]
            b = first + np.sign(dp)[:, None] * k
            t = (b - p0) / dp[:, None]
        t[(dp == 0)[:, None].repeat(n, axis=1)] = np.inf
        return t

    n_c = int(np.ceil(reach * np.abs(dcol).max())) + 1
    n_r = int(np.ceil(reach * np.abs(drow).max())) + 1
    t = np.concatenate([np.zeros((az.size, 1)), crossings(col0, dcol, n_c), crossings(row0, drow, n_r)], axis=1)
    t.sort(axis=1)
    t_in, t_out = t[:, :-1], t[:, 1:]
    seg = (t_out > t_in) & np.isfinite(t_out)
    t_mid = np.where(seg, 0.5 * (t_in + t_out), 0.0)
    c = np.floor(col0 + t_mid * dcol[:, None])
    r = np.floor(row0 + t_mid * drow[:, None])
    inside = (r >= 0) & (r < rows) & (c >= 0) & (c < cols)
    inside = np.cumprod(inside | ~seg, axis=1).astype(bool) & seg  # kenara varınca dur (K-014)
    zs = values[np.where(inside, r, 0).astype(int), np.where(inside, c, 0).astype(int)]
    nan = inside & np.isnan(zs)
    ok = inside & ~nan
    dz = np.where(ok, zs - z, -np.inf)
    with np.errstate(divide="ignore", invalid="ignore"):
        ang = np.degrees(np.arctan2(dz, t_in))
    # t_giriş = 0 (noktanın kendi pikseli): sütun noktanın üstündeyse 90°, değilse engel değil.
    ang = np.where(ok & (t_in == 0.0), np.where(dz > 0, 90.0, -90.0), ang)
    ang = np.where(ok, ang, -90.0)
    return Horizon(azimuth_deg=az, horizon_deg=ang.max(axis=1), missing_samples=int(nan.sum()))


def sky_view_factor(normal_enu, horizon: Horizon, sub: int = 8) -> float:
    """Eğik yüzün gökyüzü görüş faktörü F ∈ [0, 1] (kosinüs ağırlıklı).

    Ufuk her azimut diliminde sabit kabul edilir; dilim içinde `sub` alt
    azimutla orta nokta kuralı (a(φ)'nin işaret değiştirdiği dilimler için).
    Azimutlar eşit aralıklı dilim merkezleri olmalıdır (`azimuth_centers`).
    """
    nx, ny, nz = (float(v) for v in normal_enu)
    az = horizon.azimuth_deg
    n = az.size
    width = 360.0 / n
    offs = ((np.arange(sub) + 0.5) / sub - 0.5) * width
    phi = np.radians((az[:, None] + offs[None, :]).ravel())
    eps_lo = np.radians(np.clip(np.repeat(horizon.horizon_deg, sub), 0.0, 90.0))
    a = nx * np.sin(phi) + ny * np.cos(phi)

    # n·s > 0 koşulu: n_z > 0 ise ε > atan(−a / n_z); dikey yüzde (n_z = 0) a > 0;
    # n_z < 0 (aşağı bakan) ise a > 0 ve ε < atan(a / |n_z|).
    hi = np.full_like(a, np.pi / 2)
    if nz > 1e-12:
        eps_front = np.arctan2(-a, nz)  # (−90°, 90°)
        lo = np.maximum(eps_lo, eps_front)
    elif nz < -1e-12:
        lo = np.where(a > 0, eps_lo, np.pi / 2)
        hi = np.where(a > 0, np.arctan2(a, -nz), np.pi / 2)
    else:
        lo = np.where(a > 0, eps_lo, np.pi / 2)
    lo = np.minimum(lo, hi)

    def prim(e):
        return a * (e / 2 + np.sin(2 * e) / 4) + nz * np.sin(e) ** 2 / 2

    dphi = np.radians(width / sub)
    return float(np.sum(prim(hi) - prim(lo)) * dphi / np.pi)


def unobstructed_sky_view_factor(normal_enu) -> float:
    """Düz ufukta (engelsiz) görüş faktörü: (1 + cos β)/2, β = eğim."""
    return float((1.0 + float(normal_enu[2])) / 2.0)


def ground_view_factor(normal_enu) -> float:
    """Düz zemin görüş faktörü: (1 − cos β)/2 (engeller zemini kapatmaz kabulü)."""
    return float((1.0 - float(normal_enu[2])) / 2.0)


def points_sky_view_factor(dsm: Raster, points: np.ndarray, normal_enu, n_azimuth: int = 72) -> tuple[np.ndarray, int]:
    """Her örnek noktası için F; (n,) dizi ve toplam NaN DSM sayısı."""
    az = azimuth_centers(n_azimuth)
    out = np.empty(len(points))
    missing = 0
    for i, (px, py, pz) in enumerate(points):
        hz = horizon_dda(dsm, px, py, pz, az)
        missing += hz.missing_samples
        out[i] = sky_view_factor(normal_enu, hz)
    return out, missing

"""DSM üzerinde gölge: iki bağımsız çekirdek (K-016).

1. `point_sunlit`: nokta ışını (ray marching). Verilen (x, y, z) noktasından
   Güneş yönünde ışın atılır; ışın boyunca DSM örneklenir. Bir örnekte
   DSM > ışın yüksekliği ise nokta gölgededir. Yüz bazlı sonuç (M5) bundan
   gelir. Birçok Güneş konumu için vektöreldir.
2. `shadow_map`: Ratti–Richens kaydır-ve-karşılaştır. Bütün DSM, Güneş'e
   doğru adım adım kaydırılır ve her adımda d·tan(h) kadar alçaltılır; bir
   pikselin üstünde kalan kaydırılmış yüzey varsa piksel gölgededir.
   Alıcı yüksekliği pikselin kendi DSM değeridir (çatı/ağaç tepesi/zemin).

Geometri ve birimler:
- Koordinatlar RD New (EPSG:28992), metre; yükseklikler NAP metre.
- Azimut kuzeyden saat yönünde, derece (90 = doğu); yükseklik derece.
  Güneş'e doğru yatay birim vektör (doğu, kuzey) = (sin az, cos az).
- Raster satırları GÜNEYE doğru artar (transform.e < 0); bu yüzden kuzeye
  gitmek satır indisini azaltır. Dönüşüm `Raster._fractional_rowcol` ile
  tek yerde yapılır; elle satır/sütun işareti çevrilmez.

Sayısal notlar (ayrıklaştırma):
- Örnekleme en yakın piksel (`horizon.py` ile aynı); bilinear yok. Engel
  kenarı ±yarım piksel (0,25 m) kuantalanır.
- Adım varsayılanı yarım piksel (0,25 m): ışın bir pikseli atlamaz. Gölge
  kenarındaki ek hata en fazla bir adım (0,25 m) kadardır.
- Işın uzunluğu üstten sınırlanır: d_max = (max DSM − z) / tan(h). Bundan
  sonra ışın en yüksek yüzeyin de üstündedir; karmaşıklık güneş alçaldıkça
  1/tan(h) ile artar.
- Kenar kuralı (K-014): pencere dışına çıkan ışın engelsiz (açık gökyüzü)
  sayılır. Yeterli tampon (~300 m) yoksa gölge eksik çıkar.
- DSM'de veri yok (NaN) örnekler engel sayılmaz, atlanır ve sayılır; 0
  yapılmaz. Alıcı pikselin kendisi NaN ise harita sonucu geçersizdir.
- h ≤ 0 (Güneş ufkun altında) ise sonuç "güneş almıyor"dur; ışın atılmaz.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from pantarhei.loaders.ahn import Raster


@dataclass(frozen=True)
class PointShadow:
    sunlit: np.ndarray  # (n,) bool; h ≤ 0 için False
    missing_samples: int  # ışınlar boyunca NaN DSM örneği sayısı
    max_ray_length_m: float  # atılan en uzun ışın


@dataclass(frozen=True)
class ShadowMap:
    shadow: np.ndarray  # (satır, sütun) bool; geçersiz piksellerde False
    valid: np.ndarray  # (satır, sütun) bool; alıcı DSM'i NaN ise False
    missing_samples: int  # karşılaştırmalarda NaN olan kaydırılmış örnek sayısı
    n_shifts: int  # kaydırma (adım) sayısı; maliyet ölçüsü


def _step_and_reach(dsm: Raster, step_m: float | None) -> tuple[float, float]:
    pixel = min(dsm.pixel_size_m)
    step = pixel / 2 if step_m is None else float(step_m)
    if step <= 0:
        raise ValueError("step_m pozitif olmalı")
    x_min, y_min, x_max, y_max = dsm.bounds
    return step, float(np.hypot(x_max - x_min, y_max - y_min))


def point_sunlit(
    dsm: Raster,
    x: float,
    y: float,
    z: float,
    elevation_deg,
    azimuth_deg,
    step_m: float | None = None,
    chunk: int = 256,
) -> PointShadow:
    """(x, y, z) noktası her Güneş konumunda doğrudan güneş alıyor mu?

    `elevation_deg`, `azimuth_deg` aynı uzunlukta diziler (ya da skaler).
    İlk örnek `step_m` uzaklıktadır; noktanın kendi pikseli o uzaklıkta
    hâlâ örneklenebilir, bu yüzden `z` o pikselin DSM'inin altındaysa
    (ör. ağaç tacının altı) nokta doğru olarak gölgede çıkar.
    """
    if not np.isfinite(z):
        raise ValueError("Nokta yüksekliği sonlu olmalı")
    if not dsm.contains(x, y):
        raise ValueError("Nokta DSM penceresinin dışında")
    h = np.atleast_1d(np.asarray(elevation_deg, dtype=float))
    az = np.atleast_1d(np.asarray(azimuth_deg, dtype=float))
    if h.shape != az.shape:
        raise ValueError("elevation_deg ve azimuth_deg aynı şekilde olmalı")
    step, max_len = _step_and_reach(dsm, step_m)
    z_top = float(np.nanmax(dsm.values))

    sunlit = np.zeros(h.shape, dtype=bool)
    up = np.flatnonzero(h > 0)
    if z >= z_top:
        sunlit[up] = True
        return PointShadow(sunlit=sunlit, missing_samples=0, max_ray_length_m=0.0)

    tan_h = np.tan(np.radians(h[up]))
    reach = np.minimum((z_top - z) / tan_h, max_len)
    missing = 0
    longest = 0.0
    # Benzer uzunluktaki ışınları birlikte işlemek için uzunluğa göre sırala.
    order = np.argsort(reach)
    for start in range(0, order.size, chunk):
        idx = order[start : start + chunk]
        length = float(reach[idx].max())
        longest = max(longest, length)
        d = np.arange(step, length + step, step)[None, :]
        a = np.radians(az[up][idx])[:, None]
        px = x + d * np.sin(a)
        py = y + d * np.cos(a)
        inside = dsm.contains(px, py)
        inside = np.cumprod(inside, axis=1).astype(bool)  # kenara varınca dur
        inside &= d <= reach[idx][:, None]
        row, col = dsm._fractional_rowcol(np.where(inside, px, x), np.where(inside, py, y))
        zs = dsm.values[np.floor(row).astype(int), np.floor(col).astype(int)]
        nan = inside & np.isnan(zs)
        missing += int(nan.sum())
        ray_z = z + d * tan_h[idx][:, None]
        blocked = inside & ~nan & (zs > ray_z)
        sunlit[up[idx]] = ~blocked.any(axis=1)
    return PointShadow(sunlit=sunlit, missing_samples=missing, max_ray_length_m=longest)


def _shifted(values: np.ndarray, d_row: int, d_col: int) -> np.ndarray:
    """out[r, c] = values[r + d_row, c + d_col]; pencere dışı NaN."""
    rows, cols = values.shape
    out = np.full_like(values, np.nan)
    r0, r1 = max(0, -d_row), min(rows, rows - d_row)
    c0, c1 = max(0, -d_col), min(cols, cols - d_col)
    if r0 < r1 and c0 < c1:
        out[r0:r1, c0:c1] = values[r0 + d_row : r1 + d_row, c0 + d_col : c1 + d_col]
    return out


def shadow_map(
    dsm: Raster,
    elevation_deg: float,
    azimuth_deg: float,
    step_m: float | None = None,
) -> ShadowMap:
    """Tek Güneş konumu için bütün DSM'in gölge maskesi (Ratti–Richens).

    k. adımda uzaklık d = k·step; piksel kaydırması en yakın tamsayıya
    yuvarlanır (bu, `point_sunlit`'in piksel merkezinden en yakın piksel
    örneklemesiyle aynı kuraldır). Pencere dışına kayan örnek NaN olur ve
    engel sayılmaz (K-014: kenar açık gökyüzü). Karmaşıklık
    O(satır·sütun·adım), adım ≈ (max − min DSM) / (tan h · step).
    """
    values = dsm.values
    valid = ~np.isnan(values)
    shadow = np.zeros(values.shape, dtype=bool)
    if elevation_deg <= 0:
        return ShadowMap(shadow=valid.copy(), valid=valid, missing_samples=0, n_shifts=0)

    step, max_len = _step_and_reach(dsm, step_m)
    px_x, px_y = dsm.pixel_size_m
    sign_x = 1.0 if dsm.transform.a > 0 else -1.0
    sign_y = -1.0 if dsm.transform.e < 0 else 1.0  # kuzey -> satır azalır
    a = np.radians(azimuth_deg)
    tan_h = np.tan(np.radians(elevation_deg))
    relief = float(np.nanmax(values) - np.nanmin(values))
    length = min(relief / tan_h, max_len)
    n = int(np.floor(length / step))

    rows, cols = values.shape
    missing = 0
    for k in range(1, n + 1):
        d = k * step
        d_col = int(np.floor(0.5 + sign_x * d * np.sin(a) / px_x))
        d_row = int(np.floor(0.5 + sign_y * d * np.cos(a) / px_y))
        if (d_row, d_col) == (0, 0):
            continue  # alıcının kendi pikseli: kendini gölgeleyemez
        shifted = _shifted(values, d_row, d_col)
        # Yalnızca pencere içindeki NaN'ı say (pencere dışı da NaN ama veri eksiği değil).
        r0, r1 = max(0, -d_row), min(rows, rows - d_row)
        c0, c1 = max(0, -d_col), min(cols, cols - d_col)
        if r0 < r1 and c0 < c1:
            missing += int((np.isnan(shifted[r0:r1, c0:c1]) & valid[r0:r1, c0:c1]).sum())
        with np.errstate(invalid="ignore"):
            shadow |= (shifted - d * tan_h) > values
    shadow &= valid
    return ShadowMap(shadow=shadow, valid=valid, missing_samples=missing, n_shifts=n)

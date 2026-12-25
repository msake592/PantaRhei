"""Raster üzerinde tam piksel geçişi (Amanatides–Woo DDA): ortak çekirdek.

`shadow.point_sunlit` (K-022) ve `sky.horizon_dda` (K-024) aynı geçişi
kullanır; "ufuk açısı < h ise güneşli" tutarlılığı bu tek kopyaya dayanır.

Bir ışın (x, y)'den azimut φ yönünde yatay ilerler (t, metre). Satır ve
sütun sınırlarını kesme uzaklıkları ayrı hesaplanır, birleştirilip
sıralanır; ardışık iki kesme bir parçadır [t_giriş, t_çıkış) ve parçanın
pikseli ORTA noktasından bulunur (sınırda başlayan nokta, ışının gerçekten
girdiği pikseli görür). İlk parça t = 0'dan başlar (noktanın kendi
pikseli). Sıfır uzunluklu parçalar (köşe teması) ve geçerlilik (kenar,
erişim) çağıranın maskesidir.

Birimler: t metre; satır/sütun kesirli piksel indisi. Azimut kuzeyden saat
yönünde, radyan. Raster satırları güneye doğru artar (transform.e < 0).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from pantarhei.loaders.ahn import Raster


def pixel_rates(dsm: Raster, azimuth_rad: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Yatay metre başına kesirli (satır, sütun) değişimi, azimut başına."""
    px_x, px_y = dsm.pixel_size_m
    sign_x = 1.0 if dsm.transform.a > 0 else -1.0
    sign_y = -1.0 if dsm.transform.e < 0 else 1.0  # kuzey -> satır azalır
    a = np.asarray(azimuth_rad, dtype=float)
    return sign_y * np.cos(a) / px_y, sign_x * np.sin(a) / px_x


def boundary_crossings(p0: float, dp: np.ndarray, n: int) -> np.ndarray:
    """p0'dan dp hızıyla giden ışınların ilk n tamsayı sınırını kestiği t (m); dp = 0 ise inf."""
    k = np.arange(n)[None, :]
    with np.errstate(divide="ignore", invalid="ignore"):
        first = np.where(dp > 0, np.floor(p0) + 1.0, np.ceil(p0) - 1.0)[:, None]
        b = first + np.sign(dp)[:, None] * k
        t = (b - p0) / dp[:, None]
    t[(dp == 0)[:, None].repeat(n, axis=1)] = np.inf
    return t


@dataclass(frozen=True)
class Segments:
    """(ışın, parça) dizileri. t_out sonsuz olabilir (son parça); row/col kesirsiz indis (float)."""

    t_in: np.ndarray
    t_out: np.ndarray
    row: np.ndarray
    col: np.ndarray


def ray_segments(row0: float, col0: float, drow: np.ndarray, dcol: np.ndarray, reach_m: float) -> Segments:
    """`reach_m` metreye kadar geçilen piksel parçaları; her parçanın pikseli orta noktasından.

    t_out sonsuzsa (bir eksende hareket yok, son parça) piksel t_in'den alınır.
    """
    n_c = int(np.ceil(reach_m * np.abs(dcol).max())) + 1
    n_r = int(np.ceil(reach_m * np.abs(drow).max())) + 1
    t = np.concatenate(
        [np.zeros((drow.size, 1)), boundary_crossings(col0, dcol, n_c), boundary_crossings(row0, drow, n_r)], axis=1
    )
    t.sort(axis=1)
    t_in, t_out = t[:, :-1], t[:, 1:]
    with np.errstate(invalid="ignore"):
        t_mid = np.where(np.isfinite(t_out), 0.5 * (t_in + t_out), t_in)
        col = np.floor(col0 + t_mid * dcol[:, None])
        row = np.floor(row0 + t_mid * drow[:, None])
    return Segments(t_in, t_out, row, col)

"""DSM üzerinde gölge: iki bağımsız çekirdek (K-016) ve bir karşılaştırma çekirdeği.

1. `point_sunlit`: nokta ışını, tam piksel geçişi (Amanatides–Woo DDA,
   K-022). Verilen (x, y, z) noktasından Güneş yönünde atılan ışının yatay
   izdüşümü geçtiği HER pikseli ziyaret eder; piksel, DSM yüksekliğinde tam
   bir sütun sayılır ve ışının o pikseldeki en alçak (giriş) yüksekliğiyle
   karşılaştırılır. Adım yoktur; sonuç bu sütun modeline göre kesindir.
   Yüz bazlı sonuç (M5) bundan gelir. Birçok Güneş konumu için vektöreldir.
2. `shadow_map`: Ratti–Richens kaydır-ve-karşılaştır. Bütün DSM, Güneş'e
   doğru adım adım kaydırılır ve her adımda d·tan(h) kadar alçaltılır; bir
   pikselin üstünde kalan kaydırılmış yüzey varsa piksel gölgededir.
   Alıcı yüksekliği pikselin kendi DSM değeridir (çatı/ağaç tepesi/zemin).
3. `point_sunlit_step`: eski sabit adımlı nokta ışını (K-021'e kadar üretim).
   Harita çekirdeği ve SOLWEIG gibi noktasal örnekler; eşleşik
   ayrıklaştırmalı çapraz kontrollerde ve yakınsama raporunda kullanılır.

Geometri ve birimler:
- Koordinatlar RD New (EPSG:28992), metre; yükseklikler NAP metre.
- Azimut kuzeyden saat yönünde, derece (90 = doğu); yükseklik derece.
  Güneş'e doğru yatay birim vektör (doğu, kuzey) = (sin az, cos az).
- Raster satırları GÜNEYE doğru artar (transform.e < 0); bu yüzden kuzeye
  gitmek satır indisini azaltır. Dönüşüm `Raster._fractional_rowcol` ile
  tek yerde yapılır; elle satır/sütun işareti çevrilmez.

Sayısal notlar (ayrıklaştırma):
- DSM modeli: piksel = tam sütun (en yakın piksel; bilinear yok). DDA bu
  modele göre kesindir; sabit adım (`point_sunlit_step`) bu modelin
  altörneklemesidir ve gölgeyi yalnızca kaçırabilir (tek yönlü hata; adım
  → 0 iken DDA'ya monoton yakınsar, M5 kanıtı).
- Sütun modeli alıcının hemen yanında kabadır: yere yakın alıcıda komşu
  pikselin 10–25 cm'lik farkı, sütun duvarı alıcıdan ~0,25 m ötede
  başladığı için alçak Güneş'te gölge verir. Noktasal örnekleyen
  SOLWEIG/harita çekirdeği bunu daha az görür; fark ayrıklaştırma modeli
  farkıdır ve M6'da raporlanır (K-022).
- Işın uzunluğu üstten sınırlanır: d_max = (max DSM − z) / tan(h). Bundan
  sonra ışın en yüksek yüzeyin de üstündedir; karmaşıklık güneş alçaldıkça
  1/tan(h) ile artar.
- Kenar kuralı (K-014): pencere dışına çıkan ışın engelsiz (açık gökyüzü)
  sayılır. Yeterli tampon (~300 m) yoksa gölge eksik çıkar.
- Işın tam piksel sınırı boyunca giderse (az 0/90/180/270 ve nokta tam
  sınırda) DDA iki komşudan yalnızca birini görür (orta nokta + floor).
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


def point_sunlit_step(
    dsm: Raster,
    x: float,
    y: float,
    z: float,
    elevation_deg,
    azimuth_deg,
    step_m: float | None = None,
    chunk: int = 256,
) -> PointShadow:
    """Sabit adımlı nokta ışını: KARŞILAŞTIRMA çekirdeği (K-022 öncesi üretim).

    Ratti–Richens/SOLWEIG ile aynı türden örnekleme yaptığı için eşleşik
    ayrıklaştırmalı çapraz kontrollerde (M4, M6) ve adım → 0 yakınsamasını
    göstermekte kullanılır. Gölgeyi yalnızca KAÇIRABİLİR (örnek yüksekliği
    pikselin giriş yüksekliğinden büyük ya da eşittir); sınırı `point_sunlit`.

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


def _shifted_region(
    values: np.ndarray, rs: slice, cs: slice, d_row: int, d_col: int
) -> tuple[np.ndarray, tuple[slice, slice]]:
    """Bölge [rs, cs] için out[i, j] = values[rs.start + i + d_row, cs.start + j + d_col].

    Pencere dışına düşen örnek NaN olur. İkinci dönüş değeri, çıktının
    pencere içinde kalan (yani gerçekten örneklenen) kısmının dilimidir.
    """
    rows, cols = values.shape
    h, w = rs.stop - rs.start, cs.stop - cs.start
    out = np.full((h, w), np.nan, dtype=values.dtype)
    i0, i1 = max(0, -(rs.start + d_row)), min(h, rows - (rs.start + d_row))
    j0, j1 = max(0, -(cs.start + d_col)), min(w, cols - (cs.start + d_col))
    if i0 < i1 and j0 < j1:
        out[i0:i1, j0:j1] = values[
            rs.start + d_row + i0 : rs.start + d_row + i1, cs.start + d_col + j0 : cs.start + d_col + j1
        ]
    else:
        i0 = i1 = j0 = j1 = 0
    return out, (slice(i0, i1), slice(j0, j1))


def shadow_map(
    dsm: Raster,
    elevation_deg: float,
    azimuth_deg: float,
    step_m: float | None = None,
    region: tuple[slice, slice] | None = None,
) -> ShadowMap:
    """Tek Güneş konumu için DSM'in gölge maskesi (Ratti–Richens).

    k. adımda uzaklık d = k·step; piksel kaydırması en yakın tamsayıya
    yuvarlanır (bu, `point_sunlit_step`'in piksel merkezinden en yakın piksel
    örneklemesiyle aynı kuraldır). Pencere dışına kayan örnek NaN olur ve
    engel sayılmaz (K-014: kenar açık gökyüzü). Karmaşıklık
    O(satır·sütun·adım), adım ≈ (max − min DSM) / (tan h · step).

    `region` = (satır dilimi, sütun dilimi) verilirse yalnızca o alt bölgenin
    alıcıları hesaplanır (dönen diziler bölge boyutundadır); engeller yine
    bütün pencereden örneklenir. Sonuç, tam haritanın aynı bölgesiyle
    birebir aynıdır, maliyet bölge alanıyla orantılıdır (M9 güneşlenme
    haritası). Dilimler adımsız ve pencere içinde olmalı.
    """
    values = dsm.values
    rows, cols = values.shape
    if region is None:
        rs, cs = slice(0, rows), slice(0, cols)
    else:
        rs, cs = (slice(*sl.indices(n)[:2]) for sl, n in zip(region, (rows, cols)))
        if any(sl.step not in (None, 1) for sl in region) or rs.start >= rs.stop or cs.start >= cs.stop:
            raise ValueError("region: adımsız, boş olmayan dilimler olmalı")
    target = values[rs, cs]
    valid = ~np.isnan(target)
    shadow = np.zeros(target.shape, dtype=bool)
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

    missing = 0
    for k in range(1, n + 1):
        d = k * step
        d_col = int(np.floor(0.5 + sign_x * d * np.sin(a) / px_x))
        d_row = int(np.floor(0.5 + sign_y * d * np.cos(a) / px_y))
        if (d_row, d_col) == (0, 0):
            continue  # alıcının kendi pikseli: kendini gölgeleyemez
        shifted, (ii, jj) = _shifted_region(values, rs, cs, d_row, d_col)
        # Yalnızca pencere içindeki NaN'ı say (pencere dışı da NaN ama veri eksiği değil).
        missing += int((np.isnan(shifted[ii, jj]) & valid[ii, jj]).sum())
        with np.errstate(invalid="ignore"):
            shadow |= (shifted - d * tan_h) > target
    shadow &= valid
    return ShadowMap(shadow=shadow, valid=valid, missing_samples=missing, n_shifts=n)


def point_sunlit(
    dsm: Raster,
    x: float,
    y: float,
    z: float,
    elevation_deg,
    azimuth_deg,
    chunk: int = 256,
) -> PointShadow:
    """(x, y, z) noktası her Güneş konumunda doğrudan güneş alıyor mu?
    Tam piksel geçişi (Amanatides–Woo DDA); üretim çekirdeği (K-022).

    Model: her piksel, DSM değeri yüksekliğinde tam bir sütundur (0,5 m kare
    taban). Işının yatay izdüşümü (x, y)'den Güneş azimutunda ilerler ve
    geçtiği HER pikseli ziyaret eder (adım yok). Işın yükseldiği için (h > 0)
    bir piksel içindeki en alçak ışın yüksekliği pikselin GİRİŞ noktasındadır;
    DSM > z + t_giriş · tan h ise ışın engellenir. Bu, sütun modeline göre
    kesindir: sabit adımın sınırı (adım → 0) budur.

    Ayrıntılar:
    - Piksel sınırını kesme uzaklıkları (sütun ve satır sınırları) ayrı
      hesaplanıp birleştirilir ve sıralanır; her parçanın pikseli parçanın
      ORTA noktasından bulunur. Böylece başlangıç noktası tam sınırdaysa
      (kutu yüzleri) ışının gerçekten girdiği piksel seçilir; köşeden geçen
      sıfır uzunluklu parçalar atılır (köşeye nokta teması engel değil).
    - Başlangıç pikseli (t = 0) dahildir: z o pikselin DSM'inin altındaysa
      nokta gölgededir (sabit adımda ilk örnek `step` uzaklıktaydı).
    - Pikseller arası sınır boyunca giden ışın (az tam 0/90/180/270 ve nokta
      tam sınırda) için orta nokta kuralı tek bir komşuyu seçer (floor).
    - Kenar (K-014), NaN ve d_max kuralları `point_sunlit_step` ile aynı.
    """
    if not np.isfinite(z):
        raise ValueError("Nokta yüksekliği sonlu olmalı")
    if not dsm.contains(x, y):
        raise ValueError("Nokta DSM penceresinin dışında")
    h = np.atleast_1d(np.asarray(elevation_deg, dtype=float))
    az = np.atleast_1d(np.asarray(azimuth_deg, dtype=float))
    if h.shape != az.shape:
        raise ValueError("elevation_deg ve azimuth_deg aynı şekilde olmalı")
    _, max_len = _step_and_reach(dsm, None)
    z_top = float(np.nanmax(dsm.values))
    values = dsm.values
    rows, cols = values.shape

    sunlit = np.zeros(h.shape, dtype=bool)
    up = np.flatnonzero(h > 0)
    if z >= z_top:
        sunlit[up] = True
        return PointShadow(sunlit=sunlit, missing_samples=0, max_ray_length_m=0.0)

    row0, col0 = (float(v) for v in dsm._fractional_rowcol(x, y))
    px_x, px_y = dsm.pixel_size_m
    sign_x = 1.0 if dsm.transform.a > 0 else -1.0
    sign_y = -1.0 if dsm.transform.e < 0 else 1.0  # kuzey -> satır azalır
    tan_h_all = np.tan(np.radians(h[up]))
    reach_all = np.minimum((z_top - z) / tan_h_all, max_len)
    a_all = np.radians(az[up])
    # Yatay metre başına kesirli sütun/satır değişimi.
    dcol_all = sign_x * np.sin(a_all) / px_x
    drow_all = sign_y * np.cos(a_all) / px_y

    def crossings(p0: float, dp: np.ndarray, n: int) -> np.ndarray:
        """p0'dan dp hızıyla giden ışınların ilk n tamsayı sınırını kestiği t (m); yoksa inf."""
        k = np.arange(n)[None, :]
        with np.errstate(divide="ignore", invalid="ignore"):
            first = np.where(dp > 0, np.floor(p0) + 1.0, np.ceil(p0) - 1.0)[:, None]
            b = first + np.sign(dp)[:, None] * k
            t = (b - p0) / dp[:, None]
        t[(dp == 0)[:, None].repeat(n, axis=1)] = np.inf
        return t

    missing = 0
    longest = 0.0
    order = np.argsort(reach_all)
    for start in range(0, order.size, chunk):
        idx = order[start : start + chunk]
        reach = reach_all[idx]
        longest = max(longest, float(reach.max()))
        dcol, drow = dcol_all[idx], drow_all[idx]
        n_c = int(np.ceil(reach.max() * np.abs(dcol).max())) + 1
        n_r = int(np.ceil(reach.max() * np.abs(drow).max())) + 1
        t = np.concatenate(
            [np.zeros((idx.size, 1)), crossings(col0, dcol, n_c), crossings(row0, drow, n_r)], axis=1
        )
        t.sort(axis=1)
        t_in, t_out = t[:, :-1], t[:, 1:]
        seg = (t_out > t_in) & (t_in < reach[:, None])  # sıfır uzunluk ve d_max sonrası atılır
        t_mid = np.where(np.isfinite(t_out), 0.5 * (t_in + t_out), t_in)
        c = np.floor(col0 + t_mid * dcol[:, None])
        r = np.floor(row0 + t_mid * drow[:, None])
        inside = (r >= 0) & (r < rows) & (c >= 0) & (c < cols)
        inside = np.cumprod(inside, axis=1).astype(bool)  # kenara varınca dur (K-014)
        ok = seg & inside
        zs = values[np.where(ok, r, 0).astype(int), np.where(ok, c, 0).astype(int)]
        nan = ok & np.isnan(zs)
        missing += int(nan.sum())
        ray_z = z + t_in * tan_h_all[idx][:, None]
        blocked = ok & ~nan & (zs > ray_z)
        sunlit[up[idx]] = ~blocked.any(axis=1)
    return PointShadow(sunlit=sunlit, missing_samples=missing, max_ray_length_m=longest)

"""SOLWEIG (UMEP) ile çapraz doğrulama yardımcıları (M6, K-005, K-020).

SOLWEIG'in iki parçası kullanılır, modelin geri kalanı (difüz, yansıyan,
uzun dalga, Tmrt) kullanılmaz; karşılaştırılan büyüklük yalnızca doğrudan
ışınımdır (K-004):

1. Güneş konumu: SOLWEIG'in NREL SPA kopyası (Reda & Andreas 2003) ve kendi
   kırılma düzeltmesi (1010 hPa, 283 K; Bennett tipi). Bizimki NOAA/Meeus +
   NOAA parçalı kırılma (K-013, K-017). İki algoritma bağımsızdır.
2. Gölge maskesi: SOLWEIG'in Ratti–Richens kaydır-ve-karşılaştır çekirdeği.
   Algoritma bizim `shadow.shadow_map` ile aynı ailedendir; bağımsız olan
   uygulamadır. Asıl bağımsız karşılaştırma nokta ışınımızladır
   (`shadow.point_sunlit`).

Uygulamalar (K-020):
- `solweig` (Rust + Python, UMEP-dev, beta; `SOLWEIG_VERSION` sabit): tüm
  yıl. Kare başına ~0,05 s (1200² piksel).
- `umep-solweig` (UMEP'in resmi Python kodu, git commit'ine sabit,
  `UMEP_SOLWEIG_COMMIT`): örnek saatlerde Rust ile eşdeğerlik kontrolü.
  Kare başına 5–30 s. Paketin `__init__`'i GDAL/matplotlib ister; burada
  yalnızca iki saf numpy modülü dosya yolundan yüklenir.

Birim tuzağı: gölge fonksiyonlarının `scale` parametresi Rust sürümünde
PİKSEL BOYU (m), resmi Python sürümünde 1 / PİKSEL BOYU'dur (piksel/m).
Yanlış verilince gölge boyu piksel boyunun karesi kadar (0,5 m'de 4 kat)
yanlış çıkar. Bkz. `tests/test_solweig_compare.py`.

Girdi eşleştirme:
- DSM aynıdır (AHN 0,5 m, RD New, satırlar güneye artar). SOLWEIG ağaçları
  ayrı bir kanopi katmanında geçirgen modelleyebilir; burada kanopi katmanı
  verilmez, ağaçlar dahil bütün DSM opak "bina" yüzeyidir (bizimle aynı
  tanım).
- NaN: SOLWEIG NaN kabul etmez. NaN pikseller DSM'in en düşük değeriyle
  doldurulur: böylece engel olamazlar (bizde NaN engel sayılmaz) ve sayıları
  raporlanır. Karşılaştırma noktaları NaN olmayan piksellerden seçilir.
- Yükseklikler en düşük değere göre kaydırılır (float32 hassasiyeti için;
  gölge testi kaydırmaya duyarsızdır).
- Rust sürümünün varsayılan `min_sun_elev_deg=3` gölge erimini h = 3°'deki
  boyla sınırlar; resmi kodda böyle bir sınır yoktur. Eşdeğerlik için bu
  değer o anki Güneş yüksekliğine eşitlenir (sınır etkisiz kalır).
- Raster kenarı: iki modelde de pencere dışı engelsizdir (K-014).
- Zaman: iki model de aynı anı (TMY damgası + 30 dk, K-015) ve aynı kaynak
  yılı (K-013) alır. SOLWEIG'in kendi meteoroloji okuyucusu damgayı "saat
  sonu" sayıp Güneş'i damga − 30 dk'da hesaplar; PVGIS TMY'si olduğu gibi
  verilseydi bir saatlik kayma olurdu (`reproduce_solweig` bunu ayrıca
  ölçer).

Açılar derece; azimut kuzeyden saat yönünde (90 = doğu).
"""
from __future__ import annotations

import importlib.util
from dataclasses import dataclass
from functools import lru_cache, cache
from pathlib import Path

import numpy as np
import pandas as pd

from pantarhei.loaders.ahn import Raster

SOLWEIG_VERSION = "0.1.0b106"
UMEP_SOLWEIG_COMMIT = "bc37351c733ab680f8a892fb396977f43fb7b4dd"


@dataclass(frozen=True)
class PreparedDsm:
    heights_m: np.ndarray  # float32, en düşük değere göre (≥ 0); NaN yok
    offset_m: float  # heights_m + offset_m = NAP yüksekliği
    pixel_size_m: float
    n_filled: int  # en düşük değerle doldurulan NaN piksel sayısı

    @property
    def max_height_m(self) -> float:
        return float(self.heights_m.max())


def prepare_dsm(dsm: Raster) -> PreparedDsm:
    """DSM'i SOLWEIG'e uygun hale getirir: NaN → en düşük değer, en düşüğe göre kaydır."""
    px, py = dsm.pixel_size_m
    if not np.isclose(px, py):
        raise ValueError(f"Kare piksel bekleniyordu: {px} × {py} m")
    if dsm.transform.e >= 0 or dsm.transform.a <= 0:
        raise ValueError("Kuzey yukarı raster bekleniyordu (satırlar güneye artar)")
    values = np.asarray(dsm.values, dtype=float)
    nan = np.isnan(values)
    if nan.all():
        raise ValueError("DSM tamamen veri yok")
    low = float(np.nanmin(values))
    heights = np.where(nan, low, values) - low
    return PreparedDsm(
        heights_m=heights.astype(np.float32),
        offset_m=low,
        pixel_size_m=float(px),
        n_filled=int(nan.sum()),
    )


# --- Güneş konumu (SOLWEIG'in SPA'sı) -------------------------------------


def solweig_sun(times_utc: pd.DatetimeIndex, latitude_deg: float, longitude_deg: float) -> tuple[np.ndarray, np.ndarray]:
    """SOLWEIG'in Güneş konumu: (görünür yükseklik, azimut), derece.

    `solweig.physics.sun_position` (NREL SPA + SOLWEIG kırılması) verilen UTC
    anlarında çağrılır (UTC ofseti 0, rakım 0 m). SOLWEIG ufkun altında da
    kırılma ekler; çağıran yalnızca yükseklik > 0 saatleri kullanmalıdır.
    """
    from solweig.physics.sun_position import sun_position

    times = pd.DatetimeIndex(times_utc)
    if times.tz is None:
        raise ValueError("Zamanlar saat dilimi bilgili (UTC) olmalı")
    times = times.tz_convert("UTC")
    location = {"latitude": latitude_deg, "longitude": longitude_deg, "altitude": 0.0}
    elevation = np.empty(len(times))
    azimuth = np.empty(len(times))
    for i, t in enumerate(times):
        sun = sun_position(
            {"year": t.year, "month": t.month, "day": t.day, "hour": t.hour,
             "min": t.minute, "sec": t.second + t.microsecond / 1e6, "UTC": 0},
            location,
        )
        elevation[i] = 90.0 - float(np.asarray(sun["zenith"]).flat[0])
        azimuth[i] = float(np.asarray(sun["azimuth"]).flat[0])
    return elevation, azimuth


# --- Gölge maskeleri ------------------------------------------------------


def rust_sunlit(dsm: PreparedDsm, elevation_deg: float, azimuth_deg: float) -> np.ndarray:
    """SOLWEIG (Rust) bina gölgesi: True = doğrudan güneş alıyor. h ≤ 0 → hepsi False."""
    if elevation_deg <= 0:
        return np.zeros(dsm.heights_m.shape, dtype=bool)
    from solweig.rustalgos import shadowing

    _cpu_only()
    result = shadowing.calculate_shadows_wall_ht_25(
        float(azimuth_deg),
        float(elevation_deg),
        dsm.pixel_size_m,  # Rust: scale = piksel boyu (m)
        dsm.max_height_m,
        dsm.heights_m,
        min_sun_elev_deg=float(elevation_deg),  # 3° erim sınırını etkisiz kıl
    )
    return np.asarray(result.bldg_sh) > 0.5


def umep_sunlit(dsm: PreparedDsm, elevation_deg: float, azimuth_deg: float) -> np.ndarray:
    """UMEP resmi Python gölgesi (`shadowingfunction_20`): True = güneş alıyor."""
    if elevation_deg <= 0:
        return np.zeros(dsm.heights_m.shape, dtype=bool)
    module = _umep_module("util/shadowingfunctions.py")
    a = dsm.heights_m.astype(float)
    empty = np.zeros_like(a)
    result = module.shadowingfunction_20(
        a, empty, empty, float(azimuth_deg), float(elevation_deg),
        1.0 / dsm.pixel_size_m,  # resmi kod: scale = 1 / piksel boyu
        float(a.max()), empty, None, 1,
    )
    return np.asarray(result["sh"]) > 0.5


def umep_sun(times_utc: pd.DatetimeIndex, latitude_deg: float, longitude_deg: float) -> tuple[np.ndarray, np.ndarray]:
    """UMEP resmi kodundaki SPA ile aynı hesap (Rust paketindeki kopyayla karşılaştırma için)."""
    module = _umep_module("util/SEBESOLWEIGCommonFiles/sun_position.py")
    times = pd.DatetimeIndex(times_utc).tz_convert("UTC")
    location = {"latitude": latitude_deg, "longitude": longitude_deg, "altitude": 0.0}
    out = np.array([
        [float(np.asarray(v).flat[0]) for v in (s["zenith"], s["azimuth"])]
        for s in (
            module.sun_position(
                {"year": t.year, "month": t.month, "day": t.day, "hour": t.hour,
                 "min": t.minute, "sec": t.second, "UTC": 0},
                location,
            )
            for t in times
        )
    ])
    return 90.0 - out[:, 0], out[:, 1]


@cache
def _umep_module(relative: str):
    spec = importlib.util.find_spec("umep_solweig")
    if spec is None or not spec.submodule_search_locations:
        raise ImportError(
            "umep-solweig kurulu değil: pip install -e '.[solweig]' "
            f"(commit {UMEP_SOLWEIG_COMMIT})"
        )
    path = Path(list(spec.submodule_search_locations)[0]) / relative
    mod_spec = importlib.util.spec_from_file_location(f"_umep_{path.stem}", path)
    if mod_spec is None or mod_spec.loader is None:
        raise ImportError(f"umep-solweig modülü yüklenemedi: {path}")
    module = importlib.util.module_from_spec(mod_spec)
    mod_spec.loader.exec_module(module)
    return module


@lru_cache(maxsize=1)
def _cpu_only() -> None:
    """GPU yolunu kapatır: sonuç makineden bağımsız olsun (tekrar üretilebilirlik)."""
    from solweig.rustalgos import shadowing

    shadowing.disable_gpu()


# --- Karşılaştırma noktaları ----------------------------------------------


@dataclass(frozen=True)
class GroundPixels:
    rows: np.ndarray
    cols: np.ndarray
    x_m: np.ndarray  # piksel merkezi, RD
    y_m: np.ndarray
    z_m: np.ndarray  # alıcı yüksekliği = pikselin DSM değeri (NAP), SOLWEIG ile aynı


def ground_pixels(
    dsm: Raster, dtm: Raster, x: float, y: float, radius_m: float, max_above_ground_m: float
) -> GroundPixels:
    """(x, y) çevresinde, merkezi `radius_m` içinde kalan zemin pikselleri.

    Zemin: DSM ve DTM ikisi de var ve DSM − DTM < `max_above_ground_m`
    (çim, yol; ağaç tacı ve çatı dışarıda). DSM ve DTM aynı ızgarada olmalı.
    """
    if dsm.values.shape != dtm.values.shape or dsm.transform != dtm.transform:
        raise ValueError("DSM ve DTM aynı ızgarada olmalı")
    rows, cols = np.indices(dsm.values.shape)
    px = dsm.pixel_size_m[0]
    xs = dsm.transform.c + (cols + 0.5) * px
    ys = dsm.transform.f - (rows + 0.5) * px
    near = np.hypot(xs - x, ys - y) <= radius_m
    with np.errstate(invalid="ignore"):
        ground = (dsm.values - dtm.values) < max_above_ground_m
    keep = near & ground & np.isfinite(dsm.values) & np.isfinite(dtm.values)
    return GroundPixels(
        rows=rows[keep], cols=cols[keep], x_m=xs[keep], y_m=ys[keep], z_m=dsm.values[keep]
    )


def near_shadow_edge(sunlit: np.ndarray, radius_px: int = 1) -> np.ndarray:
    """±`radius_px` komşuluğunda farklı durumda (güneş/gölge) piksel olan pikseller."""
    s = sunlit.astype(bool)
    any_sun = s.copy()
    any_shade = ~s
    rows, cols = s.shape
    for dr in range(-radius_px, radius_px + 1):
        for dc in range(-radius_px, radius_px + 1):
            if dr == dc == 0:
                continue
            shifted = np.zeros_like(s)
            shade = np.zeros_like(s)
            r0, r1 = max(0, -dr), min(rows, rows - dr)
            c0, c1 = max(0, -dc), min(cols, cols - dc)
            shifted[r0:r1, c0:c1] = s[r0 + dr : r1 + dr, c0 + dc : c1 + dc]
            shade[r0:r1, c0:c1] = ~s[r0 + dr : r1 + dr, c0 + dc : c1 + dc]
            any_sun |= shifted
            any_shade |= shade
    return any_sun & any_shade


# --- M8: gökyüzü görüş faktörü (K-024 6B) ---------------------------------

def rust_svf(dsm: PreparedDsm) -> np.ndarray:
    """SOLWEIG (Rust) yatay SVF'si, 153 yama (patch_option 2), kanopi yok.

    Yamalar gölge dökümüyle değerlendirilir; en alçak yama bandı ~6° olduğu
    için erim sınırı 1°'ye çekilir (K-020'deki 3° sınırı burada etkisiz).
    """
    from solweig.rustalgos import skyview

    _cpu_only()
    zeros = np.zeros_like(dsm.heights_m)
    result = skyview.SkyviewRunner().calculate_svf(
        dsm.heights_m, zeros, zeros, dsm.pixel_size_m, False, dsm.max_height_m, 2, 1.0
    )
    return np.asarray(result.svf, dtype=float)

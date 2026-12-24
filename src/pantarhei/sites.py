"""İki sabit konumun ortak sahnesi: hizalı DSM/DTM, taban maskeleme (K-033).

M5, M8, M10, M11 ve nesne şekli aynı girdiyi buradan alır:

- Pencere: M7'nin harita penceresi (AHN'nin kendi 0,5 m ızgarasına hizalı,
  yarı kenar 360 m; iki konumu da kapsar, konumlardan kenara ≥ 300 m tampon,
  K-014). Eski konum pencereleri hizasızdı: PDOK WCS en yakın komşuyla
  yeniden örneklediği için pikseller ≤ 0,25 m kayıyordu. O pencereler
  yalnızca M4, M6 ve SOLWEIG SVF doğrulamalarında kalır.
- Taban: merkezi kutu tabanında kalan piksellerde DSM yerine DTM (K-023).
- Geçerlilik: `check_site`; geçersiz konum hata verir, sessizce hesaplanmaz.

`clear_margin_m > 0` tabanın bu kadar genişletilmiş dikdörtgenindeki
pikselleri de DTM'e indirir: kutuya bitişik alçak cismin etkisini ölçen
"cisimsiz" varyant. Ana sonuçta 0'dır (cisim gerçek engel sayılır).

Birimler: metre (RD New, NAP).
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from pantarhei import fetch
from pantarhei.config import MAP_WINDOW_KEY, SITES
from pantarhei.loaders.ahn import Raster, load_raster
from pantarhei.placement import Placement, SiteCheck, check_site, masked_dsm

SITE_WINDOW_HALF_SIZE_M = 360.0
COVERAGES = ("dsm_05m", "dtm_05m")
# "Cisimsiz" varyant: tabanın 1 m çevresi temizlenir. Gölgeli konumda bu
# yalnızca kutunun güneybatı köşesindeki ~0,5 × 1 m'lik cismi siler.
CLEAR_MARGIN_M = 1.0


@dataclass(frozen=True)
class SiteScene:
    key: str
    placement: Placement
    check: SiteCheck
    dsm: Raster  # tabanı maskelenmiş
    dsm_unmasked: Raster
    dtm: Raster

    @property
    def x(self) -> float:
        return self.placement.x

    @property
    def y(self) -> float:
        return self.placement.y

    @property
    def ground_z(self) -> float:
        return self.check.ground_z


def site_window_paths(raw: Path) -> dict[str, Path]:
    """Ortak pencerenin dosyaları: {"dsm_05m": ..., "dtm_05m": ...}."""
    return {c: fetch.ahn_path(raw, MAP_WINDOW_KEY, c, SITE_WINDOW_HALF_SIZE_M) for c in COVERAGES}


def site_window_inputs(raw: Path) -> dict[str, str]:
    """Kanıt dosyaları için ortak pencerenin adları ve SHA-256 özetleri."""
    out = {}
    for c, path in site_window_paths(raw).items():
        k = c.split("_")[0]
        out[f"{k}_file"] = path.name
        out[f"{k}_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def make_scene(key: str, dsm: Raster, dtm: Raster, p: Placement, clear_margin_m: float = 0.0) -> SiteScene:
    check = check_site(dsm, dtm, p)
    if not check.valid:
        raise ValueError(f"{key}: yerleşim geçersiz ({check.reason})")
    return SiteScene(key, p, check, masked_dsm(dsm, dtm, p, clear_margin_m), dsm, dtm)


def load_site_scene(raw: Path, key: str, clear_margin_m: float = 0.0) -> SiteScene:
    """Sabit konumun (K-009) kutu tabanı maskelenmiş sahnesi."""
    paths = site_window_paths(raw)
    dsm, dtm = (load_raster(paths[c]) for c in COVERAGES)
    return make_scene(key, dsm, dtm, Placement(*SITES[key].rd()), clear_margin_m)

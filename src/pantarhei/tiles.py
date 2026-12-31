"""1 m karo haritası: her karoya konan kutunun tahmini yıpranma hızı ve doğrudan dozu (K-035).

Karo ızgarası RD New'un tam metrelerine oturur; kutu karonun merkezine konur.
Böylece komşu bölgelerin karoları çakışmaz ve karo kenarları AHN'nin 0,5 m
piksel sınırlarıyla aynıdır.

Karo başına (yalnız uygun ve yasaksız karolar, diğerleri NaN):
- `rates`: M10 hasar hızının yıllık toplamı (Σ I^p·Arrhenius, W^p·m^-2p·saat),
  beş yüzün alan ağırlıklı ortalaması; üç sıcaklık modeliyle (K-030). Mutlak
  ömür değil, oran için kullanılır (K-002).
- `beam_kwh`: kutunun yıllık doğrudan dozu (kWh/yıl, K-023 ile aynı tanım).

Ayrıklaştırma: yüz başına tek nokta (yüz merkezi; `spacing_m=None`). Hatası
`build_tiles` ile 0,25 m yüz ızgarasına karşı ölçülür.
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

import numpy as np
import pandas as pd

from pantarhei import ground
from pantarhei.damage import DamageMaterial, damage_rate
from pantarhei.exposure import PointGeometry, Weather, point_geometry, unshaded_geometry, weather_from_tmy
from pantarhei.irradiance import TMY_OFFSET_MINUTES
from pantarhei.loaders.ahn import Raster
from pantarhei.loaders.bgt import GroundWindow
from pantarhei.placement import (
    DOSE_FACES,
    Placement,
    check_site,
    masked_dsm,
    placement_face_points,
    rotated_face,
)
from pantarhei.region import Region
from pantarhei.reproduce_damage import source_band_fields_all
from pantarhei.solar import tmy_solar_position
from pantarhei.spectral import spectrl2_band_ratios
from pantarhei.uv import UVSplit

TILE_M = 1.0
TEMP_MODELS = ("energy_balance", "faiman", "sapm")  # ilk = ana (K-030)
OK, NOT_FLAT, BANNED, UNKNOWN = 0, 1, 2, 3  # karo durumu


@dataclass(frozen=True)
class TileGrid:
    """Karolar: satır 0 en kuzeyde, sütun 0 en batıda; kenarlar tam metrede."""

    x_min: float
    y_max: float
    n_cols: int
    n_rows: int

    def center(self, row: int, col: int) -> tuple[float, float]:
        return self.x_min + (col + 0.5) * TILE_M, self.y_max - (row + 0.5) * TILE_M

    def tile_of(self, x: float, y: float) -> tuple[int, int]:
        """Noktayı içeren karo (satır, sütun); sol ve üst kenar içeride."""
        return math.floor((self.y_max - y) / TILE_M), math.floor((x - self.x_min) / TILE_M)


def tile_grid(region: Region) -> TileGrid:
    """Bölge alanının içine tam sığan karolar."""
    x0, y0, x1, y1 = region.extent_rd
    x_min, y_min, x_max, y_max = math.ceil(x0), math.ceil(y0), math.floor(x1), math.floor(y1)
    return TileGrid(float(x_min), float(y_max), x_max - x_min, y_max - y_min)


@dataclass(frozen=True)
class DamageInputs:
    weather: Weather
    uv: UVSplit
    band_ratios: object  # SPECTRL2 (doğrudan, difüz) bant oranları
    material: DamageMaterial


def damage_inputs(tmy: pd.DataFrame, lat: float, lon: float, material: DamageMaterial) -> DamageInputs:
    if tmy.isna().any().any():
        raise ValueError(f"TMY'de eksik değer var: {tmy.isna().sum().to_dict()}")
    w = weather_from_tmy(tmy, tmy_solar_position(tmy.index, lat, lon, TMY_OFFSET_MINUTES))
    band = (float(material.band_nm[0]), float(material.band_nm[1]))
    ratios = spectrl2_band_ratios(
        tmy.index + pd.Timedelta(minutes=TMY_OFFSET_MINUTES), w.elevation_deg,
        tmy["pressure_pa"].to_numpy(float), w.temp_air_c, w.rel_humidity_pct, (band,),
    )[band]
    return DamageInputs(w, w.uv(), ratios, material)


@dataclass(frozen=True)
class TileValue:
    rates: tuple[float, float, float]  # TEMP_MODELS sırasıyla
    beam_kwh: float


def _value(faces: list[PointGeometry], d: DamageInputs) -> TileValue:
    area = sum(g.area_m2 for g in faces)
    rates = np.zeros(len(TEMP_MODELS))
    beam = 0.0
    for g in faces:
        uv, temps, _ = source_band_fields_all(g, d.weather, d.uv, d.band_ratios)
        for i, model in enumerate(TEMP_MODELS):
            rate = damage_rate(uv, temps[model], d.material.ea_kj_mol, d.material.p)
            rates[i] += g.area_m2 / area * float(rate.sum(axis=1).mean())
        beam += g.area_m2 * float((g.beam_unshaded_w_m2 * g.sunlit).sum(axis=1).mean()) / 1000.0
    return TileValue((float(rates[0]), float(rates[1]), float(rates[2])), beam)


def placement_value(
    dsm: Raster, dtm: Raster, p: Placement, d: DamageInputs, spacing_m: float | None = None, unshaded: bool = False
) -> TileValue:
    """Bir yerleşimin hızı ve dozu. `unshaded`: aynı kutu, engelsiz düz ufukta (referans)."""
    chk = check_site(dsm, dtm, p)
    if not chk.valid:
        raise ValueError(f"Yerleşim geçersiz: {chk.reason}")
    surface = masked_dsm(dsm, dtm, p)
    faces = []
    for f in DOSE_FACES:
        pts = placement_face_points(p, f, chk.ground_z, spacing_m)
        normal = rotated_face(f, p.yaw_deg).normal_enu
        g = point_geometry(surface, f.key, normal, p.box.face_area_m2(f), pts, d.weather)
        faces.append(unshaded_geometry(g) if unshaded else g)
    return _value(faces, d)


def tile_status(
    dsm: Raster, dtm: Raster, p: Placement, window: GroundWindow, rules: dict[str, ground.BanRule]
) -> tuple[int, tuple[str, ...]]:
    """Karo durumu ve gerekçesi. Yasak zemin, yükseklik denetiminden önce gelir (gerekçesi daha açık)."""
    g = ground.check_ground(p, window, rules)
    if g.status == ground.BANNED:
        return BANNED, g.reasons
    chk = check_site(dsm, dtm, p)
    if not chk.valid:
        return NOT_FLAT, (chk.reason,)
    if g.status == ground.UNKNOWN:
        return UNKNOWN, g.reasons
    return OK, ()


_SHARED: dict = {}


def _init(dsm: Raster, dtm: Raster, d: DamageInputs) -> None:
    _SHARED.update(dsm=dsm, dtm=dtm, d=d)


def _one(job: tuple[Placement, float | None]) -> TileValue:
    return placement_value(_SHARED["dsm"], _SHARED["dtm"], job[0], _SHARED["d"], job[1])


def evaluate(
    dsm: Raster, dtm: Raster, d: DamageInputs, jobs: Sequence[tuple[Placement, float | None]], workers: int = 1
) -> list[TileValue]:
    """(yerleşim, yüz aralığı) işleri, girdi sırasıyla; paralel ve seri aynı sayıları verir."""
    if workers <= 1 or len(jobs) < 2:
        return [placement_value(dsm, dtm, p, d, s) for p, s in jobs]
    with ProcessPoolExecutor(workers, initializer=_init, initargs=(dsm, dtm, d)) as ex:
        return list(ex.map(_one, jobs, chunksize=max(1, min(50, len(jobs) // (4 * workers)))))


def wgs84_affine(region: Region) -> list[list[float]]:
    """Bölge içinde (enlem, boylam) → RD doğrusal yaklaşımı, sayfadaki koordinat girişi için.

    [[ax, bx, cx], [ay, by, cy]]: x = ax + bx·(lat − lat0) + cx·(lon − lon0).
    Projeksiyonun eğriliği birkaç yüz metrede milimetre düzeyindedir (testte denetlenir).
    """
    from pantarhei.config import wgs84_to_rd

    h = 1e-3  # derece, ~100 m
    x0, y0 = wgs84_to_rd(region.lat, region.lon)
    n, s = wgs84_to_rd(region.lat + h, region.lon), wgs84_to_rd(region.lat - h, region.lon)
    e, w = wgs84_to_rd(region.lat, region.lon + h), wgs84_to_rd(region.lat, region.lon - h)
    return [[c0, (n[i] - s[i]) / (2 * h), (e[i] - w[i]) / (2 * h)] for i, c0 in enumerate((x0, y0))]

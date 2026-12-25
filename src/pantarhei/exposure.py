"""M8 maruziyet motoru: yüz noktası başına toplam ışınım, UV-A, yüzey
sıcaklığı, bozunma indeksi ve ıslaklık süresi (K-024).

İki aşama (pahalı geometri bir kez, ucuz fizik duyarlılık için tekrar):

1. `point_geometry`: her örnek noktası için gökyüzü görüş faktörü
   (`sky.py`, ufuk profili) ve saatlik güneşli/gölge durumu (DDA nokta
   ışını, K-022; yalnız doğrudan ışınımın > 0 olduğu saatlerde).
2. `face_physics`: Hay–Davies (`diffuse.py`), UV-A (`uv.py`), enerji
   dengesi (`surface_temp.py`), indeks (`degradation.py`).

Neden nokta başına: yüzey sıcaklığı ve Arrhenius doğrusal değil (dışbükey).
Kısmi gölgeli bir yüzde önce ışınımı ortalayıp sonra sıcaklık/indeks
hesaplamak indeksi düşük verir; bu yüzden her nokta kendi sıcaklığıyla
hesaplanır, sonra yüz ortalaması alınır (eşit alanlı hücreler, K-018).
Bu, noktalar arası yanal ısı iletimini yok sayar (ince PE, düşük k).

Birimler: W/m² (saatlik), kWh/m² (yıllık), °C, saat. Yıllık toplamlar
Δt = 1 h ile. Eksik veri (NaN) toplamlarda NaN olarak görünür kalır.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from pantarhei.degradation import EA_RANGE_KJ_MOL, P_VALUES, degradation_index, surface_tow_hours
from pantarhei.diffuse import (
    GRASS_ALBEDO,
    circumsolar_w_m2,
    extraterrestrial_normal_w_m2,
    ground_reflected_w_m2,
    hay_davies_sky,
)
from pantarhei.irradiance import cos_incidence
from pantarhei.loaders.ahn import Raster
from pantarhei.shadow import point_sunlit
from pantarhei.sky import ground_view_factor, points_sky_view_factor, unobstructed_sky_view_factor
from pantarhei.solar import SolarPosition
from pantarhei.surface_temp import (
    ThermalParams,
    WallParams,
    dew_point_c,
    lumped_surface_temp_c,
    steady_surface_temp_c,
)
from pantarhei.uv import GRASS_UV_ALBEDO, UVSplit, uva_split


@dataclass(frozen=True)
class Weather:
    """TMY + Güneş, saatlik diziler (H,). Yükseklik görünür (K-017), saat ortası (K-015)."""

    dni_w_m2: np.ndarray
    dhi_w_m2: np.ndarray
    ghi_w_m2: np.ndarray
    temp_air_c: np.ndarray
    wind_speed_m_s: np.ndarray
    rel_humidity_pct: np.ndarray
    lw_down_w_m2: np.ndarray
    elevation_deg: np.ndarray
    azimuth_deg: np.ndarray
    dni_extra_w_m2: np.ndarray

    @property
    def dew_point_c(self) -> np.ndarray:
        return dew_point_c(self.temp_air_c, self.rel_humidity_pct)

    def uv(self, clear_diffuse_fraction: float | None = None) -> UVSplit:
        args = (self.ghi_w_m2, self.dhi_w_m2, self.dni_w_m2, self.elevation_deg, self.dni_extra_w_m2)
        if clear_diffuse_fraction is None:
            return uva_split(*args)
        return uva_split(*args, clear_diffuse_fraction=clear_diffuse_fraction)


def weather_from_tmy(data: pd.DataFrame, sun: SolarPosition) -> Weather:
    col = lambda k: data[k].to_numpy(dtype=float)  # noqa: E731
    return Weather(
        dni_w_m2=col("dni_w_m2"),
        dhi_w_m2=col("dhi_w_m2"),
        ghi_w_m2=col("ghi_w_m2"),
        temp_air_c=col("temp_air_c"),
        wind_speed_m_s=col("wind_speed_m_s"),
        rel_humidity_pct=col("rel_humidity_pct"),
        lw_down_w_m2=col("lw_down_w_m2"),
        elevation_deg=np.asarray(sun.apparent_elevation_deg, dtype=float),
        azimuth_deg=np.asarray(sun.azimuth_deg, dtype=float),
        dni_extra_w_m2=extraterrestrial_normal_w_m2(sun.times_utc),
    )


@dataclass(frozen=True)
class PointGeometry:
    face: str
    normal_enu: tuple[float, float, float]
    area_m2: float
    points: np.ndarray  # (n, 3)
    sky_view: np.ndarray  # (n,) F_gök
    sunlit: np.ndarray  # (n, H) float 0/1; doğrudan > 0 olmayan saatlerde 0
    beam_unshaded_w_m2: np.ndarray  # (H,) DNI·max(cos θ, 0), h ≤ 0 → 0
    cos_theta: np.ndarray  # (H,)
    missing_dsm_sky: int
    missing_dsm_sun: int
    # K-032 (şekilli nesne): eleman alanları (m²; None → eşit alanlı hücreler, K-018)
    # ve nokta başına zemin görüş faktörü (None → düz zemin (1 − n_z)/2).
    weights_m2: np.ndarray | None = None
    ground_view: np.ndarray | None = None

    @property
    def area_weights(self) -> np.ndarray:
        """(n,) toplamı 1 olan alan ağırlıkları."""
        if self.weights_m2 is None:
            return np.full(len(self.points), 1.0 / len(self.points))
        return self.weights_m2 / np.sum(self.weights_m2)


def point_geometry(
    dsm: Raster,
    face: str,
    normal_enu,
    area_m2: float,
    points: np.ndarray,
    w: Weather,
    n_azimuth: int = 72,
) -> PointGeometry:
    nx, ny, nz = (float(v) for v in normal_enu)
    normal = (nx, ny, nz)
    cos_t = cos_incidence(np.array(normal), w.elevation_deg, w.azimuth_deg)
    beam = np.where(w.elevation_deg > 0, w.dni_w_m2 * np.maximum(cos_t, 0.0), 0.0)
    beam = np.where(np.isnan(w.dni_w_m2), np.nan, beam)
    hours = np.flatnonzero(np.nan_to_num(beam) > 0)
    lit = np.zeros((len(points), beam.size))
    miss_sun = 0
    for i, (px, py, pz) in enumerate(points):
        res = point_sunlit(dsm, px, py, pz, w.elevation_deg[hours], w.azimuth_deg[hours])
        lit[i, hours] = res.sunlit
        miss_sun += res.missing_samples
    svf, miss_sky = points_sky_view_factor(dsm, points, normal, n_azimuth)
    return PointGeometry(face, normal, area_m2, points, svf, lit, beam, cos_t, miss_sky, miss_sun)


def unshaded_geometry(g: PointGeometry) -> PointGeometry:
    """Aynı yüz, engelsiz: F_gök düz ufukta, her saat güneşli (karşılaştırma ve pvlib kontrolü)."""
    f = unobstructed_sky_view_factor(g.normal_enu)
    return PointGeometry(
        g.face, g.normal_enu, g.area_m2, g.points, np.full(len(g.points), f), np.ones_like(g.sunlit),
        g.beam_unshaded_w_m2, g.cos_theta, 0, 0,
    )


@dataclass(frozen=True)
class PointFields:
    """Nokta × saat alanları (W/m², °C)."""

    beam: np.ndarray
    circumsolar: np.ndarray
    isotropic: np.ndarray
    ground: np.ndarray
    uv: np.ndarray
    temp_c: np.ndarray

    @property
    def shortwave(self) -> np.ndarray:
        return self.beam + self.circumsolar + self.isotropic + self.ground


def point_fields(
    g: PointGeometry,
    w: Weather,
    uv: UVSplit,
    thermal: ThermalParams = ThermalParams(),
    albedo: float = GRASS_ALBEDO,
    uv_albedo: float = GRASS_UV_ALBEDO,
    model: str = "steady",
    wall: WallParams = WallParams(),
    uv_mode: str = "split",
) -> PointFields:
    """`uv_mode="split"`: doğrudan/difüz ayrımlı UV-A (K-024 3B, ana). `"global_fraction"`:
    3A duyarlılık satırı, yüze UV = f_UV(t) × yüz kısa dalga ışınımı (ayrım yok)."""
    sky = hay_davies_sky(w.dni_w_m2, w.dhi_w_m2, w.dni_extra_w_m2)
    cs = circumsolar_w_m2(w.dhi_w_m2, sky.anisotropy, g.cos_theta, w.elevation_deg)
    f_gnd = ground_view_factor(g.normal_enu) if g.ground_view is None else g.ground_view[:, None]
    svf = g.sky_view[:, None]
    beam = g.beam_unshaded_w_m2[None, :] * g.sunlit
    circ = cs[None, :] * g.sunlit
    iso = sky.isotropic_unit_w_m2[None, :] * svf
    gnd = np.broadcast_to(np.atleast_2d(ground_reflected_w_m2(w.ghi_w_m2[None, :], f_gnd, albedo)), beam.shape)
    uv_field = (
        uv.beam_ratio * beam
        + uv.diffuse_ratio[None, :] * (circ + iso)
        + np.atleast_2d(uv_albedo * uv.global_h_w_m2[None, :] * f_gnd)
    )
    sw = beam + circ + iso + gnd
    if uv_mode == "global_fraction":
        uv_field = np.nan_to_num(uv.fraction)[None, :] * sw
    elif uv_mode != "split":
        raise ValueError("uv_mode 'split' ya da 'global_fraction' olmalı")
    args = (sw, w.lw_down_w_m2[None, :], w.temp_air_c[None, :], w.wind_speed_m_s[None, :], svf)
    if model == "steady":
        temp = steady_surface_temp_c(*args, p=thermal)
    elif model == "lumped":
        temp = lumped_surface_temp_c(*args, wall=wall, p=thermal)
    else:
        raise ValueError("model 'steady' ya da 'lumped' olmalı")
    return PointFields(beam, circ, iso, np.array(gnd), uv_field, temp)


@dataclass(frozen=True)
class FaceExposure:
    face: str
    area_m2: float
    n_points: int
    sky_view_mean: float
    beam_kwh_m2: float
    circumsolar_kwh_m2: float
    isotropic_kwh_m2: float
    ground_kwh_m2: float
    total_kwh_m2: float
    uva_kwh_m2: float
    temp_mean_c: float  # yıl ve nokta ortalaması
    temp_max_c: float  # noktaların yıllık en büyüğünün ortalaması
    hours_above_40c: float  # nokta ortalaması
    tow_surface_hours: float  # nokta ortalaması
    index: dict[str, float] = field(default_factory=dict)  # "Ea=..,p=.." -> yüz ortalaması


def index_key(ea: float, p: float) -> str:
    return f"Ea={ea:g},p={p:g}"


def summarize_face(
    g: PointGeometry,
    f: PointFields,
    w: Weather,
    ea_values=EA_RANGE_KJ_MOL,
    p_values=P_VALUES,
) -> FaceExposure:
    wt = g.area_weights
    mean = lambda a: float(np.sum(wt * a))  # noqa: E731  (alan ağırlıklı nokta ortalaması)
    kwh = lambda a: mean(np.sum(a, axis=1)) / 1000.0  # noqa: E731
    idx = {index_key(ea, p): mean(degradation_index(f.uv, f.temp_c, ea, p)) for ea in ea_values for p in p_values}
    return FaceExposure(
        face=g.face,
        area_m2=g.area_m2,
        n_points=len(g.points),
        sky_view_mean=mean(g.sky_view),
        beam_kwh_m2=kwh(f.beam),
        circumsolar_kwh_m2=kwh(f.circumsolar),
        isotropic_kwh_m2=kwh(f.isotropic),
        ground_kwh_m2=kwh(f.ground),
        total_kwh_m2=kwh(f.shortwave),
        uva_kwh_m2=kwh(f.uv),
        temp_mean_c=mean(np.mean(f.temp_c, axis=1)),
        temp_max_c=mean(np.max(f.temp_c, axis=1)),
        hours_above_40c=mean(np.sum(f.temp_c > 40.0, axis=1)),
        tow_surface_hours=mean(surface_tow_hours(f.temp_c, w.dew_point_c[None, :])),
        index=idx,
    )


def box_totals(faces: dict[str, FaceExposure]) -> dict[str, float]:
    """Kutu toplamları: alan ağırlıklı (kWh/yıl, indeks·m²) ve alan ortalamalı (°C, saat)."""
    area = sum(f.area_m2 for f in faces.values())
    out = {
        "area_m2": area,
        "beam_kwh": sum(f.area_m2 * f.beam_kwh_m2 for f in faces.values()),
        "total_kwh": sum(f.area_m2 * f.total_kwh_m2 for f in faces.values()),
        # Gökten gelen (doğrudan + difüz), yerden yansıyan hariç: konumdan bağımsız sabit
        # yansıma terimi (ρ = 0,23) toplam farkı seyreltir; UV'de bu terim küçük (ρ_UV = 0,015).
        "sky_kwh": sum(f.area_m2 * (f.total_kwh_m2 - f.ground_kwh_m2) for f in faces.values()),
        "uva_kwh": sum(f.area_m2 * f.uva_kwh_m2 for f in faces.values()),
        "tow_surface_hours": sum(f.area_m2 * f.tow_surface_hours for f in faces.values()) / area,
        "temp_max_c": max(f.temp_max_c for f in faces.values()),
    }
    keys = next(iter(faces.values())).index.keys()
    for k in keys:
        out[f"index[{k}]"] = sum(f.area_m2 * f.index[k] for f in faces.values())
    return out

"""Şekilli nesnenin nokta geometrisi: kendi gölgesi ve kendi parçalarının
gökyüzü/zemin görüşüne etkisi (K-032). Sonuç `exposure.PointGeometry`;
fizik zinciri (difüz, UV, sıcaklık, hasar) M8/M10'daki gibi aynen çalışır.

Güneşli durum (K-032 3A), her yüz noktası ve doğrudan ışınımın > 0 olduğu
her saat için:
    güneşli = DSM'den güneşli (DDA nokta ışını, K-022) VE nesneye çarpmıyor
Nesne testi kesin ışın–üçgen kesişimidir (`mesh.occluded`); başlangıç dış
normal boyunca `SELF_OFFSET_M` kaydırılır. Yalnız noktanın yüz düzleminin
ÖNÜNDE kalan üçgenler denenir: dışbükey nesnede bu küme boştur, kutu M5/M8
ile aynı sonucu verir (kendini gölgelemez).

Gökyüzü görüşü (K-032 4B):
    F_gök = F_DSM − ΔF_nesne
- F_DSM: M8'in kapalı formu (ufuk profili + analitik ε integrali, `sky.py`).
- ΔF_nesne: DSM ufkunun ve 0°'nin üstünde kalıp nesneye çarpan yönlerin
  kosinüs ağırlıklı payı, deterministik yön kümesiyle (orta nokta kuralı):
  azimut, ufuk dilimleri × `az_sub` alt azimut; yükseklik `el_step_deg`
  adımla. Ağırlık max(n·s, 0)·cos ε·Δε·Δφ/π. Dışbükey nesnede ΔF = 0
  kesin (ön üçgen yok), yani kapalı form değişmez; sayısal hata yalnız
  girintili şekillerde ve yalnız nesne payında. Yakınsama raporlanır.
- Zemin görüşü: F_zemin = (1 − n_z)/2 − ΔF_nesne,zemin (ufuk altı yönlerde
  nesneye çarpan pay). Zemin yansıması bu F_zemin ile hesaplanır.
- Nesnenin kapattığı pay, M8'deki bina/ağaç engelleriyle AYNI işlenir:
  kısa dalgada katkı yok (nesne yüzlerinden yansıma ve çoklu yansıma
  yok), uzun dalgada hava sıcaklığında yüzey (`surface_temp`, 1 − F_gök).
  Bu bir sınırlamadır: iç köşede yansıyan ışınımı biraz eksik sayar.

Birimler: RD New / NAP metre, derece, W/m². Nesne DSM'de yoktur; sabit
konumlarda (M5/M8 kuralı) zemine, taban merkezindeki DTM'ye oturur.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from pantarhei.exposure import PointGeometry, Weather
from pantarhei.irradiance import cos_incidence, sun_vector_enu
from pantarhei.loaders.ahn import Raster
from pantarhei.mesh import SELF_OFFSET_M, FacetSamples, Mesh, front_triangles, occluded
from pantarhei.shadow import point_sunlit
from pantarhei.sky import azimuth_centers, horizon_dda, sky_view_factor

N_AZIMUTH = 72  # DSM ufuk dilimi (M8 ile aynı)
AZ_SUB = 4  # nesne payı için dilim başına alt azimut (1,25°)
EL_STEP_DEG = 1.0  # nesne payı için yükseklik adımı


@dataclass(frozen=True)
class ObjectView:
    """Nokta başına nesnenin kapattığı görüş payları (kosinüs ağırlıklı)."""

    sky_blocked: np.ndarray  # (n,) DSM ufkunun ve 0°'nin üstünde, nesneye çarpan
    ground_blocked: np.ndarray  # (n,) ufuk altı (ε < 0), nesneye çarpan
    n_directions: int  # n·s > 0 olan denenmiş yön sayısı (nokta başına en çok)


def direction_grid(n_azimuth: int = N_AZIMUTH, az_sub: int = AZ_SUB, el_step_deg: float = EL_STEP_DEG):
    """Yön kümesi: (yön (D, 3), azimut dilim indisi (D,), yükseklik ε derece (D,), dΩ·cos ε ağırlığı (D,)).

    Ağırlık, birim kürede ∫ cos ε dε dφ ölçüsüdür (radyan²); kosinüs (n·s)
    çarpanı ve 1/π çağıranda eklenir.
    """
    az_c = azimuth_centers(n_azimuth)
    width = 360.0 / n_azimuth
    offs = ((np.arange(az_sub) + 0.5) / az_sub - 0.5) * width
    az = (az_c[:, None] + offs[None, :]).ravel()
    slice_idx = np.repeat(np.arange(n_azimuth), az_sub)
    n_el = int(round(180.0 / el_step_deg))
    if abs(n_el * el_step_deg - 180.0) > 1e-9:
        raise ValueError("el_step_deg 180'i tam bölmeli")
    el = -90.0 + (np.arange(n_el) + 0.5) * el_step_deg
    A, E = np.meshgrid(az, el, indexing="ij")
    S, _ = np.meshgrid(slice_idx, el, indexing="ij")
    dirs = sun_vector_enu(E.ravel(), A.ravel())
    w = np.cos(np.radians(E.ravel())) * np.radians(el_step_deg) * np.radians(width / az_sub)
    return dirs, S.ravel(), E.ravel(), w


def object_view(
    mesh: Mesh,
    points: np.ndarray,
    normal_enu,
    dsm_horizon_deg: np.ndarray | None,
    n_azimuth: int = N_AZIMUTH,
    az_sub: int = AZ_SUB,
    el_step_deg: float = EL_STEP_DEG,
) -> ObjectView:
    """Bir yüzün noktaları için nesnenin kapattığı gök ve zemin payları.

    `dsm_horizon_deg`: (n, n_azimuth) ufuk açıları; None → düz ufuk (0°).
    """
    n = np.asarray(normal_enu, dtype=float)
    pts = np.asarray(points, dtype=float)
    zero = np.zeros(len(pts))
    tris = front_triangles(mesh, pts[0], n)
    if tris.size == 0:
        return ObjectView(zero, zero.copy(), 0)
    dirs, sl, el, w = direction_grid(n_azimuth, az_sub, el_step_deg)
    cos_ns = dirs @ n
    front = cos_ns > 0
    dirs, sl, el, w = dirs[front], sl[front], el[front], (w * cos_ns)[front] / np.pi
    hit = occluded(pts + SELF_OFFSET_M * n, dirs, mesh.corners[tris])  # (n, D)
    up = el > 0
    if dsm_horizon_deg is None:
        above = np.broadcast_to(up[None, :], hit.shape)
    else:
        above = up[None, :] & (el[None, :] > np.asarray(dsm_horizon_deg)[:, sl])
    sky = (hit & above) @ w
    ground = (hit & ~up[None, :]) @ w
    return ObjectView(sky, ground, int(dirs.shape[0]))


def object_sunlit(mesh: Mesh, points: np.ndarray, normal_enu, elevation_deg, azimuth_deg) -> np.ndarray:
    """(n, H) bool: nesne Güneş'i kapatmıyor mu (kendi gölgesi yok)."""
    n = np.asarray(normal_enu, dtype=float)
    pts = np.asarray(points, dtype=float)
    tris = front_triangles(mesh, pts[0], n)
    h = np.atleast_1d(np.asarray(elevation_deg, dtype=float))
    out = np.ones((len(pts), h.size), dtype=bool)
    if tris.size == 0 or h.size == 0:
        return out
    dirs = sun_vector_enu(h, np.atleast_1d(np.asarray(azimuth_deg, dtype=float)))
    return ~occluded(pts + SELF_OFFSET_M * n, dirs, mesh.corners[tris])


def facet_geometry(
    dsm: Raster,
    mesh: Mesh,
    fs: FacetSamples,
    w: Weather,
    n_azimuth: int = N_AZIMUTH,
    az_sub: int = AZ_SUB,
    el_step_deg: float = EL_STEP_DEG,
    with_object: bool = True,
) -> tuple[PointGeometry, np.ndarray]:
    """Bir yüzün `PointGeometry`'si ve yalnız-DSM güneşli dizisi (n, H).

    `mesh` dünya koordinatında (`Mesh.placed`). İkinci dönüş, kendi gölgesinin
    payını raporlamak içindir. `with_object=False`: nesne yok sayılır (yalnız
    DSM; kutuda M5/M8'e eşdeğerlik denetimi).
    """
    normal = np.array(fs.normal_enu)
    cos_t = cos_incidence(normal, w.elevation_deg, w.azimuth_deg)
    beam = np.where(w.elevation_deg > 0, w.dni_w_m2 * np.maximum(cos_t, 0.0), 0.0)
    beam = np.where(np.isnan(w.dni_w_m2), np.nan, beam)
    hours = np.flatnonzero(np.nan_to_num(beam) > 0)
    lit = np.zeros((len(fs.points), beam.size))
    miss_sun = 0
    for i, (px, py, pz) in enumerate(fs.points):
        res = point_sunlit(dsm, px, py, pz, w.elevation_deg[hours], w.azimuth_deg[hours])
        lit[i, hours] = res.sunlit
        miss_sun += res.missing_samples
    lit_dsm = lit.copy()
    if with_object:
        lit[:, hours] *= object_sunlit(mesh, fs.points, normal, w.elevation_deg[hours], w.azimuth_deg[hours])
    az = azimuth_centers(n_azimuth)
    hz = np.empty((len(fs.points), n_azimuth))
    svf = np.empty(len(fs.points))
    miss_sky = 0
    for i, (px, py, pz) in enumerate(fs.points):
        h = horizon_dda(dsm, px, py, pz, az)
        miss_sky += h.missing_samples
        hz[i] = h.horizon_deg
        svf[i] = sky_view_factor(normal, h)
    gnd = np.full(len(fs.points), (1.0 - normal[2]) / 2.0)
    if with_object:
        ov = object_view(mesh, fs.points, normal, hz, n_azimuth, az_sub, el_step_deg)
        svf = svf - ov.sky_blocked
        gnd = gnd - ov.ground_blocked
    g = PointGeometry(
        fs.name, (float(normal[0]) + 0.0, float(normal[1]) + 0.0, float(normal[2]) + 0.0), fs.area_m2, fs.points, svf, lit, beam, cos_t,
        miss_sky, miss_sun, weights_m2=fs.weights_m2, ground_view=gnd,
    )
    return g, lit_dsm

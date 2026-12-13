"""Yıllık doğrudan ışınım dozu: kutunun her yüzü için gölgeli birikim (M5).

Bir yüzün yıllık dozu (kWh/m²), saatlik yüz ışınımının (W/m², K-015 saat
ortası tek an) güneşli kesirle çarpılıp 1 saatlik adımla toplanmasıdır:

    D = Σ_t E_t · f_t · Δt / 1000,   Δt = 1 h

- E_t: gölgesiz doğrudan yüz ışınımı, DNI · max(cos θ, 0) (`irradiance.py`).
- f_t: yüz üzerindeki örnek noktalarından güneş alanların oranı, [0, 1]
  (`shadow.point_sunlit`, tam piksel geçişli nokta ışını; K-016, K-022).
  Kısmi gölge bu kesirle temsil edilir.

Yalnızca doğrudan bileşen (K-004): sonuç "toplam ışınım" değildir.

Örnekleme (ayrıklaştırma):
- Yüz, kenar uzunluğu `spacing_m` olan hücrelere bölünür; örnek noktası
  hücre merkezidir (yüzey üzerinde, dışa ofset yok). Yüz noktası piksel
  sınırına denk gelirse DDA ışının girdiği (kutunun dışındaki) pikseli
  kullanır. `spacing_m=None` → yüz merkezinde tek nokta.
- Hücreler eşit alanlı olduğundan f_t nokta ortalamasıdır.

Geometri (K-010): kutu 2,0 × 1,0 × 1,5 m; uzun kenar doğu-batı (güney ve
kuzey yüzleri 2,0 × 1,5 m, doğu ve batı 1,0 × 1,5 m, üst 2,0 × 1,0 m).
Kutu DSM'de yoktur; zemine (kutu merkezindeki DTM) düz oturur. Kutu
dışbükey olduğu için kendi kendini gölgelemez: cos θ > 0 olan bir yüzden
Güneş'e atılan ışın kutunun dışına doğru gider.

Eksik veri: DNI NaN ise o saat NaN kalır; yıllık toplam NaN'sız saatler
üzerinden alınır ve eksik saat sayısı ayrıca döner (0'a çevrilmez).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from pantarhei.irradiance import BOX_FACES, Face, beam_on_surface_w_m2
from pantarhei.loaders.ahn import Raster
from pantarhei.shadow import point_sunlit, point_sunlit_step

# 1 kWh = 3,6 MJ (malzeme yaşlandırma literatürü dozu çoğunlukla MJ/m² verir).
MJ_PER_KWH = 3.6
HOURS_PER_STEP = 1.0  # TMY saatlik


@dataclass(frozen=True)
class Box:
    length_ew_m: float = 2.0  # doğu-batı kenarı (x)
    width_ns_m: float = 1.0  # kuzey-güney kenarı (y)
    height_m: float = 1.5

    def face_size_m(self, face: Face) -> tuple[float, float]:
        """(yatay kenar, ikinci kenar) uzunlukları; üst/alt için (doğu-batı, kuzey-güney)."""
        n = face.normal_enu
        if n[2] != 0.0:
            return self.length_ew_m, self.width_ns_m
        if n[1] != 0.0:  # güney/kuzey: doğu-batı boyunca uzanır
            return self.length_ew_m, self.height_m
        return self.width_ns_m, self.height_m  # doğu/batı

    def face_area_m2(self, face: Face) -> float:
        a, b = self.face_size_m(face)
        return a * b


BOX = Box()


def _cell_centers(length_m: float, spacing_m: float | None) -> np.ndarray:
    """[-L/2, L/2] aralığını eşit hücrelere bölüp merkezlerini verir (merkezden ölçülü)."""
    if spacing_m is None:
        return np.array([0.0])
    if spacing_m <= 0:
        raise ValueError("spacing_m pozitif olmalı")
    n = max(1, int(round(length_m / spacing_m)))
    edges = np.linspace(-length_m / 2, length_m / 2, n + 1)
    return 0.5 * (edges[:-1] + edges[1:])


def face_sample_points(
    face: Face, x: float, y: float, ground_z: float, box: Box = BOX, spacing_m: float | None = 0.25
) -> np.ndarray:
    """Yüz üzerindeki örnek noktaları, (n, 3) RD metre / NAP metre.

    (x, y) kutunun taban merkezi, `ground_z` zemin yüksekliği (NAP m).
    """
    nx, ny, nz = face.normal_enu
    a, b = box.face_size_m(face)
    u = _cell_centers(a, spacing_m)
    v = _cell_centers(b, spacing_m)
    uu, vv = np.meshgrid(u, v, indexing="ij")
    uu, vv = uu.ravel(), vv.ravel()
    if nz > 0:  # üst
        pts = np.column_stack([x + uu, y + vv, np.full(uu.shape, ground_z + box.height_m)])
    elif nz < 0:  # alt (zeminde; doğrudan ışınım hep 0)
        pts = np.column_stack([x + uu, y + vv, np.full(uu.shape, ground_z)])
    elif ny != 0.0:  # güney/kuzey
        pts = np.column_stack(
            [x + uu, np.full(uu.shape, y + ny * box.width_ns_m / 2), ground_z + box.height_m / 2 + vv]
        )
    else:  # doğu/batı
        pts = np.column_stack(
            [np.full(uu.shape, x + nx * box.length_ew_m / 2), y + uu, ground_z + box.height_m / 2 + vv]
        )
    return pts


@dataclass(frozen=True)
class FaceDose:
    face: str
    area_m2: float
    n_points: int
    unshaded_kwh_m2: float  # gölgesiz yıllık doğrudan doz
    shaded_kwh_m2: float  # gölgeli yıllık doğrudan doz
    beam_hours: int  # E > 0 olan saat
    sunlit_fraction: np.ndarray  # (saat,) f_t; E ≤ 0 veya NaN saatlerde NaN
    point_sunlit_hours: np.ndarray  # (n_points,) her noktanın güneşli saat sayısı (E > 0 saatlerinde)
    missing_dni_hours: int
    missing_dsm_samples: int


def face_dose(
    dsm: Raster,
    face: Face,
    x: float,
    y: float,
    ground_z: float,
    dni_w_m2: np.ndarray,
    elevation_deg: np.ndarray,
    azimuth_deg: np.ndarray,
    box: Box = BOX,
    spacing_m: float | None = 0.25,
    step_m: float | None = None,
) -> FaceDose:
    """Bir yüzün yıllık gölgesiz ve gölgeli doğrudan dozu (kWh/m²).

    `elevation_deg` görünür yükseklik olmalıdır (K-017). Işın yalnızca
    E > 0 olan saatlerde atılır (gece ve sırtı dönük saatler maliyetsiz).
    `step_m=None` üretim çekirdeğidir (DDA, K-022); sayı verilirse sabit
    adımlı karşılaştırma çekirdeği kullanılır (yakınsama raporu için).
    """
    pts = face_sample_points(face, x, y, ground_z, box, spacing_m)
    return dose_from_points(
        dsm, face.key, face.normal_enu, box.face_area_m2(face), pts, dni_w_m2, elevation_deg, azimuth_deg, step_m
    )


def dose_from_points(
    dsm: Raster,
    face_key: str,
    normal_enu,
    area_m2: float,
    pts: np.ndarray,
    dni_w_m2: np.ndarray,
    elevation_deg: np.ndarray,
    azimuth_deg: np.ndarray,
    step_m: float | None = None,
) -> FaceDose:
    """Verilen örnek noktaları ve dış normalle bir yüzün yıllık dozu (kWh/m²).

    `face_dose` ve döndürülmüş kutu (`placement`, M7) aynı hesabı kullanır.
    """
    dni = np.asarray(dni_w_m2, dtype=float)
    h = np.asarray(elevation_deg, dtype=float)
    az = np.asarray(azimuth_deg, dtype=float)
    e = beam_on_surface_w_m2(dni, normal_enu, h, az)
    missing = np.isnan(e)
    beam = ~missing & (e > 0.0)

    lit = np.zeros((len(pts), int(beam.sum())), dtype=bool)
    missing_dsm = 0
    if beam.any():
        for i, (px, py, pz) in enumerate(pts):
            if step_m is None:
                res = point_sunlit(dsm, px, py, pz, h[beam], az[beam])
            else:
                res = point_sunlit_step(dsm, px, py, pz, h[beam], az[beam], step_m=step_m)
            lit[i] = res.sunlit
            missing_dsm += res.missing_samples

    frac = np.full(e.shape, np.nan)
    frac[beam] = lit.mean(axis=0) if beam.any() else frac[beam]
    shaded = np.where(beam, e * np.nan_to_num(frac), 0.0)  # E ≤ 0 saatleri katkı 0
    shaded[missing] = np.nan
    to_kwh = HOURS_PER_STEP / 1000.0
    return FaceDose(
        face=face_key,
        area_m2=area_m2,
        n_points=len(pts),
        unshaded_kwh_m2=float(np.nansum(e) * to_kwh),
        shaded_kwh_m2=float(np.nansum(shaded) * to_kwh),
        beam_hours=int(beam.sum()),
        sunlit_fraction=frac,
        point_sunlit_hours=lit.sum(axis=1),
        missing_dni_hours=int(missing.sum()),
        missing_dsm_samples=missing_dsm,
    )


def box_dose(
    dsm: Raster,
    x: float,
    y: float,
    ground_z: float,
    dni_w_m2: np.ndarray,
    elevation_deg: np.ndarray,
    azimuth_deg: np.ndarray,
    box: Box = BOX,
    spacing_m: float | None = 0.25,
    step_m: float | None = None,
    faces: tuple[Face, ...] = BOX_FACES,
) -> dict[str, FaceDose]:
    """Kutunun bütün yüzleri için `face_dose`."""
    return {
        f.key: face_dose(dsm, f, x, y, ground_z, dni_w_m2, elevation_deg, azimuth_deg, box, spacing_m, step_m)
        for f in faces
    }


def absorbed_kwh_m2(incident_kwh_m2: float, absorptance: float | None) -> float | None:
    """Soğurulan doz = α · gelen doz. α yoksa None ("hesaplanamadı", K-002)."""
    if absorptance is None:
        return None
    if not 0.0 <= absorptance <= 1.0:
        raise ValueError("Soğurma katsayısı [0, 1] aralığında olmalı")
    return absorptance * incident_kwh_m2


def cumulative_kwh_m2(annual_kwh_m2: float, years: float) -> float:
    """N yıllık doz = N · yıllık (K-019): TMY tek tipik yıldır, yıllar arası
    oynama ve iklim eğilimi modellenmez; sonuç "tipik yıl × N" diye etiketlenir."""
    if years < 0:
        raise ValueError("years negatif olamaz")
    return annual_kwh_m2 * years

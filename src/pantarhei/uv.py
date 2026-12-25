"""UV-A (315–400 nm) ışınımı: global pay + doğrudan/difüz ayrımı (M8, K-024 3B).

PVGIS'te UV yok; iki kaynaklı birleşik model:

1. Yatay global UV-A: UV_g = f_UV · GHI, f_UV = a0 · kt^a1 · m^a2
   (Laguarda & Abal 2019, ISES SWC, F21 güç yasası, LES istasyonu,
   Uruguay: a0 = 0,054, a1 = −0,24, a2 = −0,20). kt = GHI / (I0·cos Z),
   m: Young (1994) bağıl hava kütlesi. Bulut arttıkça (kt düşük) pay artar.
   Model h > 7° verisiyle uydurulmuş; h < 7°'de h = 7°'deki m kullanılır,
   kt [0,05; 1,1] aralığına kırpılır (kırpılan saatler sayılır).
2. Ayrım: doğrudan UV yatay = c_b · DNI · sin h. c_b, açık saatlerde
   (kt > 0,65, h > 7°) UV-A difüz payı d_açık = 0,45 olacak biçimde (enerji
   ağırlıklı) TMY'den ayarlanır: Granada'da düşük aerosollü açık günlerde
   UV-A ortasında difüz pay ~%40–50 (Román ve ark. 2013, Tellus B 65,
   19578). Bant: d_açık 0,40 / 0,50. Difüz UV yatay = UV_g − doğrudan UV
   (negatifse 0'a kırpılır ve sayılır).
3. Yüze düşen UV: c_b · E_doğrudan,yüz + r_d · (E_cs + E_iso)_yüz
   + ρ_UV · UV_g · F_zemin, burada r_d = UV_d / DHI (saatlik difüz UV oranı;
   Hay–Davies bileşenlerine aynı oran uygulanır). ρ_UV = 0,015 (çim UV
   albedosu ~%1–2; Turner & Parisi 2018 derlemesi, Diffey ve ark. 1995).

Sınırlamalar: katsayılar başka iklimlerde ölçülmüş (Uruguay, İspanya);
geniş bant UV-A, PE etki spektrumu (~300–340 nm) ağırlıklandırılmaz; UV-B
ayrıca modellenmez. Sonuç göreceli karşılaştırma içindir (K-002).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

UVA_F21 = (0.054, -0.24, -0.20)  # Laguarda & Abal 2019, LES
MIN_ELEVATION_DEG = 7.0
KT_RANGE = (0.05, 1.1)
CLEAR_KT = 0.65
CLEAR_DIFFUSE_FRACTION = 0.45  # Román ve ark. 2013 (UV-A, açık gün, ~0,40–0,50)
GRASS_UV_ALBEDO = 0.015


def airmass_young1994(zenith_deg) -> np.ndarray:
    """Young (1994) bağıl hava kütlesi; Z gerçek (geometrik) tepe açısı, derece."""
    c = np.cos(np.radians(np.asarray(zenith_deg, dtype=float)))
    return (1.002432 * c**2 + 0.148386 * c + 0.0096467) / (c**3 + 0.149864 * c**2 + 0.0102963 * c + 0.000303978)


@dataclass(frozen=True)
class UVSplit:
    global_h_w_m2: np.ndarray  # yatay global UV-A
    beam_ratio: float  # c_b: doğrudan UV / doğrudan geniş bant
    diffuse_ratio: np.ndarray  # r_d: difüz UV / DHI (DHI = 0 → 0)
    fraction: np.ndarray  # f_UV = UV_g / GHI
    clipped_kt_hours: int
    negative_diffuse_hours: int
    clear_hours: int


def uva_split(
    ghi_w_m2,
    dhi_w_m2,
    dni_w_m2,
    elevation_deg,
    dni_extra_w_m2,
    clear_diffuse_fraction: float = CLEAR_DIFFUSE_FRACTION,
    coeffs: tuple[float, float, float] = UVA_F21,
) -> UVSplit:
    """Saatlik UV-A global ve doğrudan/difüz oranları.

    `elevation_deg`: motor (`exposure.Weather`) görünür yüksekliği verir
    (K-017). Hava kütlesi bağıntısı (Young 1994) geometrik tepe açısı ister;
    fark h ≥ 7°'de (model sınırı) kırılma kadardır (≤ 0,12°), hava
    kütlesinde ≤ %1,5 ve f_UV'de ≤ %0,3: ihmal edilir.
    """
    ghi = np.asarray(ghi_w_m2, dtype=float)
    dhi = np.asarray(dhi_w_m2, dtype=float)
    dni = np.asarray(dni_w_m2, dtype=float)
    h = np.asarray(elevation_deg, dtype=float)
    up = h > 0
    h_eval = np.maximum(h, MIN_ELEVATION_DEG)
    cos_z = np.sin(np.radians(h_eval))
    kt_raw = ghi / (np.asarray(dni_extra_w_m2, dtype=float) * cos_z)
    kt = np.clip(kt_raw, *KT_RANGE)
    clipped = int(np.sum(up & (ghi > 0) & ((kt_raw < KT_RANGE[0]) | (kt_raw > KT_RANGE[1]))))
    a0, a1, a2 = coeffs
    frac = a0 * kt**a1 * airmass_young1994(90.0 - h_eval) ** a2
    uv_g = np.where(up & (ghi > 0), frac * ghi, 0.0)

    beam_h = np.where(up, dni * np.sin(np.radians(np.maximum(h, 0.0))), 0.0)
    clear = up & (h > MIN_ELEVATION_DEG) & (kt_raw > CLEAR_KT) & (beam_h > 0)
    if not clear.any():
        raise ValueError("Açık saat yok; doğrudan UV oranı ayarlanamaz")
    c_b = float((1.0 - clear_diffuse_fraction) * uv_g[clear].sum() / beam_h[clear].sum())
    uv_d = uv_g - c_b * beam_h
    neg = int(np.sum(uv_d < -1e-9))
    uv_d = np.maximum(uv_d, 0.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        r_d = np.where(dhi > 0, uv_d / dhi, 0.0)
    return UVSplit(
        global_h_w_m2=uv_g,
        beam_ratio=c_b,
        diffuse_ratio=r_d,
        fraction=np.where(up & (ghi > 0), frac, np.nan),
        clipped_kt_hours=clipped,
        negative_diffuse_hours=neg,
        clear_hours=int(clear.sum()),
    )

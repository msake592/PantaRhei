"""Göreceli bozunma indeksi ve ıslaklık süresi (M8, K-024 5B).

İndeks (yüz noktası başına, yıllık):

    I = Σ_t UV_t^p · exp(−Ea/R · (1/T_t − 1/T_ref)) · Δt

- UV_t: yüze düşen UV-A, W/m² (`uv.py`); T_t yüzey sıcaklığı, K.
- Ea: Arrhenius etkinleşme enerjisi. Tek değer verilmez; HDPE için
  Fairbrother ve ark. (2019, Polym. Degrad. Stab. 165, 153–160, NIST
  SPHERE) özelliğe göre 30,2 (kopma uzaması) – 85,6 (karbonil) kJ/mol
  ölçmüştür; bu aralık taranır.
- p: karşılıklılık (Schwarzschild) üssü. p = 1 yalnızca doz önemli
  demektir. Aynı çalışmada özelliğe göre 0,54–1,2. p ∈ {0,7; 1} raporlanır;
  p < 1 düşük şiddeti (difüzü) göreli olarak daha etkili yapar.
- T_ref konumlar arası ORANDA sadeleşir; birimi (W/m²)^p·h olan indeks
  yalnızca göreceli kullanılır (K-002), mutlak ömür değildir.
- Gece ısıl oksidasyon (UV = 0) indekse girmez (PE'de oda sıcaklığında
  ihmal edilebilir kabul).

Duyarlılık: d ln k / dT = Ea / (R·T²); Ea = 50 kJ/mol, 40 °C'de ~%6/K.
Yüzey sıcaklığı hatası indekse büyütülerek taşınır.

Islaklık süresi (yan yana, çarpılmaz):
- Yüzey TOW: T_yüzey ≤ T_çiy saatleri (yoğuşma). Konuma ve yüze göre
  değişir (gece ışınımla soğuma F_gök'e bağlı). Yağış PVGIS TMY'de yok:
  yağmurla ıslanma modellenmez.
- ISO 9223 TOW: RH > %80 ve T_hava > 0 °C saatleri (hava tabanlı,
  konumdan bağımsız referans).
"""
from __future__ import annotations

import numpy as np

R_J_MOLK = 8.314462618
T_REF_K = 298.15
KELVIN = 273.15
EA_RANGE_KJ_MOL = (30.2, 55.0, 85.6)  # Fairbrother ve ark. 2019 uçları + orta
P_VALUES = (0.7, 1.0)


def arrhenius_factor(temp_c, ea_kj_mol: float, t_ref_k: float = T_REF_K) -> np.ndarray:
    """exp(−Ea/R·(1/T − 1/T_ref)); T = T_ref'te 1."""
    t = np.asarray(temp_c, dtype=float) + KELVIN
    return np.exp(-ea_kj_mol * 1e3 / R_J_MOLK * (1.0 / t - 1.0 / t_ref_k))


def degradation_index(uv_w_m2, temp_c, ea_kj_mol: float, p: float = 1.0, axis: int = -1) -> np.ndarray:
    """Σ UV^p · Arrhenius (Δt = 1 h). NaN saatler atlanmaz: NaN döner (eksik veri görünür kalır)."""
    if p <= 0:
        raise ValueError("p pozitif olmalı")
    uv = np.maximum(np.asarray(uv_w_m2, dtype=float), 0.0)
    return np.sum(uv**p * arrhenius_factor(temp_c, ea_kj_mol), axis=axis)


def surface_tow_hours(surface_temp_c, dew_point_c, axis: int = -1) -> np.ndarray:
    """Yüzey sıcaklığı çiy noktasında ya da altında olan saat sayısı."""
    return np.sum(np.asarray(surface_temp_c) <= np.asarray(dew_point_c), axis=axis)


def iso9223_tow_hours(rel_humidity_pct, temp_air_c) -> int:
    """ISO 9223 ıslaklık süresi: RH > %80 ve T > 0 °C saatleri."""
    rh = np.asarray(rel_humidity_pct, dtype=float)
    t = np.asarray(temp_air_c, dtype=float)
    return int(np.sum((rh > 80.0) & (t > 0.0)))

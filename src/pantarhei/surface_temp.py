"""Yüzey sıcaklığı: saatlik kararlı enerji dengesi (M8, K-024 4A) ve
duyarlılık için örtük Euler'li toplu (lumped) model (4B).

Yüz noktası başına denge (W/m²), arka yüz yalıtılmış (adyabatik):

    α·E + ε·L_in = ε·σ·T⁴ + h_c·(T − T_hava)
    L_in = F_gök·L_gök + (1 − F_gök)·σ·T_hava⁴

- E: gelen kısa dalga (doğrudan + difüz + yansıyan, `diffuse.py`), α = 0,80
  (K-011).
- L_gök: PVGIS TMY'nin IR(h) sütunu (yatay düzleme gelen uzun dalga gök
  ışınımı); gök uzun dalgası izotropik kabul edilir, yüze F_gök ile düşer.
  Gökyüzü dışında kalan görüş (engeller ve zemin) hava sıcaklığında kara
  cisim kabul edilir (sınırlama: güneşli zemin gündüz daha sıcaktır).
- h_c = 4 + 4·v (W/m²K), v yüz yakınındaki rüzgâr (ISO 6946, Ek C). Rüzgâr
  10 m'den yüksekliğe log profille indirilir: v = v10·ln(z/z0)/ln(10/z0),
  z = kutu yüksekliği (1,5 m), z0 = 0,1 m (Wieringa "kabaca açık").
  Bağıntılar arası yayılım büyüktür (Mirsadeghi ve ark. 2013); h_c ±%30
  duyarlılığı raporlanır.
- ε = 0,92 ("polyethylene, black plastic", Engineering ToolBox yayılım
  tablosu; zayıf kaynak, 0,85–0,97 bandı raporlanır).

Sayısal: f(T) = εσT⁴ + h_c·T − (sabit) T > 0 için kesin artan ve dışbükey;
tek kök vardır ve Newton (doğrusallaştırılmış çözümden başlayarak) monoton
yakınsar. Sıcaklıklar içeride Kelvin, girdi/çıktı °C.

Kararlı kabulün sınaması: duvarın zaman sabiti τ = ρ·c·d / (h_c + 4εσT³).
5 mm PE (ρ = 950 kg/m³, c = 1900 J/kgK, varsayım) için h_toplam ≈ 15 W/m²K
iken τ ≈ 10 dk < 1 saat. Toplu model aynı dengeye C·dT/dt terimini ekler ve
örtük Euler'le çözülür (koşulsuz kararlı; açık Euler Δt > 2τ'da salınıp
patlar). Yalnızca duyarlılık için; duvar kalınlığı bilinmiyor.

Ampirik karşılaştırma modelleri (K-030, M10 sıcaklık bandı): enerji
dengesi Florida panelini ~27 °C fazla ısıttığı için (K-029) mutlak süreler
iki bağımsız, ölçümden uydurulmuş PV modül sıcaklık modeliyle de verilir.
İkisi de kısa dalga gelen ışınımla (E) doğrusal, gece T = T_hava (ışınımla
soğuma yok; gece UV = 0 olduğundan hasara etkisi yok):
- Faiman (2008, Prog. Photovolt. 16:307–315; IEC 61853-2):
  T = T_hava + E / (u0 + u1·v), u0 = 25 W/m²K, u1 = 6,84 W·s/m³K; v modül
  yüksekliğindeki rüzgâr (burada 1,5 m'ye indirilmiş yerel rüzgâr).
- Sandia SAPM (King ve ark. 2004, SAND2004-3535): T = E·exp(a + b·v10) +
  T_hava, açık raf cam/polimer: a = −3,56, b = −0,075 s/m; v10 10 m rüzgâr.
Katsayılar PV modülleri içindir (α ~0,9, elektrik üretimi düşülmüş); kutu
için yalnızca ölçek kontrolüdür, uydurma değildir. pvlib `faiman` ve
`sapm_module` ile birebir aynıdır (testler).

Çiy noktası: Magnus formülü, Alduchov ve Eskridge (1996) katsayıları
(b = 17,625, c = 243,04 °C).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

SIGMA = 5.670374419e-8  # Stefan–Boltzmann, W/m²K⁴
KELVIN = 273.15


@dataclass(frozen=True)
class ThermalParams:
    absorptance: float = 0.80  # güneş α (K-011)
    emissivity: float = 0.92  # uzun dalga ε
    hc_a_w_m2k: float = 4.0  # ISO 6946: h_c = a + b·v
    hc_b_w_s_m3k: float = 4.0
    hc_scale: float = 1.0  # duyarlılık çarpanı
    wind_ref_height_m: float = 10.0  # PVGIS WS10m
    wind_height_m: float = 1.5  # kutu yüksekliği
    roughness_m: float = 0.1


def local_wind_m_s(wind10_m_s, p: ThermalParams = ThermalParams()) -> np.ndarray:
    """10 m rüzgârı log profille yüz yüksekliğine indirir (nötr atmosfer)."""
    if not p.wind_height_m > p.roughness_m:
        raise ValueError("Yükseklik pürüzlülükten büyük olmalı")
    k = np.log(p.wind_height_m / p.roughness_m) / np.log(p.wind_ref_height_m / p.roughness_m)
    return np.asarray(wind10_m_s, dtype=float) * k


def convective_coefficient(wind10_m_s, p: ThermalParams = ThermalParams()) -> np.ndarray:
    """h_c (W/m²K), ISO 6946: a + b·v_yerel, duyarlılık çarpanıyla."""
    return p.hc_scale * (p.hc_a_w_m2k + p.hc_b_w_s_m3k * local_wind_m_s(wind10_m_s, p))


def incoming_longwave_w_m2(lw_sky_w_m2, temp_air_c, sky_view) -> np.ndarray:
    """Yüze gelen uzun dalga (W/m²): F_gök·L_gök + (1 − F_gök)·σ·T_hava⁴."""
    ta = np.asarray(temp_air_c, dtype=float) + KELVIN
    f = np.asarray(sky_view, dtype=float)
    return f * np.asarray(lw_sky_w_m2, dtype=float) + (1.0 - f) * SIGMA * ta**4


def _solve(rhs, linear, quart: float, t0, tol_k: float = 1e-6, max_iter: int = 50) -> np.ndarray:
    """quart·T⁴ + linear·T = rhs için Newton (Kelvin); vektörel, T0'dan başlar."""
    t = np.asarray(t0, dtype=float).copy()
    for _ in range(max_iter):
        f = quart * t**4 + linear * t - rhs
        step = f / (4.0 * quart * t**3 + linear)
        t = t - step
        if np.max(np.abs(step)) < tol_k:
            return t
    raise RuntimeError("Enerji dengesi Newton yakınsamadı")


def _absorbed_and_hc(shortwave_w_m2, lw_sky_w_m2, temp_air_c, wind10_m_s, sky_view, p: ThermalParams):
    ta = np.asarray(temp_air_c, dtype=float) + KELVIN
    hc = convective_coefficient(wind10_m_s, p)
    q_in = p.absorptance * np.asarray(shortwave_w_m2, dtype=float) + p.emissivity * incoming_longwave_w_m2(
        lw_sky_w_m2, temp_air_c, sky_view
    )
    return np.broadcast_arrays(q_in, hc, ta)


def steady_surface_temp_c(
    shortwave_w_m2, lw_sky_w_m2, temp_air_c, wind10_m_s, sky_view, p: ThermalParams = ThermalParams()
) -> np.ndarray:
    """Kararlı yüzey sıcaklığı (°C). Girdiler yayılabilir (ör. noktalar × saatler); NaN girdi NaN verir."""
    q_in, hc, ta = _absorbed_and_hc(shortwave_w_m2, lw_sky_w_m2, temp_air_c, wind10_m_s, sky_view, p)
    quart = p.emissivity * SIGMA
    nan = ~(np.isfinite(q_in) & np.isfinite(hc) & np.isfinite(ta))
    q_in, hc, ta = (np.where(nan, d, v) for v, d in ((q_in, 400.0), (hc, 10.0), (ta, 290.0)))
    # Başlangıç: hava sıcaklığında doğrusallaştırılmış çözüm (Newton buradan monoton yakınsar).
    t0 = ta + (q_in - quart * ta**4) / (hc + 4.0 * quart * ta**3)
    t = _solve(q_in + hc * ta, hc, quart, np.maximum(t0, 150.0))
    return np.where(nan, np.nan, t - KELVIN)


@dataclass(frozen=True)
class WallParams:
    density_kg_m3: float = 950.0  # PE, varsayım (duyarlılık)
    heat_capacity_j_kgk: float = 1900.0
    thickness_m: float = 0.005

    @property
    def areal_capacity_j_m2k(self) -> float:
        return self.density_kg_m3 * self.heat_capacity_j_kgk * self.thickness_m


def lumped_surface_temp_c(
    shortwave_w_m2,
    lw_sky_w_m2,
    temp_air_c,
    wind10_m_s,
    sky_view,
    wall: WallParams = WallParams(),
    p: ThermalParams = ThermalParams(),
    dt_s: float = 3600.0,
) -> np.ndarray:
    """Toplu model, örtük Euler; zaman son eksen (..., saat). Başlangıç = ilk saatin kararlı çözümü.

    C·(T_n − T_{n−1})/Δt = α·E_n + ε·L_in,n − εσT_n⁴ − h_c,n·(T_n − T_hava,n)
    Her adımda T_n Newton ile çözülür (f' = C/Δt + 4εσT³ + h_c > 0, tek kök).
    NaN girdi desteklenmez (zaman zinciri bozulur); çağıran önceden denetler.
    """
    q_in, hc_all, ta = _absorbed_and_hc(shortwave_w_m2, lw_sky_w_m2, temp_air_c, wind10_m_s, sky_view, p)
    if not (np.isfinite(q_in).all() and np.isfinite(hc_all).all() and np.isfinite(ta).all()):
        raise ValueError("Toplu model NaN girdi kabul etmez")
    quart = p.emissivity * SIGMA
    c_dt = wall.areal_capacity_j_m2k / dt_s
    q0, h0, t0 = q_in[..., 0], hc_all[..., 0], ta[..., 0]
    t_prev = _solve(q0 + h0 * t0, h0, quart, np.maximum(t0 + (q0 - quart * t0**4) / (h0 + 4 * quart * t0**3), 150.0))
    out = np.empty(q_in.shape)
    for n in range(q_in.shape[-1]):
        hc = hc_all[..., n]
        t_prev = _solve(q_in[..., n] + hc * ta[..., n] + c_dt * t_prev, hc + c_dt, quart, t_prev)
        out[..., n] = t_prev
    return out - KELVIN


def time_constant_s(wind10_m_s, temp_c, wall: WallParams = WallParams(), p: ThermalParams = ThermalParams()) -> np.ndarray:
    """τ = C / (h_c + 4εσT³), saniye."""
    t = np.asarray(temp_c, dtype=float) + KELVIN
    return wall.areal_capacity_j_m2k / (convective_coefficient(wind10_m_s, p) + 4 * p.emissivity * SIGMA * t**3)


FAIMAN_U0_W_M2K = 25.0
FAIMAN_U1_W_S_M3K = 6.84
SAPM_OPEN_RACK_POLYMER = (-3.56, -0.075)  # (a, b [s/m]), King ve ark. 2004


def faiman_temp_c(
    shortwave_w_m2, temp_air_c, wind10_m_s, p: ThermalParams = ThermalParams(),
    u0: float = FAIMAN_U0_W_M2K, u1: float = FAIMAN_U1_W_S_M3K,
) -> np.ndarray:
    """Faiman modül sıcaklığı (°C); rüzgâr 10 m'den yüz yüksekliğine indirilir (`local_wind_m_s`)."""
    v = local_wind_m_s(wind10_m_s, p)
    return np.asarray(temp_air_c, dtype=float) + np.asarray(shortwave_w_m2, dtype=float) / (u0 + u1 * v)


def sapm_temp_c(shortwave_w_m2, temp_air_c, wind10_m_s, ab: tuple[float, float] = SAPM_OPEN_RACK_POLYMER) -> np.ndarray:
    """Sandia (SAPM) modül arka yüz sıcaklığı (°C); rüzgâr 10 m'de."""
    a, b = ab
    e = np.asarray(shortwave_w_m2, dtype=float)
    return e * np.exp(a + b * np.asarray(wind10_m_s, dtype=float)) + np.asarray(temp_air_c, dtype=float)


def dew_point_c(temp_air_c, rel_humidity_pct) -> np.ndarray:
    """Çiy noktası (°C), Magnus; Alduchov & Eskridge (1996). RH ≤ 0 → NaN."""
    t = np.asarray(temp_air_c, dtype=float)
    rh = np.asarray(rel_humidity_pct, dtype=float)
    b, c = 17.625, 243.04
    with np.errstate(divide="ignore", invalid="ignore"):
        g = np.log(rh / 100.0) + b * t / (c + t)
        td = c * g / (b - g)
    return np.where(rh > 0, td, np.nan)

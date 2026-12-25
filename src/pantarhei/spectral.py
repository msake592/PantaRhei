"""UV bant dönüşümü: saatlik SPECTRL2 (pvlib) bant oranları (M10).

Bizim UV modeli (`uv.py`) 315–400 nm UV-A verir. Fairbrother ve ark.
(2019) dozları 295–400 nm (laboratuvar) ve 295–385 nm (Florida
radyometresi) bantlarındadır. Her saat için açık gök SPECTRL2 spektrumundan
(Bird & Riordan 1986; pvlib `spectrum.spectrl2`) bant oranı hesaplanır:

    r_hedef(t) = ∫_hedef E(λ, t) dλ / ∫_315^400 E(λ, t) dλ

Doğrudan ve difüz bileşen ayrı oranla çevrilir (difüz, Rayleigh saçılması
yüzünden kısa dalgaya daha zengindir); yerden yansıyan UV difüz oranıyla.

Sayısal notlar:
- SPECTRL2 ızgarası 300 nm'de başlar (300, 305, …, 350, 360, …). 295–300 nm
  yer seviyesinde ihmal edilebilir (ozon soğurması); "295–400" bandı burada
  300–400 nm olarak hesaplanır. Bant uçları ızgara noktası değilse (385 nm)
  spektrum doğrusal ara değerlenir; integral yamuk kuralıyla.
- Güneş ufkun altında ya da çok alçakken (görünür tepe açısı > 88°) oran
  88°'deki değerle alınır; bu saatlerde UV zaten ~0.
- Varsayım (ROADMAP M10): açık gök oranı bulutlu saatlerde de geçerli.
  Bulut UV'yi spektral olarak az seçici zayıflatır; bu bir sınırlamadır.
- Atmosfer girdileri: basınç (Pa; veri ya da yükseklikten), yağışa
  dönüşebilir su (Gueymard 1994, T ve RH'den), ozon ve aerosol optik
  kalınlığı sabit (pvlib örnek değerleri; ozon 0,31 atm-cm, AOD500 0,1);
  ikisi de bant oranına duyarlı, duyarlılık raporlanır.

Birimler: dalga boyu nm, ışınım W/m², açılar derece.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

UVA_BAND_NM = (315.0, 400.0)  # `uv.py` bandı
OZONE_ATM_CM = 0.31
AOD500 = 0.1
MAX_ZENITH_DEG = 88.0


def band_integral(wavelength_nm, spectrum, lo_nm: float, hi_nm: float) -> np.ndarray:
    """∫_lo^hi E dλ (yamuk), E (λ, ...) W/m²/nm; uçlar doğrusal ara değerli. Eksen 0 dalga boyu."""
    wl = np.asarray(wavelength_nm, dtype=float)
    s = np.asarray(spectrum, dtype=float)
    if not (wl[0] <= lo_nm < hi_nm <= wl[-1]):
        raise ValueError(f"bant [{lo_nm}, {hi_nm}] ızgara [{wl[0]}, {wl[-1]}] dışında")
    inner = (wl > lo_nm) & (wl < hi_nm)

    def at(x: float) -> np.ndarray:
        j = int(np.searchsorted(wl, x))
        if wl[j] == x:
            return s[j]
        w = (x - wl[j - 1]) / (wl[j] - wl[j - 1])
        return (1 - w) * s[j - 1] + w * s[j]

    x = np.concatenate([[lo_nm], wl[inner], [hi_nm]])
    y = np.concatenate([at(lo_nm)[None], s[inner], at(hi_nm)[None]], axis=0)
    dx = np.diff(x).reshape((-1,) + (1,) * (y.ndim - 1))
    return np.sum(0.5 * (y[1:] + y[:-1]) * dx, axis=0)


@dataclass(frozen=True)
class BandRatios:
    """Saatlik oranlar (H,): hedef bant / 315–400 nm, doğrudan ve difüz için ayrı."""

    band_nm: tuple[float, float]
    beam: np.ndarray
    diffuse: np.ndarray


def spectrl2_band_ratios(
    times_utc: pd.DatetimeIndex,
    apparent_elevation_deg,
    pressure_pa,
    temp_air_c,
    rel_humidity_pct,
    bands_nm: tuple[tuple[float, float], ...],
    ozone_atm_cm: float = OZONE_ATM_CM,
    aod500: float = AOD500,
) -> dict[tuple[float, float], BandRatios]:
    """Her hedef bant için saatlik doğrudan/difüz oranı (yatay düzlemde, açık gök)."""
    import pvlib

    z = np.clip(90.0 - np.asarray(apparent_elevation_deg, dtype=float), 0.0, MAX_ZENITH_DEG)
    am = pvlib.atmosphere.get_relative_airmass(z, model="kasten1966")
    pw = pvlib.atmosphere.gueymard94_pw(np.asarray(temp_air_c, dtype=float), np.asarray(rel_humidity_pct, dtype=float))
    out = pvlib.spectrum.spectrl2(
        apparent_zenith=z,
        aoi=z,
        surface_tilt=0.0,
        ground_albedo=0.0,
        surface_pressure=np.asarray(pressure_pa, dtype=float),
        relative_airmass=am,
        precipitable_water=pw,
        ozone=ozone_atm_cm,
        aerosol_turbidity_500nm=aod500,
        dayofyear=np.asarray(pd.DatetimeIndex(times_utc).dayofyear),
    )
    wl = np.asarray(out["wavelength"], dtype=float)
    beam = np.asarray(out["poa_direct"]) / 1000.0  # W/m²/µm → W/m²/nm
    diff = np.asarray(out["poa_sky_diffuse"]) / 1000.0
    lo, hi = UVA_BAND_NM
    ref_b = band_integral(wl, beam, lo, hi)
    ref_d = band_integral(wl, diff, lo, hi)
    res = {}
    for band in bands_nm:
        b_lo = max(band[0], wl[0])  # 295 → 300 nm (ızgara başı; 295–300 ihmal)
        with np.errstate(divide="ignore", invalid="ignore"):
            rb = band_integral(wl, beam, b_lo, band[1]) / ref_b
            rd = band_integral(wl, diff, b_lo, band[1]) / ref_d
        key = (float(band[0]), float(band[1]))
        res[key] = BandRatios(key, np.where(np.isfinite(rb), rb, 1.0), np.where(np.isfinite(rd), rd, 1.0))
    return res


def convert_band(uv_beam_w_m2, uv_diffuse_w_m2, ratios: BandRatios) -> np.ndarray:
    """315–400 nm doğrudan + difüz UV'yi hedef banda çevirir; son eksen saat."""
    return np.asarray(uv_beam_w_m2) * ratios.beam + np.asarray(uv_diffuse_w_m2) * ratios.diffuse

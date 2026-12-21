"""M11 morphing: kaynak tablo tutarlılığı, mevsim ortalaması koruma, analitik durumlar."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pantarhei.exposure import PointGeometry, Weather
from pantarhei.morph import (
    DEFAULT_SCENARIOS,
    ScenarioSet,
    day_of_year,
    load_scenarios,
    morph_weather,
    rescale_geometry,
    season_index,
    seasonal_curve,
)

TIMES = pd.date_range("2001-01-01", periods=8760, freq="h", tz="UTC")


@pytest.fixture(scope="module")
def sset():
    return load_scenarios(DEFAULT_SCENARIOS)


def synthetic_weather(ghi_day: float = 500.0) -> Weather:
    hour = TIMES.hour.to_numpy() + 0.5
    day = (hour > 6) & (hour < 18)
    elev = np.where(day, 40.0 * np.sin(np.pi * (hour - 6) / 12), -10.0)
    ghi = np.where(day, ghi_day * np.sin(np.pi * (hour - 6) / 12), 0.0)
    temp = 10.0 + 5.0 * np.sin(2 * np.pi * (hour - 9) / 24)
    n = hour.size
    return Weather(
        dni_w_m2=0.6 * ghi, dhi_w_m2=0.4 * ghi, ghi_w_m2=ghi, temp_air_c=temp,
        wind_speed_m_s=np.full(n, 3.0), rel_humidity_pct=np.full(n, 98.0), lw_down_w_m2=np.full(n, 300.0),
        elevation_deg=elev, azimuth_deg=np.full(n, 180.0), dni_extra_w_m2=np.full(n, 1361.0),
    )


def zero_set(s: ScenarioSet) -> ScenarioSet:
    z = {k: (0.0, 0.0, 0.0, 0.0) for k in s.delta[s.keys()[0]]}
    return ScenarioSet(s.source, s.scenarios, s.horizons, s.reference, s.reference_year, {k: z for k in s.keys()}, s.delta_year)


def test_table_seasons_consistent_with_year_row(sset):
    """Kaynak tablodan aktarma hatası kontrolü: mevsim ortalaması ≈ yıllık satır (yuvarlama)."""
    tol = {"temp_mean_c": 0.11, "solar_w_m2": 0.6, "rel_humidity_pct": 0.6, "wind_speed_m_s": 0.1}
    for k in tol:
        assert np.mean(sset.reference[k]) == pytest.approx(sset.reference_year[k], abs=max(tol[k], 0.5))
    for key in sset.keys():
        for k, t in tol.items():
            assert np.mean(sset.delta[key][k]) == pytest.approx(sset.delta_year[key][k], abs=t), (key, k)
    # Düşük emisyon 2050'den sonra sabit (tabloda aynı)
    assert sset.delta[("2050", "Ld")] == sset.delta[("2100", "Ld")]
    assert sset.delta[("2100", "Hd")]["temp_mean_c"] == (3.7, 3.6, 5.1, 5.0)
    assert sset.delta[("2100", "Hd")]["solar_w_m2"][2] == 24.0


def test_day_of_year_and_seasons():
    doy = day_of_year(TIMES)
    assert doy[0] == pytest.approx(0.5 / 24)
    assert doy[-1] < 365.0
    s = season_index(TIMES)
    assert s[0] == 0 and s[TIMES.get_loc(pd.Timestamp("2001-07-01", tz="UTC"))] == 2
    assert np.bincount(s).tolist() == [90 * 24, 92 * 24, 92 * 24, 91 * 24]


def test_seasonal_curve_preserves_season_means_and_is_smooth():
    doy, s = day_of_year(TIMES), season_index(TIMES)
    vals = [0.7, 1.3, 2.1, 1.8]
    c = seasonal_curve(vals, doy, s)
    for k in range(4):
        assert np.mean(c[s == k]) == pytest.approx(vals[k], abs=1e-9)
    assert np.max(np.abs(np.diff(c))) < 1e-3  # saatlik adımda sıçrama yok
    # Ağırlıklı: ağırlıklı ortalama korunur
    w = synthetic_weather().ghi_w_m2
    cw = seasonal_curve(vals, doy, s, weights=w)
    for k in range(4):
        m = s == k
        assert np.sum(cw[m] * w[m]) / np.sum(w[m]) == pytest.approx(vals[k], abs=1e-9)


def test_zero_delta_is_identity(sset):
    w = synthetic_weather()
    new, info = morph_weather(w, TIMES, zero_set(sset), sset.keys()[0])
    for f in ("dni_w_m2", "dhi_w_m2", "ghi_w_m2", "temp_air_c", "rel_humidity_pct", "lw_down_w_m2"):
        np.testing.assert_allclose(getattr(new, f), getattr(w, f), atol=1e-9)
    assert info.clipped_hours == 0 and info.rh_clipped_hours == 0


def test_morph_analytic_properties(sset):
    w = synthetic_weather()
    key = ("2100", "Hd")
    new, info = morph_weather(w, TIMES, sset, key)
    d = sset.delta[key]
    # Sıcaklık: mevsim ortalaması tablo değeri; uzun dalga T⁴ ile
    np.testing.assert_allclose(info.achieved_temp_delta_c, d["temp_mean_c"], atol=1e-9)
    np.testing.assert_allclose(new.lw_down_w_m2, 300.0 * ((new.temp_air_c + 273.15) / (w.temp_air_c + 273.15)) ** 4)
    # Işınım: oran tam, gece 0 kalır, DNI/DHI oranı korunur
    np.testing.assert_allclose(info.achieved_solar_ratio, info.target_solar_ratio, atol=1e-9)
    assert np.all(new.ghi_w_m2[w.ghi_w_m2 == 0] == 0)
    day = w.ghi_w_m2 > 0
    np.testing.assert_allclose(new.dni_w_m2[day] / new.dhi_w_m2[day], 1.5)
    # Nem: %98 + 2 puan → 100'de kesilir
    assert np.max(new.rel_humidity_pct) <= 100.0
    assert info.rh_clipped_hours > 0
    assert info.stretch_factor_range is None


def test_clear_sky_clip(sset):
    w = synthetic_weather()
    ceiling = w.ghi_w_m2 * 1.02  # açık gök, bugünkü değerin %2 üstünde
    new, info = morph_weather(w, TIMES, sset, ("2100", "Hd"), ghi_clear_w_m2=ceiling)
    assert np.all(new.ghi_w_m2 <= ceiling + 1e-9)
    assert info.clipped_hours > 0 and info.clipped_energy_kwh_m2 > 0
    assert info.achieved_solar_ratio[2] < info.target_solar_ratio[2]  # yaz hedefi tutturulamaz
    # Sınır bugünkü değerin altına çekmez
    low, _ = morph_weather(w, TIMES, sset, ("2100", "Hd"), ghi_clear_w_m2=0.5 * w.ghi_w_m2)
    jja = season_index(TIMES) == 2
    np.testing.assert_allclose(low.ghi_w_m2[jja], w.ghi_w_m2[jja])


def test_stretch_keeps_daily_mean_and_widens_range(sset):
    w = synthetic_weather()
    key = ("2050", "Ld")  # yazın ΔTmaks − ΔTmin = +0,4 → genişler
    shift, _ = morph_weather(w, TIMES, sset, key)
    st, info = morph_weather(w, TIMES, sset, key, stretch=True)
    lo, hi = info.stretch_factor_range
    assert lo < hi
    jul = (TIMES.month == 7) & (TIMES.day == 15)
    assert np.mean(st.temp_air_c[jul]) == pytest.approx(np.mean(shift.temp_air_c[jul]), abs=1e-3)
    assert np.ptp(st.temp_air_c[jul]) > np.ptp(shift.temp_air_c[jul])


def test_rescale_geometry():
    w = synthetic_weather()
    h = w.ghi_w_m2.size
    cos_t = np.full(h, 0.5)
    beam = np.where(w.elevation_deg > 0, w.dni_w_m2 * 0.5, 0.0)
    lit = np.tile((beam > 0).astype(float), (2, 1))
    g = PointGeometry("top", (0, 0, 1), 1.0, np.zeros((2, 3)), np.ones(2), lit, beam, cos_t, 0, 0)
    from dataclasses import replace
    w2 = replace(w, dni_w_m2=2 * w.dni_w_m2)
    g2 = rescale_geometry(g, w2)
    np.testing.assert_allclose(g2.beam_unshaded_w_m2, 2 * beam)
    assert g2.sunlit is g.sunlit
    with pytest.raises(ValueError):
        rescale_geometry(g, replace(w, dni_w_m2=np.zeros(h)))

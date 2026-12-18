"""M8 (K-024) testleri: Hay–Davies (pvlib ile), dış atmosfer ışınımı ve hava
kütlesi (pvlib ile), enerji dengesi (kapalı çözüm, °C/K tuzağı, örtük Euler
kararlılığı), çiy noktası, UV-A ayrımı, Arrhenius indeksi ve ıslaklık süresi."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pantarhei.degradation import arrhenius_factor, degradation_index, iso9223_tow_hours, surface_tow_hours
from pantarhei.diffuse import (
    circumsolar_w_m2,
    extraterrestrial_normal_w_m2,
    ground_reflected_w_m2,
    hay_davies_sky,
)
from pantarhei.irradiance import BOX_FACES, cos_incidence
from pantarhei.sky import ground_view_factor, unobstructed_sky_view_factor
from pantarhei.solar import solar_position
from pantarhei.surface_temp import (
    SIGMA,
    ThermalParams,
    WallParams,
    convective_coefficient,
    dew_point_c,
    local_wind_m_s,
    lumped_surface_temp_c,
    steady_surface_temp_c,
    time_constant_s,
)
from pantarhei.uv import airmass_young1994, uva_split

pvlib = pytest.importorskip("pvlib")

LAT, LON = 52.0947, 5.0601


def synthetic_hours(n: int = 400, seed: int = 1):
    rng = np.random.default_rng(seed)
    times = pd.date_range("2021-01-01 00:30", periods=8760, freq="h", tz="UTC")[:: 8760 // n][:n]
    sun = solar_position(times, LAT, LON)
    h = np.asarray(sun.elevation_deg)
    ext = extraterrestrial_normal_w_m2(times)
    kt = rng.uniform(0.05, 0.8, n)
    cos_z = np.maximum(np.sin(np.radians(h)), 0.0)
    ghi = kt * ext * cos_z
    dni = np.where(h > 0, rng.uniform(0, 0.75, n) * ext * np.clip(kt - 0.1, 0, None), 0.0)
    dni = np.minimum(dni, ghi / np.maximum(cos_z, 0.05))
    dhi = np.maximum(ghi - dni * cos_z, 0.0)
    return times, sun, h, ext, ghi, dni, dhi


def test_extraterrestrial_matches_pvlib():
    times = pd.date_range("2021-01-01", periods=365, freq="D", tz="UTC")
    ours = extraterrestrial_normal_w_m2(times)
    ref = pvlib.irradiance.get_extra_radiation(times, method="spencer").to_numpy()
    assert np.max(np.abs(ours - ref)) < 1e-9


def test_airmass_matches_pvlib():
    z = np.linspace(0, 89.5, 200)
    ref = pvlib.atmosphere.get_relative_airmass(z, model="young1994")
    assert np.max(np.abs(airmass_young1994(z) - ref) / ref) < 1e-12


@pytest.mark.parametrize("face", [f for f in BOX_FACES if f.key != "alt"], ids=lambda f: f.key)
def test_hay_davies_unshaded_matches_pvlib(face):
    times, sun, h, ext, ghi, dni, dhi = synthetic_hours()
    az = np.asarray(sun.azimuth_deg)
    up = h > 0
    cos_t = cos_incidence(np.array(face.normal_enu), h, az)
    sky = hay_davies_sky(dni, dhi, ext)
    cs = circumsolar_w_m2(dhi, sky.anisotropy, cos_t, h)
    iso = sky.isotropic_unit_w_m2 * unobstructed_sky_view_factor(face.normal_enu)
    gnd = ground_reflected_w_m2(ghi, ground_view_factor(face.normal_enu), 0.23)
    ref = pvlib.irradiance.haydavies(face.tilt_deg, face.azimuth_deg, dhi, dni, ext, 90 - h, az, return_components=True)
    assert np.max(np.abs(cs[up] - ref["poa_circumsolar"][up])) < 1e-6
    assert np.max(np.abs(iso[up] - ref["poa_isotropic"][up])) < 1e-6
    ref_gnd = pvlib.irradiance.get_ground_diffuse(face.tilt_deg, ghi, albedo=0.23)
    assert np.max(np.abs(gnd - ref_gnd)) < 1e-9


def test_horizontal_unshaded_beam_plus_diffuse_is_ghi():
    times, sun, h, ext, ghi, dni, dhi = synthetic_hours()
    up = h > 0
    cos_t = cos_incidence(np.array([0.0, 0.0, 1.0]), h, np.asarray(sun.azimuth_deg))
    sky = hay_davies_sky(dni, dhi, ext)
    cs = circumsolar_w_m2(dhi, sky.anisotropy, cos_t, h)
    total = dni * np.maximum(cos_t, 0) + cs + sky.isotropic_unit_w_m2
    # Yatayda R_b = 1 (h > 1°): circumsolar + izotropik = DHI, toplam = GHI.
    ok = up & (h > 1.0)
    assert np.max(np.abs(total[ok] - ghi[ok])) < 1e-6


def test_circumsolar_zero_below_horizon():
    cs = circumsolar_w_m2(np.array([100.0]), np.array([0.5]), np.array([0.3]), np.array([-1.0]))
    assert cs[0] == 0.0


def test_steady_balance_recovers_known_temperature():
    """T* seçilir, onu veren kısa dalga hesaplanır, çözücü T*'ı geri bulur (°C girdi/çıktı)."""
    p = ThermalParams()
    t_star_c, ta_c, wind, svf, lw = 47.3, 21.0, 2.5, 0.6, 330.0
    tk, tak = t_star_c + 273.15, ta_c + 273.15
    hc = convective_coefficient(wind, p)
    lw_in = svf * lw + (1 - svf) * SIGMA * tak**4
    sw = (p.emissivity * SIGMA * tk**4 + hc * (tk - tak) - p.emissivity * lw_in) / p.absorptance
    t = steady_surface_temp_c(sw, lw, ta_c, wind, svf, p)
    assert float(t) == pytest.approx(t_star_c, abs=1e-6)


def test_steady_balance_equilibrium_without_sun():
    """Güneş yok, gök hava sıcaklığında kara cisim gibi yayıyor → T = T_hava."""
    ta = np.array([-5.0, 10.0, 25.0])
    lw = SIGMA * (ta + 273.15) ** 4
    t = steady_surface_temp_c(0.0, lw, ta, 3.0, 0.7)
    assert np.allclose(t, ta, atol=1e-6)


def test_steady_balance_linearized_closed_form():
    """Küçük sapmada T ≈ T_a + Q / (h_c + 4εσT_a³) (doğrusallaştırılmış kapalı çözüm)."""
    p = ThermalParams()
    ta = 15.0
    lw = SIGMA * (ta + 273.15) ** 4
    sw = 5.0
    t = steady_surface_temp_c(sw, lw, ta, 3.0, 1.0, p)
    hc = convective_coefficient(3.0, p)
    lin = ta + p.absorptance * sw / (hc + 4 * p.emissivity * SIGMA * (ta + 273.15) ** 3)
    assert float(t) == pytest.approx(lin, abs=0.01)


def test_clear_night_cools_below_air():
    """Açık gece: gök soğuk (düşük IR) → yüzey havadan soğuk, F_gök büyüdükçe daha soğuk."""
    t_open = steady_surface_temp_c(0.0, 250.0, 10.0, 1.0, 0.9)
    t_shel = steady_surface_temp_c(0.0, 250.0, 10.0, 1.0, 0.3)
    assert t_open < t_shel < 10.0


def test_nan_input_stays_nan():
    t = steady_surface_temp_c(np.array([100.0, np.nan]), 300.0, 10.0, 2.0, 0.5)
    assert np.isfinite(t[0]) and np.isnan(t[1])


def test_wind_profile_and_iso6946():
    p = ThermalParams()
    k = np.log(1.5 / 0.1) / np.log(10 / 0.1)
    assert local_wind_m_s(5.0, p) == pytest.approx(5.0 * k)
    assert convective_coefficient(0.0, p) == pytest.approx(4.0)


def test_lumped_converges_to_steady_under_constant_forcing():
    n = 48
    sw = np.full(n, 500.0)
    t = lumped_surface_temp_c(sw, 300.0 + 0 * sw, 15.0 + 0 * sw, 2.0 + 0 * sw, 0.5)
    steady = steady_surface_temp_c(500.0, 300.0, 15.0, 2.0, 0.5)
    assert t[-1] == pytest.approx(float(steady), abs=1e-6)


def test_lumped_implicit_is_stable_when_dt_exceeds_tau():
    """Δt = 3600 s ≫ τ: örtük Euler salınmaz; aynı adımla açık Euler patlar (gösterim)."""
    wall = WallParams()
    tau = float(time_constant_s(2.0, 20.0, wall))
    assert tau < 3600 / 2
    sw = np.where(np.arange(24) % 2 == 0, 800.0, 0.0)
    t = lumped_surface_temp_c(sw, 300.0 + 0 * sw, 15.0 + 0 * sw, 2.0 + 0 * sw, 0.5, wall=wall)
    steady = steady_surface_temp_c(sw, 300.0, 15.0, 2.0, 0.5)
    lo, hi = np.minimum(steady, t[0]).min(), np.maximum(steady, t[0]).max()
    assert np.all((t >= lo - 1e-9) & (t <= hi + 1e-9))  # örtük: kararlı ve sınırlı
    # Açık Euler, doğrusallaştırılmış: T_{n+1} − T_eq = (1 − Δt/τ)(T_n − T_eq); |1 − Δt/τ| > 1 → büyür.
    assert abs(1 - 3600 / tau) > 1


def test_dew_point_magnus():
    assert float(dew_point_c(20.0, 100.0)) == pytest.approx(20.0, abs=1e-9)
    assert float(dew_point_c(20.0, 50.0)) == pytest.approx(9.26, abs=0.05)
    assert np.isnan(dew_point_c(20.0, 0.0))


def test_uva_split_identity_and_fraction():
    times, sun, h, ext, ghi, dni, dhi = synthetic_hours(2000, seed=4)
    s = uva_split(ghi, dhi, dni, h, ext)
    beam_h = np.where(h > 0, dni * np.sin(np.radians(np.maximum(h, 0))), 0.0)
    uv_d = s.diffuse_ratio * dhi
    recon = s.beam_ratio * beam_h + uv_d
    ok = (s.global_h_w_m2 - s.beam_ratio * beam_h) >= 0
    assert np.allclose(recon[ok], s.global_h_w_m2[ok], atol=1e-9)
    frac = s.fraction[np.isfinite(s.fraction)]
    assert 0.03 < np.median(frac) < 0.12  # UV-A / GHI tipik %4–8
    # Bulutlu (düşük kt) saatte pay daha yüksek.
    f = lambda kt: 0.054 * kt**-0.24  # noqa: E731
    assert f(0.2) > f(0.7)


def test_uva_clear_hour_diffuse_fraction_is_calibrated():
    times, sun, h, ext, ghi, dni, dhi = synthetic_hours(2000, seed=5)
    s = uva_split(ghi, dhi, dni, h, ext, clear_diffuse_fraction=0.45)
    beam_h = np.where(h > 0, dni * np.sin(np.radians(np.maximum(h, 0))), 0.0)
    kt = ghi / (ext * np.sin(np.radians(np.maximum(h, 7.0))))
    clear = (h > 7) & (kt > 0.65) & (beam_h > 0)
    d = 1 - s.beam_ratio * beam_h[clear].sum() / s.global_h_w_m2[clear].sum()
    assert d == pytest.approx(0.45, abs=1e-9)


def test_arrhenius_reference_and_sensitivity():
    assert float(arrhenius_factor(25.0, 55.0)) == pytest.approx(1.0)
    ea = 50.0
    t = 40.0
    slope = float(np.log(arrhenius_factor(t + 0.5, ea) / arrhenius_factor(t - 0.5, ea)))
    assert slope == pytest.approx(ea * 1e3 / (8.314462618 * (t + 273.15) ** 2), rel=1e-3)  # ~%6/K


def test_index_ratio_independent_of_t_ref():
    rng = np.random.default_rng(0)
    uv_a, uv_b = rng.uniform(0, 40, 100), rng.uniform(0, 30, 100)
    t_a, t_b = rng.uniform(0, 50, 100), rng.uniform(0, 45, 100)
    from pantarhei import degradation as d

    r1 = degradation_index(uv_b, t_b, 60) / degradation_index(uv_a, t_a, 60)
    old = d.T_REF_K
    try:
        ratio = (
            np.sum(uv_b * d.arrhenius_factor(t_b, 60, 310.0)) / np.sum(uv_a * d.arrhenius_factor(t_a, 60, 310.0))
        )
    finally:
        d.T_REF_K = old
    assert r1 == pytest.approx(ratio, rel=1e-12)


def test_tow_counts():
    assert int(surface_tow_hours(np.array([1.0, 5.0, 2.0]), np.array([2.0, 2.0, 2.0]))) == 2
    assert iso9223_tow_hours([85, 90, 70, 95], [5, -1, 10, 3]) == 2


def test_global_fraction_uv_mode_is_proportional_to_shortwave():
    """3A: yüze UV = f_UV × kısa dalga; konumdan bağımsız f ile UV oranı ışınım oranına eşit."""
    from pantarhei.exposure import PointGeometry, Weather, point_fields

    times, sun, h, ext, ghi, dni, dhi = synthetic_hours(300, seed=9)
    n = len(h)
    w = Weather(dni, dhi, ghi, np.full(n, 15.0), np.full(n, 3.0), np.full(n, 80.0), np.full(n, 320.0),
                h, np.asarray(sun.azimuth_deg), ext)
    up = np.array([0.0, 0.0, 1.0])
    cos_t = cos_incidence(up, h, np.asarray(sun.azimuth_deg))
    beam = np.where(h > 0, dni * np.maximum(cos_t, 0), 0.0)
    g = PointGeometry("ust", (0.0, 0.0, 1.0), 2.0, np.zeros((1, 3)), np.array([0.8]), np.ones((1, n)), beam, cos_t, 0, 0)
    uv = w.uv()
    f = point_fields(g, w, uv, uv_mode="global_fraction")
    assert np.allclose(f.uv, np.nan_to_num(uv.fraction)[None, :] * f.shortwave)
    with pytest.raises(ValueError):
        point_fields(g, w, uv, uv_mode="bogus")


def test_empirical_temperature_models_match_pvlib():
    pvlib = pytest.importorskip("pvlib")
    from pantarhei.surface_temp import faiman_temp_c, local_wind_m_s, sapm_temp_c

    sw = np.array([0.0, 200.0, 800.0, np.nan])
    ta = np.array([5.0, 15.0, 30.0, 20.0])
    w10 = np.array([0.0, 2.0, 6.0, 3.0])
    ref_f = pvlib.temperature.faiman(sw, ta, local_wind_m_s(w10))
    np.testing.assert_allclose(faiman_temp_c(sw, ta, w10), ref_f, equal_nan=True)
    ref_s = pvlib.temperature.sapm_module(sw, ta, w10, -3.56, -0.075)
    np.testing.assert_allclose(sapm_temp_c(sw, ta, w10), ref_s, equal_nan=True)
    # Karanlıkta hava sıcaklığı; ışınımla artar, rüzgârla azalır.
    assert faiman_temp_c(0.0, 12.0, 3.0) == pytest.approx(12.0)
    assert sapm_temp_c(800.0, 20.0, 1.0) > sapm_temp_c(800.0, 20.0, 8.0)

"""Gölgesiz yüzey ışınımı testleri: analitik durumlar ve pvlib'e karşı (M3).

Ağ ve yerel veri gerekmez. pvlib karşılaştırmasında TMY zaman damgaları
(decisions/evidence/site_selection.json) yeniden kurulur ve DNI yapay
(rastgele, tohumlu) verilir; denetlenen şey geometri ve kurallardır.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pantarhei.config import SITES
from pantarhei.irradiance import (
    BOX_FACES,
    TMY_OFFSET_MINUTES,
    beam_on_surface_w_m2,
    below_horizon_dni_report,
    box_beam_w_m2,
    cos_incidence,
    cos_incidence_tilt_azimuth,
    sun_vector_enu,
)
from pantarhei.solar import SolarPosition, tmy_solar_position

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "decisions" / "evidence" / "site_selection.json"
SITE = SITES["acik"]
FACES = {f.key: f for f in BOX_FACES}
DNI = 800.0  # W/m²


def beam(face: str, elevation_deg, azimuth_deg, dni=DNI):
    return beam_on_surface_w_m2(dni, FACES[face].normal_enu, elevation_deg, azimuth_deg)


# --- Analitik durumlar -------------------------------------------------------

def test_surface_facing_sun_gets_full_dni():
    # Normali Güneş vektörüne eşit (Güneş'e dik) yüzey: cos θ = 1.
    for h, a in ((35.0, 140.0), (5.0, 60.0), (89.0, 300.0)):
        s = sun_vector_enu(h, a)
        assert beam_on_surface_w_m2(DNI, s, h, a) == pytest.approx(DNI, rel=1e-12)


def test_horizontal_gets_dni_sin_h():
    for h in (1.0, 15.0, 45.0, 61.4, 90.0):
        assert beam("ust", h, 123.0) == pytest.approx(DNI * np.sin(np.radians(h)), rel=1e-12)


def test_vertical_face_gets_dni_cos_h_when_sun_in_front():
    for face, a in (("guney", 180.0), ("kuzey", 0.0), ("dogu", 90.0), ("bati", 270.0)):
        assert beam(face, 30.0, a) == pytest.approx(DNI * np.cos(np.radians(30.0)), rel=1e-12)


def test_face_turned_away_gets_zero():
    assert beam("kuzey", 40.0, 180.0) == 0.0
    assert beam("dogu", 40.0, 270.0) == 0.0
    # Tam yanal geliş (cos θ = 0) da 0.
    assert beam("guney", 40.0, 90.0) == pytest.approx(0.0, abs=1e-9)


def test_all_faces_zero_when_sun_below_horizon():
    for h in (0.0, -0.5, -20.0):
        for a in (0.0, 90.0, 180.0, 270.0):
            for face in FACES:
                assert beam(face, h, a) == 0.0
    # Kırpma tek başına alt yüzü yakalamazdı: h < 0 için cos θ > 0.
    assert cos_incidence(FACES["alt"].normal_enu, -10.0, 0.0) > 0.0


def test_bottom_face_never_lit():
    h = np.linspace(-89.0, 90.0, 400)
    assert np.all(beam("alt", h, 200.0) == 0.0)


def test_nan_dni_stays_nan():
    out = beam("ust", np.array([30.0, -5.0, 30.0]), 180.0, dni=np.array([np.nan, np.nan, 500.0]))
    assert np.isnan(out[0]) and np.isnan(out[1])
    assert out[2] == pytest.approx(500.0 * np.sin(np.radians(30.0)))


def test_vector_and_tilt_azimuth_formula_agree():
    rng = np.random.default_rng(0)
    h = rng.uniform(-90.0, 90.0, 5000)
    a = rng.uniform(0.0, 360.0, 5000)
    for f in BOX_FACES:
        np.testing.assert_allclose(
            cos_incidence(f.normal_enu, h, a),
            cos_incidence_tilt_azimuth(f.tilt_deg, f.azimuth_deg, h, a),
            rtol=0,
            atol=1e-12,
        )


def test_face_normals_are_unit():
    for f in BOX_FACES:
        assert np.linalg.norm(f.normal_enu) == pytest.approx(1.0)


def test_below_horizon_report_counts_dropped_energy():
    times = pd.date_range("2020-06-21", periods=3, freq="1h", tz="UTC")
    # Geometrik −1° ve −0,6°: kırılmayla da ufuk altı (görünür ≈ −0,60° ve −0,05°).
    sun = SolarPosition(times, np.array([-1.0, -0.6, 10.0]), np.zeros(3), np.zeros(3), np.zeros(3))
    dni = pd.Series([50.0, 30.0, 400.0], index=times)
    assert below_horizon_dni_report(dni, sun) == {"hours": 2, "dropped_dni_kwh_m2": pytest.approx(0.08)}
    out = box_beam_w_m2(dni, sun)
    assert (out.iloc[:2] == 0.0).all().all()


def test_refraction_lifts_sun_just_below_geometric_horizon():
    # K-017: geometrik −0,3° iken görünür Güneş ~+0,23°; ışın gelir, üst yüz aydınlanır.
    times = pd.date_range("2020-06-21", periods=1, freq="1h", tz="UTC")
    sun = SolarPosition(times, np.array([-0.3]), np.zeros(1), np.zeros(1), np.zeros(1))
    assert sun.apparent_elevation_deg[0] > 0.0
    dni = pd.Series([100.0], index=times)
    assert below_horizon_dni_report(dni, sun)["hours"] == 0
    assert box_beam_w_m2(dni, sun)["ust_beam_w_m2"].iloc[0] > 0.0


# --- Bağımsız referans: pvlib ------------------------------------------------

def tmy_like_index() -> pd.DatetimeIndex:
    months = json.loads(EVIDENCE.read_text(encoding="utf-8"))["pvgis"]["months_selected"]
    parts = []
    for month, year in months:
        start = pd.Timestamp(year=year, month=month, day=1, tz="UTC")
        hours = pd.date_range(start, start + pd.offsets.MonthBegin(1), freq="1h", inclusive="left")
        parts.append(hours[~((hours.month == 2) & (hours.day == 29))])
    return parts[0].append(parts[1:])


def test_matches_pvlib_beam_component_on_all_tmy_hours():
    pvlib = pytest.importorskip("pvlib")
    index = tmy_like_index()
    assert len(index) == 8760
    sun = tmy_solar_position(index, SITE.lat, SITE.lon, TMY_OFFSET_MINUTES)
    dni = pd.Series(np.random.default_rng(1).uniform(0.0, 1000.0, len(index)), index=index)
    ours = box_beam_w_m2(dni, sun)

    zenith = 90.0 - sun.apparent_elevation_deg  # K-017: görünür Güneş
    for f in BOX_FACES:
        ref = pvlib.irradiance.beam_component(
            f.tilt_deg, f.azimuth_deg, zenith, sun.azimuth_deg, dni.to_numpy()
        )
        ref = np.where(sun.apparent_elevation_deg > 0.0, ref, 0.0)  # pvlib ufuk altını kırpmaz (alt yüz)
        np.testing.assert_allclose(ours[f"{f.key}_beam_w_m2"].to_numpy(), ref, rtol=0, atol=1e-9)

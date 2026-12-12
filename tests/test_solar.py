"""Güneş konumu testleri: pvlib NREL SPA'ya karşı (K-013) ve analitik denetimler.

Ağ gerekmez. TMY zaman damgaları, PVGIS'in seçtiği (ay, yıl) çiftlerinden
(decisions/evidence/site_selection.json) yeniden kurulur; böylece 8760 saatin
tamamı, her biri kendi kaynak yılında, saat ortasında (+30 dk) denetlenir.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pantarhei.config import SITES
from pantarhei.solar import refraction_deg, shadow_tip_shift_m, solar_position, tmy_solar_position

pvlib = pytest.importorskip("pvlib")

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "decisions" / "evidence" / "site_selection.json"
SITE = SITES["acik"]

OBSTACLE_HEIGHT_M = 20.0  # K-013
MAX_SHIFT_M = 1.0  # K-013
MIN_ELEVATION_DEG = 5.0  # K-013: test h ≥ 5° saatlerde
MIDPOINT_MIN = 30.0  # K-015: saat ortası


def tmy_like_index() -> pd.DatetimeIndex:
    months = json.loads(EVIDENCE.read_text(encoding="utf-8"))["pvgis"]["months_selected"]
    parts = []
    for month, year in months:
        start = pd.Timestamp(year=year, month=month, day=1, tz="UTC")
        end = start + pd.offsets.MonthBegin(1)
        hours = pd.date_range(start, end, freq="1h", inclusive="left")
        parts.append(hours[~((hours.month == 2) & (hours.day == 29))])
    index = parts[0].append(parts[1:])
    assert len(index) == 8760
    return index


def spa(times: pd.DatetimeIndex) -> pd.DataFrame:
    return pvlib.solarposition.get_solarposition(times, SITE.lat, SITE.lon, method="nrel_numpy")


def test_matches_spa_on_all_tmy_hours_within_shadow_tolerance():
    ours = tmy_solar_position(tmy_like_index(), SITE.lat, SITE.lon, MIDPOINT_MIN)
    ref = spa(ours.times_utc)
    h_ref, a_ref = ref["elevation"].to_numpy(), ref["azimuth"].to_numpy()

    up = h_ref >= MIN_ELEVATION_DEG
    assert up.sum() > 3500  # yılın güneşli saatleri gerçekten denetlendi
    shift = shadow_tip_shift_m(
        ours.elevation_deg[up], ours.azimuth_deg[up], h_ref[up], a_ref[up], OBSTACLE_HEIGHT_M
    )
    worst = int(np.argmax(shift))
    assert shift.max() <= MAX_SHIFT_M, (
        f"gölge kayması {shift.max():.2f} m, an {ours.times_utc[up][worst]}"
    )

    # Açı farkları da derece olarak raporlanır (karar metre üzerinden).
    dh = np.abs(ours.elevation_deg - h_ref)
    da = np.abs((ours.azimuth_deg - a_ref + 180.0) % 360.0 - 180.0)
    assert dh[up].max() < 0.02
    assert da[up].max() < 0.03


def test_below_horizon_hours_are_negative_not_nan():
    """Gece saatleri NaN ya da 0 olmaz; SPA ile aynı işaretli (ufuk altında) çıkar."""
    ours = tmy_solar_position(tmy_like_index(), SITE.lat, SITE.lon, MIDPOINT_MIN)
    ref = spa(ours.times_utc)["elevation"].to_numpy()
    assert np.isfinite(ours.elevation_deg).all()
    assert np.isfinite(ours.azimuth_deg).all()
    assert ((ours.azimuth_deg >= 0) & (ours.azimuth_deg < 360)).all()
    # Şafak/alacakaranlıkta işaret: yalnızca ufka çok yakın anlarda ayrışabilir.
    disagree = np.sign(ours.elevation_deg) != np.sign(ref)
    assert np.all(np.abs(ref[disagree]) < 0.02)


@pytest.mark.parametrize(
    "date, expected_declination",
    [("2023-06-21", 23.44), ("2022-12-21", -23.44), ("2021-03-20", 0.0), ("2013-09-23", 0.0)],
)
def test_noon_elevation_solstices_equinoxes(date, expected_declination):
    """Güneş öğleninde h = 90 − φ + δ ve azimut 180° (analitik)."""
    day = pd.date_range(f"{date} 10:00", f"{date} 14:00", freq="1min", tz="UTC")
    pos = solar_position(day, SITE.lat, SITE.lon)
    i = int(np.argmax(pos.elevation_deg))
    assert pos.azimuth_deg[i] == pytest.approx(180.0, abs=0.3)  # 1 dk ≈ 0,25° saat açısı
    expected = 90.0 - SITE.lat + pos.declination_deg[i]
    assert pos.elevation_deg[i] == pytest.approx(expected, abs=0.01)
    assert pos.declination_deg[i] == pytest.approx(expected_declination, abs=0.5)


def test_morning_east_evening_west():
    day = pd.date_range("2021-03-20 00:30", periods=24, freq="1h", tz="UTC")
    pos = solar_position(day, SITE.lat, SITE.lon)
    up = pos.elevation_deg > 0
    morning = up & (day.hour < 11)
    evening = up & (day.hour > 13)
    assert np.all((pos.azimuth_deg[morning] > 60) & (pos.azimuth_deg[morning] < 180))
    assert np.all((pos.azimuth_deg[evening] > 180) & (pos.azimuth_deg[evening] < 300))


def test_naive_times_rejected_and_timezones_converted():
    naive = pd.date_range("2021-06-21 12:00", periods=3, freq="1h")
    with pytest.raises(ValueError):
        solar_position(naive, SITE.lat, SITE.lon)
    utc = naive.tz_localize("UTC")
    local = utc.tz_convert("Europe/Amsterdam")
    a = solar_position(utc, SITE.lat, SITE.lon)
    b = solar_position(local, SITE.lat, SITE.lon)
    np.testing.assert_allclose(a.elevation_deg, b.elevation_deg)
    np.testing.assert_allclose(a.azimuth_deg, b.azimuth_deg)


def test_shadow_tip_shift_analytic():
    # Aynı azimut, yükseklik 45° -> atan(20/21): gölge boyu 20 m -> 21 m, kayma 1 m.
    h2 = np.degrees(np.arctan(20.0 / 21.0))
    assert shadow_tip_shift_m(45.0, 180.0, h2, 180.0) == pytest.approx(1.0)
    # Aynı yükseklik, azimut 90° döner: iki 20 m'lik vektör, kayma 20·√2.
    assert shadow_tip_shift_m(45.0, 90.0, 45.0, 180.0) == pytest.approx(20.0 * np.sqrt(2))


def test_tmy_file_if_present():
    """Yerel TMY varsa (data/raw, git dışı) gerçek damgalarla da denetle."""
    path = ROOT / "data" / "raw" / "pvgis_tmy_usehorizon0.json"
    if not path.exists():
        pytest.skip("data/raw/pvgis_tmy_usehorizon0.json yok (python -m pantarhei.fetch)")
    from pantarhei.loaders import pvgis

    tmy = pvgis.load_tmy(path)
    np.testing.assert_array_equal(tmy.data.index, tmy_like_index())


# --- Kırılma (K-017) ---------------------------------------------------------

def test_refraction_matches_spa_formula():
    """NOAA parçalı formülü, SPA'nın (Bennett/Saemundsson tipi) bağımsız
    formülüyle aynı standart atmosferde (1010 hPa, 10 °C) karşılaştırılır."""
    from pvlib import spa

    h = np.linspace(0.0, 89.0, 8901)
    ref = spa.atmospheric_refraction_correction(1010.0, 10.0, h, 0.5667)
    assert np.max(np.abs(refraction_deg(h) - ref)) < 0.003
    up = h >= MIN_ELEVATION_DEG
    shift = shadow_tip_shift_m(
        h[up] + refraction_deg(h[up]), np.zeros(up.sum()), h[up] + ref[up], np.zeros(up.sum()), OBSTACLE_HEIGHT_M
    )
    assert shift.max() < 0.1  # iki formül arasındaki fark gölgede < 10 cm


def test_refraction_known_values_and_continuity():
    assert refraction_deg(0.0) == pytest.approx(1735.0 / 3600.0)
    assert refraction_deg(5.0) == pytest.approx(0.16, abs=0.002)
    assert refraction_deg(90.0) == 0.0
    for edge in (-0.575, 5.0):
        assert abs(refraction_deg(edge - 1e-9) - refraction_deg(edge + 1e-9)) < 0.0006
    assert np.isnan(refraction_deg(np.nan))
    # Kırılma her zaman Güneş'i yükseltir ve yükseklikle azalır (h ≥ 0).
    h = np.linspace(0.0, 85.0, 1000)
    r = refraction_deg(h)
    assert (r > 0).all() and (np.diff(r) < 0).all()

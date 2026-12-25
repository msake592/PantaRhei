"""Yıllık doz modülünün analitik testleri (sentetik DSM, ağ gerekmez)."""
from __future__ import annotations

import numpy as np
import pytest
from rasterio.transform import from_origin

from pantarhei.dose import BOX, Box, MJ_PER_KWH, absorbed_kwh_m2, box_dose, face_dose, face_sample_points
from pantarhei.irradiance import BOX_FACES
from pantarhei.loaders.ahn import Raster

FACES = {f.key: f for f in BOX_FACES}
PIXEL = 0.5
OX, OY = 1000.0, 2000.0
SIZE = 400  # 200 m pencere
XC, YC = OX + SIZE / 2 * PIXEL, OY - SIZE / 2 * PIXEL


def flat(values: np.ndarray | None = None) -> Raster:
    v = np.zeros((SIZE, SIZE)) if values is None else values
    return Raster(values=v, transform=from_origin(OX, OY, PIXEL, PIXEL), crs="EPSG:28992")


def wall_south(height: float, distance: float) -> Raster:
    """Kutunun güneyinde, doğu-batı boyunca uzanan sonsuz (pencere boyu) duvar."""
    v = np.zeros((SIZE, SIZE))
    row = int((OY - (YC - distance)) / PIXEL)
    v[row : row + 2, :] = height
    return flat(v)


def test_sample_points_on_faces_and_areas():
    for _key, f in FACES.items():
        pts = face_sample_points(f, XC, YC, 0.0, spacing_m=0.25)
        a, b = BOX.face_size_m(f)
        assert len(pts) == round(a / 0.25) * round(b / 0.25)
        assert BOX.face_area_m2(f) == pytest.approx(a * b)
        n = np.array(f.normal_enu)
        # Noktalar yüz düzleminde: merkezden normal yönündeki uzaklık yarı kalınlık.
        half = np.array([BOX.length_ew_m, BOX.width_ns_m, BOX.height_m]) / 2
        centre = np.array([XC, YC, BOX.height_m / 2])
        assert np.allclose((pts - centre) @ n, half @ np.abs(n))
        # Noktalar yüzün içinde (sınır dahil değil).
        assert np.all(np.abs(pts - centre) <= half + 1e-12)
    centre_only = face_sample_points(FACES["guney"], XC, YC, 0.0, spacing_m=None)
    assert centre_only.shape == (1, 3)
    assert np.allclose(centre_only[0], [XC, YC - 0.5, 0.75])


def test_unobstructed_dose_equals_unshaded_sum():
    rng = np.random.default_rng(0)
    n = 200
    h = rng.uniform(-10, 60, n)
    az = rng.uniform(0, 360, n)
    dni = rng.uniform(0, 900, n)
    res = box_dose(flat(), XC, YC, 0.0, dni, h, az, spacing_m=0.5)
    for _key, d in res.items():
        assert d.shaded_kwh_m2 == pytest.approx(d.unshaded_kwh_m2, rel=1e-12)
        assert d.missing_dni_hours == 0
    assert res["alt"].unshaded_kwh_m2 == 0.0


def test_constant_sun_analytic_value():
    # Güneş güneyde 30°: güney yüzü DNI·cos30°, üst yüz DNI·sin30°, 10 saat.
    h = np.full(10, 30.0)
    az = np.full(10, 180.0)
    dni = np.full(10, 800.0)
    res = box_dose(flat(), XC, YC, 0.0, dni, h, az, spacing_m=None)
    assert res["guney"].shaded_kwh_m2 == pytest.approx(10 * 800 * np.cos(np.radians(30)) / 1000)
    assert res["ust"].shaded_kwh_m2 == pytest.approx(10 * 800 * 0.5 / 1000)
    assert res["kuzey"].shaded_kwh_m2 == 0.0


def test_partial_shadow_fraction_from_wall():
    # Güneyde d = 5 m uzakta H = 3 m duvar, Güneş tam güneyde h:
    # güney yüzünde z < H − d·tan(h) yüksekliğindeki noktalar gölgede.
    h_deg = 20.0
    d, H = 5.0, 3.0
    dsm = wall_south(H, d + BOX.width_ns_m / 2)
    res = face_dose(dsm, FACES["guney"], XC, YC, 0.0, np.array([1000.0]), np.array([h_deg]), np.array([180.0]),
                    spacing_m=0.05)
    z_shadow = H - d * np.tan(np.radians(h_deg))  # 1,18 m
    expected = 1 - z_shadow / BOX.height_m
    # Duvar iki piksel kalın, piksel kuantalaması ±0,25 m -> tan(h)·0,5 m pay.
    tol = (0.5 * np.tan(np.radians(h_deg)) + 0.05) / BOX.height_m
    assert res.sunlit_fraction[0] == pytest.approx(expected, abs=tol)
    assert res.shaded_kwh_m2 == pytest.approx(np.cos(np.radians(h_deg)) * res.sunlit_fraction[0])
    # Kuzey tarafı duvarı görmez (Güneş arkada): ışınım 0, ışın da atılmaz.
    north = face_dose(dsm, FACES["kuzey"], XC, YC, 0.0, np.array([1000.0]), np.array([h_deg]), np.array([180.0]))
    assert north.beam_hours == 0 and north.shaded_kwh_m2 == 0.0


def test_missing_dni_stays_missing_and_is_counted():
    dni = np.array([500.0, np.nan, 500.0])
    h = np.full(3, 40.0)
    az = np.full(3, 180.0)
    res = face_dose(flat(), FACES["ust"], XC, YC, 0.0, dni, h, az, spacing_m=None)
    assert res.missing_dni_hours == 1
    assert np.isnan(res.sunlit_fraction[1])
    assert res.shaded_kwh_m2 == pytest.approx(2 * 500 * np.sin(np.radians(40)) / 1000)


def test_units_and_absorbed():
    assert MJ_PER_KWH == 3.6
    assert absorbed_kwh_m2(100.0, 0.8) == pytest.approx(80.0)
    assert absorbed_kwh_m2(100.0, None) is None
    with pytest.raises(ValueError):
        absorbed_kwh_m2(100.0, 1.2)


def test_box_orientation_long_side_east_west():
    b = Box()
    assert b.face_area_m2(FACES["guney"]) == pytest.approx(3.0)
    assert b.face_area_m2(FACES["dogu"]) == pytest.approx(1.5)
    assert b.face_area_m2(FACES["ust"]) == pytest.approx(2.0)


def test_cumulative_is_linear_in_years():
    from pantarhei.dose import cumulative_kwh_m2

    assert cumulative_kwh_m2(476.5, 10) == pytest.approx(4765.0)
    assert cumulative_kwh_m2(476.5, 0) == 0.0
    with pytest.raises(ValueError):
        cumulative_kwh_m2(476.5, -1)

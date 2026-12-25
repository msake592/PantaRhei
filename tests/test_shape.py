"""Şekilli nesne (`shape.py`, K-032) testleri: analitik gölge boyu, analitik
görüş faktörü, dışbükey nesnede kendi gölgesi yok, ofset duyarsızlığı,
aşağı bakan yüzün SVF'si, alan niceliği."""
from __future__ import annotations

import numpy as np
import pytest
from rasterio.transform import from_origin

import pantarhei.shape as shape_mod
from pantarhei.damage import area_quantile_years
from pantarhei.exposure import Weather, point_fields, summarize_face
from pantarhei.loaders.ahn import Raster
from pantarhei.mesh import box_mesh, sloped_top_mesh, step_mesh, subdivide_facets
from pantarhei.shape import facet_geometry, object_sunlit, object_view
from pantarhei.sky import azimuth_centers, Horizon, sky_view_factor

OX, OY, PIXEL = 1000.0, 2000.0, 0.5


def flat_dsm(n: int = 200) -> Raster:
    return Raster(values=np.zeros((n, n)), transform=from_origin(OX, OY, PIXEL, PIXEL), crs="EPSG:28992")


def weather(elev, azim) -> Weather:
    h = np.asarray(elev, dtype=float)
    one = np.ones_like(h)
    ghi = 800 * np.sin(np.radians(np.maximum(h, 0))) + 100  # açık gök (kt yüksek)
    return Weather(800 * one, 100 * one, ghi, 20 * one, 2 * one, 60 * one, 300 * one, h, np.asarray(azim, float), 1361 * one)


def shadow_fraction(mesh, fs, elev, azim) -> np.ndarray:
    lit = object_sunlit(mesh, fs.points, fs.normal_enu, elev, azim)
    return 1.0 - (fs.weights_m2 @ lit) / fs.weights_m2.sum()


@pytest.mark.parametrize("elev", [55.0, 60.0, 70.0, 80.0])
def test_step_shadow_length_analytic(elev):
    """Duvar (0,75 m) güneyde, Güneş güneyde: alçak üst yüzde gölge derinliği Δh/tan h."""
    m = step_mesh()
    fs = subdivide_facets(m, 0.05)["ust_alcak"]
    got = shadow_fraction(m, fs, [elev], [180.0])[0]
    expected = min(1.0, 0.75 / np.tan(np.radians(elev)) / 0.5)
    assert got == pytest.approx(expected, abs=0.05 / 0.5 + 1e-9)  # bir şerit (spacing / derinlik)


def test_step_low_top_fully_shaded_low_sun_and_lit_from_north():
    m = step_mesh()
    fs = subdivide_facets(m, 0.25)["ust_alcak"]
    assert shadow_fraction(m, fs, [20.0], [180.0])[0] == pytest.approx(1.0)
    assert shadow_fraction(m, fs, [20.0], [0.0])[0] == pytest.approx(0.0)  # Güneş kuzeyde: duvar arkada


def test_oblique_sun_shadow_analytic():
    """Güneş güneydoğudan: gölge derinliği Δh·cos(az − 180)/tan h (uzun duvar, uçlardan uzak şerit)."""
    m = step_mesh(length_ew_m=20.0)
    fs = subdivide_facets(m, 0.05)["ust_alcak"]
    mid = np.abs(fs.points[:, 0]) < 5.0
    elev, az = 65.0, 150.0
    lit = object_sunlit(m, fs.points[mid], fs.normal_enu, [elev], [az])[:, 0]
    depth = 0.75 * np.cos(np.radians(az - 180.0)) / np.tan(np.radians(elev))
    got = 1.0 - (fs.weights_m2[mid] @ lit) / fs.weights_m2[mid].sum()
    assert got == pytest.approx(depth / 0.5, abs=0.15)


@pytest.mark.parametrize("make", [box_mesh, sloped_top_mesh])
def test_convex_shapes_never_self_shade(make):
    m = make()
    rng = np.random.default_rng(0)
    elev = rng.uniform(1, 89, 200)
    azim = rng.uniform(0, 360, 200)
    for fs in subdivide_facets(m, 0.25).values():
        assert object_sunlit(m, fs.points, fs.normal_enu, elev, azim).all()
        ov = object_view(m, fs.points, fs.normal_enu, None)
        assert ov.n_directions == 0 and not ov.sky_blocked.any() and not ov.ground_blocked.any()


@pytest.mark.parametrize("offset", [1e-9, 1e-6, 1e-3])
def test_offset_insensitive(monkeypatch, offset):
    """Işın başlangıcı ofseti 1e-9..1e-3 m: kendine çarpma yok, iç köşe gölgesi kaçmıyor."""
    monkeypatch.setattr(shape_mod, "SELF_OFFSET_M", offset)
    m = step_mesh()
    fs = subdivide_facets(m, 0.05)
    for elev in (55.0, 65.0, 75.0):
        expected = 0.75 / np.tan(np.radians(elev)) / 0.5
        assert shadow_fraction(m, fs["ust_alcak"], [elev], [180.0])[0] == pytest.approx(expected, abs=0.1 + 1e-9)
    # Basamak alnı (kuzeye bakar) Güneş kuzeydeyken kendi gölgesinde değil (kendine çarpma yok)
    assert shadow_fraction(m, fs["basamak"], [30.0], [0.0])[0] == pytest.approx(0.0)


@pytest.mark.parametrize("d, height", [(0.3, 1.0), (1.0, 1.0), (2.0, 0.5)])
def test_view_factor_to_long_wall_analytic(d, height):
    """Yatay eleman → uzun dikey duvar: F = (1 − d/√(d² + H²))/2 (2B kapalı form)."""
    wall = box_mesh(400.0, 0.2, height)
    pt = np.array([[0.0, 0.1 + d, 0.0]])
    ov = object_view(wall, pt, (0, 0, 1), None)
    expected = 0.5 * (1.0 - d / np.hypot(d, height))
    assert ov.sky_blocked[0] == pytest.approx(expected, abs=2e-3)


def test_vertical_element_sees_wall_below_and_above_horizon():
    """Dikey eleman uzun duvara bakıyor, eleman yerden H/2'de: kapatılan pay ufuk üstü/altı simetrik."""
    wall = box_mesh(400.0, 0.2, 2.0)
    pt = np.array([[0.0, 1.1, 1.0]])
    ov = object_view(wall, pt, (0, -1, 0), None)
    # Paralel sonsuz şerit (2B): F = (sin θ_üst − sin θ_alt)/2, θ = ±45° (d = 1, H/2 = 1)
    assert ov.sky_blocked[0] == pytest.approx(ov.ground_blocked[0], abs=2e-3)
    assert ov.sky_blocked[0] + ov.ground_blocked[0] == pytest.approx(np.sin(np.arctan(1.0)), abs=4e-3)


def test_facet_geometry_flat_ground():
    dsm = flat_dsm()
    x, y = OX + 50.0, OY - 50.0
    w = weather([60.0, 20.0, 30.0], [180.0, 180.0, 0.0])
    m = step_mesh().placed(x, y, 0.0)
    fs = subdivide_facets(m, 0.25)
    g, lit_dsm = facet_geometry(dsm, m, fs["ust_alcak"], w)
    assert lit_dsm[:, :2].all()  # düz zemin gölge vermez
    frac = 1 - (fs["ust_alcak"].weights_m2 @ g.sunlit) / fs["ust_alcak"].area_m2
    assert frac[1] == pytest.approx(1.0) and frac[2] == pytest.approx(0.0)
    assert frac[0] == pytest.approx(0.866, abs=0.05)
    # Gök + nesnenin kapattığı = 1 (düz ufuk, yatay yüz)
    ov = object_view(m, fs["ust_alcak"].points, (0, 0, 1), None)
    assert np.allclose(g.sky_view + ov.sky_blocked, 1.0, atol=1e-6)
    # Kutu yüzleri: düz ufukta kapalı form (1 + n_z)/2, zemin (1 − n_z)/2
    b = box_mesh().placed(x, y, 0.0)
    for _k, f in subdivide_facets(b, 0.5).items():
        gb, _ = facet_geometry(dsm, b, f, w)
        assert np.allclose(gb.sky_view, (1 + f.normal_enu[2]) / 2, atol=1e-6)
        assert np.allclose(gb.ground_view, (1 - f.normal_enu[2]) / 2, atol=1e-12)


def test_downward_facing_sky_view():
    az = azimuth_centers(72)
    flat = Horizon(az, np.full(72, -90.0), 0)
    assert sky_view_factor((0, 0, -1), flat) == pytest.approx(0.0, abs=1e-12)
    b = np.radians(135.0)
    n = (0.0, -np.sin(b), np.cos(b))
    assert sky_view_factor(n, flat) == pytest.approx((1 + np.cos(b)) / 2, abs=1e-4)


def test_weighted_summary_equal_weights_matches_mean():
    dsm = flat_dsm()
    w = weather([40.0, 50.0], [170.0, 200.0])
    m = box_mesh().placed(OX + 50.0, OY - 50.0, 0.0)
    f = subdivide_facets(m, 0.5)["ust"]
    g, _ = facet_geometry(dsm, m, f, w)
    s1 = summarize_face(g, point_fields(g, w, w.uv()), w, (55.0,), (1.0,))
    g2 = g.__class__(**{**g.__dict__, "weights_m2": None})
    s2 = summarize_face(g2, point_fields(g2, w, w.uv()), w, (55.0,), (1.0,))
    # Eşit alanlı alt üçgenler: alan ağırlığı = eşit ağırlık
    assert s1.total_kwh_m2 == pytest.approx(s2.total_kwh_m2, rel=1e-12)


def test_area_quantile_years():
    years = np.array([3.0, 1.0, 2.0, 4.0])
    area = np.array([1.0, 1.0, 1.0, 1.0])
    assert area_quantile_years(years, area, 0.25) == 1.0
    assert area_quantile_years(years, area, 0.26) == 2.0
    assert area_quantile_years(years, area, 1.0) == 4.0
    assert area_quantile_years(years, np.array([0.05, 0.9, 0.025, 0.025]), 0.05) == 1.0
    assert np.isnan(area_quantile_years(np.array([1.0, np.nan]), np.ones(2), 0.5))
    with pytest.raises(ValueError):
        area_quantile_years(years, area, 0.0)

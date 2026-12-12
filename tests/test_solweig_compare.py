"""SOLWEIG çapraz doğrulama yardımcılarının testleri (sentetik DSM, ağ gerekmez).

`solweig` / `umep-solweig` kurulu değilse ilgili testler atlanır
(`pip install -e ".[solweig]"`).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from rasterio.transform import from_origin

from pantarhei.loaders.ahn import Raster
from pantarhei.shadow import point_sunlit
from pantarhei.solar import solar_position
from pantarhei.solweig_compare import (
    ground_pixels,
    near_shadow_edge,
    prepare_dsm,
)

PIXEL = 0.5
ORIGIN_X, ORIGIN_Y = 1000.0, 2000.0
H = 20.0
SIZE = 240
C = SIZE // 2
K = 4  # kule yarı genişliği, piksel (2 m)


def tower_dsm(base: float = 3.0) -> Raster:
    values = np.full((SIZE, SIZE), base)
    values[C - K : C + K, C - K : C + K] = base + H
    return Raster(values=values, transform=from_origin(ORIGIN_X, ORIGIN_Y, PIXEL, PIXEL), crs="EPSG:28992")


def pixel_xy(row: int, col: int) -> tuple[float, float]:
    return ORIGIN_X + (col + 0.5) * PIXEL, ORIGIN_Y - (row + 0.5) * PIXEL


# --- solweig gerektirmeyen testler ----------------------------------------


def test_prepare_dsm_fills_nan_with_minimum_and_offsets():
    dsm = tower_dsm()
    values = dsm.values.copy()
    values[0, 0] = np.nan
    values[5, 7] = np.nan
    prep = prepare_dsm(Raster(values=values, transform=dsm.transform, crs=dsm.crs))
    assert prep.n_filled == 2
    assert prep.offset_m == pytest.approx(3.0)
    assert prep.heights_m.dtype == np.float32
    assert not np.isnan(prep.heights_m).any()
    assert prep.heights_m[0, 0] == 0.0  # doldurulan piksel en alçak: engel olamaz
    assert prep.max_height_m == pytest.approx(H)


def test_prepare_dsm_rejects_south_up_raster():
    values = np.zeros((4, 4))
    south_up = Raster(values=values, transform=from_origin(0, 0, 0.5, -0.5), crs="EPSG:28992")
    with pytest.raises(ValueError):
        prepare_dsm(south_up)


def test_ground_pixels_selects_low_pixels_in_radius():
    dsm = tower_dsm()
    dtm = Raster(values=np.full((SIZE, SIZE), 3.0), transform=dsm.transform, crs=dsm.crs)
    x, y = pixel_xy(C, C)
    pts = ground_pixels(dsm, dtm, x, y, radius_m=5.0, max_above_ground_m=0.5)
    # Kule pikselleri (DSM − DTM = 20 m) dışarıda, geri kalan daire içi pikseller içeride.
    assert not np.any((np.abs(pts.rows - C + 0.5) < K) & (np.abs(pts.cols - C + 0.5) < K))
    assert np.all(np.hypot(pts.x_m - x, pts.y_m - y) <= 5.0)
    assert np.allclose(pts.z_m, 3.0)
    n_disc = np.pi * 5.0**2 / PIXEL**2
    assert 0.6 * n_disc < pts.rows.size < n_disc


def test_near_shadow_edge():
    s = np.ones((5, 5), dtype=bool)
    s[2, 2] = False
    edge = near_shadow_edge(s)
    assert edge[1:4, 1:4].all()
    assert edge.sum() == 9


# --- solweig (Rust) -------------------------------------------------------


@pytest.fixture(scope="module")
def solweig_mod():
    return pytest.importorskip("solweig")


def test_rust_tower_shadow_direction_and_length_match_point_ray(solweig_mod):
    """Sentetik kule: SOLWEIG maskesi nokta ışınımızla pikseller üzerinde uyuşur.

    Eksen/azimut yönü (satırlar güneye artar, azimut kuzeyden saat yönünde) ve
    gölge boyu H / tan(h) birlikte sınanır. Kenar pikselleri (±1 px) hariç.
    """
    from pantarhei.solweig_compare import rust_sunlit

    dsm = tower_dsm()
    prep = prepare_dsm(dsm)
    rows, cols = np.mgrid[C - 90 : C + 90 : 3, C - 90 : C + 90 : 3]
    rows, cols = rows.ravel(), cols.ravel()
    outside = ~((np.abs(rows - C + 0.5) < K + 1) & (np.abs(cols - C + 0.5) < K + 1))
    rows, cols = rows[outside], cols[outside]
    for elevation, azimuth in [(30.0, 180.0), (20.0, 135.0), (15.0, 250.0), (40.0, 30.0)]:
        mask = rust_sunlit(prep, elevation, azimuth)
        edge = near_shadow_edge(mask)
        ours = np.array([
            point_sunlit(dsm, *pixel_xy(r, c), dsm.values[r, c], elevation, azimuth).sunlit[0]
            for r, c in zip(rows, cols)
        ])
        theirs = mask[rows, cols]
        interior = ~edge[rows, cols]
        assert (~theirs).sum() > 10  # gölge gerçekten var
        assert np.array_equal(ours[interior], theirs[interior]), (elevation, azimuth)
        # Yön: gölge Güneş'in tersinde (azimut + 180°).
        r, c = np.nonzero(~mask)
        x, y = c - C, -(r - C)  # doğu, kuzey (piksel)
        a = np.radians(azimuth)
        assert np.mean(x * np.sin(a) + y * np.cos(a)) < 0


def test_rust_scale_is_pixel_size_not_inverse(solweig_mod):
    """Birim tuzağı: Rust'ta scale = piksel boyu; 1/piksel verilirse gölge 4 kat kısalır."""
    from solweig.rustalgos import shadowing

    prep = prepare_dsm(tower_dsm())
    elevation, azimuth = 30.0, 180.0
    right = ~np.asarray(shadowing.calculate_shadows_wall_ht_25(
        azimuth, elevation, PIXEL, prep.max_height_m, prep.heights_m, min_sun_elev_deg=elevation).bldg_sh > 0.5)
    wrong = ~np.asarray(shadowing.calculate_shadows_wall_ht_25(
        azimuth, elevation, 1 / PIXEL, prep.max_height_m, prep.heights_m, min_sun_elev_deg=elevation).bldg_sh > 0.5)
    # Güneş güneyde (180°): gölge kuzeye, yani satır indisi azalan yöne düşer.
    length = lambda m: ((C - K) - np.nonzero(m[:, C])[0].min()) * PIXEL
    expected = H / np.tan(np.radians(elevation))
    assert length(right) == pytest.approx(expected, abs=1.0)
    assert length(wrong) == pytest.approx(expected / 4, abs=1.0)


def test_rust_default_min_elevation_truncates_low_sun_shadow(solweig_mod):
    """Rust varsayılanı (3°) alçak güneşte gölgeyi kısaltır; biz bu sınırı kapatırız."""
    from solweig.rustalgos import shadowing

    from pantarhei.solweig_compare import rust_sunlit

    big = 1200
    values = np.zeros((big, big))
    values[big - 108 : big - 100, big // 2 - 4 : big // 2 + 4] = 10.0
    prep = prepare_dsm(Raster(values=values, transform=from_origin(0, 0 + big * PIXEL, PIXEL, PIXEL), crs="EPSG:28992"))
    elevation = 1.5  # gölge 10 / tan(1,5°) ≈ 382 m; 3° sınırıyla ≈ 191 m
    ours = ~rust_sunlit(prep, elevation, 180.0)
    default = ~(np.asarray(shadowing.calculate_shadows_wall_ht_25(
        180.0, elevation, PIXEL, prep.max_height_m, prep.heights_m).bldg_sh) > 0.5)
    # Kule kuzeyde (satır 100–107), Güneş güneyde: gölge kuzeye, raster kenarına kadar
    # uzanmasın diye kule güneyde olmalı.
    tip = lambda m: ((big - 108) - np.nonzero(m[:, big // 2])[0].min()) * PIXEL
    assert tip(ours) == pytest.approx(10 / np.tan(np.radians(elevation)), abs=2.0)
    assert tip(default) == pytest.approx(10 / np.tan(np.radians(3.0)), abs=2.0)


def test_solweig_sun_close_to_ours(solweig_mod):
    """SOLWEIG'in SPA'sı ile NOAA'mız: h ≥ 5°'te ≤ 0,02°; kırılma formülleri farklı."""
    from pantarhei.solweig_compare import solweig_sun

    times = pd.date_range("2025-01-01 00:30", periods=24 * 365 // 7, freq="7h", tz="UTC")
    lat, lon = 52.0951083, 5.0599067
    h_sw, az_sw = solweig_sun(times, lat, lon)
    ours = solar_position(times, lat, lon)
    h = ours.apparent_elevation_deg
    high = h >= 5
    assert np.max(np.abs(h_sw[high] - h[high])) < 0.02
    d_az = (az_sw[high] - ours.azimuth_deg[high] + 180) % 360 - 180
    assert np.max(np.abs(d_az)) < 0.03


def test_solweig_sun_rejects_naive_times(solweig_mod):
    from pantarhei.solweig_compare import solweig_sun

    with pytest.raises(ValueError):
        solweig_sun(pd.DatetimeIndex(["2025-06-21 12:00"]), 52.0, 5.0)


# --- umep-solweig (resmi Python) ------------------------------------------


@pytest.fixture(scope="module")
def umep_mod():
    try:
        from pantarhei.solweig_compare import _umep_module

        return _umep_module("util/shadowingfunctions.py")
    except ImportError:
        pytest.skip("umep-solweig kurulu değil")


def test_rust_equals_official_umep(solweig_mod, umep_mod):
    """Rust sürümü resmi Python koduyla (doğru scale ile) birebir aynı maskeyi verir."""
    from pantarhei.solweig_compare import rust_sunlit, umep_sunlit

    prep = prepare_dsm(tower_dsm())
    for elevation, azimuth in [(30.0, 200.0), (12.0, 100.0), (45.0, 300.0)]:
        r = rust_sunlit(prep, elevation, azimuth)
        u = umep_sunlit(prep, elevation, azimuth)
        assert np.array_equal(r, u), (elevation, azimuth, int((r != u).sum()))


def test_umep_sun_equals_rust_package_sun(solweig_mod, umep_mod):
    from pantarhei.solweig_compare import solweig_sun, umep_sun

    times = pd.date_range("2025-03-21 06:30", periods=12, freq="1h", tz="UTC")
    a = solweig_sun(times, 52.09, 5.06)
    b = umep_sun(times, 52.09, 5.06)
    assert np.allclose(a[0], b[0], atol=1e-6)
    assert np.allclose(a[1], b[1], atol=1e-6)

"""SVF (`sky.py`, M8 K-024 2B) testleri: analitik görüş faktörleri, sonsuz
kanyon kapalı formu ve DDA nokta ışınıyla ufuk tutarlılığı."""
from __future__ import annotations

import numpy as np
import pytest
from rasterio.transform import from_origin

from pantarhei.loaders.ahn import Raster
from pantarhei.shadow import point_sunlit
from pantarhei.sky import (
    Horizon,
    azimuth_centers,
    ground_view_factor,
    horizon_dda,
    sky_view_factor,
    unobstructed_sky_view_factor,
)

PIXEL = 0.5
OX, OY = 1000.0, 2000.0

UP = (0.0, 0.0, 1.0)
SOUTH = (0.0, -1.0, 0.0)
EAST = (1.0, 0.0, 0.0)


def raster(values: np.ndarray) -> Raster:
    return Raster(values=values, transform=from_origin(OX, OY, PIXEL, PIXEL), crs="EPSG:28992")


def flat_horizon(n: int, angle: float = -90.0) -> Horizon:
    az = azimuth_centers(n)
    return Horizon(azimuth_deg=az, horizon_deg=np.full(n, angle), missing_samples=0)


@pytest.mark.parametrize("normal, expected", [(UP, 1.0), (SOUTH, 0.5), (EAST, 0.5)])
def test_unobstructed_view_factors(normal, expected):
    f = sky_view_factor(normal, flat_horizon(72))
    assert f == pytest.approx(expected, abs=1e-4)
    assert unobstructed_sky_view_factor(normal) == pytest.approx(expected)
    assert f + ground_view_factor(normal) == pytest.approx(1.0, abs=1e-4)


def test_tilted_face_matches_closed_form():
    beta = np.radians(30.0)
    n = (0.0, -np.sin(beta), np.cos(beta))  # güneye 30° eğik
    assert sky_view_factor(n, flat_horizon(144)) == pytest.approx((1 + np.cos(beta)) / 2, abs=1e-4)


def test_uniform_horizon_closed_form():
    """Her yönde ufuk açısı ψ: yatay F = cos²ψ; dikey F = (π/2 − ψ − sinψcosψ)/π."""
    psi = 20.0
    p = np.radians(psi)
    hz = flat_horizon(72, psi)
    assert sky_view_factor(UP, hz) == pytest.approx(np.cos(p) ** 2, abs=1e-6)
    expected_v = (np.pi / 2 - p - np.sin(p) * np.cos(p)) / np.pi
    assert sky_view_factor(SOUTH, hz) == pytest.approx(expected_v, abs=1e-4)


def test_long_canyon_converges_to_closed_form():
    """Uzun kanyon tabanının ortasında yatay SVF = cos(atan(2H/W)) (Oke 1987)."""
    h_wall, w = 6.0, 6.0
    length_px = 3000  # 1500 m kanyon
    width_px = int(w / PIXEL)
    values = np.full((width_px + 40, length_px), h_wall)
    top = 20
    values[top : top + width_px, :] = 0.0
    dsm = raster(values)
    x = OX + length_px / 2 * PIXEL
    y = OY - (top + width_px / 2) * PIXEL
    expected = np.cos(np.arctan(2 * h_wall / w))
    f72 = sky_view_factor(UP, horizon_dda(dsm, x, y, 0.0, azimuth_centers(72)))
    f360 = sky_view_factor(UP, horizon_dda(dsm, x, y, 0.0, azimuth_centers(360)))
    # Uçlardan sızan gökyüzü ~ (H/L)², ihmal edilebilir; hata azimut ayrıklaştırmasından.
    assert f360 == pytest.approx(expected, abs=0.01)
    assert abs(f360 - expected) <= abs(f72 - expected) + 1e-6


def test_horizon_consistent_with_point_sunlit():
    """Aynı azimutta Güneş ufuk açısının biraz üstündeyse güneş, biraz altındaysa gölge."""
    rng = np.random.default_rng(7)
    size = 80
    values = rng.uniform(0, 0.05, (size, size))
    for _ in range(40):
        r, c = rng.integers(0, size - 4, 2)
        values[r : r + rng.integers(1, 4), c : c + rng.integers(1, 4)] = rng.uniform(1, 8)
    dsm = raster(values)
    az = rng.uniform(0, 360, 40)
    checked = 0
    for _ in range(10):
        x = OX + rng.uniform(5, 35)
        y = OY - rng.uniform(5, 35)
        z = 0.5
        hz = horizon_dda(dsm, x, y, z, az)
        for a, ang in zip(az, hz.horizon_deg):
            if not 0.5 < ang < 80.0:
                continue
            assert point_sunlit(dsm, x, y, z, ang + 0.05, a).sunlit[0]
            assert not point_sunlit(dsm, x, y, z, ang - 0.05, a).sunlit[0]
            checked += 1
    assert checked > 50


def test_point_inside_column_sees_no_sky():
    values = np.zeros((40, 40))
    values[20, 20] = 3.0
    dsm = raster(values)
    x, y = OX + 20 * PIXEL + 0.25, OY - 20 * PIXEL - 0.25  # pikselin merkezi
    hz = horizon_dda(dsm, x, y, 1.0, azimuth_centers(36))
    assert np.all(hz.horizon_deg == 90.0)
    assert sky_view_factor(UP, hz) == pytest.approx(0.0)


def test_nan_pixels_are_counted_not_obstacles():
    values = np.zeros((40, 40))
    values[:, 25:] = np.nan
    dsm = raster(values)
    hz = horizon_dda(dsm, OX + 10.25, OY - 10.25, 0.5, azimuth_centers(36))
    assert hz.missing_samples > 0
    assert sky_view_factor(UP, hz) == pytest.approx(1.0, abs=1e-4)


def test_downward_face_supported():
    """K-032: aşağı bakan yüz (çıkıntı altı) artık desteklenir; düz ufukta (1 + cos β)/2."""
    assert sky_view_factor((0.0, 0.0, -1.0), flat_horizon(36)) == pytest.approx(0.0, abs=1e-12)
    b = np.radians(120.0)
    assert sky_view_factor((np.sin(b), 0.0, np.cos(b)), flat_horizon(72)) == pytest.approx((1 + np.cos(b)) / 2, abs=1e-4)

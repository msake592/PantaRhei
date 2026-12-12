"""Ufuk taramasının analitik testleri (sentetik DSM, ağ gerekmez)."""
from __future__ import annotations

import numpy as np
import pytest
from rasterio.transform import from_origin

from pantarhei.horizon import horizon_profile
from pantarhei.loaders.ahn import Raster

PIXEL = 0.5
ORIGIN_X, ORIGIN_Y = 1000.0, 2000.0  # sol üst köşe, RD metre


def flat_dsm(size: int = 400, z: float = 0.0) -> Raster:
    values = np.full((size, size), z, dtype="float64")
    return Raster(values=values, transform=from_origin(ORIGIN_X, ORIGIN_Y, PIXEL, PIXEL), crs="EPSG:28992")


def center(raster: Raster) -> tuple[float, float]:
    rows, cols = raster.values.shape
    return raster.xy(rows // 2, cols // 2)


def test_wall_to_the_east_gives_analytic_angle():
    dsm = flat_dsm()
    x, y = center(dsm)
    # x + 30 m'de başlayan, 10 m yüksek, kuzey-güney uzanan duvar
    row, col = dsm.rowcol(x + 30.0, y)
    dsm.values[:, col : col + 2] = 10.0
    wall_x = dsm.xy(row, col)[0] - PIXEL / 2  # duvar pikselinin batı kenarı
    expected = np.degrees(np.arctan2(10.0 - 1.0, wall_x - x))

    profile = horizon_profile(dsm, x, y, z_observer=1.0)

    # Işın 0,25 m adımla örneklediği için ilk isabet duvar kenarından en fazla bir adım sonra
    assert profile.at(90) == pytest.approx(expected, abs=0.1)
    assert profile.distance_m[90] == pytest.approx(wall_x - x, abs=0.26)
    # Batıda engel yok: düz zemin, ufuk negatif ve kenara yaklaştıkça 0'a yakın
    assert -1.0 < profile.at(270) < 0.0


def test_edge_is_open_sky_and_ray_stops_at_window():
    dsm = flat_dsm(size=200)  # 100 m pencere, gözlemci ortada -> ~50 m tampon
    x, y = center(dsm)

    profile = horizon_profile(dsm, x, y, z_observer=1.0)

    assert np.all(profile.ray_length_m <= np.hypot(50, 50) + PIXEL)
    assert profile.ray_length_m[0] == pytest.approx(50.0, abs=PIXEL)
    # Pencere dışındaki yüksek bir engel görülmez (K-014: kenar = açık gökyüzü)
    assert np.all(profile.horizon_deg < 0)


def test_nan_samples_are_skipped_not_zero():
    dsm = flat_dsm(z=5.0)
    x, y = center(dsm)
    dsm.values[:, : dsm.values.shape[1] // 2 - 4] = np.nan  # batı yarısı veri yok

    profile = horizon_profile(dsm, x, y, z_observer=1.0)

    assert profile.missing_samples > 0
    # Batıda yalnızca gözlemciye çok yakın birkaç geçerli piksel kalır; NaN 0 sayılsaydı
    # açı negatif çıkardı (0 m < 1 m gözlemci). Geçerli örnekler 5 m -> pozitif açı.
    assert profile.at(270) > 0


def test_all_nan_ray_gives_nan_horizon():
    dsm = flat_dsm()
    x, y = center(dsm)
    row, col = dsm.rowcol(x, y)
    dsm.values[:row, :] = np.nan  # kuzey yarısı tamamen veri yok

    profile = horizon_profile(dsm, x, y, z_observer=1.0)

    assert np.isnan(profile.at(0))
    assert np.isfinite(profile.at(180))


def test_sector_max_wraps_around_north():
    dsm = flat_dsm()
    x, y = center(dsm)
    # Kuzeybatıda (az ≈ 350°) bir kule
    tx, ty = x + 40 * np.sin(np.radians(350)), y + 40 * np.cos(np.radians(350))
    r, c = dsm.rowcol(tx, ty)
    dsm.values[r - 2 : r + 3, c - 2 : c + 3] = 20.0

    profile = horizon_profile(dsm, x, y, z_observer=1.0)

    assert profile.at(0) < 0  # tek ışın kuleyi kaçırır
    assert profile.sector_max(0, 22.5) > 20  # dilim 337,5°–22,5° kuleyi yakalar
    assert profile.sector_max(180, 22.5) < 0


def test_observer_outside_or_without_ground_is_rejected():
    dsm = flat_dsm()
    with pytest.raises(ValueError):
        horizon_profile(dsm, 0.0, 0.0, z_observer=1.0)
    x, y = center(dsm)
    with pytest.raises(ValueError):
        horizon_profile(dsm, x, y, z_observer=float("nan"))

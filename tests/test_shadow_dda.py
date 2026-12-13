"""Deneysel DDA nokta ışını (`point_sunlit_dda`) testleri: analitik kule,
atlama (tunneling), sınırda başlangıç ve sabit adımın sınırı olma."""
from __future__ import annotations

import numpy as np
import pytest
from rasterio.transform import from_origin

from pantarhei.loaders.ahn import Raster
from pantarhei.shadow import point_sunlit, point_sunlit_dda

from test_shadow import H, ORIGIN_X, ORIGIN_Y, PIXEL, SUNS, edge_distance, probe, tower_scene


def flat(size: int = 40) -> tuple[Raster, np.ndarray]:
    values = np.zeros((size, size))
    return Raster(values=values, transform=from_origin(ORIGIN_X, ORIGIN_Y, PIXEL, PIXEL), crs="EPSG:28992"), values


@pytest.mark.parametrize("h, az", SUNS)
def test_tower_shadow_edge_is_exact(h, az):
    """Sütun modelinde gölge kenarı kesin: kenarın 2 cm önü gölge, 2 cm arkası güneş."""
    dsm, x_c, y_c = tower_scene()
    edge = edge_distance(az) + H / np.tan(np.radians(h))
    for d, expected in ((edge - 0.02, False), (edge + 0.02, True)):
        px, py = probe(x_c, y_c, az, d)
        assert point_sunlit_dda(dsm, px, py, 0.0, h, az).sunlit[0] == expected


def test_grazing_corner_is_caught_but_fixed_step_misses_it():
    """Işın 1 m'lik tek piksel direğin köşesinden ~3 cm geçer: DDA yakalar,
    0,25 m sabit adım atlar (tek yönlü hata: hep 'güneşli')."""
    dsm, values = flat()
    values[10, 20] = 1.0  # piksel: x ∈ [1010, 1010.5], y ∈ [1994.5, 1995]
    az = 45.0  # kuzeydoğuya giden ışın
    u = np.array([1.0, 1.0]) / np.sqrt(2)
    n_in = np.array([-1.0, 1.0]) / np.sqrt(2)  # ışına dik, pikselin içine doğru
    se_corner = np.array([1010.5, 1994.5])
    # Işın güneydoğu köşesinden 2 cm içeriden geçer: kiriş 4 cm. Başlangıç 3,1 m
    # geride; kiriş d ∈ [3,08; 3,12] m, 0,25 m adımın örnekleri (3,0; 3,25) dışında.
    x, y = se_corner + 0.02 * n_in - 3.1 * u
    h = 5.0
    assert not point_sunlit_dda(dsm, x, y, 0.5, h, az).sunlit[0]
    assert point_sunlit(dsm, x, y, 0.5, h, az, step_m=0.25).sunlit[0]


def test_dda_is_the_limit_of_fixed_step():
    """Rastgele şehir: DDA ile 1 mm adım yalnızca 'adım kaçırdı' yönünde ayrışabilir,
    ayrışma oranı çok küçük; 0,25 m adımda tersi (DDA güneş, adım gölge) hiç yok."""
    rng = np.random.default_rng(3)
    size = 80
    values = rng.uniform(0, 0.05, (size, size))
    for _ in range(40):
        r, c = rng.integers(0, size - 4, 2)
        values[r : r + rng.integers(1, 4), c : c + rng.integers(1, 4)] = rng.uniform(1, 8)
    dsm = Raster(values=values, transform=from_origin(ORIGIN_X, ORIGIN_Y, PIXEL, PIXEL), crs="EPSG:28992")
    h = rng.uniform(3, 60, 300)
    az = rng.uniform(0, 360, 300)
    n_more_lit_fine = n_more_lit_coarse = n_total = 0
    for _ in range(15):
        x = ORIGIN_X + rng.uniform(15, 25)
        y = ORIGIN_Y - rng.uniform(15, 25)
        z = 0.3
        exact = point_sunlit_dda(dsm, x, y, z, h, az).sunlit
        fine = point_sunlit(dsm, x, y, z, h, az, step_m=0.001).sunlit
        coarse = point_sunlit(dsm, x, y, z, h, az, step_m=0.25).sunlit
        # Sabit adım, DDA'nın bulmadığı bir gölgeyi asla bulamaz (örnek yüksekliği ≥ giriş yüksekliği).
        assert not np.any(exact & ~fine)
        assert not np.any(exact & ~coarse)
        n_more_lit_fine += int(np.sum(fine & ~exact))
        n_more_lit_coarse += int(np.sum(coarse & ~exact))
        n_total += h.size
    assert n_more_lit_fine <= 0.002 * n_total
    assert n_more_lit_coarse >= n_more_lit_fine


def test_start_on_pixel_boundary_uses_the_pixel_the_ray_enters():
    dsm, values = flat()
    values[10, 19] = 5.0  # sınırın batısındaki piksel (x ∈ [1009.5, 1010])
    x, y = 1010.0, ORIGIN_Y - 5.25  # tam sütun sınırında, satır 10'un ortası
    # Doğuya giden ışın batıdaki yüksek pikseli görmemeli, batıya giden görmeli.
    assert point_sunlit_dda(dsm, x, y, 0.5, 20.0, 90.0).sunlit[0]
    assert not point_sunlit_dda(dsm, x, y, 0.5, 20.0, 270.0).sunlit[0]


def test_start_pixel_counts():
    dsm, values = flat()
    values[10, 20] = 2.0
    x, y = 1010.25, ORIGIN_Y - 5.25  # yüksek pikselin ortası, tepesinin altında
    assert not point_sunlit_dda(dsm, x, y, 1.0, 60.0, 180.0).sunlit[0]
    assert point_sunlit_dda(dsm, x, y, 2.5, 60.0, 180.0).sunlit[0]


def test_edge_open_sky_and_below_horizon():
    dsm, values = flat()
    values[0, :] = 50.0  # kuzey kenarında duvar
    x, y = ORIGIN_X + 10.25, ORIGIN_Y - 10.25
    assert not point_sunlit_dda(dsm, x, y, 0.1, 30.0, 0.0).sunlit[0]  # duvar
    assert point_sunlit_dda(dsm, x, y, 0.1, 30.0, 180.0).sunlit[0]  # güney kenarı: açık gök
    assert not point_sunlit_dda(dsm, x, y, 0.1, -1.0, 180.0).sunlit[0]

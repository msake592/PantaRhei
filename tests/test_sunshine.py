"""M9 güneşlenme haritası (sunshine.py): sentetik sahnede analitik kontroller."""
from __future__ import annotations

import numpy as np
import pytest
from rasterio.transform import from_origin

from pantarhei.loaders.ahn import Raster
from pantarhei.sunshine import ground_mask, sampled_hours, sunshine_map

PIXEL = 0.5


def _scene(size: int = 120):
    dsm = np.zeros((size, size))
    dsm[50:60, 50:60] = 10.0  # 5 m × 5 m, 10 m bina
    dtm = np.zeros((size, size))
    t = from_origin(0.0, size * PIXEL, PIXEL, PIXEL)
    return Raster(dsm, t, "EPSG:28992"), Raster(dtm, t, "EPSG:28992")


def _year(n_days: int = 14):
    """Gün başına 24 saat; Güneş 06–17 arası güneyde 30° yükseklikte, DNI 500 W/m²."""
    hours = np.arange(n_days * 24) % 24
    up = (hours >= 6) & (hours < 18)
    h = np.where(up, 30.0, -10.0)
    az = np.full(h.shape, 180.0)
    dni = np.where(up, 500.0, 0.0)
    return dni, h, az


def test_sampled_hours_picks_whole_days():
    idx = sampled_hours(24 * 10, 3, 1)
    assert idx.size == 24 * 3  # günler 1, 4, 7
    np.testing.assert_array_equal(idx[:24], np.arange(24, 48))
    with pytest.raises(ValueError):
        sampled_hours(25, 1)
    with pytest.raises(ValueError):
        sampled_hours(48, 2, 2)


def test_open_ground_gets_all_sun_hours_and_analytic_beam():
    dsm, dtm = _scene()
    dni, h, az = _year()
    region = (slice(0, 120), slice(0, 120))
    sm = sunshine_map(dsm, dtm, region, dni, h, az)
    # Binanın kuzeyinden uzak, açık zemin pikseli: Güneş her saat görünür.
    assert sm.sunlit_hours[5, 100] == pytest.approx(14 * 12)
    assert sm.beam_kwh_m2[5, 100] == pytest.approx(14 * 12 * 500 * 0.5 / 1000)
    assert sm.sun_up_hours == pytest.approx(14 * 12)
    # Bina zemin değil -> NaN.
    assert np.isnan(sm.sunlit_hours[55, 55])
    # Binanın hemen kuzeyi (Güneş güneyde, gölge boyu 10 / tan 30° ≈ 17 m): hep gölgede.
    assert sm.sunlit_hours[45, 55] == 0.0


def test_day_sampling_is_exact_for_identical_days():
    """Bütün günler aynıysa her k. gün örneklemesi tam yılı birebir verir."""
    dsm, dtm = _scene()
    dni, h, az = _year(14)
    region = (slice(30, 80), slice(30, 80))
    ref = sunshine_map(dsm, dtm, region, dni, h, az, day_stride=1)
    est = sunshine_map(dsm, dtm, region, dni, h, az, day_stride=7, day_offset=3)
    assert est.n_days == 2 and est.weight == pytest.approx(7.0)
    np.testing.assert_allclose(est.sunlit_hours, ref.sunlit_hours, equal_nan=True)
    np.testing.assert_allclose(est.beam_kwh_m2, ref.beam_kwh_m2, equal_nan=True)


def test_ground_mask_uses_object_height_threshold():
    dsm, dtm = _scene(20)
    dsm.values[0, 0] = 0.49
    dsm.values[0, 1] = 0.5
    dtm.values[0, 2] = np.nan
    g = ground_mask(dsm, dtm, (slice(0, 1), slice(0, 3)))
    np.testing.assert_array_equal(g[0], [True, False, False])

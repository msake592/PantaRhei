"""Ortak konum sahnesi (K-033): maskeleme, cisimsiz varyant, geçerlilik, komşuluk."""
from dataclasses import replace

import numpy as np
import pytest
from affine import Affine

from pantarhei.config import SITES, map_center_rd
from pantarhei.loaders.ahn import Raster
from pantarhei.placement import Placement, placement_dose
from pantarhei.reproduce_annual_dose import neighbour_offsets
from pantarhei.sites import CLEAR_MARGIN_M, SITE_WINDOW_HALF_SIZE_M, make_scene

N, PX = 80, 0.5
P = Placement(20.11, 19.94)  # gerçek konum gibi piksel ızgarasına oturmayan merkez


def scene_rasters(object_height=0.0, under_box=0.0):
    dtm = Raster(np.zeros((N, N)), Affine(PX, 0, 0, 0, -PX, N * PX), None)
    r, c = dtm.rowcol(P.x, P.y)
    v = np.zeros((N, N))
    v[r + 1 : r + 3, c - 3] = object_height  # güneybatı köşesine bitişik, taban dışında
    v[r, c] = under_box
    return replace(dtm, values=v), dtm, (r, c)


def test_adjacent_object_kept_in_main_and_removed_in_variant():
    dsm, dtm, (r, c) = scene_rasters(object_height=0.7, under_box=0.3)
    main = make_scene("t", dsm, dtm, P)
    assert main.dsm.values[r, c] == 0.0  # taban maskeli
    assert main.dsm.values[r + 1, c - 3] == 0.7  # cisim gerçek engel
    clear = make_scene("t", dsm, dtm, P, CLEAR_MARGIN_M)
    assert np.all(clear.dsm.values == 0.0)
    assert main.dsm_unmasked.values[r, c] == 0.3  # girdi değişmez


def test_clear_margin_leaves_distant_objects():
    dsm, dtm, (r, c) = scene_rasters()
    v = dsm.values.copy()
    v[r + 8, c] = 1.6
    clear = make_scene("t", replace(dsm, values=v), dtm, P, CLEAR_MARGIN_M)
    assert clear.dsm.values[r + 8, c] == 1.6


def test_invalid_footprint_raises():
    dsm, dtm, _ = scene_rasters(under_box=0.6)
    with pytest.raises(ValueError, match="taban zemin değil"):
        make_scene("t", dsm, dtm, P)


def test_object_only_reduces_dose():
    dsm, dtm, _ = scene_rasters(object_height=0.7)
    h, az = np.array([20.0, 30.0, 45.0]), np.array([225.0, 200.0, 250.0])
    dni = np.full(3, 500.0)
    with_obj = placement_dose(dsm, dtm, P, dni, h, az)
    without = placement_dose(make_scene("t", dsm, dtm, P, CLEAR_MARGIN_M).dsm, dtm, P, dni, h, az)
    assert with_obj.total_kwh < without.total_kwh
    assert without.total_kwh == pytest.approx(sum(f.area_m2 * f.unshaded_kwh_m2 for f in without.faces.values()))


def test_neighbour_offsets():
    offs = neighbour_offsets(2.0, 1.0)
    assert len(offs) == len(set(offs)) == 13 and (0.0, 0.0) in offs
    assert max(np.hypot(*o) for o in offs) <= 2.0


def test_shared_window_buffer():
    """K-014: iki konumdan ortak pencerenin kenarına en az 300 m."""
    mx, my = map_center_rd()
    for s in SITES.values():
        x, y = s.rd()
        assert SITE_WINDOW_HALF_SIZE_M - max(abs(x - mx), abs(y - my)) >= 300.0

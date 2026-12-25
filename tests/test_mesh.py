"""Üçgen ağ (`mesh.py`, K-032) testleri: kapalılık, hacim, bölme, ışın–üçgen."""
from __future__ import annotations

import numpy as np
import pytest

from pantarhei.mesh import (
    SHAPES,
    Mesh,
    box_mesh,
    occluded,
    prism_mesh,
    sloped_top_mesh,
    step_mesh,
    subdivide_facets,
    subdivide_triangle,
)


@pytest.mark.parametrize("name, volume", [("kutu", 3.0), ("basamak", 2.25), ("egik_kapak", 2.5)])
def test_shapes_closed_with_expected_volume(name, volume):
    m = SHAPES[name]()
    m.validate()
    assert m.volume_m3 == pytest.approx(volume, rel=1e-12)


def test_box_facets_match_k010():
    m = box_mesh()
    expected = {"ust": (0, 0, 1, 2.0), "guney": (0, -1, 0, 3.0), "kuzey": (0, 1, 0, 3.0), "dogu": (1, 0, 0, 1.5), "bati": (-1, 0, 0, 1.5), "alt": (0, 0, -1, 2.0)}
    for k, (nx, ny, nz, area) in expected.items():
        assert m.facet_normal(k) == pytest.approx([nx, ny, nz], abs=1e-12)
        assert m.facet_area_m2(k) == pytest.approx(area)
    assert m.is_ground_facet("alt") and not m.is_ground_facet("ust")


def test_sloped_top_tilt():
    n = sloped_top_mesh().facet_normal("egik_ust")
    assert np.degrees(np.arccos(n[2])) == pytest.approx(np.degrees(np.arctan(0.5)), abs=1e-9)
    assert n[1] < 0  # güneye bakar


def test_step_concave_facets():
    m = step_mesh()
    assert m.facet_normal("basamak") == pytest.approx([0, 1, 0], abs=1e-12)
    assert m.facet_area_m2("ust_alcak") == pytest.approx(1.0)
    # L kesitli uç yüz: 0,5·1,5 + 0,5·0,75
    assert m.facet_area_m2("dogu") == pytest.approx(1.125)


def test_validate_rejects_open_and_inverted():
    m = box_mesh()
    keep = m.facet != m.facet_names.index("ust")
    with pytest.raises(ValueError, match="kapalı|Açık"):
        Mesh(m.vertices, m.triangles[keep], m.facet[keep], m.facet_names).validate()
    with pytest.raises(ValueError, match="Hacim"):
        Mesh(m.vertices, m.triangles[:, ::-1], m.facet, m.facet_names).validate()


def test_prism_requires_names():
    with pytest.raises(ValueError):
        prism_mesh([(0, 0), (1, 0), (0, 1)], 1.0, ["a", "b"])


def test_ear_clip_concave_polygon():
    # L biçimli düz çokgen (içbükey köşe) + taban: uç yüz alanı doğru olmalı
    m = step_mesh(low_height_m=0.3, split_ns_m=0.2)
    assert m.facet_area_m2("dogu") == pytest.approx(0.7 * 1.5 + 0.3 * 0.3)


def test_placed_translates_and_rotates():
    m = box_mesh().placed(100.0, 200.0, 5.0, yaw_deg=90.0)
    assert m.volume_m3 == pytest.approx(3.0)
    # yaw 90: "guney" yüzü batıya bakar (M7 kuralı)
    assert m.facet_normal("guney") == pytest.approx([-1, 0, 0], abs=1e-12)
    assert m.vertices[:, 2].min() == pytest.approx(5.0)


@pytest.mark.parametrize("spacing", [None, 0.5, 0.25, 0.1])
def test_subdivision_weights_sum_to_area(spacing):
    for _name, f in SHAPES.items():
        m = f()
        for fs in subdivide_facets(m, spacing).values():
            assert fs.weights_m2.sum() == pytest.approx(fs.area_m2, rel=1e-12)
            # noktalar yüz düzleminde
            p0 = m.corners[m.facet == m.facet_names.index(fs.name)][0, 0]
            assert np.max(np.abs((fs.points - p0) @ np.array(fs.normal_enu))) < 1e-12


def test_subdivide_triangle_count_and_centroid():
    a, b, c = np.zeros(3), np.array([1.0, 0, 0]), np.array([0, 1.0, 0])
    pts, w = subdivide_triangle(a, b, c, 0.5)  # en uzun kenar √2 → k = 3
    assert len(pts) == 9
    assert w.sum() == pytest.approx(0.5)
    # alan ağırlıklı ağırlık merkezi = üçgenin ağırlık merkezi
    assert (w @ pts) / w.sum() == pytest.approx((a + b + c) / 3)


def test_ground_facet_excluded():
    assert "alt" not in subdivide_facets(box_mesh(), 0.25)


def test_occluded_hit_and_miss():
    tri = np.array([[[0.0, -1, -1], [0, 1, -1], [0, 0, 1]]])  # x = 0 düzleminde
    o = np.array([[-1.0, 0, 0], [1.0, 0, 0]])
    d = np.array([[1.0, 0, 0], [0, 1.0, 0]])
    hit = occluded(o, d, tri)
    assert hit.tolist() == [[True, False], [False, False]]  # ikinci başlangıçtan +x ileri: arkada


def test_ray_through_shared_edge_does_not_leak():
    # Kare iki üçgen; ışın tam ortak köşegenden geçer
    corners = np.array([[[0.0, 0, 0], [1, 0, 0], [1, 1, 0]], [[0.0, 0, 0], [1, 1, 0], [0, 1, 0]]])
    o = np.array([[0.5, 0.5, 1.0], [0.25, 0.25, 1.0], [0.0, 0.0, 1.0]])
    assert occluded(o, np.array([[0, 0, -1.0]]), corners).all()

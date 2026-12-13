"""M7 parametrik yerleştirme testleri (sentetik DSM/DTM, ağ gerekmez)."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest
from rasterio.transform import from_origin

from pantarhei.dose import box_dose
from pantarhei.loaders.ahn import Raster
from pantarhei.placement import (
    DOSE_FACES,
    Placement,
    check_site,
    evaluate_many,
    footprint_pixels,
    load_config,
    masked_dsm,
    placement_dose,
    rotate_enu,
    rotated_face,
)

PIXEL = 0.5
OX, OY = 1000.0, 2000.0
SIZE = 400  # 200 m pencere
# Kutu merkezi piksel sınırlarına denk gelmesin (döndürmede sınır belirsizliği olmasın).
XC, YC = OX + SIZE / 2 * PIXEL + 0.1, OY - SIZE / 2 * PIXEL - 0.07

rng = np.random.default_rng(7)
N = 300
H = rng.uniform(-5, 60, N)
AZ = rng.uniform(0, 360, N)
DNI = rng.uniform(0, 900, N)


def raster(values: np.ndarray) -> Raster:
    return Raster(values=values, transform=from_origin(OX, OY, PIXEL, PIXEL), crs="EPSG:28992")


def scene() -> tuple[Raster, Raster]:
    """Düz zemin + kutunun güneybatısında 6 m'lik bir blok + doğusunda 3 m'lik duvar."""
    dtm = np.zeros((SIZE, SIZE))
    dsm = dtm.copy()
    r0 = int((OY - (YC - 6)) / PIXEL)
    c0 = int((XC - 5 - OX) / PIXEL)
    dsm[r0 : r0 + 4, c0 : c0 + 4] = 6.0
    c1 = int((XC + 4 - OX) / PIXEL)
    dsm[r0 - 30 : r0 + 10, c1 : c1 + 2] = 3.0
    return raster(dsm), raster(dtm)


def total(res) -> float:
    return sum(f.area_m2 * f.shaded_kwh_m2 for f in res.values())


def test_rotation_convention():
    # Güneye bakan normal 90° (saat yönü) dönünce batıya bakar.
    assert np.allclose(rotate_enu(np.array([0.0, -1.0, 0.0]), 90.0), [-1.0, 0.0, 0.0])
    assert np.allclose(rotate_enu(np.array([1.0, 0.0, 0.0]), 90.0), [0.0, -1.0, 0.0])
    f = rotated_face(next(f for f in DOSE_FACES if f.key == "guney"), 90.0)
    assert f.azimuth_deg == pytest.approx(270.0)


@pytest.mark.parametrize("spacing", [0.25, None])
def test_yaw0_matches_m5_box_dose(spacing):
    dsm, dtm = scene()
    p = Placement(XC, YC)
    res = placement_dose(dsm, dtm, p, DNI, H, AZ, spacing_m=spacing)
    ref = box_dose(dsm, XC, YC, 0.0, DNI, H, AZ, spacing_m=spacing, faces=DOSE_FACES)
    assert res.check.valid
    for k, d in ref.items():
        assert res.faces[k].shaded_kwh_m2 == d.shaded_kwh_m2
        assert res.faces[k].unshaded_kwh_m2 == d.unshaded_kwh_m2


def test_yaw90_unshaded_faces_swap():
    dsm, dtm = raster(np.zeros((SIZE, SIZE))), raster(np.zeros((SIZE, SIZE)))
    a = placement_dose(dsm, dtm, Placement(XC, YC, 0.0), DNI, H, AZ, spacing_m=None)
    b = placement_dose(dsm, dtm, Placement(XC, YC, 90.0), DNI, H, AZ, spacing_m=None)
    # yaw 90: guney -> batı, dogu -> güney, kuzey -> doğu, bati -> kuzey; üst aynı.
    for k_rot, k_ref in [("guney", "bati"), ("dogu", "guney"), ("kuzey", "dogu"), ("bati", "kuzey"), ("ust", "ust")]:
        assert b.faces[k_rot].unshaded_kwh_m2 == pytest.approx(a.faces[k_ref].unshaded_kwh_m2, rel=1e-12)
    # Gölgesiz toplam yönelime bağlı; per-m² yüz dozları yer değiştirir, alanlar değişmez.
    assert b.faces["guney"].area_m2 == a.faces["guney"].area_m2


def test_yaw180_total_symmetry_with_shading():
    dsm, dtm = scene()
    a = placement_dose(dsm, dtm, Placement(XC, YC, 0.0), DNI, H, AZ, spacing_m=0.25)
    b = placement_dose(dsm, dtm, Placement(XC, YC, 180.0), DNI, H, AZ, spacing_m=0.25)
    assert a.total_kwh < sum(f.area_m2 * f.unshaded_kwh_m2 for f in a.faces.values())  # gölge var
    assert b.total_kwh == pytest.approx(a.total_kwh, rel=1e-9)
    assert b.faces["guney"].shaded_kwh_m2 == pytest.approx(a.faces["kuzey"].shaded_kwh_m2, rel=1e-9)


def test_footprint_pixel_count():
    dsm = raster(np.zeros((SIZE, SIZE)))
    rr, _ = footprint_pixels(dsm, Placement(XC, YC, 0.0))
    assert rr.size == 8  # 2 × 1 m / 0,25 m² ; merkez sınırda değil
    for yaw in (30.0, 45.0, 117.0):
        rr, _ = footprint_pixels(dsm, Placement(XC, YC, yaw))
        assert abs(rr.size - 8) <= 4  # döndürülmüş taban ızgaraya oturmaz; alan ~8 piksel


def test_mask_removes_low_object_under_box():
    # Kutunun altında 0,3 m'lik alçak cisim (zemin eşiği 0,5 m'nin altında): geçerli,
    # maskelenmezse yüzlerin alt sırası kendi tabanından gölge alırdı.
    dtm = raster(np.zeros((SIZE, SIZE)))
    flat = placement_dose(dtm, dtm, Placement(XC, YC), DNI, H, AZ, spacing_m=0.25)
    v = np.zeros((SIZE, SIZE))
    p = Placement(XC, YC)
    rr, cc = footprint_pixels(dtm, p, 0.25)
    v[rr, cc] = 0.3
    bump = raster(v)
    res = placement_dose(bump, dtm, p, DNI, H, AZ, spacing_m=0.25)
    assert res.check.valid
    unmasked = box_dose(bump, XC, YC, 0.0, DNI, H, AZ, spacing_m=0.25, faces=DOSE_FACES)
    # Maskeli sonuç düz zeminle birebir aynı değil (genişletilmiş halka maskelenmez) ama
    # maskesizden daha güneşli; taban pikselleri DTM'e iner.
    assert total(unmasked) < res.total_kwh <= flat.total_kwh + 1e-9
    m = masked_dsm(bump, dtm, p)
    fr, fc = footprint_pixels(dtm, p)
    assert np.all(m.values[fr, fc] == 0.0)
    assert np.all(bump.values[fr, fc] == 0.3)  # girdi değişmez


def test_mask_exact_when_object_only_in_footprint():
    dtm = raster(np.zeros((SIZE, SIZE)))
    p = Placement(XC, YC, 30.0)
    v = np.zeros((SIZE, SIZE))
    rr, cc = footprint_pixels(dtm, p)
    v[rr, cc] = 0.4
    res = placement_dose(raster(v), dtm, p, DNI, H, AZ, spacing_m=0.5)
    flat = placement_dose(dtm, dtm, p, DNI, H, AZ, spacing_m=0.5)
    assert res.total_kwh == flat.total_kwh


def test_invalid_placements_are_nan_not_zero():
    dtm0 = np.zeros((SIZE, SIZE))
    p = Placement(XC, YC)
    # Ağaç tabanın hemen yanında (genişletilmiş halkada).
    v = dtm0.copy()
    rr, cc = footprint_pixels(raster(dtm0), p, 0.25)
    v[rr.max(), cc.max()] = 2.0
    r = placement_dose(raster(v), raster(dtm0), p, DNI, H, AZ, spacing_m=None)
    assert not r.check.valid and r.check.reason == "taban zemin değil"
    assert math.isnan(r.total_kwh) and r.faces == {}
    # Merkezde DTM yok (bina/su).
    t = dtm0.copy()
    t[raster(dtm0).rowcol(XC, YC)] = np.nan
    r = placement_dose(raster(dtm0), raster(t), p, DNI, H, AZ, spacing_m=None)
    assert not r.check.valid and r.check.reason == "merkezde DTM yok"
    # Pencere dışı.
    r = check_site(raster(dtm0), raster(dtm0), Placement(OX - 5, OY + 5))
    assert not r.valid


def test_pedestal_raises_box_out_of_shadow():
    # Kutunun güneyinde 1 m'lik alçak duvar: kaide yükseldikçe güney yüzü dozu artar.
    v = np.zeros((SIZE, SIZE))
    row = int((OY - (YC - 2.0)) / PIXEL)
    v[row : row + 2, :] = 1.0
    dtm = raster(np.zeros((SIZE, SIZE)))
    doses = [
        placement_dose(raster(v), dtm, Placement(XC, YC, pedestal_m=ped), DNI, H, AZ, spacing_m=0.5)
        .faces["guney"].shaded_kwh_m2
        for ped in (0.0, 0.5, 2.0)
    ]
    assert doses[0] < doses[1] < doses[2]
    with pytest.raises(ValueError):
        Placement(XC, YC, pedestal_m=-1.0)


def test_evaluate_many_parallel_equals_serial():
    dsm, dtm = scene()
    ps = [Placement(XC + dx, YC + dy, yaw) for dx, dy, yaw in [(0, 0, 0), (3, -2, 45), (-4, 5, 90), (1, 1, 10)]]
    serial = evaluate_many(dsm, dtm, ps, DNI, H, AZ, None, workers=1)
    par = evaluate_many(dsm, dtm, ps, DNI, H, AZ, None, workers=2)
    np.testing.assert_array_equal([r.total_kwh for r in serial], [r.total_kwh for r in par])  # NaN = NaN
    assert any(not r.check.valid for r in serial) and any(r.check.valid for r in serial)


def test_load_config_repo_file():
    cfg = load_config(Path(__file__).resolve().parents[1] / "configs" / "m7_placement.toml")
    assert cfg.box.length_ew_m == 2.0 and cfg.pedestal_m == 0.0
    assert cfg.map.x_min < cfg.map.x_max and cfg.map.grid_m > 0
    names = [n for n, _ in cfg.placements]
    assert "golgeli" in names and "acik" in names

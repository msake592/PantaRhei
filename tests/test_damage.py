"""M10 hasar modeli: analitik testler (laboratuvar koşullarını geri üretme, birikim, döngü)."""
from __future__ import annotations

import math

import numpy as np
import pytest

from pantarhei.damage import (
    DEFAULT_MATERIAL,
    arrhenius,
    criterion_dose,
    criterion_doses,
    cyclic_failure_time_h,
    damage_rate,
    failure_time_h,
    load_material,
    outside_range_share,
    piecewise_damage_rate,
    segment_activation_kj_mol,
)


@pytest.fixture(scope="module")
def mat():
    return load_material(DEFAULT_MATERIAL)


def test_material_file_matches_source_tables(mat):
    assert (mat.ea_kj_mol, mat.ea_sd_kj_mol, mat.p, mat.p_sd) == (30.2, 0.5, 0.79, 0.05)
    assert [(pt.temp_c, pt.time_to_failure_h, pt.dose_mj_m2) for pt in mat.lab] == [
        (50.0, 192.0, 41.6), (40.0, 408.0, 88.4), (30.0, 456.0, 98.8)]
    # doz / süre = 60,19 W/m² (makalede "61 W/m²")
    for pt in mat.lab:
        assert pt.irradiance_w_m2 == pytest.approx(60.185, abs=0.01)
    assert mat.band_nm == (295.0, 400.0)
    assert mat.outdoor["time_to_failure_h"] == 1512.0
    assert mat.outdoor["acceptance_ratio"] == [0.67, 1.5]


def test_lab_point_reproduces_its_own_failure_time(mat):
    """Sabit laboratuvar koşulu, kendi Q_i'siyle tam laboratuvar süresini verir."""
    for pt, q in zip(mat.lab, criterion_doses(mat)):
        rate = damage_rate(np.full(2000, pt.irradiance_w_m2), np.full(2000, pt.temp_c), mat.ea_kj_mol, mat.p)
        assert failure_time_h(rate, q) == pytest.approx(pt.time_to_failure_h, rel=1e-9)


def test_criterion_dose_gmean_and_bounds(mat):
    q = criterion_doses(mat)
    assert criterion_dose(mat) == pytest.approx(math.exp(np.mean(np.log(q))))
    assert criterion_dose(mat, which="min") == q.min() < criterion_dose(mat) < q.max() == criterion_dose(mat, which="max")
    with pytest.raises(ValueError):
        criterion_dose(mat, which="median")


def test_piecewise_model_hits_all_lab_points(mat):
    for pt in mat.lab:
        r = piecewise_damage_rate(np.full(1000, pt.irradiance_w_m2), np.full(1000, pt.temp_c), mat)
        assert failure_time_h(r, 1.0) == pytest.approx(pt.time_to_failure_h, rel=1e-9)


def test_piecewise_extrapolates_with_end_segment_slopes(mat):
    lo, hi = segment_activation_kj_mol(mat)
    assert lo == pytest.approx(8.8, abs=0.1) and hi == pytest.approx(63.4, abs=0.1)
    i = np.array([50.0, 50.0])
    r20, r30 = piecewise_damage_rate(i, np.array([20.0, 30.0]), mat)
    assert r20 / r30 == pytest.approx(arrhenius(20.0, lo) / arrhenius(30.0, lo), rel=1e-9)
    r50, r60 = piecewise_damage_rate(i, np.array([50.0, 60.0]), mat)
    assert r60 / r50 == pytest.approx(arrhenius(60.0, hi) / arrhenius(50.0, hi), rel=1e-9)


def test_damage_rate_scaling():
    r = damage_rate(np.array([10.0, 20.0, 10.0]), np.array([30.0, 30.0, 40.0]), 30.2, 0.79)
    assert r[1] / r[0] == pytest.approx(2**0.79)
    assert r[2] / r[0] == pytest.approx(math.exp(30.2e3 / 8.314462618 * (1 / 303.15 - 1 / 313.15)))
    assert damage_rate(np.array([-5.0]), np.array([30.0]), 30.2, 0.79)[0] == 0.0
    assert np.isnan(damage_rate(np.array([np.nan]), np.array([30.0]), 30.2, 0.79)[0])
    with pytest.raises(ValueError):
        damage_rate(np.array([1.0]), np.array([30.0]), 30.2, 0.0)


def test_failure_time_interpolates_and_reports_not_reached():
    r = np.array([1.0, 1.0, 2.0, 2.0])
    assert failure_time_h(r, 3.0) == pytest.approx(2.5)
    assert failure_time_h(r, 1.0) == pytest.approx(1.0)
    assert math.isnan(failure_time_h(r, 100.0))
    assert math.isnan(failure_time_h(np.array([1.0, np.nan]), 0.5))


def test_cyclic_failure_time():
    r = np.ones(8760)
    assert cyclic_failure_time_h(r, 100.0, 5000) == pytest.approx(100.0)
    assert cyclic_failure_time_h(r, 2.5 * 8760, 0) == pytest.approx(2.5 * 8760)
    # yalnız ilk yarı yıl hasar alıyorsa: ikinci yarıda başlayan, bekler
    half = np.r_[np.ones(4380), np.zeros(4380)]
    assert cyclic_failure_time_h(half, 10.0, 0) == pytest.approx(10.0)
    assert cyclic_failure_time_h(half, 10.0, 4380) == pytest.approx(4380 + 10.0)
    assert math.isnan(cyclic_failure_time_h(np.zeros(10), 1.0, 0))


def test_outside_range_share():
    s = outside_range_share(np.array([1.0, 2.0, 3.0, 4.0]), np.array([20.0, 35.0, 55.0, 30.0]), 30.0, 50.0)
    assert s == {"below": pytest.approx(0.1), "above": pytest.approx(0.3)}


def test_rate_is_per_element(mat):
    """Nokta × saat dizileri: her eleman kendi sıcaklığıyla (Arrhenius dışbükey, önce ortalama alınmaz)."""
    uv = np.full((2, 3), 30.0)
    t = np.array([[20.0, 20.0, 20.0], [60.0, 60.0, 60.0]])
    per_elem = damage_rate(uv, t, mat.ea_kj_mol, mat.p).mean(axis=0)
    from_mean_t = damage_rate(uv[0], t.mean(axis=0), mat.ea_kj_mol, mat.p)
    assert np.all(per_elem > from_mean_t)


def test_failure_time_zero_threshold_is_zero():
    assert failure_time_h(np.array([0.0, 1.0, 1.0]), 0.0) == 0.0

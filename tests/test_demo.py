"""M9 demo karşılaştırıcısı: tolerans ve atlanan dallar."""
from __future__ import annotations

import pytest

from pantarhei.demo import compare, number_tolerance


def test_tolerance_is_last_digit_or_relative():
    assert number_tolerance(17.53) == pytest.approx(0.01753 + 1e-12)  # %0,1 > 0,01
    assert number_tolerance(722822.2) == pytest.approx(722.8222 + 1e-12)  # %0,1
    assert number_tolerance(2.5) == pytest.approx(0.1 + 1e-12)  # son basamak 0,1
    assert number_tolerance(0.0079) == pytest.approx(1e-4 + 1e-12)
    assert number_tolerance(2.0) == pytest.approx(0.1 + 1e-12)
    assert number_tolerance(53) == pytest.approx(1.0 + 1e-12)


def test_compare_passes_on_rounding_and_flags_real_differences():
    ref = {"a": 17.5, "b": [1.0, "x"], "c": {"d": 3}, "solweig": {"m": 1.0}}
    ok = compare({"a": 17.6, "b": [1.0, "x"], "c": {"d": 3}, "solweig": None}, ref)
    assert ok.ok and ok.skipped == ["/solweig"]
    bad = compare({"a": 17.7, "b": [1.0, "y"], "c": {"d": 3}}, ref)
    assert len(bad.mismatches) == 2 and not bad.ok
    assert not compare({"a": 17.5, "b": [1.0]}, ref).ok  # liste uzunluğu


def test_nothing_checked_is_not_a_pass():
    assert not compare({}, {"x": 1.0}).ok

"""M10 UV bant dönüşümü: yamuk integrali (analitik) ve SPECTRL2 oranlarının fiziksel yönü."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pantarhei.spectral import BandRatios, band_integral, convert_band


def test_band_integral_constant_and_linear():
    wl = np.array([300.0, 310.0, 320.0, 380.0, 390.0, 400.0])
    assert band_integral(wl, np.ones(6), 315.0, 400.0) == pytest.approx(85.0)
    lin = wl - 300.0  # E = λ − 300: ∫_305^385 = (85² − 5²)/2
    assert band_integral(wl, lin, 305.0, 385.0) == pytest.approx((85**2 - 5**2) / 2)
    two = np.stack([np.ones(6), 2 * np.ones(6)], axis=1)
    assert np.allclose(band_integral(wl, two, 300.0, 400.0), [100.0, 200.0])
    with pytest.raises(ValueError):
        band_integral(wl, np.ones(6), 295.0, 400.0)


def test_convert_band():
    r = BandRatios((295.0, 400.0), np.array([1.0, 1.1]), np.array([1.2, 1.3]))
    out = convert_band(np.array([[10.0, 10.0]]), np.array([[5.0, 0.0]]), r)
    assert np.allclose(out, [[16.0, 11.0]])


def test_spectrl2_ratios_physical_direction():
    pytest.importorskip("pvlib")
    from pantarhei.spectral import spectrl2_band_ratios

    times = pd.DatetimeIndex(["2016-06-21 12:00", "2016-06-21 12:00", "2016-06-21 12:00"], tz="UTC")
    elev = np.array([70.0, 30.0, 10.0])
    res = spectrl2_band_ratios(times, elev, np.full(3, 101325.0), np.full(3, 20.0), np.full(3, 60.0),
                               ((295.0, 400.0), (295.0, 385.0)))
    wide, narrow = res[(295.0, 400.0)], res[(295.0, 385.0)]
    # 300–400 ⊃ 315–400: oran > 1; UV-B payı Güneş alçaldıkça azalır; difüz daha kısa dalgalı.
    assert np.all(wide.beam > 1.0) and np.all(wide.diffuse > wide.beam)
    assert wide.beam[0] > wide.beam[1] > wide.beam[2]
    assert np.all(wide.beam < 1.05)
    # 295–385 bandı 385–400'ü kaçırır: yüksek Güneşte 295–400'ün ~%70–80'i, alçakta daha az
    frac = narrow.beam / wide.beam
    assert 0.7 < frac[0] < 0.85 and frac[0] > frac[1] > frac[2] > 0.4

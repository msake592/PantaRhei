import math

import pandas as pd
import pytest

from pantarhei.loaders import pvgis


def make_payload(times: list[str], dni: list) -> dict:
    """PVGIS TMY JSON biçiminde küçük, yapay bir içerik üretir."""
    rows = [
        {
            "time(UTC)": t,
            "T2m": 10.0,
            "G(h)": 100.0,
            "Gb(n)": d,
            "Gd(h)": 50.0,
            "WS10m": 3.0,
            "RH": 80.0,
            "IR(h)": 300.0,
            "SP": 101300.0,
        }
        for t, d in zip(times, dni)
    ]
    return {
        "inputs": {
            "location": {
                "latitude": 52.09,
                "longitude": 5.06,
                "elevation": 1.0,
                "irradiance_time_offset": 0.18,
            },
            "meteo_data": {"radiation_db": "PVGIS-SARAH3", "use_horizon": False},
        },
        "outputs": {
            "months_selected": [{"month": 1, "year": 2019}],
            "tmy_hourly": rows,
        },
    }


def full_year_times() -> list[str]:
    """Her ayı farklı bir yıldan gelen, eksiksiz 8760 saatlik zaman listesi."""
    times = []
    for month in range(1, 13):
        year = 2005 + month  # aylara göre karışık yıllar, TMY'deki gibi
        start = pd.Timestamp(year=2001, month=month, day=1)
        end = start + pd.offsets.MonthBegin(1)
        for t in pd.date_range(start, end, freq="h", inclusive="left"):
            times.append(t.replace(year=year).strftime("%Y%m%d:%H%M"))
    return times


def test_parse_columns_units_and_utc():
    payload = make_payload(["20190101:1100", "20190101:1200"], [10.0, 20.0])
    tmy = pvgis.parse_tmy(payload, require_full_year=False)

    assert list(tmy.data.columns) == list(pvgis.COLUMNS.values())
    assert str(tmy.data.index.tz) == "UTC"
    assert tmy.data.index[1] == pd.Timestamp("2019-01-01 12:00", tz="UTC")
    assert tmy.data["dni_w_m2"].tolist() == [10.0, 20.0]
    assert tmy.radiation_db == "PVGIS-SARAH3"
    assert tmy.use_horizon is False
    assert tmy.irradiance_time_offset_h == pytest.approx(0.18)


def test_missing_values_stay_nan_not_zero():
    payload = make_payload(["20190101:1100", "20190101:1200"], [None, 20.0])
    tmy = pvgis.parse_tmy(payload, require_full_year=False)

    assert math.isnan(tmy.data["dni_w_m2"].iloc[0])
    assert tmy.missing_counts()["dni_w_m2"] == 1


def test_missing_column_raises():
    payload = make_payload(["20190101:1100"], [10.0])
    del payload["outputs"]["tmy_hourly"][0]["Gb(n)"]
    with pytest.raises(ValueError, match="eksik sütunlar"):
        pvgis.parse_tmy(payload, require_full_year=False)


def test_full_year_with_mixed_years_is_valid():
    times = full_year_times()
    assert len(times) == 8760
    tmy = pvgis.parse_tmy(make_payload(times, [0.0] * len(times)))
    assert len(tmy.data) == 8760


def test_missing_hour_is_rejected():
    times = full_year_times()
    del times[100]
    times.append(times[-1])  # sayı 8760 kalsın ama bir saat tekrarlansın
    with pytest.raises(ValueError, match="sıralı ve eksiksiz"):
        pvgis.validate_full_year(pd.to_datetime(times, format="%Y%m%d:%H%M", utc=True))


def test_wrong_length_is_rejected():
    times = full_year_times()[:-1]
    with pytest.raises(ValueError, match="8760"):
        pvgis.validate_full_year(pd.to_datetime(times, format="%Y%m%d:%H%M", utc=True))


@pytest.mark.network
def test_download_real_tmy(tmp_path):
    path = pvgis.download_tmy(52.0947, 5.0601, False, tmp_path / "tmy.json")
    tmy = pvgis.load_tmy(path)
    assert len(tmy.data) == 8760
    assert tmy.use_horizon is False


def _series_payload(mounting: str, times: list[str], gb: list, gd: list) -> dict:
    ms = {"two_axis": {}} if mounting == "two_axis" else {"fixed": {"slope": {"value": 0}, "azimuth": {"value": 0}}}
    return {
        "inputs": {
            "location": {"latitude": 25.47, "longitude": -80.48, "elevation": 8.0},
            "meteo_data": {"radiation_db": "PVGIS-ERA5"},
            "mounting_system": ms,
        },
        "outputs": {"hourly": [
            {"time": t, "Gb(i)": b, "Gd(i)": d, "Gr(i)": 0.0, "H_sun": 30.0, "T2m": 25.0, "WS10m": 2.0, "Int": 0}
            for t, b, d in zip(times, gb, gd)
        ]},
    }


def test_parse_series_combines_horizontal_and_two_axis():
    times = ["20160803:1630", "20160803:1730"]
    s = pvgis.parse_series(_series_payload("horizontal", times, [300.0, None], [100.0, 90.0]),
                           _series_payload("two_axis", times, [600.0, 500.0], [150.0, 140.0]))
    assert list(s.data["dni_w_m2"]) == [600.0, 500.0]
    assert s.data["ghi_w_m2"].iloc[0] == 400.0
    assert math.isnan(s.data["ghi_w_m2"].iloc[1])  # eksik NaN kalır
    assert s.data.index[0] == pd.Timestamp("2016-08-03 16:30", tz="UTC")


def test_parse_series_rejects_mismatch():
    h = _series_payload("horizontal", ["20160803:1630"], [1.0], [1.0])
    t = _series_payload("two_axis", ["20160803:1730"], [1.0], [1.0])
    with pytest.raises(ValueError):
        pvgis.parse_series(h, t)
    with pytest.raises(ValueError):
        pvgis.parse_series(t, t)

"""Karo haritası: ızgara hizası, değer eşdeğerliği, durum önceliği, sayfa dosyası."""
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from rasterio.transform import from_origin
from shapely.geometry import box as rectangle

pytest.importorskip("pvlib")

from pantarhei import ground, tiles
from pantarhei.build_tiles import write_index
from pantarhei.config import wgs84_to_rd
from pantarhei.damage import load_material
from pantarhei.loaders.ahn import RD_NEW, Raster
from pantarhei.loaders.bgt import GroundFeature, GroundWindow
from pantarhei.placement import Placement, placement_dose
from pantarhei.region import load_region

ROOT = Path(__file__).resolve().parents[1]
UTRECHT = load_region(ROOT / "configs" / "regions" / "utrecht.toml")
X0, Y0 = 132500.0, 456300.0  # sahnenin sol alt köşesi


def scene(wall=False):
    """60 × 60 m düz zemin; istenirse güneyde 6 m yüksek duvar."""
    dtm = np.zeros((120, 120))
    dsm = dtm.copy()
    if wall:
        dsm[70:74, 30:90] = 6.0  # merkezin 5–7 m güneyi
    t = from_origin(X0, Y0 + 60, 0.5, 0.5)
    return Raster(dsm, t, RD_NEW), Raster(dtm, t, RD_NEW)


@pytest.fixture(scope="module")
def inputs():
    """Yapay yıl: hava sabit, ışınım basit; yalnız hesap zincirini sınar."""
    idx = pd.date_range("2019-01-01", periods=8760, freq="h", tz="UTC")
    from pantarhei.irradiance import TMY_OFFSET_MINUTES
    from pantarhei.solar import tmy_solar_position

    s = np.sin(np.radians(np.maximum(tmy_solar_position(idx, UTRECHT.lat, UTRECHT.lon, TMY_OFFSET_MINUTES).apparent_elevation_deg, 0)))
    dni, dhi = 850.0 * s**0.3, 120.0 * s
    tmy = pd.DataFrame(
        {"dni_w_m2": dni, "dhi_w_m2": dhi, "ghi_w_m2": dni * s + dhi, "temp_air_c": 12.0, "wind_speed_m_s": 3.0,
         "rel_humidity_pct": 75.0, "lw_down_w_m2": 320.0, "pressure_pa": 101325.0}, index=idx)
    return tiles.damage_inputs(tmy, UTRECHT.lat, UTRECHT.lon, load_material(ROOT / "configs/materials/hdpe_ref_fairbrother2019.toml"))


def test_grid_is_on_whole_rd_metres():
    g = tiles.tile_grid(UTRECHT)
    assert (g.x_min, g.y_max, g.n_cols, g.n_rows) == (132534.0, 456402.0, 100, 150)
    assert g.center(0, 0) == (132534.5, 456401.5)
    assert all(g.tile_of(*g.center(r, c)) == (r, c) for r, c in ((0, 0), (149, 99), (70, 3)))
    # Merkezi yarım metrede olan bölge: karolar yine tam metrede ve alanın içinde.
    half = replace(UTRECHT, lat=UTRECHT.lat + 0.5 / 111258.0, width_m=99.0)
    g2, (x0, y0, x1, y1) = tiles.tile_grid(half), half.extent_rd
    assert g2.x_min % 1 == 0 and g2.y_max % 1 == 0
    assert x0 <= g2.x_min and g2.x_min + g2.n_cols <= x1 and y0 <= g2.y_max - g2.n_rows and g2.y_max <= y1


def test_beam_matches_m7_dose(inputs):
    dsm, dtm = scene(wall=True)
    p = Placement(X0 + 30.5, Y0 + 30.5, 90.0)
    w = inputs.weather
    ref = placement_dose(dsm, dtm, p, w.dni_w_m2, w.elevation_deg, w.azimuth_deg, None).total_kwh
    assert tiles.placement_value(dsm, dtm, p, inputs).beam_kwh == pytest.approx(ref, rel=1e-12)


def test_open_field_equals_reference_and_wall_slows(inputs):
    p = Placement(X0 + 30.5, Y0 + 30.5)
    open_ = tiles.placement_value(*scene(), p, inputs)
    ref = tiles.placement_value(*scene(wall=True), p, inputs, unshaded=True)
    wall = tiles.placement_value(*scene(wall=True), p, inputs)
    assert open_.rates == pytest.approx(ref.rates, rel=1e-6)
    assert open_.beam_kwh == pytest.approx(ref.beam_kwh, rel=1e-6)
    assert all(a < b for a, b in zip(wall.rates, open_.rates)) and wall.beam_kwh < open_.beam_kwh


def test_parallel_equals_serial(inputs):
    dsm, dtm = scene(wall=True)
    jobs = [(Placement(X0 + 28.5 + i, Y0 + 30.5), None) for i in range(4)]
    assert tiles.evaluate(dsm, dtm, inputs, jobs, 2) == tiles.evaluate(dsm, dtm, inputs, jobs, 1)


def test_status_priority_and_unknown():
    dsm, dtm = scene(wall=True)
    rules = ground.load_rules(ROOT / "configs" / "ground_bans.toml")
    bounds = (X0, Y0, X0 + 60, Y0 + 60)
    water = GroundFeature("waterdeel", None, 0, rectangle(X0 + 20, Y0 + 20, X0 + 40, Y0 + 26))
    window = GroundWindow(bounds, (water,))
    check = lambda x, y, w=window: tiles.tile_status(dsm, dtm, Placement(X0 + x, Y0 + y), w, rules)  # noqa: E731
    assert check(30.5, 35.5) == (tiles.OK, ())
    assert check(30.5, 24.5)[0] == tiles.BANNED  # hem duvar hem su: yasak öne geçer
    assert check(18.5, 24.5) == (tiles.NOT_FLAT, ("taban zemin değil",))
    assert check(30.5, 35.5, GroundWindow((X0, Y0, X0 + 30, Y0 + 60), ()))[0] == tiles.UNKNOWN


def test_missing_weather_raises(inputs):
    with pytest.raises(ValueError, match="eksik"):
        tiles.damage_inputs(pd.DataFrame({"dni_w_m2": [np.nan]}), 52.0, 5.0, inputs.material)


def test_affine_matches_projection_within_1_cm():
    (ax, bx, cx), (ay, by, cy) = tiles.wgs84_affine(UTRECHT)
    for dlat, dlon in ((7e-4, 8e-4), (-7e-4, 8e-4), (7e-4, -8e-4)):  # ~80 m, ~55 m: alanın köşeleri
        x, y = wgs84_to_rd(UTRECHT.lat + dlat, UTRECHT.lon + dlon)
        assert ax + bx * dlat + cx * dlon == pytest.approx(x, abs=0.01)
        assert ay + by * dlat + cy * dlon == pytest.approx(y, abs=0.01)


def test_index_lists_region_files(tmp_path):
    (tmp_path / "b.js").write_text('(window.PANTARHEI = window.PANTARHEI || {})["b"] = {"key":"b","name":"B = x"};\n', encoding="utf-8")
    write_index(tmp_path)
    write_index(tmp_path)  # index.js'in kendisi okunmaz
    text = (tmp_path / "index.js").read_text(encoding="utf-8")
    assert json.loads(text.split(" = ", 1)[1].rstrip(";\n")) == [{"key": "b", "name": "B = x"}]


@pytest.mark.parametrize("path", sorted((ROOT / "web" / "data").glob("[!i]*.js")), ids=lambda p: p.stem)
def test_committed_page_data_is_consistent(path):
    d = json.loads(path.read_text(encoding="utf-8").split("] = ", 1)[1].rstrip(";\n"))
    n = d["grid"]["cols"] * d["grid"]["rows"]
    for y in d["yaws"]:
        assert len(y["status"]) == len(y["reason"]) == n
        for m in (*tiles.TEMP_MODELS, "beam"):
            # Değer yalnız uygun karoda vardır; diğerleri null (0 değil).
            assert [v is not None for v in y[m]] == [s == "0" for s in y["status"]]

"""Bölge ayarı: pilotla eşdeğerlik, denetimler, veri klasörlerinin ayrılığı."""
from dataclasses import replace
from pathlib import Path

import pytest

from pantarhei import fetch
from pantarhei.config import SITES, map_center_rd
from pantarhei.placement import load_config
from pantarhei.region import load_region

CONFIGS = Path(__file__).resolve().parents[1] / "configs"
UTRECHT = load_region(CONFIGS / "regions" / "utrecht.toml")
VALKENBURG = load_region(CONFIGS / "regions" / "valkenburg.toml")


def test_utrecht_equals_previous_constants():
    # M7 kanıtının girdileri: alan, pencere merkezi ve Güneş konumu birebir aynı kalmalı.
    assert UTRECHT.extent_rd == (132534.0, 456252.0, 132634.0, 456402.0)
    assert UTRECHT.center_rd == map_center_rd()
    assert UTRECHT.lat == sum(s.lat for s in SITES.values()) / len(SITES)
    assert UTRECHT.lon == sum(s.lon for s in SITES.values()) / len(SITES)
    assert UTRECHT.buffer_m == 285.0


def test_regions_do_not_share_raw_files():
    raw = Path("data/raw")
    a, b = UTRECHT.raw_dir(raw), VALKENBURG.raw_dir(raw)
    assert a == raw  # M4–M11 betikleri pilot veriyi kökte arar
    assert b == raw / "valkenburg"
    assert fetch.tmy_path(a, False) != fetch.tmy_path(b, False)


@pytest.mark.parametrize("path", sorted((CONFIGS / "regions").glob("*.toml")), ids=lambda p: p.stem)
def test_repo_region_files_load(path):
    assert load_region(path).key == path.stem


@pytest.mark.parametrize(
    "change, match",
    [
        ({"lat": 48.8566, "lon": 2.3522}, "AHN kapsamının"),  # Paris
        ({"width_m": 400.0}, "tampon"),
        ({"width_m": 100.5}, "katı olmalı"),
        ({"height_m": 0.0}, "pozitif"),
        ({"key": "../x"}, "anahtarı"),
        ({"raw_subdir": "utrecht"}, "raw_subdir"),
    ],
)
def test_invalid_regions_raise(change, match):
    with pytest.raises(ValueError, match=match):
        replace(VALKENBURG, **change)


def test_region_override_moves_map_and_drops_outside_placements():
    path = CONFIGS / "m7_placement.toml"
    assert len(load_config(path).placements) == 3
    cfg = load_config(path, VALKENBURG)
    assert (cfg.map.x_min, cfg.map.y_min, cfg.map.x_max, cfg.map.y_max) == VALKENBURG.extent_rd
    assert cfg.map.grid_m == 2.0
    assert cfg.placements == ()

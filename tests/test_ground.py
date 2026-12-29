"""Yasaklı zemin kuralı; küçük elle kurulmuş geometri, ağ yok."""
import json

import numpy as np
import pytest
from shapely.geometry import LineString, Polygon, box, mapping

from pantarhei import ground
from pantarhei.loaders import bgt
from pantarhei.loaders.bgt import GroundFeature, GroundWindow
from pantarhei.paths import repo_root_of_package
from pantarhei.placement import Placement

X, Y = 132500.0, 456400.0
BOUNDS = (X - 50, Y - 50, X + 50, Y + 50)
RULES = ground.load_rules(repo_root_of_package() / "configs/ground_bans.toml")


def check(*features, x=X, y=Y, yaw=0.0):
    return ground.check_ground(Placement(x, y, yaw), GroundWindow(BOUNDS, features), RULES)


def feature(collection, geometry=None, functie=None, level=0):
    return GroundFeature(collection, functie, level, geometry or box(X - 5, Y - 5, X + 5, Y + 5))


@pytest.mark.parametrize(
    "collection, functie, label",
    [
        ("waterdeel", None, "su"),
        ("pand", None, "bina"),
        ("wegdeel", "rijbaan lokale weg", "araç yolu ya da ray yatağı (rijbaan lokale weg)"),
        ("wegdeel", "spoorbaan", "araç yolu ya da ray yatağı (spoorbaan)"),
    ],
)
def test_banned_ground(collection, functie, label):
    assert check(feature(collection, functie=functie)) == ground.GroundCheck("yasak", (label,))


@pytest.mark.parametrize("functie", ["voetpad", "fietspad", "parkeervlak"])
def test_other_road_parts_are_not_banned(functie):
    assert check(feature("wegdeel", functie=functie)).status == "yasak değil"


def test_unrecognised_function_is_unknown_not_free():
    assert check(feature("wegdeel", functie=None)).status == "bilinmiyor"
    assert check(feature("wegdeel", functie="yeni işlev")).status == "bilinmiyor"


def test_partial_overlap_bans_but_shared_edge_does_not():
    # Kutu 2 × 1 m: doğu kenarı X + 1'de.
    assert check(feature("waterdeel", box(X + 0.9, Y - 5, X + 5, Y + 5))).status == "yasak"
    assert check(feature("waterdeel", box(X + 1.0, Y - 5, X + 5, Y + 5))).status == "yasak değil"


def test_yaw_changes_the_footprint():
    north = feature("waterdeel", box(X - 5, Y + 0.8, X + 5, Y + 5))
    assert check(north, yaw=0).status == "yasak değil"  # yarım genişlik 0,5 m
    assert check(north, yaw=90).status == "yasak"  # yarım uzunluk 1 m


def test_footprint_follows_compass_direction():
    # yaw = 45: uzun kenarın doğu ucu güneydoğuya döner.
    p = ground.footprint_polygon(Placement(X, Y, 45.0))
    assert p.area == pytest.approx(2.0)
    assert p.covers(box(X + 0.6, Y - 0.65, X + 0.65, Y - 0.6))
    assert not p.intersects(box(X + 0.6, Y + 0.6, X + 0.65, Y + 0.65))


def test_rail_centre_line_has_gauge_width():
    def rail(dy):
        return feature("spoor", LineString([(X - 20, Y + dy), (X + 20, Y + dy)]))

    assert check(rail(1.2)).reasons == ("ray",)  # 0,5 + 0,7175 = 1,2175
    assert check(rail(1.23)).status == "yasak değil"


def test_underground_is_ignored_and_missing_level_is_not():
    assert check(feature("wegdeel", functie="spoorbaan", level=-1)).status == "yasak değil"
    assert check(feature("waterdeel", level=None)).status == "yasak"


def test_outside_window_is_unknown_and_ban_wins():
    assert check(x=X + 49.5).status == "bilinmiyor"
    water = feature("waterdeel", box(X + 40, Y - 5, X + 50, Y + 5))
    assert check(water, x=X + 49.5).status == "yasak"


def test_hole_in_polygon_is_free():
    ring = Polygon(box(X - 9, Y - 9, X + 9, Y + 9).exterior, [box(X - 3, Y - 3, X + 3, Y + 3).exterior])
    assert check(feature("waterdeel", ring)).status == "yasak değil"


def test_rules_must_cover_every_class(tmp_path):
    (tmp_path / "r.toml").write_text('[waterdeel]\nlabel = "su"\n')
    with pytest.raises(ValueError, match="içermeli"):
        ground.load_rules(tmp_path / "r.toml")


def item(geometry, **props):
    base = {"status": "bestaand", "eind_registratie": None, "relatieve_hoogteligging": 0}
    return {"type": "Feature", "geometry": mapping(geometry), "properties": base | props}


def write_window(path, crs=bgt.RD_NEW_URI, **collections):
    data = {"crs": crs, "bounds": BOUNDS, "collections": {c: [] for c in bgt.COLLECTIONS} | collections}
    path.write_text(json.dumps(data))
    return path


def test_load_drops_ended_and_planned_records(tmp_path):
    g = box(X, Y, X + 1, Y + 1)
    items = [item(g), item(g, eind_registratie="2017-04-01T16:36:15Z"), item(g, status="plan")]
    assert len(bgt.load_window(write_window(tmp_path / "w.json", pand=items)).features) == 1


def test_load_rejects_swapped_axes_wrong_crs_and_missing_class(tmp_path):
    with pytest.raises(ValueError, match="pencerenin dışında"):
        bgt.load_window(write_window(tmp_path / "a.json", pand=[item(box(Y, X, Y + 1, X + 1))]))
    with pytest.raises(ValueError, match="RD New"):
        bgt.load_window(write_window(tmp_path / "b.json", crs="EPSG:4326"))
    path = tmp_path / "c.json"
    path.write_text(json.dumps({"crs": bgt.RD_NEW_URI, "bounds": BOUNDS, "collections": {"pand": []}}))
    with pytest.raises(ValueError, match="eksik koleksiyon"):
        bgt.load_window(path)


class FakeResponse:
    def __init__(self, page, crs=f"<{bgt.RD_NEW_URI}>"):
        self.page, self.headers = page, {"content-crs": crs}

    def raise_for_status(self):
        pass

    def json(self):
        return self.page


def test_download_follows_pages_and_checks_crs(tmp_path, monkeypatch):
    g = item(box(X, Y, X + 1, Y + 1))

    def get(url, params, timeout):
        if params is None:
            return FakeResponse({"features": [g]})
        return FakeResponse({"features": [g], "links": [{"rel": "next", "href": "https://api.pdok.nl/kadaster/bgt/x?cursor=2"}]})

    monkeypatch.setattr(bgt.requests, "get", get)
    path = bgt.download_window(BOUNDS, tmp_path / "w.json")
    assert len(bgt.load_window(path).features) == 2 * len(bgt.COLLECTIONS)

    monkeypatch.setattr(bgt.requests, "get", lambda *a, **k: FakeResponse({"features": []}, crs="CRS84"))
    with pytest.raises(ValueError, match="RD New"):
        bgt.download_window(BOUNDS, tmp_path / "x.json")
    assert not (tmp_path / "x.json").exists()


def test_search_never_picks_a_banned_point():
    from pantarhei.reproduce_placement import allowed_only, pick_clusters

    xs, ys = X + np.array([-20.0, -10.0, 0.0, 10.0]), np.full(4, Y)
    dose = np.array([5.0, 1.0, 2.0, 3.0])  # en düşük nokta yolda
    window = GroundWindow(BOUNDS, (feature("wegdeel", box(X - 12, Y - 5, X - 8, Y + 5), "rijbaan lokale weg"),))
    ok = [ground.check_ground(Placement(x, y), window, RULES).status == ground.NOT_BANNED for x, y in zip(xs, ys)]
    assert ok == [True, False, True, True]
    assert pick_clusters(xs, ys, dose, 2, 6.0, lowest=True) == [1, 2]
    assert pick_clusters(xs, ys, allowed_only(dose, ok), 4, 6.0, lowest=True) == [2, 3, 0]


def test_window_file_name_carries_bounds(tmp_path, monkeypatch):
    monkeypatch.setattr(bgt.requests, "get", lambda *a, **k: FakeResponse({"features": []}))
    a = ground.load_or_download((X - 1.2, Y, X + 1.2, Y + 1), tmp_path)
    ground.load_or_download((X + 100, Y, X + 101, Y + 1), tmp_path)
    assert a.bounds == (X - 2, Y, X + 2, Y + 1)
    assert len(list(tmp_path.iterdir())) == 2

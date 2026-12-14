"""Unit tests for agents.facts.surface_water. Invented geometry only, no network.
Run from the emailsync folder: python tests/test_facts_surface_water.py   (pytest also works)"""
import contextlib
import io
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agents.facts import surface_water as sw  # noqa: E402


def approx(a, b, abs=1e-6):
    if isinstance(a, (tuple, list)):
        return len(a) == len(b) and all(approx(x, y, abs) for x, y in zip(a, b))
    return math.fabs(a - b) <= abs


def raises(exc, fn, *args, **kw):
    try:
        fn(*args, **kw)
    except exc:
        return True
    return False


class Patch:
    """Minimal monkeypatch: setattr now, undo() restores."""
    def __init__(self):
        self.saved = []

    def setattr(self, obj, name, value):
        self.saved.append((obj, name, getattr(obj, name)))
        setattr(obj, name, value)

    def undo(self):
        for obj, name, value in reversed(self.saved):
            setattr(obj, name, value)
        self.saved = []


def square(x0, y0, size):
    return [(x0, y0), (x0 + size, y0), (x0 + size, y0 + size), (x0, y0 + size)]


def feature(field, value, rings):
    return {"type": "Feature", "properties": {field: value},
            "geometry": {"type": "Polygon", "coordinates": [[list(p) for p in r] for r in rings]}}


# ------------------------------------------------------------------ coordinates
def test_gridref_known_squares():
    assert sw.gridref_to_en("SD") == (300000.0, 400000.0, 100000.0)
    assert sw.gridref_to_en("TQ") == (500000.0, 100000.0, 100000.0)
    e, n, size = sw.gridref_to_en("SD 53 29")
    assert (e, n, size) == (353000.0, 429000.0, 1000.0)
    assert raises(ValueError, sw.gridref_to_en, "SD123")


def test_os_sheet_quarter():
    assert sw.os_sheet_bbox("SD5329NW") == (353000.0, 429500.0, 353500.0, 430000.0)
    assert sw.os_sheet_bbox("SD5329SE") == (353500.0, 429000.0, 354000.0, 429500.0)
    assert sw.os_sheet_bbox("sd 5329") == (353000.0, 429000.0, 354000.0, 430000.0)


def test_bng_round_trip_and_known_point():
    # OS guide worked example point TG 51409 13177 lies at about 52.65798 N, 1.71605 E in WGS84
    lat, lon = sw.bng_to_wgs84(651409.903, 313177.270)
    assert abs(lat - 52.65798) < 1e-4 and abs(lon - 1.71605) < 1e-4
    e, n = sw.wgs84_to_bng(lat, lon)
    assert abs(e - 651409.903) < 0.01 and abs(n - 313177.270) < 0.01


# ------------------------------------------------------------------ site builders
def test_site_from_latlng_orders_lon_lat():
    s = sw.site_from_latlng([(53.0, -2.0), (53.0, -1.999), (53.001, -1.999)])
    assert s["crs"] == sw.CRS_WGS
    assert s["polygons"][0][0][0] == (-2.0, 53.0)


def test_site_from_geojson_detects_bng_and_closes_ring():
    gj = {"type": "Feature", "geometry": {"type": "Polygon",
                                          "coordinates": [[[400000, 400000], [400100, 400000],
                                                           [400100, 400100], [400000, 400000]]]}}
    s = sw.site_from_geojson(json.dumps(gj))
    assert s["crs"] == sw.CRS_BNG
    assert len(s["polygons"][0][0]) == 3


def test_site_from_geojson_rejects_point():
    assert raises(ValueError, sw.site_from_geojson, {"type": "Point", "coordinates": [-2, 53]})


def test_circle_area_close_to_pi_r2():
    s = sw.site_from_point(e=400000, n=400000, radius_m=50)
    area = sw.poly_area(s["polygons"][0])
    assert abs(area - math.pi * 2500) / (math.pi * 2500) < 0.01


def test_drawing_control_points_and_origin():
    pts = [(0, 0), (10, 0), (10, 5)]
    out = sw.drawing_to_en(pts, control=[((0, 0), (400000, 400000)), ((10, 0), (400000, 400010))])  # rotated 90
    assert approx(out[1], (400000, 400010))
    assert approx(out[2], (399995, 400010))
    out2 = sw.drawing_to_en(pts, origin_en=(400000, 400000), scale=2, rotation_deg=0)
    assert approx(out2[2], (400020, 400010))
    assert raises(ValueError, sw.drawing_to_en, pts)


def test_title_plan_bbox_and_bad_bbox():
    s = sw.site_from_title_plan_bbox(400000, 400000, 400200, 400100)
    assert sw.poly_area(s["polygons"][0]) == 20000
    assert s["notes"]
    assert raises(ValueError, sw.polygon_from_bbox, 1, 1, 0, 2)


# ------------------------------------------------------------------ geometry core
def test_point_in_rings_with_hole():
    rings = [square(0, 0, 10), square(4, 4, 2)]
    assert sw.point_in_rings(1, 1, rings)
    assert not sw.point_in_rings(5, 5, rings)


def test_rings_intersect_cases():
    site = [square(0, 0, 10)]
    assert sw.rings_intersect(site, [square(9, 9, 5)])           # corner overlap
    assert sw.rings_intersect(site, [square(-5, -5, 30)])        # feature contains site
    assert sw.rings_intersect(site, [square(4, 4, 1)])           # feature inside site
    assert not sw.rings_intersect(site, [square(20, 20, 5)])     # apart
    assert sw.rings_intersect(site, [[(-1, 5), (11, 5), (11, 5.2), (-1, 5.2)]])  # thin strip crossing, no vertex in


def test_classify_area_shares_and_worst():
    site = [[square(0, 0, 100)]]
    layers = [(3, [[square(0, 0, 10)]]),        # 1 % high in a corner
              (2, [[square(0, 0, 50)]]),        # 25 % medium (overlaps high)
              (1, [[square(0, 50, 100)]])]      # 50 % low
    r = sw.classify_area(site, layers, spacing=1)
    assert r["worst"] == 3
    assert approx(r["share"][3], 0.01, abs=0.002)
    assert approx(r["share"][2], 0.24, abs=0.003)
    assert approx(r["share"][1], 0.50, abs=0.003)
    assert approx(r["share"][0], 0.25, abs=0.003)


def test_sliver_smaller_than_grid_still_counts_as_worst():
    """The failure this tool exists to fix: a thin HIGH strip on the land, missed by a point check."""
    site = [[square(0, 0, 200)]]
    ditch = [[(-5, 150.0), (205, 150.0), (205, 150.3), (-5, 150.3)]]   # 0.3 m wide, crossing the site
    r = sw.classify_area(site, [(3, [ditch])], spacing=5)
    assert r["worst"] == 3
    assert r["touches"][3] is True


def test_polygon_distance_and_nearby():
    site = [square(0, 0, 10)]
    assert sw.polygon_distance(site, [square(13, 0, 5)]) == 3.0
    assert sw.polygon_distance(site, [square(5, 5, 10)]) == 0.0
    near = sw.nearby_bands([site], [(3, [[square(18, 0, 5)]]), (2, [[square(40, 0, 5)]])], 25)
    assert near == {3: 8.0, 2: None}


def test_high_just_outside_is_reported_as_nearby_not_on_site(monkeypatch):
    site = sw.site_from_en([(400000, 400000), (400020, 400000), (400020, 400040), (400000, 400040)])
    feats = {"rofsw": [feature("risk_band", "High", [square(400024, 400000, 10)]),
                       feature("risk_band", "Low", [square(400010, 400000, 5)])], "fz": []}
    monkeypatch.setattr(sw, "_fetch_chain", _fake_chain(feats))
    monkeypatch.setattr(sw, "dataset_dates", lambda ds: None)
    out = sw.check_site(site, spacing=0.5, do_fz=False)
    s = out["surface_water"]
    assert s["worst_band"] == "low"
    assert s["nearest_m"]["high"] == 4.0 and s["nearest_m"]["low"] == 0.0
    assert any("4.0 m from the boundary" in n for n in s["notes"])


def test_absent_bands_mean_background():
    r = sw.classify_area([[square(0, 0, 10)]], [], spacing=1)
    assert r["worst"] == 0 and r["share"][0] == 1.0


def test_explode_and_wkt():
    g = {"type": "MultiPolygon", "coordinates": [[[[0, 0], [1, 0], [1, 1], [0, 0]]], [[[5, 5], [6, 5], [6, 6], [5, 5]]]]}
    assert len(sw.explode_feature_geometry(g)) == 2
    assert sw.explode_feature_geometry({"type": "Point", "coordinates": [0, 0]}) == []
    polys = sw.parse_wkt_multipolygon("MULTIPOLYGON (((0 0, 1 0, 1 1, 0 0)), ((5 5, 6 5, 6 6, 5 5), (5.2 5.2, 5.4 5.2, 5.4 5.4, 5.2 5.2)))")
    assert len(polys) == 2 and len(polys[1]) == 2 and polys[0][0][1] == (1.0, 0.0)
    assert len(sw.parse_wkt_multipolygon("POLYGON ((0 0, 1 0, 1 1, 0 0))")) == 1


def test_value_rankers():
    assert sw.sw_band("High") == 3 and sw.sw_band("very_low") == 0 and sw.sw_band("x") is None
    assert sw.fz_rank("FZ3") == 3 and sw.fz_rank("Flood Zone 2") == 2 and sw.fz_rank(None) is None


# ------------------------------------------------------------------ assessment with faked network
def _fake_chain(features_by_kind):
    def fake(kind, site, bbox, attempts):
        attempts.append({"source": "ogc", "ok": True})
        return features_by_kind[kind], {"dataset": "invented", "url": "https://example.invalid/" + kind,
                                        "retrieved": "2026-01-01T00:00:00+00:00", "complete": True}
    return fake


def test_check_site_reports_worst_not_centre(monkeypatch):
    site = sw.site_from_en([(400000, 400000), (400100, 400000), (400100, 400100), (400000, 400100)])
    feats = {"rofsw": [feature("risk_band", "High", [square(400090, 400000, 10)])],
             "fz": [feature("flood_zone", "FZ2", [square(399990, 400000, 15)])]}
    monkeypatch.setattr(sw, "_fetch_chain", _fake_chain(feats))
    monkeypatch.setattr(sw, "dataset_dates", lambda ds: {"revision": "2026-01-01"})
    out = sw.check_site(site, spacing=1, address_point_latlng=sw.bng_to_wgs84(400050, 400050))
    s = out["surface_water"]
    assert out["status"] == "ok"
    assert s["worst_band"] == "high" and s["centre_point_band"] == "very low"
    assert s["address_point_band"] == "very low"
    assert approx(s["shares"]["high"], 0.01, abs=0.002)
    assert s["source"]["url"].startswith("https://") and s["source"]["retrieved"]
    assert any("worst band" in n for n in s["notes"])
    f = out["flood_zone"]
    assert f["worst_zone"] == 2 and approx(f["shares"]["Flood Zone 2"], 0.0075, abs=0.001)
    assert "HIGH" in out["summary"] and "Flood Zone 2" in out["summary"]


def test_check_site_unavailable_never_invents(monkeypatch):
    def boom(kind, site, bbox, attempts):
        attempts.append({"source": "ogc", "ok": False, "error": "down"})
        raise RuntimeError("ogc: down; wfs: down; fallback: down")
    monkeypatch.setattr(sw, "_fetch_chain", boom)
    out = sw.check_site(sw.site_from_point(e=400000, n=400000, radius_m=20))
    assert out["status"] == "unavailable"
    assert out["surface_water"]["status"] == "unavailable"
    assert "worst_band" not in out["surface_water"]
    assert out["flood_zone"]["manual_check"].startswith("https://")


def test_no_polygons_and_no_data_nearby_is_not_found(monkeypatch):
    monkeypatch.setattr(sw, "_fetch_chain", _fake_chain({"rofsw": [], "fz": []}))
    monkeypatch.setattr(sw, "dataset_dates", lambda ds: None)
    monkeypatch.setattr(sw, "fetch_ogc", lambda ds, bbox, crs: ([], "u", True))   # nothing within 1 km either
    monkeypatch.setattr(sw, "_COVERAGE", {})
    out = sw.check_site(sw.site_from_point(e=400000, n=400000, radius_m=20))
    assert out["surface_water"]["status"] == "not_found"
    assert out["flood_zone"]["status"] == "not_found"      # outside England: never reported as Zone 1
    assert "worst_zone" not in out["flood_zone"]
    assert out["status"] == "not_found"


def test_no_polygons_inside_england_is_very_low_and_zone_1(monkeypatch):
    monkeypatch.setattr(sw, "_fetch_chain", _fake_chain({"rofsw": [], "fz": []}))
    monkeypatch.setattr(sw, "dataset_dates", lambda ds: None)
    monkeypatch.setattr(sw, "fetch_ogc", lambda ds, bbox, crs: ([{"x": 1}], "u", True))
    monkeypatch.setattr(sw, "_COVERAGE", {})
    out = sw.check_site(sw.site_from_point(e=400000, n=400000, radius_m=20))
    assert out["status"] == "ok"
    assert out["surface_water"]["worst_band"] == "very low" and out["flood_zone"]["worst_zone"] == 1


def test_fallback_marks_partial(monkeypatch):
    def fake(kind, site, bbox, attempts):
        return [feature("risk_band", "Low", [square(399990, 399990, 100)])], {
            "dataset": "old", "url": "https://example.invalid", "retrieved": "x", "complete": True, "fallback": True}
    monkeypatch.setattr(sw, "_fetch_chain", fake)
    out = sw.check_site(sw.site_from_point(e=400000, n=400000, radius_m=20), do_fz=False)
    assert out["surface_water"]["status"] == "partial"
    assert out["surface_water"]["worst_band"] == "low"


def _run_cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = sw.main(argv)
    return rc, json.loads(buf.getvalue())


def test_cli_bad_input_returns_unavailable():
    rc, out = _run_cli(["--drawing", "0,0;1,0;1,1"])
    assert rc == 2 and out["status"] == "unavailable"


def test_cli_parses_en_polygon(monkeypatch):
    monkeypatch.setattr(sw, "_fetch_chain", _fake_chain({"rofsw": [], "fz": []}))
    monkeypatch.setattr(sw, "dataset_dates", lambda ds: None)
    monkeypatch.setattr(sw, "fetch_ogc", lambda ds, bbox, crs: ([{"x": 1}], "u", True))   # data exists nearby
    monkeypatch.setattr(sw, "_COVERAGE", {})
    rc, out = _run_cli(["--en", "400000,400000;400050,400000;400050,400050", "--spacing", "1"])
    assert rc == 0 and out["surface_water"]["worst_band"] == "very low"


if __name__ == "__main__":
    import inspect
    failed = 0
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        patch = Patch()
        try:
            fn(patch) if "monkeypatch" in inspect.signature(fn).parameters else fn()
            print("PASS", name)
        except Exception as e:  # noqa: BLE001
            failed += 1
            print("FAIL", name, type(e).__name__, e)
        finally:
            patch.undo()
    print("ALL PASS" if not failed else "%d FAILED" % failed)
    sys.exit(1 if failed else 0)

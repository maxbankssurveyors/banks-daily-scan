"""Unit tests for agents.facts.road_distance. Invented data only, no network.
Run from the emailsync folder: python tests/test_facts_road_distance.py   (pytest also works)"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agents.facts import road_distance as rd  # noqa: E402


def test_pick_place_nearest_of_same_name():
    res = [{"name_1": "Testford", "local_type": "Town", "latitude": 56.0, "longitude": -3.0},
           {"name_1": "Testford", "local_type": "Town", "latitude": 53.1, "longitude": -2.1,
            "district_borough": "Invented District"},
           {"name_1": "Testford", "local_type": "Named Road", "latitude": 53.0, "longitude": -2.0}]
    p = rd.pick_place(res, 53.0, -2.0, "testford")
    assert p["lat"] == 53.1 and p["area"] == "Invented District" and p["other_matches"] == 1
    assert rd.pick_place(res, 53.0, -2.0, "Nowhere") is None


def test_label_junctions_follows_slip_chain_off_motorway():
    els = [
        {"type": "node", "id": 1, "lat": 53.0, "lon": -2.0, "tags": {"highway": "motorway_junction", "ref": "7",
                                                                      "name": "Invented Interchange"}},
        {"type": "way", "id": 10, "nodes": [0, 1, 2], "tags": {"highway": "motorway", "ref": "M99"}},
        {"type": "way", "id": 11, "nodes": [1, 5], "tags": {"highway": "motorway_link"}},
        {"type": "way", "id": 12, "nodes": [5, 6], "tags": {"highway": "motorway_link"}},
        {"type": "node", "id": 5, "lat": 53.001, "lon": -2.001},
        {"type": "node", "id": 6, "lat": 53.002, "lon": -2.002},
    ]
    j = rd.label_junctions(els)
    assert len(j) == 1
    assert j[0]["name"] == "M99 J7 (Invented Interchange)"
    assert j[0]["route_to"]["lat"] == 53.002


def test_label_junctions_slip_ending_on_motorway_has_no_route_to():
    els = [
        {"type": "node", "id": 1, "lat": 53.0, "lon": -2.0, "tags": {"highway": "motorway_junction", "ref": "1"}},
        {"type": "way", "id": 10, "nodes": [1, 2], "tags": {"highway": "motorway", "ref": "M98"}},
        {"type": "way", "id": 20, "nodes": [8, 9], "tags": {"highway": "motorway", "ref": "M97"}},
        {"type": "way", "id": 11, "nodes": [1, 9], "tags": {"highway": "motorway_link"}},
        {"type": "node", "id": 9, "lat": 53.01, "lon": -2.01},
    ]
    j = rd.label_junctions(els)
    assert "route_to" not in j[0] and j[0]["name"].startswith("M98 J1")


def test_nearest_unique_dedupes():
    items = [{"name": "A", "lat": 53.01, "lon": -2.0}, {"name": "A", "lat": 53.011, "lon": -2.0},
             {"name": "B", "lat": 53.05, "lon": -2.0}, {"name": "C", "lat": 53.2, "lon": -2.0}]
    out = rd.nearest_unique(items, 53.0, -2.0, 2)
    assert [o["name"] for o in out] == ["A", "B"]


def test_estimate_is_flagged():
    e = rd.estimate(10.0)
    assert e["driving_km"] == 13.0 and e["driving_min"] == 16 and e["method"] == "straight_line_estimate"
    assert "estimate only" in e["basis"]


def test_combine_osrm_and_fallback_and_warnings():
    dests = [{"name": "A", "lat": 53.01, "lon": -2.0}, {"name": "B", "lat": 53.02, "lon": -2.0},
             {"name": "C", "lat": 53.03, "lon": -2.0}, {"name": "D", "lat": 53.04, "lon": -2.0}]
    table = {"code": "Ok", "_retrieved": "2026-12-01",
             "distances": [[0, 1500.0, 50000.0, None, 4000.0]],
             "durations": [[0, 120.0, 2400.0, None, 300.0]],
             "destinations": [{}, {"distance": 5}, {"distance": 5}, {"distance": 5}, {"distance": 900}]}
    out = rd.combine((53.0, -2.0), dests, table)
    assert out[0]["method"] == "osrm" and out[0]["driving_km"] == 1.5 and out[0]["driving_min"] == 2
    assert "much longer" in out[1]["warning"]
    assert out[2]["method"] == "straight_line_estimate"
    assert "snapped 900 m" in out[3]["warning"]
    out = rd.combine((53.0, -2.0), dests[:1], None, "OSRM unavailable: x")
    assert out[0]["method"] == "straight_line_estimate" and out[0]["reason"].startswith("OSRM unavailable")


def test_route_point_prefers_slip_end():
    assert rd.route_point({"lat": 1, "lon": 2}) == (1, 2)
    assert rd.route_point({"lat": 1, "lon": 2, "route_to": {"lat": 3, "lon": 4}}) == (3, 4)


def test_resolve_to_point_needs_no_network():
    d = rd.resolve_to("53.5,-2.5", 53.0, -2.0)
    assert d["kind"] == "point" and d["lat"] == 53.5


def test_osrm_table_uses_cache():
    calls = []

    class R:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"code": "Ok", "distances": [[0, 1.0]], "durations": [[0, 1.0]], "destinations": [{}, {}]}

    class H:
        def get(self, url, params=None, headers=None, timeout=None):
            calls.append(url)
            return R()
    saved_http, saved_cache, saved_gap = rd._http, rd.CACHE, rd.MIN_GAP_S
    rd._http, rd.CACHE, rd.MIN_GAP_S = (lambda: H()), Path(tempfile.mkdtemp()), 0
    try:
        a = rd.osrm_table((53.0, -2.0), [{"lat": 53.1, "lon": -2.1}])
        b = rd.osrm_table((53.0, -2.0), [{"lat": 53.1, "lon": -2.1}])
    finally:
        rd._http, rd.CACHE, rd.MIN_GAP_S = saved_http, saved_cache, saved_gap
    assert len(calls) == 1 and b.get("_cached") and a["code"] == "Ok"


def test_lookup_offline_gives_flagged_estimates():
    class Down:
        def get(self, *a, **k):
            raise RuntimeError("no network")
    saved = rd._http
    rd._http = lambda: Down()
    try:
        r = rd.lookup(53.0, -2.0, to=["53.1,-2.0"], nearest=0)
    finally:
        rd._http = saved
    assert r["status"] == "partial"
    assert r["named"][0]["method"] == "straight_line_estimate"
    assert r["osrm_error"].startswith("OSRM unavailable")


if __name__ == "__main__":
    n = 0
    for k, v in list(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
            n += 1
    print(f"{n} tests passed")

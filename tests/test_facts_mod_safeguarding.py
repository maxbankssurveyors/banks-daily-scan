"""Unit tests for agents.facts.mod_safeguarding. Invented data only, no network.
Run from the emailsync folder: python tests/test_facts_mod_safeguarding.py   (pytest also works)"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agents.facts import mod_safeguarding as ms  # noqa: E402


def test_haversine():
    assert ms.haversine_m(53.0, -2.0, 53.0, -2.0) == 0
    d = ms.haversine_m(53.0, -2.0, 54.0, -2.0)
    assert 111000 < d < 111400


def test_classify_osm():
    assert ms.classify_osm({"aeroway": "aerodrome"}) == "aerodrome"
    assert ms.classify_osm({"aeroway": "aerodrome", "military": "airfield"}) == "military_aerodrome"
    assert ms.classify_osm({"aeroway": "helipad"}) == "helipad"
    assert ms.classify_osm({"military": "ammunition"}) == "military_ammunition"
    assert ms.classify_osm({"landuse": "military"}) == "military_land"
    assert ms.classify_osm({"amenity": "cafe"}) is None


def test_summarise_sorts_dedupes_and_flags_indicative():
    els = [
        {"type": "way", "id": 1, "center": {"lat": 53.10, "lon": -2.0}, "tags": {"aeroway": "aerodrome", "name": "Far Field"}},
        {"type": "node", "id": 2, "lat": 53.01, "lon": -2.0, "tags": {"aeroway": "aerodrome", "name": "Near Strip"}},
        {"type": "node", "id": 3, "lat": 53.01, "lon": -2.0, "tags": {"aeroway": "aerodrome", "name": "Near Strip"}},
        {"type": "node", "id": 4, "lat": 53.02, "lon": -2.0, "tags": {"shop": "bakery"}},
    ]
    out = ms.summarise_osm(els, 53.0, -2.0, "2026-12-01")
    assert [o["name"] for o in out] == ["Near Strip", "Far Field"]
    assert "indicative" in out[0]["source"] and out[0]["retrieved"] == "2026-12-01"
    assert out[0]["osm"].endswith("/node/2")


def test_official_answer_three_states():
    hit = ms.official_answer("a", "safeguarded-aerodrome", 10, [{"name": "Zone X", "reference": "Z1", "entity": 9}], "d")
    assert hit["value"] == "yes" and hit["zones"][0]["name"] == "Zone X"
    no = ms.official_answer("a", "safeguarded-aerodrome", 10, [], "d")
    assert no["value"] == "no" and "confirm" in no["basis"]
    un = ms.official_answer("a", "safeguarded-aerodrome", 0, [], "d")
    assert un["status"] == "unavailable" and "no free machine-readable source" in un["reason"]
    assert un["manual_url"].startswith("https://www.gov.uk/")


def test_assemble_status_and_notes():
    un = ms.official_answer("a", "x", 0, [], "d")
    near = [{"kind": "aerodrome", "straight_line_km": 3.0, "name": "Invented Field"},
            {"kind": "military_range", "straight_line_km": 4.0, "name": None}]
    r = ms.assemble({"a": un}, near, {})
    assert r["status"] == "partial"
    assert any("13 km" in n for n in r["notes"]) and any("Military land" in n for n in r["notes"])
    r = ms.assemble({"a": un}, None, {}, "down")
    assert r["status"] == "unavailable" and r["nearby_indicative"]["status"] == "unavailable"
    ok = ms.official_answer("a", "x", 5, [], "d")
    assert ms.assemble({"a": ok}, [], {})["status"] == "ok"


class Resp:
    def __init__(self, code, data=None, text=False):
        self.status_code, self.data, self.text = code, data, text

    def json(self):
        if self.text:
            raise ValueError("not json")
        return self.data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


def test_overpass_retries_then_succeeds():
    replies = [Resp(502), Resp(200, text=True), Resp(200, {"elements": [{"id": 1}]})]

    class H:
        def post(self, url, data=None, headers=None, timeout=None):
            return replies.pop(0)
    saved = ms._http
    ms._http = lambda: H()
    try:
        els, used = ms.overpass("q", waits=(0,), sleep=lambda s: None)
    finally:
        ms._http = saved
    assert els == [{"id": 1}] and used == ms.OVERPASS_MIRRORS[2]


def test_overpass_all_fail_raises():
    class H:
        def post(self, *a, **k):
            return Resp(504)
    saved = ms._http
    ms._http = lambda: H()
    try:
        ms.overpass("q", waits=(0, 1), sleep=lambda s: None)
    except RuntimeError as e:
        assert "HTTP 504" in str(e)
    else:
        raise AssertionError("should raise")
    finally:
        ms._http = saved


if __name__ == "__main__":
    n = 0
    for k, v in list(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
            n += 1
    print(f"{n} tests passed")

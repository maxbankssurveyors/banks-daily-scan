"""Unit tests for agents.facts.coal. Invented geometry and replies only, no network.
Run from the emailsync folder: python tests/test_facts_coal.py   (pytest also works)"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agents.facts import coal  # noqa: E402

SRC = {"name": "test layer", "url": "https://example.invalid/layer", "data_date": "2026-01-02",
       "retrieved": "2026-12-01"}


def ans(inside, near=None, ty="Invented type"):
    return {"status": "ok", "intersects": inside, "near": near,
            "features": [{"FEATURE_TY": ty}] if inside else [], "source": SRC}


def test_parse_latlng_polygon():
    assert coal.parse_latlng_polygon("53.1,-2.1;53.2,-2.1;53.2,-2.0") == [(53.1, -2.1), (53.2, -2.1), (53.2, -2.0)]
    for bad in ("53.1,-2.1;53.2,-2.1", "95,1;1,1;1,2", "a,b;c,d;e,f"):
        try:
            coal.parse_latlng_polygon(bad)
        except ValueError:
            continue
        raise AssertionError(bad)


def test_esri_geometry_point_and_polygon_closes_ring():
    t, g, sr = coal.esri_geometry({"type": "Point", "srid": 27700, "coords": (350000, 430000)})
    assert t == "esriGeometryPoint" and sr == 27700 and json.loads(g)["x"] == 350000
    t, g, sr = coal.esri_geometry({"type": "Polygon", "srid": 4326,
                                   "coords": [(-2.0, 53.0), (-2.0, 53.1), (-1.9, 53.1)]})
    ring = json.loads(g)["rings"][0]
    assert t == "esriGeometryPolygon" and ring[0] == ring[-1] and len(ring) == 4


def test_epoch_date():
    assert coal.epoch_ms_to_date(0) == "1970-01-01"
    assert coal.epoch_ms_to_date(None) is None


def test_decide_high_risk_implies_reporting_area():
    f = coal.decide(ans(True), {"status": "unavailable", "reason": "down"})
    assert f["development_high_risk_area"]["value"] == "yes"
    assert f["coal_mining_reporting_area"]["value"] == "yes"
    assert f["development_high_risk_area"]["feature_types"] == ["Invented type"]
    assert f["development_high_risk_area"]["data_date"] == "2026-01-02"


def test_decide_low_risk_only():
    f = coal.decide(ans(False, near=False), ans(True))
    assert f["development_high_risk_area"]["value"] == "no"
    assert f["coal_mining_reporting_area"]["value"] == "yes"


def test_decide_outside_coalfield():
    f = coal.decide(ans(False, near=False), ans(False, near=False))
    assert f["coal_mining_reporting_area"]["value"] == "no"
    r = coal.assemble(f, {"input": {}})
    assert r["status"] == "ok" and r["advice"] == []


def test_decide_high_unknown_low_no_is_not_answered():
    # high risk layer down, site outside low risk: must NOT say 'not in reporting area' (it could be in high risk)
    f = coal.decide({"status": "unavailable", "reason": "down"}, ans(False))
    assert "value" not in f["coal_mining_reporting_area"]
    r = coal.assemble(f, {"input": {}})
    assert r["status"] == "unavailable" and r["manual_url"] == coal.MANUAL_URL


def test_assemble_advice_and_near_warning():
    r = coal.assemble(coal.decide(ans(True), ans(False)), {"input": {"approximate": True}})
    assert any("Coal Mining Risk Assessment" in a for a in r["advice"])
    assert any("CON29M" in a for a in r["advice"])
    assert any("screening only" in a for a in r["advice"])
    r = coal.assemble(coal.decide(ans(False, near=True), ans(True)), {"input": {}})
    assert any("near distance" in a for a in r["advice"])


class FakeResp:
    def __init__(self, data, code=200):
        self.data, self.status_code = data, code

    def json(self):
        return self.data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeHttp:
    """Routes GETs by URL: high layer says inside, low layer down (forces the BGS fallback path for 'low')."""
    def __init__(self):
        self.calls = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append(url)
        if "DevelopmentLowRiskArea" in url:
            return FakeResp({}, 503)
        if url.endswith("/MapServer"):
            return FakeResp({"layers": [{"id": 3, "name": "Development High Risk Area"},
                                        {"id": 4, "name": "Coal Mining Reporting Area"}]})
        if url.endswith("/query"):
            return FakeResp({"features": [{"attributes": {"FEATURE_TY": "Invented"}}]})
        return FakeResp({"name": "x", "editingInfo": {"dataLastEditDate": 0}})


def test_lookup_with_fallback():
    fake = FakeHttp()
    saved = coal._http
    coal._http = lambda: fake
    try:
        r = coal.lookup({"type": "Point", "srid": 4326, "coords": (-2.0, 53.0)})
    finally:
        coal._http = saved
    assert r["status"] == "ok"
    assert r["development_high_risk_area"]["value"] == "yes"
    assert any("MapServer" in c for c in fake.calls)


def test_lookup_all_down_is_unavailable():
    class Down:
        def get(self, *a, **k):
            raise RuntimeError("no network")
    saved = coal._http
    coal._http = lambda: Down()
    try:
        r = coal.lookup({"type": "Point", "srid": 4326, "coords": (-2.0, 53.0)})
    finally:
        coal._http = saved
    assert r["status"] == "unavailable"
    assert r["development_high_risk_area"]["status"] == "unavailable"


if __name__ == "__main__":
    n = 0
    for k, v in list(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
            n += 1
    print(f"{n} tests passed")

"""Unit tests for agents.facts.postcode_at. Invented postcodes and replies only, no network.
Run from the emailsync folder: python tests/test_facts_postcode_at.py   (pytest also works)"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agents.facts import postcode_at as pa  # noqa: E402


def test_normalise():
    assert pa.normalise_postcode("zz991aa") == "ZZ99 1AA"
    assert pa.normalise_postcode(" zz9 9zz ") == "ZZ9 9ZZ"
    assert pa.normalise_postcode("not a postcode") is None
    assert not pa.valid_postcode("12345")


def test_quality_note():
    assert "building" in pa.quality_note(1)
    assert pa.quality_note("x") == "unknown quality code"


def test_shape_reverse_sorted_and_limited():
    res = [{"postcode": "ZZ1 2BB", "distance": 80.4, "quality": 1, "admin_district": "Invented"},
           {"postcode": "ZZ1 1AA", "distance": 12.06, "quality": 1, "admin_district": "Invented"},
           {"postcode": "ZZ1 3CC", "distance": 300, "quality": 3}]
    r = pa.shape_reverse(res, 53.0, -2.0, 500, 2)
    assert r["status"] == "ok" and r["nearest"] == "ZZ1 1AA" and r["nearest_distance_m"] == 12.1
    assert [x["postcode"] for x in r["postcodes"]] == ["ZZ1 1AA", "ZZ1 2BB"]
    assert r["source"].startswith("postcodes.io") and r["retrieved"]
    assert "not proof" in r["caveat"]


def test_shape_reverse_empty():
    r = pa.shape_reverse(None, 53.0, -2.0, 500, 5)
    assert r["status"] == "not_found"


def test_shape_forward_live_terminated_missing():
    ok = pa.shape_forward({"postcode": "ZZ1 1AA", "latitude": 53.0, "longitude": -2.0, "quality": 1}, "ZZ1 1AA")
    assert ok["status"] == "ok" and ok["lat"] == 53.0 and ok["url"].endswith("/ZZ11AA")
    t = pa.shape_forward(None, "ZZ1 1AA", {"year_terminated": 2001, "month_terminated": 3})
    assert t["status"] == "not_found" and t["terminated"] and t["terminated_year"] == 2001
    m = pa.shape_forward(None, "ZZ1 1AA")
    assert m["status"] == "not_found" and "not in" in m["reason"]


class Resp:
    def __init__(self, code, result=None):
        self.status_code, self.result = code, result

    def json(self):
        return {"status": self.status_code, "result": self.result}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


def with_http(handler, fn):
    class H:
        def get(self, url, params=None, headers=None, timeout=None):
            return handler(url, params or {})
    saved = pa._http
    pa._http = lambda: H()
    try:
        return fn()
    finally:
        pa._http = saved


def test_reverse_widens_once():
    seen = []

    def h(url, params):
        seen.append(params.get("radius"))
        if params.get("radius") == 2000:
            return Resp(200, [{"postcode": "ZZ1 1AA", "distance": 1500, "quality": 1}])
        return Resp(200, None)
    r = with_http(h, lambda: pa.reverse(53.0, -2.0, 500, 5))
    assert seen == [500, 2000] and r["status"] == "ok" and r["widened_from_m"] == 500
    r = with_http(lambda u, p: Resp(200, None), lambda: pa.reverse(53.0, -2.0, 500, 5, widen=False))
    assert r["status"] == "not_found"


def test_forward_bad_format_and_outage():
    assert pa.forward("hello")["status"] == "not_found"

    def down(url, params):
        raise RuntimeError("no network")
    r = with_http(down, lambda: pa.forward("ZZ1 1AA"))
    assert r["status"] == "unavailable"


def test_forward_terminated_path():
    def h(url, params):
        if "/terminated_postcodes/" in url:
            return Resp(200, {"year_terminated": 1999, "month_terminated": 1})
        return Resp(404)
    r = with_http(h, lambda: pa.forward("zz11aa"))
    assert r["status"] == "not_found" and r["terminated"]


if __name__ == "__main__":
    n = 0
    for k, v in list(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
            n += 1
    print(f"{n} tests passed")

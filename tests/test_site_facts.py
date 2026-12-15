"""Tests for agents.facts.site_facts. Invented places and replies only; every reader is monkeypatched, no network.
Run from the emailsync folder: python tests/test_site_facts.py"""
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agents.facts import site_facts as SF  # noqa: E402

ok = True


def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok &= bool(cond)


# --- invented reader outputs (place names are made up) -------------------------------------------------------------
SRC_EA = {"dataset": "EA test dataset", "dataset_page": "https://example.invalid/ea", "retrieved": "2026-12-01T06:00Z"}
FLOOD = {"status": "ok",
         "flood_zone": {"status": "ok", "worst_zone": 3, "worst_zone_name": "Flood Zone 3",
                        "shares": {"Flood Zone 3": 0.2, "Flood Zone 2": 0.1, "Flood Zone 1": 0.7},
                        "nearest_m": {"Flood Zone 3": 0, "Flood Zone 2": 0}, "source": SRC_EA},
         "surface_water": {"status": "ok", "worst_band": "high",
                           "shares": {"high": 0.05, "medium": 0, "low": 0.1, "very low": 0.85},
                           "meaning": {"high": "more than 3.3% chance each year"}, "source": SRC_EA}}
COAL = {"status": "ok",
        "development_high_risk_area": {"value": "no", "within_near_distance": False, "url": "https://example.invalid/h",
                                       "data_date": "2026-04-27", "retrieved": "2026-12-01"},
        "coal_mining_reporting_area": {"value": "yes", "url": "https://example.invalid/l", "retrieved": "2026-12-01"}}
PROW = {"status": "ok", "input": {"radius_m": 250}, "authorities": {"lancashire": {"status": "ok", "name": "Test CC"}},
        "routes": [{"ref": "FP 9-9-FP 1", "type": "Footpath", "distance_m": 0, "definitive": True,
                    "source": {"dataset": "Test PROW", "url": "https://example.invalid/p", "retrieved": "2026-12-01"}}],
        "legal_orders": [], "summary": {"count": 1, "crossing": ["FP 9-9-FP 1"], "any_not_definitive": False}}
ROAD = {"status": "ok", "search_radius_m": 500,
        "roads": [{"class": "C", "road_number": None, "name": "Nowhere Lane", "trunk": False, "os_link_id": "x1",
                   "distance_centreline_m": 18.0}],
        "a1h_25m": {"status": "ok", "within_25m": "yes"},
        "source": {"dataset": "OS Open Roads", "version": "2026-10", "url": "https://example.invalid/os",
                   "retrieved": "2026-12-01"}}
ROAD["nearest_classified"] = ROAD["roads"][0]
RDIST = {"status": "ok",
         "towns": [{"name": "Testtown", "driving_km": 7.2, "driving_min": 11, "method": "osrm", "retrieved": "2026-12-01"}],
         "motorway_junctions": {"status": "unavailable", "reason": "Overpass busy"},
         "stations": [{"name": "Sampleford", "driving_km": 9.0, "method": "straight_line_estimate",
                       "retrieved": "2026-12-01"}]}
MODR = {"status": "partial", "run_date": "2026-12-01", "input": {"radius_m": 15000},
        "official": {"safeguarded_aerodrome": {"status": "unavailable"}},
        "nearby_indicative": [{"name": "Testfield Airstrip", "kind": "aerodrome", "straight_line_km": 4.2}],
        "notes": ["1 aerodrome(s) within 13 km ..."]}
REG = {"status": "ok", "council": "wyre", "council_name": "Test Council", "total_on_register": 2,
       "source": "https://example.invalid/reg", "retrieved": "2026-12-01",
       "table": [{"ref": "99/0001/FUL", "proposal": "Invented barn conversion", "decision": "Approved",
                  "decision_date": "2020-01-02", "flags": ["approved"]}]}
A4 = {"status": "ok", "datasets": {"article-4-direction-area": {"status": "not_found", "entities": [],
                                                                "source": "https://example.invalid/a4"}}}


class Fake:
    """Swap the module-level readers SF uses for fakes; restore afterwards."""
    def __init__(self, over):
        self.over, self.saved = over, []

    def __enter__(self):
        for (mod, attr), fn in self.over.items():
            self.saved.append((mod, attr, getattr(mod, attr)))
            setattr(mod, attr, fn)
        return self

    def __exit__(self, *a):
        for mod, attr, fn in reversed(self.saved):
            setattr(mod, attr, fn)


def located(method="postcode_centroid", conf="low"):
    return {"status": "found", "method": method, "confidence": conf, "warnings": [],
            "point": {"lat": 53.9, "lon": -2.7, "easting": 345000, "northing": 440000},
            "admin": {"value": {"postcode": "ZZ9 9ZZ", "admin_district": "Wyre", "admin_county": "Lancashire",
                                "admin_ward": "Test Ward", "parish": "Testparish"}}}


def boom(*a, **k):
    raise RuntimeError("invented outage")


def slow(*a, **k):
    time.sleep(5)
    return FLOOD


ALL_OK = {(SF.LS, "locate"): lambda **k: located(),
          (SF.SW, "check_site"): lambda site, **k: FLOOD,
          (SF.COAL, "lookup"): lambda geom, **k: COAL,
          (SF.PROW, "lookup"): lambda geom, **k: PROW,
          (SF.RC, "lookup"): lambda geom, **k: ROAD,
          (SF.RD, "lookup"): lambda lat, lon, **k: RDIST,
          (SF.MOD, "lookup"): lambda lat, lon, **k: MODR,
          (SF.CR, "search"): lambda key, q, **k: REG,
          (SF.CR, "planning_data_fallback"): lambda lat, lon, **k: A4,
          (SF.PA, "reverse"): boom,
          (SF.SL, "_fetch"): boom,                                  # site_layers readers: offline, own cache
          (SF.SL, "CACHE"): Path(tempfile.mkdtemp(prefix="site_facts_test_"))}


def topics(b):
    return {f["topic"]: f for f in b["facts"]}


# --- 1. postcode centroid: everything answers, approximate flagged ------------------------------------------------
with Fake(ALL_OK):
    b = SF.site_facts(postcode="ZZ9 9ZZ", timeout_s=10)
t = topics(b)
check("located from postcode centroid, flagged approximate",
      b["located"]["how"] == "postcode centroid (approximate)" and b["located"]["approximate"] is True)
check("flood zone fact says Flood Zone 3", "Flood Zone 3" in t["Flood risk (rivers and sea)"]["text"])
check("surface water fact says HIGH", "HIGH" in t["Flood risk (surface water)"]["text"])
check("coal: not high risk, in reporting area",
      "not in a Coal Authority Development High Risk Area" in t["Coal mining risk"]["text"]
      and "in the coal mining reporting area" in t["Coal mining risk"]["text"])
check("PROW crossing reported", "crosses or lies inside" in t["Public rights of way"]["text"])
check("road class C and A.1(h) yes", "C (classified unnumbered)" in t["Road access and class"]["text"]
      and "A.1(h) test): yes" in t["Road access and class"]["text"])
check("register lists the invented application", "99/0001/FUL" in t["Planning history (council register)"]["text"])
check("local authority from locate admin", "Wyre" in t["Local authority"]["text"])
check("every fact has topic/text/source/confidence",
      all(set(f) == {"topic", "text", "source", "confidence"} and f["source"] for f in b["facts"]))
check("approximate: every fact says so and none is high",
      all("approximate" in f["text"] and f["confidence"] != "high" for f in b["facts"]))
check("approximate: fine-scale facts are low",
      all(t[k]["confidence"] == "low" for k in ("Flood risk (rivers and sea)", "Public rights of way",
                                                "Road access and class")))
check("approximate: coarse facts are medium at best", t["Coal mining risk"]["confidence"] == "medium")
check("unavailable junction group goes to failed",
      any(f["topic"] == "Distance to nearest motorway junctions" and "Overpass" in f["reason"] for f in b["failed"]))
check("straight-line station estimate is low", t["Distance to nearest railway stations"]["confidence"] == "low")
check("MOD not determined, nearby airstrip named", "Testfield Airstrip" in t["MOD and aerodrome safeguarding"]["text"]
      and "Not determined" in t["MOD and aerodrome safeguarding"]["text"])
check("article 4 not found is a low fact", t["Article 4 direction"]["confidence"] == "low")
check("site_layers readers offline go to failed, never raise",
      any(f["topic"] == "Planning designations" and "invented outage" in f["reason"] for f in b["failed"]))

# --- 2. precise point: no approximate note, admin from postcode_at reverse ------------------------------------------
rev = {"status": "ok", "source": "postcodes.io", "url": "https://example.invalid/rev", "retrieved": "2026-12-01",
       "postcodes": [{"postcode": "ZZ9 9ZY", "distance_m": 120.0, "admin_district": "Wyre",
                      "admin_county": "Lancashire", "admin_ward": None, "parish": None}]}
seen = {}
over = dict(ALL_OK)
over[(SF.PA, "reverse")] = lambda lat, lon, **k: rev
over[(SF.CR, "search")] = lambda key, q, **k: seen.update(key=key, q=q) or REG
with Fake(over):
    b = SF.site_facts(lat=53.9, lon=-2.7, timeout_s=10)
t = topics(b)
check("point given is high, not approximate", b["located"]["how"] == "point given" and not b["located"]["approximate"])
check("no approximate note on a given point", not any("approximate" in f["text"] for f in b["facts"]))
check("flood fact high for a given point", t["Flood risk (rivers and sea)"]["confidence"] == "high")
check("register searched by nearest postcode and district council", seen == {"key": "wyre", "q": "ZZ9 9ZY"})

# --- 3. failures and timeouts never raise ----------------------------------------------------------------------------
over = dict(ALL_OK)
over[(SF.COAL, "lookup")] = boom
over[(SF.SW, "check_site")] = slow
with Fake(over):
    t0 = time.monotonic()
    b = SF.site_facts(postcode="ZZ9 9ZZ", timeout_s=2)
    took = time.monotonic() - t0
fl = {f["topic"]: f["reason"] for f in b["failed"]}
check("raising reader goes to failed", "invented outage" in fl.get("Coal mining risk", ""))
check("slow reader times out into failed (both flood topics)",
      "timed out" in fl.get("Flood risk (rivers and sea)", "") and "timed out" in fl.get("Flood risk (surface water)", ""))
check("deadline respected", took < 4)
check("other readers still answered", "Public rights of way" in topics(b))

# --- 4. location failure ---------------------------------------------------------------------------------------------
with Fake({(SF.LS, "locate"): lambda **k: {"status": "not_found", "errors": [{"step": "postcode",
                                                                               "reason": "postcode not found"}]},
           (SF, "_outcode_point"): lambda pc: None}):
    b = SF.site_facts(postcode="ZZ9 9ZZ", timeout_s=5)
check("not located: located None, failed says why",
      b["located"] is None and "postcode not found" in b["failed"][0]["reason"] and not b["facts"])
with Fake({(SF.LS, "locate"): boom}):
    b = SF.site_facts(postcode="ZZ9 9ZZ", timeout_s=5)
check("locate raising never raises", b["located"] is None and "invented outage" in b["failed"][0]["reason"])

# --- 5. polygon input (BNG), no network for geometry --------------------------------------------------------------
with Fake(over | {(SF.SW, "check_site"): lambda site, **k: FLOOD, (SF.PA, "reverse"): lambda *a, **k: rev}):
    b = SF.site_facts(polygon="345000,440000;345060,440000;345060,440050;345000,440050", timeout_s=5)
check("BNG polygon located at its centre", b["located"]["how"] == "site polygon given"
      and abs(b["located"]["easting"] - 345030) < 1 and abs(b["located"]["northing"] - 440025) < 1)
check("polygon PROW text says site boundary", "site boundary" in topics(b)["Public rights of way"]["text"])

# --- 6. CLI prints JSON ----------------------------------------------------------------------------------------------
import io, json, contextlib  # noqa: E401,E402
buf = io.StringIO()
with Fake(ALL_OK), contextlib.redirect_stdout(buf):
    code = SF.main(["--postcode", "ZZ9 9ZZ", "--timeout", "5"])
out = json.loads(buf.getvalue() or "{}")
check("CLI prints the bundle as JSON", code == 0 and out.get("located") and out.get("facts"))

# --- 7. each reader has its own time limit; the run returns what finished --------------------------------------------
def very_slow(*a, **k):
    time.sleep(3)
    return RDIST


over = dict(ALL_OK)
over[(SF.RD, "lookup")] = very_slow
over[(SF.SL, "time")] = type("NoWait", (), {"sleep": staticmethod(lambda s: None)})   # no Overpass back-off wait
saved = dict(SF.READER_TIMEOUTS)
SF.READER_TIMEOUTS["road_distance"] = 0.5
try:
    with Fake(over):
        t0 = time.monotonic()
        b = SF.site_facts(postcode="ZZ9 9ZZ", timeout_s=20)
        took = time.monotonic() - t0
finally:
    SF.READER_TIMEOUTS.clear()
    SF.READER_TIMEOUTS.update(saved)
fl = {f["topic"]: f["reason"] for f in b["failed"]}
check("slow reader gives up at its own limit, not the overall deadline", took < 2.5)
check("its topics say it hit its own limit", "its own limit" in fl.get("Distance to nearest towns", ""))
check("the other readers' facts are kept", "Flood risk (rivers and sea)" in topics(b) and "Coal mining risk" in topics(b))
check("every reader has a limit of 20 to 60 s", all(20 <= SF.reader_timeout(n) <= 60 for n in SF.READERS))
check("road distance and MOD fail fast (30 s)", SF.reader_timeout("road_distance") == SF.reader_timeout("mod") == 30)

# --- 8. not found by address: road point, else postcode district centre (never sure) -------------------------------
road_only = {"status": "not_found", "errors": [{"step": "address_geocode", "reason": "OSM has the road only"}],
             "candidates": [{"method": "address_geocode", "lat": 53.91, "lon": -2.71, "easting": 344900,
                             "northing": 441100, "road_only": True}]}
with Fake(ALL_OK | {(SF.LS, "locate"): lambda **k: road_only, (SF.PA, "reverse"): lambda *a, **k: rev}):
    b = SF.site_facts(address="Nowhere Lane, Testtown", timeout_s=5)
check("road-level address: located on the road, approximate, not sure",
      b["located"] and b["located"]["approximate"] and b["located"]["sure"] is False
      and "road named in the address" in b["located"]["how"] and abs(b["located"]["lat"] - 53.91) < 1e-6)
check("road point facts carry the approximate note", all("approximate" in f["text"] for f in b["facts"]))
seen = {}
with Fake(ALL_OK | {(SF.LS, "locate"): lambda **k: {"status": "not_found", "errors": [], "candidates": []},
                    (SF, "_outcode_point"): lambda pc: seen.setdefault("pc", pc) and (53.95, -2.75, "ZZ9"),
                    (SF.PA, "reverse"): lambda *a, **k: rev}):
    b = SF.site_facts(address="Invented Farm, Nowhere Lane, ZZ9 9ZZ", timeout_s=5)
check("unknown postcode: postcode district centre, not sure",
      b["located"] and b["located"]["sure"] is False and "postcode district" in b["located"]["how"]
      and seen.get("pc") == "ZZ9 9ZZ")
with Fake(ALL_OK):
    b = SF.site_facts(postcode="ZZ9 9ZZ", timeout_s=5)
check("a postcode centroid is reported as not sure", b["located"]["sure"] is False)
with Fake(ALL_OK | {(SF.LS, "locate"): lambda **k: located("uprn", "high")}):
    b = SF.site_facts(postcode="ZZ9 9ZZ", timeout_s=5)
check("a UPRN match is sure", b["located"]["sure"] is True)

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

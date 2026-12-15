"""Tests for agents.facts.site_layers. Invented places and replies only; _fetch is replaced, so no network.
Run from the emailsync folder: python tests/test_site_layers.py"""
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agents.facts import site_layers as SL  # noqa: E402
from agents.facts import road_class as RC  # noqa: E402

import time as _time  # noqa: E402
SL.time = type("NoWait", (), {"sleep": staticmethod(lambda s: None),   # no real Overpass back-off waits
                              "monotonic": staticmethod(_time.monotonic), "time": staticmethod(_time.time)})
ok = True


def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok &= bool(cond)


def fresh():
    """Empty cache for each case."""
    SL.CACHE = Path(tempfile.mkdtemp(prefix="site_layers_test_"))
    SL._MEM.clear()


def site(lat=53.9, lon=-2.7, polygon=None, address=None, postcode="ZZ9 9ZZ"):
    e, n = RC.wgs84_to_bng(lat, lon)
    s = {"lat": lat, "lon": lon, "e": e, "n": n, "approx": False, "postcode": postcode, "address": address,
         "is_polygon": False, "geom_bng": {"type": "Point", "srid": 27700, "coords": (e, n)},
         "sw_site": SL.SW.site_from_point(lat=lat, lng=lon, radius_m=50)}
    if polygon:
        en = [RC.wgs84_to_bng(a, b) for a, b in polygon]
        s.update(is_polygon=True, geom_bng={"type": "Polygon", "srid": 27700, "coords": en})
    return s


class Net:
    """Fake _fetch: route(url, params, data, headers) -> reply dict, or raise. Counts calls."""
    def __init__(self, route):
        self.route, self.calls = route, []

    def __call__(self, url, params=None, data=None, headers=None, timeout=None):
        self.calls.append(url)
        return self.route(url, params or {}, data, headers or {})

    def __enter__(self):
        self.saved = SL._fetch
        SL._fetch = self
        return self

    def __exit__(self, *a):
        SL._fetch = self.saved


def datasets(params):
    return [v for k, v in params if k == "dataset"] if isinstance(params, list) else []


def off(lat, lon, north_m=0.0, east_m=0.0):
    return lat + north_m / 111320.0, lon + east_m / (111320.0 * 0.5878)   # cos(54) is about 0.588


def topics(res):
    facts, failed = res
    return {f["topic"]: f for f in facts}, {f["topic"]: f["reason"] for f in failed}


# --- 1. designations: inside, outside, listed building near and far --------------------------------------------------
def pd_inside(url, params, data, headers):
    ds = datasets(params)
    if ds == ["listed-building"]:
        la, lo = off(53.9, -2.7, north_m=20)
        far_la, far_lo = off(53.9, -2.7, east_m=70)
        return {"entities": [{"dataset": "listed-building", "name": "Invented Barn", "reference": "9999001",
                              "listed-building-grade": "II", "point": f"POINT ({lo:.6f} {la:.6f})"},
                             {"dataset": "listed-building", "name": "Far Cottage", "reference": "9999002",
                              "point": f"POINT ({far_lo:.6f} {far_la:.6f})"}]}
    return {"entities": [{"dataset": "area-of-outstanding-natural-beauty", "name": "Testdale"},
                         {"dataset": "conservation-area", "name": "Old Testtown"}]}


fresh()
with Net(pd_inside):
    t, fl = topics(SL._r_designations(site()))
nat, loc, lb = t["Planning designations"]["text"], t["Local planning designations"]["text"], \
    t["Listed buildings nearby"]["text"]
check("designations: inside a National Landscape, named", "National Landscape (formerly AONB): Testdale" in nat)
check("designations: says what it is NOT in", "Not in:" in nat and "SSSI" in nat and "national park" in nat)
check("designations: national fact is high", t["Planning designations"]["confidence"] == "high")
check("designations: council layer inside conservation area, medium",
      "conservation area: Old Testtown" in loc and t["Local planning designations"]["confidence"] == "medium")
check("designations: council 'not in' says check with the council", "green belt" in loc and "council" in loc)
check("listed: nearest listed building about 20 m, grade and entry",
      "Nearest listed building 20 m" in lb and "Grade II" in lb and "9999001" in lb)
check("listed: one 70 m away is not counted", "Far Cottage" not in lb and "listed buildings within" not in lb)
check("every fact has a source with a URL", all("https://" in f["source"] for f in t.values()))
check("no failures when all answer", not fl)

fresh()
with Net(lambda url, params, data, headers: {"entities": []}):
    t, fl = topics(SL._r_designations(site()))
check("designations: outside all says not in any, and lists them",
      "is not in any of these designations" in t["Planning designations"]["text"]
      and "World Heritage Site" in t["Planning designations"]["text"])
check("listed: none within 50 m", t["Listed buildings nearby"]["text"] == "No listed building within 50 m of the site point.")

fresh()
poly = [(53.9, -2.7), (53.9, -2.699), (53.8995, -2.699), (53.8995, -2.7)]
seen = {}
with Net(lambda url, params, data, headers: seen.setdefault("p", params) and {"entities": []}):
    t, fl = topics(SL._r_designations(site(polygon=poly)))
check("polygon: asks planning.data with intersects geometry",
      ("geometry_relation", "intersects") in seen["p"] and any(k == "geometry" for k, _ in seen["p"]))
check("polygon: text says site boundary", "site boundary" in t["Planning designations"]["text"])


# --- 2. a failed endpoint gives failed reasons, never an exception, and is not cached -------------------------------
def down(url, params, data, headers):
    raise RuntimeError("HTTP 503 from www.planning.data.gov.uk")


fresh()
with Net(down):
    res = SL._r_designations(site())
t, fl = topics(res)
check("failed endpoint: no facts, every topic failed with the reason",
      not t and set(fl) == {"Planning designations", "Local planning designations", "Listed buildings nearby"}
      and all("HTTP 503" in r for r in fl.values()))
with Net(lambda url, params, data, headers: {"entities": []}) as net:
    t, fl = topics(SL._r_designations(site()))
check("failed answer was not cached: next run asks again and answers", net.calls and "Planning designations" in t)

fresh()
with Net(down):
    for fn in (SL._r_land, SL._r_parcels, SL._r_amenities):
        try:
            facts, failed = fn(site())
            good = not facts and failed and all(f["reason"] for f in failed)
        except Exception as e:  # noqa: BLE001
            good = False
            print("   raised:", e)
        check(f"failed endpoint: {fn.__name__} returns failed reasons", good)


# --- 3. land: inside and outside ------------------------------------------------------------------------------------
def land_in(url, params, data, headers):
    if url == SL.NE:
        return {"services": [{"name": "GCN_Risk_Zones_Testshire"}, {"name": "Other_Layer"}]}
    if "GCN_Risk_Zones_Testshire" in url and url.endswith("/0"):
        return {"extent": {"xmin": 300000, "ymin": 400000, "xmax": 400000, "ymax": 500000}}
    if "GCN_Risk_Zones_Testshire" in url:
        return {"features": [{"attributes": {"Risk_Zone": "Amber Zone"}}]}
    if "Provisional" in url:
        return {"features": [{"attributes": {"ALC_GRADE": "Grade 3"}}]}
    if "Post_1988" in url:
        return {"features": [{"attributes": {"ALC_GRADE": "Grade 3a"}}]}
    if "Nitrate" in url:
        return {"features": [{"attributes": {"nvz_name": "Test Brook NVZ", "nvz_type": "Surface Water", "nvz_id": 9}}]}
    if "Priority_Habitats" in url:
        return {"features": [{"attributes": {"MainHabs": "Deciduous woodland,Lowland meadows"}}]}
    if "SSSI_Impact" in url:
        return {"features": [{"attributes": {"IRZURL": "https://example.invalid/irz?irzcode=0000000000000"}}]}
    raise RuntimeError("unexpected " + url)


fresh()
with Net(land_in):
    t, fl = topics(SL._r_land(site()))
check("land: ALC provisional and post-1988 grades", "Grade 3" in t["Agricultural land classification"]["text"]
      and "Post-1988 detailed survey: Grade 3a" in t["Agricultural land classification"]["text"])
check("land: inside NVZ named", "is in a Nitrate Vulnerable Zone" in t["Nitrate Vulnerable Zone"]["text"]
      and "Test Brook NVZ" in t["Nitrate Vulnerable Zone"]["text"])
check("land: priority habitats listed once each", "Deciduous woodland; Lowland meadows" in t["Priority habitat"]["text"])
check("land: IRZ with an all-zero code says no consultation", "no kind of" in t["SSSI impact risk zone"]["text"])
check("land: GCN zone from the county layer that covers the site",
      "Amber Zone (Testshire scheme)" in t["Great crested newt risk zone"]["text"])
check("land: no failures", not fl)


def land_out(url, params, data, headers):
    if url == SL.NE:
        return {"services": [{"name": "GCN_Risk_Zones_Farshire"}]}
    if url.endswith("/0"):
        return {"extent": {"xmin": 0, "ymin": 0, "xmax": 10, "ymax": 10}}
    return {"features": []}


fresh()
with Net(land_out) as net:
    t, fl = topics(SL._r_land(site()))
check("land: outside NVZ said plainly", "is not in a Nitrate Vulnerable Zone" in t["Nitrate Vulnerable Zone"]["text"])
check("land: no priority habitat said plainly", "No priority habitat" in t["Priority habitat"]["text"])
check("land: outside any IRZ", "not in any SSSI Impact Risk Zone" in t["SSSI impact risk zone"]["text"])
check("land: no GCN scheme covers it (medium)", "No great crested newt" in t["Great crested newt risk zone"]["text"]
      and t["Great crested newt risk zone"]["confidence"] == "medium")
check("land: county layer outside its extent is not queried", not any("Farshire/FeatureServer/0/query" in c
                                                                      for c in net.calls))


# --- 4. surface water: whole-site band and rivers and sea ------------------------------------------------------------
s = site()
lon0, lat0 = -2.7, 53.9
big = [[[lon0 - 0.01, lat0 - 0.01], [lon0 + 0.01, lat0 - 0.01], [lon0 + 0.01, lat0 + 0.01], [lon0 - 0.01, lat0 + 0.01],
        [lon0 - 0.01, lat0 - 0.01]]]
SW_FAKE = {"status": "ok", "surface_water": {"status": "ok", "worst_band": "high", "shares": {"high": 0.3, "very low": 0.7},
                                             "source": {"dataset": "EA test RoFSW", "dataset_page": "https://example.invalid/sw"}}}
saved = SL.SW.check_site
SL.SW.check_site = lambda site_, **k: SW_FAKE
fresh()
with Net(lambda url, params, data, headers: {"features": [{"properties": {"risk_band": "Medium"},
                                                           "geometry": {"type": "Polygon", "coordinates": big}}]}):
    t, fl = topics(SL._r_surface_water(s))
check("surface water: worst band HIGH, mandatory check", "HIGH" in t["Surface water flood risk"]["text"]
      and "mandatory" in t["Surface water flood risk"]["text"])
check("rivers and sea: MEDIUM band covers the site", "MEDIUM" in t["Rivers and sea flood risk (long term)"]["text"])
fresh()
with Net(lambda url, params, data, headers: {"features": []}):
    t, fl = topics(SL._r_surface_water(s))
check("rivers and sea: no polygons is VERY LOW", "VERY LOW" in t["Rivers and sea flood risk (long term)"]["text"])
SL.SW.check_site = lambda site_, **k: {"status": "unavailable", "surface_water": {"status": "unavailable",
                                                                                 "reason": "EA down"}}
fresh()
with Net(down):
    t, fl = topics(SL._r_surface_water(s))
check("surface water: both fail with reasons, no exception",
      "EA down" in fl.get("Surface water flood risk", "") and "HTTP 503" in fl.get("Rivers and sea flood risk (long term)", ""))
SL.SW.check_site = saved


# --- 5. parcels ------------------------------------------------------------------------------------------------------
def parcels(url, params, data, headers):
    la, lo = off(53.9, -2.7, north_m=40)
    la2, lo2 = off(53.9, -2.7, east_m=150)
    return {"features": [{"geometry": {"coordinates": [lo2, la2]}, "properties": {"parcel_reference": "SD12345678"}},
                         {"geometry": {"coordinates": [lo, la]}, "properties": {"parcel_reference": "SD12341111"}}]}


fresh()
with Net(parcels):
    t, fl = topics(SL._r_parcels(site()))
check("parcels: nearest first, as sheet + parcel", "SD1234 1111 (40 m)" in t["RPA land parcels"]["text"]
      and t["RPA land parcels"]["text"].index("SD1234 1111") < t["RPA land parcels"]["text"].index("SD1234 5678"))
check("parcels: areas and land cover fail with a clear reason", "no free public query" in fl["RPA parcel areas and land cover"])


# --- 6. amenities ----------------------------------------------------------------------------------------------------
def overpass(url, params, data, headers):
    assert "[timeout:25]" in data["data"]
    p1 = off(53.9, -2.7, north_m=1000)
    p2 = off(53.9, -2.7, north_m=8000)
    p3 = off(53.9, -2.7, east_m=3000)
    return {"elements": [
        {"type": "node", "lat": p1[0], "lon": p1[1], "tags": {"amenity": "school", "name": "Testvale Primary School"}},
        {"type": "way", "center": {"lat": p2[0], "lon": p2[1]}, "tags": {"amenity": "school", "name": "Testtown High School"}},
        {"type": "node", "lat": p3[0], "lon": p3[1], "tags": {"railway": "station", "name": "Testtown"}},
        {"type": "node", "lat": p1[0], "lon": p1[1], "tags": {"railway": "station", "name": "Steamy", "usage": "tourism"}},
        {"type": "node", "lat": p1[0], "lon": p1[1], "tags": {"place": "village", "name": "Testvale"}}]}


fresh()
with Net(overpass) as net:
    t, fl = topics(SL._r_amenities(site()))
a = t["Nearby amenities"]["text"]
check("amenities: one Overpass query", len(net.calls) == 1)
check("amenities: primary school with km and miles", "primary school Testvale Primary School 1.0 km (0.6 miles)" in a)
check("amenities: secondary school found", "secondary school Testtown High School 8.0 km" in a)
check("amenities: heritage railway skipped", "Steamy" not in a and "railway station Testtown 3.0 km" in a)
check("amenities: missing ones said with radius", "None found:" in a and "pub (within 8 km)" in a)
fresh()
with Net(down):
    t, fl = topics(SL._r_amenities(site()))
check("amenities: Overpass down gives a failed reason", "Overpass did not answer" in fl.get("Nearby amenities", ""))


class Clock:
    """Fake time for site_layers: sleep and a timed-out fetch move the clock on, nothing waits."""
    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now

    def time(self):
        return self.now

    def sleep(self, s):
        self.now += s


def slow_main(clock, main_ok_after=None):
    """Fake _fetch: the main Overpass server uses its whole timeout then times out; the mirror answers."""
    calls = []

    def fetch(url, params=None, data=None, headers=None, timeout=None):
        calls.append((url, timeout))
        if url == SL.OVERPASS[0]:
            clock.now += timeout
            raise RuntimeError("overpass-api.de did not answer (ReadTimeout)")
        if main_ok_after is not None:
            clock.now += timeout
            raise RuntimeError("maps.mail.ru did not answer (ReadTimeout)")
        clock.now += 1
        return {"elements": []}
    return fetch, calls


saved_time, saved_fetch = SL.time, SL._fetch
try:
    clock = Clock()
    SL.time = clock
    SL._fetch, calls = slow_main(clock)
    r = SL._overpass(53.9, -2.7)
    check("overpass: main server timeout falls through to the mirror",
          r["url"] == SL.OVERPASS[1] and [u for u, _t in calls] == list(SL.OVERPASS))
    check("overpass: each try gets about 12 s, not the whole 30 s reader limit",
          all(t <= 12 for _u, t in calls) and clock.now - 1000.0 < 30)
    clock = Clock()
    SL.time = clock
    SL._fetch, calls = slow_main(clock, main_ok_after=0)
    try:
        SL._overpass(53.9, -2.7)
        failed = ""
    except RuntimeError as e:
        failed = str(e)
    check("overpass: both servers slow gives up inside the reader limit with a reason",
          "Overpass did not answer" in failed and clock.now - 1000.0 <= 30 and len(calls) == 2)
    clock = Clock()
    SL.time = clock
    n = {"i": 0}

    def busy_then_ok(url, params=None, data=None, headers=None, timeout=None):
        n["i"] += 1
        clock.now += 0.5
        if n["i"] <= 2:
            raise RuntimeError("HTTP 429 from " + url.split("/")[2])
        return {"elements": [{"type": "node", "lat": 53.9, "lon": -2.7, "tags": {}}]}
    SL._fetch = busy_then_ok
    r = SL._overpass(53.9, -2.7)
    check("overpass: both busy at once still waits and retries the main server",
          n["i"] == 3 and r["url"] == SL.OVERPASS[0] and clock.now - 1000.0 < 30)
finally:
    SL.time, SL._fetch = saved_time, saved_fetch


# --- 7. EPC ----------------------------------------------------------------------------------------------------------
os.environ.pop("EPC_API_KEY", None)
fresh()
with Net(down) as net:
    t, fl = topics(SL._r_epc(site(address="2 Test Lane, Testvale")))
check("epc: no key gives 'no EPC key set' and no call", fl.get("Energy Performance Certificate") == "no EPC key set"
      and not net.calls)

os.environ["EPC_API_KEY"] = "someone@example.invalid:oldkey"
t, fl = topics(SL._r_epc(site()))
check("epc: an old email:key says the old API closed", "closed" in fl.get("Energy Performance Certificate", ""))


def epc(url, params, data, headers):
    assert headers.get("Authorization") == "Bearer test-token"
    if url.endswith("/domestic/search"):
        return {"data": [{"certificateNumber": "0000-0000-0000-0000-0001", "addressLine1": "1 Test Lane",
                          "currentEnergyEfficiencyBand": "C", "registrationDate": "2024-05-01"},
                         {"certificateNumber": "0000-0000-0000-0000-0002", "addressLine1": "2 Test Lane",
                          "currentEnergyEfficiencyBand": "E", "registrationDate": "2023-02-01"}]}
    if url.endswith("/non-domestic/search"):
        return {"data": []}
    if url.endswith("/certificate"):
        return {"data": {"total_floor_area": 88, "main_heating": [{"description": "Boiler and radiators, oil"}],
                         "walls": [{"description": "Sandstone, as built, no insulation"}],
                         "roofs": [{"description": "Pitched, 100 mm loft insulation"}]}}
    raise RuntimeError("unexpected " + url)


os.environ["EPC_API_KEY"] = "test-token"
fresh()
with Net(epc):
    t, fl = topics(SL._r_epc(site(address="2 Test Lane, Testvale")))
e = t["Energy Performance Certificate"]["text"]
check("epc: matched to the address by house number", "2 Test Lane" in e and "rating E" in e and "2023-02-01" in e)
check("epc: floor area, heating, walls and roof", "88 m2" in e and "oil" in e and "Sandstone" in e and "Pitched" in e)
fresh()
with Net(epc):
    t, fl = topics(SL._r_epc(site(address=None)))
check("epc: no address and two certificates lists them, low", "none matched" in t["Energy Performance Certificate"]["text"]
      and t["Energy Performance Certificate"]["confidence"] == "low")
os.environ.pop("EPC_API_KEY", None)


# --- 8. cache reuse --------------------------------------------------------------------------------------------------
fresh()
with Net(pd_inside) as net:
    SL._r_designations(site())
    first = len(net.calls)
    SL._r_designations(site())
    same_run = len(net.calls)
    SL._MEM.clear()                          # a new run: memory gone, disk cache still there
    t, fl = topics(SL._r_designations(site()))
    next_run = len(net.calls)
check("cache: first run asks the service", first == 2)
check("cache: second call in the run asks nothing", same_run == first)
check("cache: next run reads the disk cache", next_run == first and "Testdale" in t["Planning designations"]["text"])
check("cache: files written", any(Path(SL.CACHE).glob("*.json")))
old = SL._cached("old-key", 30, lambda: "v1")
import json as _json  # noqa: E402
for p in Path(SL.CACHE).glob("*.json"):
    d = _json.loads(p.read_text(encoding="utf-8"))
    if d.get("_key") == "old-key":
        d["_retrieved"] = "2000-01-01"
        p.write_text(_json.dumps(d), encoding="utf-8")
SL._MEM.clear()
check("cache: stale entry is fetched again", SL._cached("old-key", 30, lambda: "v2")[0] == "v2")


# --- 9. wiring -------------------------------------------------------------------------------------------------------
from agents.facts import site_facts as SF  # noqa: E402
from register import pack_needs as PN  # noqa: E402
from register import pack_research as PR  # noqa: E402

new = {"designations", "land", "surface_water", "parcels", "amenities", "epc"}
check("site_facts READERS has the new readers", new <= set(SF.READERS))
check("pack_needs PUBLIC_TOPICS has the new topics", new | {"schemes", "companies"} <= PN.PUBLIC_TOPICS)
names = PR._reader_of()
check("pack_research maps every new title back to its reader",
      all(names.get(t) == n for n in new for t in SL.READERS[n][1]))
check("titles are not shared with the old readers",
      len({t for _n, (_f, ts, _x) in SF.READERS.items() for t in ts}) == sum(len(v[1]) for v in SF.READERS.values()))

round2 = {"population", "neighbours", "aerodromes", "radon", "moorland", "council", "cs_targeting"}
check("round 2 readers are in site_facts and PUBLIC_TOPICS", round2 <= set(SF.READERS) and round2 <= PN.PUBLIC_TOPICS)
check("pack_research maps every round 2 title back to its reader",
      all(names.get(t) == n for n in round2 for t in SL.READERS[n][1]))


# --- 10. population: ward and parish from ONS lookups and Nomis ------------------------------------------------------
def pop(url, params, data, headers):
    if url.startswith(SL.ONS_OA):
        return {"features": [{"attributes": {"OA21CD": "E00999001"}}]}
    if url.startswith(SL.ONS_WARD):
        return {"features": [{"attributes": {"WD22CD": "E05999001", "WD22NM": "Testvale"}}]}
    if url.startswith(SL.ONS_OA_PARISH):
        if "OA21CD=" in params["where"]:
            return {"features": [{"attributes": {"PARNCP25CD": "E04999001", "PARNCP25NM": "Testham"}}]}
        return {"features": [{"attributes": {"OA21CD": c}} for c in ("E00999001", "E00999002", "E00999003",
                                                                     "E00999004")]}
    if url == SL.NOMIS:
        vals = {"E05999001": 5100, "E00999001": 300, "E00999002": 310, "E00999003": 290, "E00999004": 305}
        return {"obs": [{"geography": {"geogcode": c}, "obs_value": {"value": vals[c]}}
                        for c in params["geography"].split(",")]}
    raise RuntimeError("unexpected " + url)


fresh()
with Net(pop) as net:
    t, fl = topics(SL._r_population(site()))
check("population: parish is the sum of its output areas", "Testham" in t["Parish population (Census 2021)"]["text"]
      and "1,205" in t["Parish population (Census 2021)"]["text"])
check("population: ward named with its count, high", "Testvale" in t["Ward population (Census 2021)"]["text"]
      and "5,100" in t["Ward population (Census 2021)"]["text"]
      and t["Ward population (Census 2021)"]["confidence"] == "high")
check("population: one Nomis call for ward and parish", sum(u == SL.NOMIS for u in net.calls) == 1)
fresh()
with Net(down):
    t, fl = topics(SL._r_population(site()))
check("population: service down fails both topics, no facts", not t and len(fl) == 2)

# --- 11. neighbours: nearest homes, direction, small search first -----------------------------------------------------
def homes(url, params, data, headers):
    q = data["data"]
    if "around:300," in q:
        la, lo = off(53.9, -2.7, north_m=120)
        return {"elements": [{"type": "way", "center": {"lat": la, "lon": lo},
                              "tags": {"building": "house", "addr:housename": "Invented Farm"}}]}
    la, lo = off(53.9, -2.7, east_m=600)
    la2, lo2 = off(53.9, -2.7, north_m=-900)
    bl, bo = off(53.9, -2.7, north_m=50)
    return {"elements": [
        {"type": "way", "center": {"lat": la, "lon": lo}, "tags": {"building": "detached", "addr:housenumber": "4",
                                                                  "addr:street": "Sample Lane"}},
        {"type": "way", "center": {"lat": la2, "lon": lo2}, "tags": {"building": "house"}},
        {"type": "way", "center": {"lat": bl, "lon": bo}, "tags": {"building": "barn", "addr:housename": "Big Barn"}},
        {"type": "node", "lat": la, "lon": lo, "tags": {"addr:housenumber": "9"}}]}


fresh()
with Net(homes) as net:
    t, fl = topics(SL._r_neighbours(site()))
h = t["Nearest homes"]["text"]
check("neighbours: wider search when under 3 homes nearby", len(net.calls) == 2)
check("neighbours: nearest with distance and direction", re.search(r"4 Sample Lane (599|600|601) m east", h)
      and re.search(r"(899|900|901) m south;?", h))
check("neighbours: barns and bare address nodes left out", "Big Barn" not in h and " 9 " not in h)
check("neighbours: says it cannot tell homes on the holding", "on the holding" in h)
fresh()
with Net(lambda url, params, data, headers: {"elements": []}):
    t, fl = topics(SL._r_neighbours(site()))
check("neighbours: none found is a low fact that says check", t["Nearest homes"]["confidence"] == "low"
      and "missing" in t["Nearest homes"]["text"])

# --- 12. aerodromes: from the AIP table, no network ------------------------------------------------------------------
saved_file = SL.AERODROMES_FILE
tmp = Path(tempfile.mkdtemp()) / "aero.json"
a_la, a_lo = off(53.9, -2.7, north_m=10000)
b_la, b_lo = off(53.9, -2.7, east_m=-25000)
_json.dump({"_retrieved": "2026-12-01", "aerodromes": [
    {"icao": "EGZZ", "name": "Testfield", "lat": a_la, "lon": a_lo},
    {"icao": "EGZY", "name": "Farport", "lat": b_la, "lon": b_lo},
    {"icao": "EGZX", "name": "Distant", "lat": 51.0, "lon": 0.0}]}, open(tmp, "w"))
SL.AERODROMES_FILE = tmp
with Net(down) as net:
    t, fl = topics(SL._r_aerodromes(site()))
a = t["Licensed aerodromes nearby"]["text"]
check("aerodromes: within 30 km in order, distant left out",
      a.index("Testfield") < a.index("Farport") and "Distant" not in a and not net.calls)
check("aerodromes: 13 km bird-strike line names the one inside", "13 km (the bird-strike consultation distance): "
      "Testfield." in a)
with Net(down):
    t, fl = topics(SL._r_aerodromes(site(lat=52.5, lon=-1.0)))
check("aerodromes: none within 30 km names the nearest", "No licensed or government aerodrome" in
      t["Licensed aerodromes nearby"]["text"])
SL.AERODROMES_FILE = saved_file
check("aerodromes: real table loads with over 100 entries",
      len(_json.loads(Path(saved_file).read_text(encoding="utf-8"))["aerodromes"]) > 100)

# --- 13. radon, moorland, CS targeting -------------------------------------------------------------------------------
for cls, words in ((1, "Not in a radon Affected Area"), (3, "basic radon protection"), (5, "full radon protection")):
    fresh()
    with Net(lambda url, params, data, headers: {"features": [{"attributes": {"CLASS_MAX": cls}}]}):
        t, fl = topics(SL._r_radon(site()))
    check(f"radon: band {cls} says {words}", words in t["Radon"]["text"])
fresh()
with Net(lambda url, params, data, headers: {"features": [{"attributes": {"CLASS_MAX": 2}}]}):
    check("radon: band 2 is an Affected Area", "is in a radon Affected Area" in topics(SL._r_radon(site()))[0]["Radon"]["text"])

seen = {}


def lfa(url, params, data, headers):
    seen["filter"] = params["CQL_FILTER"]
    return {"features": [{"properties": {"name": "S"}}, {"properties": {"name": "MS"}}]}


fresh()
with Net(lfa):
    t, fl = topics(SL._r_moorland(site(polygon=poly)))
m = t["Moorland Line and Less Favoured Area"]["text"]
check("moorland: polygon asks with INTERSECTS polygon", seen["filter"].startswith("INTERSECTS(shape, SRID=4326;POLYGON"))
check("moorland: names SDA and above the Moorland Line, says needs RPA map",
      "Severely Disadvantaged Area" in m and "above the Moorland Line" in m and "RPA land map" in m)
fresh()
with Net(lambda url, params, data, headers: {"features": []}):
    t, fl = topics(SL._r_moorland(site()))
check("moorland: none is lowland", "not in a Less Favoured Area" in t["Moorland Line and Less Favoured Area"]["text"])


def cs(url, params, data, headers):
    if "Air_Quality" in url:
        return {"features": [{"attributes": {"OBJECTID": 1}}]}
    if "Nutrient" in url:
        raise RuntimeError("HTTP 500 from services.arcgis.com")
    return {"features": [{"attributes": {"GS9_ELIG": "No"}}]}


fresh()
with Net(cs):
    t, fl = topics(SL._r_cs_targeting(site()))
c = t["Scheme targeting layers"]["text"]
check("cs_targeting: in CSF air quality area, GS9 'No' counts as not in", "is in a Catchment Sensitive Farming air "
      "quality priority area" in c and "Not in the GS9/GS10" in c)
check("cs_targeting: a failed layer is named, not hidden", "Not read: a nutrient neutrality catchment" in c)
check("cs_targeting: never decides eligibility", "map facts only" in c and "eligible" not in c.lower().replace(
    "eligibility area", ""))

# --- 14. council: LPA (National Park), website and CIL ----------------------------------------------------------------
def council(url, params, data, headers):
    ds = datasets(params)
    if ds == ["local-planning-authority"]:
        return {"entities": [{"name": "Testdale National Park LPA", "reference": "E60999001"}]}
    if ds == list(SL.ORG_DATASETS):
        return {"entities": [{"entity": 77, "name": "Testdale National Park Authority", "dataset":
                              "national-park-authority", "website": "https://testdale.example.invalid",
                              "local-planning-authority": "E60999001"},
                             {"entity": 78, "name": "Old Testdale Council", "local-planning-authority": "E60999001",
                              "end-date": "2020-03-31"}]}
    if ds == ["community-infrastructure-levy-schedule"]:
        return {"entities": [{"organisation-entity": 77, "name": "Testdale CIL Charging Schedule",
                              "adopted-date": "2019-01-01", "start-date": "2019-04-01",
                              "document-url": "https://testdale.example.invalid/cil.pdf"},
                             {"organisation-entity": 5, "name": "Other"}]}
    raise RuntimeError("unexpected")


fresh()
with Net(council):
    t, fl = topics(SL._r_council(site()))
lp, ci = t["Local planning authority"]["text"], t["CIL charging schedule"]["text"]
check("council: LPA is the live organisation, with website", "Testdale National Park Authority" in lp
      and "testdale.example.invalid" in lp and "Old Testdale" not in lp)
check("council: National Park note and no invented postal address", "National Park" in lp and "not in any open "
      "dataset" in lp)
check("council: CIL schedule with dates and document", "Testdale CIL Charging Schedule" in ci and "2019-04-01" in ci
      and "cil.pdf" in ci)


def council_no_cil(url, params, data, headers):
    if datasets(params) == ["community-infrastructure-levy-schedule"]:
        return {"entities": [{"organisation-entity": 5, "name": "Other"}]}
    return council(url, params, data, headers)


fresh()
with Net(council_no_cil):
    t, fl = topics(SL._r_council(site()))
check("council: no schedule is low and says it is not proof", t["CIL charging schedule"]["confidence"] == "low"
      and "Not proof" in t["CIL charging schedule"]["text"])
fresh()
with Net(down):
    t, fl = topics(SL._r_council(site()))
check("council: service down fails both topics", not t and set(fl) == {"Local planning authority",
                                                                      "CIL charging schedule"})

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

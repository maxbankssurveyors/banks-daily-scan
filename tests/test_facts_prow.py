"""prow checks: authority choice, ArcGIS parsing, LCC / YDNPA / North Yorkshire / OSM route records, distances,
ranking, status logic (ok / not_found / partial / unavailable) with faked network, and the shapefile reader.
Invented data only; no network.
Run from the emailsync folder: python tests/test_facts_prow.py   (or pytest)"""
import struct
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from agents.facts import prow as P  # noqa: E402
from agents.facts import road_class as RC  # noqa: E402

SITE = {"type": "Point", "coords": (360000.0, 440000.0)}
SRC = P.src("TEST layer", "https://example.invalid/layer", True)


def feat(attrs, *paths):
    return {"attributes": attrs, "geometry": {"paths": [list(map(list, p)) for p in paths]}}


LCC_JS = {"features": [
    feat({"PathRefLong": "FP9901001", "PathRefShort": "FP 1", "PATH_TYPE": "Footpath", "DEFINITIVE": "Y",
          "D_DISTRICT": "Testdistrict", "D_PARISH": "Testparish", "PUB_STAT": "YES", "DMMOSTATUS": None,
          "EDIT_DATE": -2209161600000, "START_DATE": 1609459200000, "END_DATE": None, "TempClosureSummary": " "},
         [(359950, 439900), (359950, 440100)]),
    feat({"PathRefLong": "BW9901002", "PATH_TYPE": "Bridleway", "DEFINITIVE": "N", "DMMOSTATUS": "Live",
          "TempClosureSummary": "Closed for test works"}, [(359000, 440000), (360500, 440000)]),
    feat({"PathRefLong": "FP9901003", "PATH_TYPE": "Footpath", "DEFINITIVE": "Y"}, [(361000, 441000), (361100, 441000)]),
]}


def test_authorities_for():
    assert P.authorities_for("Wyre") == ["lancashire"]
    assert P.authorities_for("Lancaster") == ["lancashire", "ydnpa"]
    assert P.authorities_for("Blackburn with Darwen") == ["blackburn"]
    assert P.authorities_for("Blackpool") == ["blackpool"]
    assert P.authorities_for("North Yorkshire") == ["ydnpa", "north_yorkshire"]
    assert P.authorities_for("Nowhere") == []


def test_epoch_date():
    assert P._epoch_date(1609459200000) == "2021-01-01"
    assert P._epoch_date(-2209161600000) is None          # 1899/1900 'no date' sentinel
    assert P._epoch_date(None) is None and P._epoch_date("x") is None


def test_parse_arcgis_and_error():
    f = P.parse_arcgis_features(LCC_JS)
    assert len(f) == 3 and f[0]["lines"][0][0] == (359950, 439900)
    try:
        P.parse_arcgis_features({"error": {"message": "bad"}}); assert False
    except ValueError as e:
        assert "bad" in str(e)


def test_lancs_routes_flags_and_ranking():
    routes = [P.lancs_route(f, SITE, SRC) for f in P.parse_arcgis_features(LCC_JS)]
    fp1, bw, far = routes
    assert fp1["ref"] == "FP9901001" and fp1["distance_m"] == 50.0 and fp1["definitive"] is True
    assert fp1["start_date"] == "2021-01-01" and "edit_date" not in fp1 and "temporary_closure" not in fp1
    assert bw["distance_m"] == 0.0 and bw["definitive"] is False
    assert any("not on the definitive map" in x for x in bw["flags"]) and any("modification order" in x for x in bw["flags"])
    ranked = P.rank_routes(routes, 250)
    assert [r["ref"] for r in ranked] == ["BW9901002", "FP9901001"]       # 1.4 km path dropped
    assert ranked[0]["crosses_or_inside_site"] and not ranked[1]["crosses_or_inside_site"]
    s = P.summarise(ranked)
    assert s["crossing"] == ["BW9901002"] and s["any_not_definitive"] and s["nearest"]["distance_m"] == 0.0


def test_polygon_distance_is_from_edge():
    poly = {"type": "Polygon", "coords": [(359900, 439900), (360000, 439900), (360000, 440000), (359900, 440000)]}
    f = P.parse_arcgis_features({"features": [feat({"PathRefLong": "FP1"}, [(360030, 439800), (360030, 440200)])]})[0]
    assert P.lancs_route(f, poly, SRC)["distance_m"] == 30.0


def test_rank_merges_duplicate_refs():
    rs = [{"ref": "FP1", "type": "Footpath", "distance_m": 80.0}, {"ref": "FP1", "type": "Footpath", "distance_m": 20.0}]
    out = P.rank_routes(rs, 100)
    assert len(out) == 1 and out[0]["distance_m"] == 20.0


def test_ydnpa_and_osm_routes():
    f = P.parse_arcgis_features({"features": [feat({"number": "99.1/2/3", "designatio": "Bridleway"},
                                                    [(360000, 440010), (360100, 440010)])]})[0]
    y = P.ydnpa_route(f, SITE, SRC)
    assert y["ref"] == "99.1/2/3" and y["type"] == "Bridleway" and y["distance_m"] == 10.0 and y["definitive"] is None
    lat, lon = RC.bng_to_wgs84_rough(360000, 440020)
    lat2, lon2 = RC.bng_to_wgs84_rough(360100, 440020)
    way = {"id": 1, "tags": {"designation": "public_footpath", "prow_ref": "Test FP 7", "highway": "footway"},
           "geometry": [{"lat": lat, "lon": lon}, {"lat": lat2, "lon": lon2}]}
    o = P.osm_route(way, SITE, SRC)
    assert o["definitive"] is False and "not definitive" in o["warning"] and abs(o["distance_m"] - 20) < 1.5
    assert P.osm_route({"id": 2, "tags": {"highway": "footway"}, "geometry": way["geometry"]}, SITE, SRC) is None


def _patch(**kw):
    old = {k: getattr(P, k) for k in kw}
    for k, v in kw.items(): setattr(P, k, v)
    return old


def test_lookup_status_logic():
    lancs = lambda g, r: ([P.lancs_route(f, g, SRC) for f in P.parse_arcgis_features(LCC_JS)], [])  # noqa: E731
    osm_calls = []
    def osm(g, r, ll):
        osm_calls.append(1); return []
    old = _patch(query_lancashire=lancs, query_osm=osm)
    try:
        r = P.lookup(SITE, 250, latlon=(54.0, -2.6), district="Wyre")
        assert r["status"] == "ok" and r["routes"][0]["ref"] == "BW9901002" and not osm_calls   # official ok: no OSM
        r = P.lookup(SITE, 5, latlon=(54.0, -2.6), district="Wyre")
        assert r["status"] == "ok"                        # bridleway crosses the point
        P.query_lancashire = lambda g, r: ([], [])
        r = P.lookup(SITE, 250, latlon=(54.0, -2.6), district="Wyre")
        assert r["status"] == "not_found" and "no recorded" in r["reason"]
        def boom(g, r): raise OSError("down")
        P.query_lancashire = boom
        r = P.lookup(SITE, 250, latlon=(54.0, -2.6), district="Wyre")
        assert r["status"] == "unavailable" and r["authorities"]["lancashire"]["reason"] == "unreachable"
        assert osm_calls                                  # OSM tried when the official layer failed
    finally:
        _patch(**old)


def test_lookup_unitary_uses_osm_flagged():
    lat, lon = RC.bng_to_wgs84_rough(360000, 440000)
    def osm(g, r, ll):
        return [{"ref": "FP 9", "type": "public_footpath", "definitive": False, "distance_m": 12.0,
                 "warning": "not definitive", "source": SRC}]
    old = _patch(query_osm=osm)
    try:
        r = P.lookup(SITE, 250, latlon=(lat, lon), district="Blackpool")
        assert r["status"] == "partial" and r["authorities"]["blackpool"]["reason"] == "no_free_layer"
        assert r["routes"] == [] and r["osm_routes"][0]["definitive"] is False
        assert r["summary"]["nearest"]["definitive"] is False
        P.query_osm = lambda g, r, ll: []
        r = P.lookup(SITE, 250, latlon=(lat, lon), district="Blackburn with Darwen")
        assert r["status"] == "unavailable" and "not proof" in r["reason"]
    finally:
        _patch(**old)


def test_nyc_needs_download_permission():
    old = _patch(nyc_shapefile=lambda allow, cache=None: (_ for _ in ()).throw(PermissionError("needs --allow-download")),
                 query_ydnpa=lambda g, r: [], query_osm=lambda g, r, ll: [])
    try:
        r = P.lookup(SITE, 250, latlon=(54.0, -2.2), district="North Yorkshire")
        assert r["authorities"]["north_yorkshire"]["reason"] == "download_needed"
        assert r["authorities"]["ydnpa"]["status"] == "not_found"
        assert r["status"] == "unavailable"               # never 'not_found' while one layer is missing
    finally:
        _patch(**old)


def _shapefile(path_zip):
    """Write a 1-record PolyLine shapefile (+dbf) into a zip. Invented data."""
    pts = [(359990.0, 439000.0), (359990.0, 441000.0)]
    content = struct.pack("<i4d2i", 3, 359990, 439000, 359990, 441000, 1, 2) + struct.pack("<i", 0) + \
        b"".join(struct.pack("<2d", *p) for p in pts)
    rec = struct.pack(">2i", 1, len(content) // 2) + content
    flen = (100 + len(rec)) // 2
    hdr = struct.pack(">7i", 9994, 0, 0, 0, 0, 0, flen) + struct.pack("<2i4d4d", 1000, 3, 359990, 439000, 359990, 441000, 0, 0, 0, 0)
    shp = hdr + rec
    shx = struct.pack(">7i", 9994, 0, 0, 0, 0, 0, 54) + hdr[28:] + struct.pack(">2i", 50, len(content) // 2)
    fields = [("ROUTECODE", 12), ("STATUS", 12)]
    dbf = struct.pack("<4BIHH20x", 3, 127, 1, 1, 1, 32 + 32 * len(fields) + 1, 1 + sum(l for _, l in fields))
    for n, l in fields:
        dbf += n.encode().ljust(11, b"\0") + b"C" + b"\0" * 4 + bytes([l, 0]) + b"\0" * 14
    dbf += b"\r" + b" " + b"TEST/FP/1".ljust(12) + b"Footpath".ljust(12) + b"\x1a"
    with zipfile.ZipFile(path_zip, "w") as z:
        z.writestr("prow/test.shp", shp); z.writestr("prow/test.shx", shx); z.writestr("prow/test.dbf", dbf)


def test_nyc_shapefile_reader():
    with tempfile.TemporaryDirectory() as td:
        zp = Path(td) / "t.zip"
        _shapefile(zp)
        recs = P.read_shapefile_lines(zp, (359000, 439500, 361000, 440500))
        assert len(recs) == 1 and recs[0]["ROUTECODE"] == "TEST/FP/1"
        r = P.nyc_route(recs[0], SITE, SRC)
        assert r["ref"] == "TEST/FP/1" and r["type"] == "Footpath" and r["distance_m"] == 10.0
        assert P.read_shapefile_lines(zp, (500000, 500000, 500100, 500100)) == []
        assert RC.DBF_WANT == {"identifier", "class", "roadNumber", "name1", "function", "formOfWay", "trunkRoad",
                               "primary"}                      # road_class state restored


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print("ok  ", name)
            except Exception as e:  # noqa: BLE001
                fails += 1; print("FAIL", name, repr(e))
    sys.exit(1 if fails else 0)

"""road_class checks: tiles, coordinate conversion, distances, OS class mapping (Classified Unnumbered = C), the 25 m
verdict (yes / no / borderline), error and fallback paths, the shapefile reader and the zip range reader.
Invented data only; no network (HTTP is faked).
Run from the emailsync folder: python tests/test_facts_road_class.py   (or pytest)"""
import io
import json
import struct
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from agents.facts import road_class as R  # noqa: E402

SRC = {"dataset": "TEST roads", "version": "test", "url": "https://example.invalid/roads", "retrieved": "2027-01-01",
       "official": True}

def link(ident, cls, coords, number="", name="", trunk="false"):
    return {"identifier": ident, "class": cls, "roadNumber": number, "name1": name, "trunkRoad": trunk,
            "function": "Local Road", "formOfWay": "Single Carriageway", "coords": coords}

# ---------------------------------------------------------------- grid and coordinates
def test_tiles():
    assert R.tile_of(350000, 430000) == "SD"
    assert R.tile_of(350000, 380000) == "SJ"
    assert R.tile_of(350000, 520000) == "NY"
    assert R.tile_of(530000, 180000) == "TQ"
    assert R.tile_of(-5, 10) is None
    assert R.tiles_for_bbox(399000, 430000, 401000, 430500) == ["SD", "SE"]

def test_wgs84_to_bng_and_back():
    e, n = R.wgs84_to_bng(53.76, -2.70)
    assert 352000 < e < 356000 and 427000 < n < 432000, (e, n)
    lat, lon = R.bng_to_wgs84_rough(e, n)
    assert abs(lat - 53.76) < 1e-5 and abs(lon + 2.70) < 1e-5
    assert R.looks_bng(352000, 430000) and not R.looks_bng(-2.7, 53.7)

# ---------------------------------------------------------------- geometry
def test_point_distance():
    pt = {"type": "Point", "coords": (100.0, 100.0)}
    assert abs(R.dist_geom_to_line(pt, [(0, 130), (200, 130)]) - 30) < 1e-9
    assert abs(R.dist_geom_to_line(pt, [(140, 100)]) - 40) < 1e-9
    assert abs(R.dist_geom_to_line(pt, [(0, 0), (50, 0)]) - (50 ** 2 + 100 ** 2) ** 0.5) < 1e-9

def test_polygon_distance_from_edge():
    site = {"type": "Polygon", "coords": [(0, 0), (40, 0), (40, 20), (0, 20)]}
    assert abs(R.dist_geom_to_line(site, [(-50, 45), (90, 45)]) - 25) < 1e-9      # 25 m from the north edge
    assert R.dist_geom_to_line(site, [(-10, 10), (60, 10)]) == 0                     # crosses the site
    assert R.dist_geom_to_line(site, [(10, 5), (20, 5)]) == 0                        # wholly inside
    assert R.geom_bbox(site) == (0, 0, 40, 20)

# ---------------------------------------------------------------- classification
def test_classify_c_road_not_unclassified():
    c = R.classify(link("x", "Classified Unnumbered", [(0, 0)]))
    assert c["class"] == "C" and c["classified"] and c["official_class"] == "Classified Unnumbered"
    u = R.classify(link("y", "Unclassified", [(0, 0)]))
    assert u["class"] == "Unclassified" and not u["classified"]
    t = R.classify(link("z", "A Road", [(0, 0)], number="A999", trunk="true"))
    assert t["trunk"] and t["classified"] and t["road_number"] == "A999"
    assert R.classify(link("q", "Weird", [(0, 0)]))["class"] == "Unknown"
    assert R.classify(link("m", "Motorway", [(0, 0)], number="M99"))["classified"]

# ---------------------------------------------------------------- assess + 25 m test
SITE = {"type": "Polygon", "coords": [(1000, 1000), (1040, 1000), (1040, 1020), (1000, 1020)]}

def test_assess_picks_classified_beyond_closer_unclassified():
    links = [link("u1", "Unclassified", [(990, 1030), (1050, 1030)], name="Testy Lane"),           # 10 m
             link("c1", "Classified Unnumbered", [(900, 1090), (1100, 1090)], name="Madeup Road"),  # 70 m
             link("c2", "Classified Unnumbered", [(900, 1095), (1100, 1095)], name="Madeup Road"),  # same road, further
             link("a1", "A Road", [(900, 3000), (1100, 3000)], number="A999")]                      # out of radius
    r = R.assess(SITE, links, SRC, radius=500)
    assert r["status"] == "ok"
    assert [x["name"] for x in r["roads"]] == ["Testy Lane", "Madeup Road"]
    assert r["nearest_classified"]["name"] == "Madeup Road" and r["nearest_classified"]["distance_centreline_m"] == 70
    assert r["a1h_25m"]["within_25m"] == "no"
    assert all("_coords" not in x for x in r["roads"])
    assert r["roads"][0]["source"]["dataset"] == "TEST roads" and r["a1h_25m"]["source"]["retrieved"] == "2027-01-01"

def test_a1h_yes_borderline_no():
    def verdict(d, cls="Classified Unnumbered", approx=0.0):
        return R.assess(SITE, [link("c", cls, [(900, 1020 + d), (1100, 1020 + d)])], SRC, 500, approx)["a1h_25m"]
    assert verdict(20)["within_25m"] == "yes"
    assert verdict(30)["within_25m"] == "borderline"          # like a building set 27 m back: never a clean 'no'
    assert verdict(60)["within_25m"] == "no"
    assert verdict(24, approx=5)["within_25m"] == "borderline"
    assert verdict(10, cls="Unclassified")["status"] == "not_found"

def test_trunk_counts_and_unnamed_label():
    r = R.assess(SITE, [link("TRK-1", "Unknown", [(900, 1030), (1100, 1030)], trunk="true")], SRC, 500)
    assert r["a1h_25m"]["within_25m"] == "yes" and r["a1h_25m"]["trunk"]
    assert "TRK-1" in r["a1h_25m"]["road"]

def test_not_found_paths():
    r = R.assess(SITE, [], SRC, radius=500)
    assert r["status"] == "not_found" and "reason" in r and r["a1h_25m"]["within_25m"] == "no"
    r = R.assess(SITE, [], SRC, radius=30)
    assert r["a1h_25m"]["within_25m"] == "unknown"                  # radius too small to rule it out
    r = R.assess(SITE, [], SRC, radius=200, approx_m=180)
    assert r["a1h_25m"]["within_25m"] == "unknown"

def test_point_caveat():
    r = R.assess({"type": "Point", "coords": (0, 0)}, [link("c", "B Road", [(-50, 100), (50, 100)], number="B9999")], SRC)
    assert any("point" in c for c in r["a1h_25m"]["caveats"])

# ---------------------------------------------------------------- inputs
def test_parse_inputs():
    assert R.parse_polygon("1,2; 3,4;5,6") == [(1, 2), (3, 4), (5, 6)]
    for bad in ("1,2;3,4", "1,2,3;4,5;6,7", "a,b;c,d;e,f"):
        try: R.parse_polygon(bad); raise AssertionError(bad)
        except ValueError: pass
    g, approx, ll = R.parse_geojson({"type": "Feature", "geometry": {"type": "Polygon", "coordinates":
                                     [[[350000, 430000], [350050, 430000], [350050, 430050], [350000, 430000]]]}})
    assert g["type"] == "Polygon" and approx == 0 and ll is None
    g, approx, ll = R.parse_geojson({"type": "Point", "coordinates": [-2.7, 53.76]})
    assert g["type"] == "Point" and approx == 5.0 and abs(ll[0] - 53.76) < 1e-9

def test_cli_bad_input():
    rc = R.main(["--polygon", "1,2"])
    assert rc == 2

# ---------------------------------------------------------------- lookup error / fallback paths
def test_lookup_unavailable_and_osm_fallback():
    orig_links, orig_op = R.os_links_for, R._overpass
    try:
        def boom(*a, **k): raise RuntimeError("simulated outage")
        R.os_links_for = boom
        r = R.lookup({"type": "Point", "coords": (350000.0, 430000.0)}, 200, log=lambda m: None)
        assert r["status"] == "unavailable" and "simulated outage" in r["reason"] and "roads" not in r
        lat, lon = R.bng_to_wgs84_rough(350000, 430000)
        R._overpass = lambda q: ({"elements": [{"id": 1, "tags": {"highway": "unclassified", "name": "Fake Lane"},
                                                "geometry": [{"lat": lat + 0.0003, "lon": lon - 0.001},
                                                             {"lat": lat + 0.0003, "lon": lon + 0.001}]}]},
                                 "https://example.invalid/overpass")
        r = R.lookup({"type": "Point", "coords": (350000.0, 430000.0)}, 200, allow_osm=True, log=lambda m: None)
        assert r["status"] == "partial" and r["roads"][0]["class"] == "unverified"
        assert r["roads"][0]["source"]["official"] is False and r["a1h_25m"]["status"] == "unavailable"
        def dead(q): raise RuntimeError("overpass down")
        R._overpass = dead
        r = R.lookup({"type": "Point", "coords": (350000.0, 430000.0)}, 200, allow_osm=True, log=lambda m: None)
        assert r["status"] == "unavailable" and "overpass down" in r["reason"]
    finally:
        R.os_links_for, R._overpass = orig_links, orig_op

def test_osm_name_hint_keeps_os_class():
    orig_links, orig_op = R.os_links_for, R._overpass
    try:
        R.os_links_for = lambda g, rad, cache=None, log=None: (
            [link("n1", "Classified Unnumbered", [(349900.0, 430010.0), (350100.0, 430010.0)])], SRC)
        lat, lon = R.bng_to_wgs84_rough(349900, 430012)
        lat2, lon2 = R.bng_to_wgs84_rough(350100, 430012)
        R._overpass = lambda q: ({"elements": [{"id": 2, "tags": {"highway": "unclassified", "name": "Fake Road"},
                                                "geometry": [{"lat": lat, "lon": lon}, {"lat": lat2, "lon": lon2}]}]},
                                 "https://example.invalid/overpass")
        r = R.lookup({"type": "Point", "coords": (350000.0, 430000.0)}, 200, allow_osm=True, log=lambda m: None)
        road = r["roads"][0]
        assert road["class"] == "C" and road["name"] is None and road["name_hint"]["value"] == "Fake Road"
        assert road["name_hint"]["source"]["official"] is False and r["a1h_25m"]["road_name_hint"]["value"] == "Fake Road"
        assert r["a1h_25m"]["within_25m"] == "yes" and "_coords" not in road
    finally:
        R.os_links_for, R._overpass = orig_links, orig_op

# ---------------------------------------------------------------- shapefile reader (synthetic files)
def _write_shapefile(d, recs):
    """Minimal PolyLine shp/shx/dbf writer for tests. recs: [(attrs dict, coords)]."""
    fields = [("identifier", 38), ("class", 21), ("roadNumber", 10), ("name1", 40), ("trunkRoad", 5)]
    shp, shx, off = b"", b"", 50
    for i, (_, pts) in enumerate(recs):
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        content = struct.pack("<i4d2i", 3, min(xs), min(ys), max(xs), max(ys), 1, len(pts)) + struct.pack("<i", 0)
        content += b"".join(struct.pack("<2d", *p) for p in pts)
        shp += struct.pack(">2i", i + 1, len(content) // 2) + content
        shx += struct.pack(">2i", off, len(content) // 2)
        off += 4 + len(content) // 2
    def header(length):
        return struct.pack(">7i", 9994, 0, 0, 0, 0, 0, length // 2) + struct.pack("<2i4d4d", 1000, 3, 0, 0, 0, 0, 0, 0, 0, 0)
    (d / "T_RoadLink.shp").write_bytes(header(100 + len(shp)) + shp)
    (d / "T_RoadLink.shx").write_bytes(header(100 + len(shx)) + shx)
    rlen = 1 + sum(l for _, l in fields)
    hlen = 32 + 32 * len(fields) + 1
    db = struct.pack("<B3BIHH20x", 3, 27, 1, 1, len(recs), hlen, rlen)
    for name, l in fields:
        db += name.encode().ljust(11, b"\0") + b"C" + b"\0" * 4 + bytes([l, 0]) + b"\0" * 14
    db += b"\x0d"
    for attrs, _ in recs:
        db += b" " + b"".join(str(attrs.get(n, "")).encode().ljust(l)[:l] for n, l in fields)
    (d / "T_RoadLink.dbf").write_bytes(db + b"\x1a")
    return {e: d / f"T_RoadLink.{e}" for e in ("shp", "shx", "dbf")}

def test_read_links_bbox_filter():
    d = Path(tempfile.mkdtemp(prefix="road_class_test_"))
    p = _write_shapefile(d, [({"identifier": "AA", "class": "Classified Unnumbered", "name1": "Near Lane"},
                              [(100.0, 100.0), (200.0, 100.0)]),
                             ({"identifier": "BB", "class": "A Road", "roadNumber": "A999", "trunkRoad": "true"},
                              [(5000.0, 5000.0), (5100.0, 5000.0), (5200.0, 5050.0)])])
    got = R.read_links(p["shp"], p["shx"], p["dbf"], (0, 0, 1000, 1000))
    assert len(got) == 1 and got[0]["identifier"] == "AA" and got[0]["class"] == "Classified Unnumbered"
    assert got[0]["coords"] == [(100.0, 100.0), (200.0, 100.0)]
    got = R.read_links(p["shp"], p["shx"], p["dbf"], (0, 0, 9000, 9000))
    assert [g["roadNumber"] for g in got] == ["", "A999"] and len(got[1]["coords"]) == 3 and got[1]["trunkRoad"] == "true"

# ---------------------------------------------------------------- zip range reader (fake HTTP)
class _Resp:
    def __init__(self, content=b"", headers=None, status=200):
        self.content, self.headers, self.status_code = content, headers or {}, status

class _FakeHttp:
    def __init__(self, blob): self.blob = blob
    def get(self, url, headers=None, **k):
        a, b = headers["Range"].split("=")[1].split("-")
        return _Resp(self.blob[int(a):int(b) + 1])

def test_zip_member_by_range():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("data/XX_RoadLink.shp", b"shape" * 1000)
        z.writestr("data/XX_RoadLink.dbf", b"table" * 500)
    blob = buf.getvalue()
    orig = R._http
    try:
        R._http = lambda: _FakeHttp(blob)
        cd = R._central_directory("u", len(blob))
        assert set(cd) == {"data/XX_RoadLink.shp", "data/XX_RoadLink.dbf"}
        assert R._fetch_member("u", cd["data/XX_RoadLink.shp"]) == b"shape" * 1000
    finally:
        R._http = orig

def test_ensure_tile_uses_cache_when_api_down():
    d = Path(tempfile.mkdtemp(prefix="road_class_cache_"))
    v = d / "2099-01"; v.mkdir()
    for e in ("shp", "shx", "dbf"): (v / f"ZZ_RoadLink.{e}").write_bytes(b"x")
    (v / "ZZ_meta.json").write_text(json.dumps({"tile": "ZZ", "version": "2099-01"}))
    orig = R.os_product_info
    try:
        def down(): raise RuntimeError("no network")
        R.os_product_info = down
        paths, meta = R.ensure_tile("ZZ", d, log=lambda m: None)
        assert meta["version"] == "2099-01" and paths["shp"].exists()
        try: R.ensure_tile("YY", d, log=lambda m: None); raise AssertionError("should fail")
        except RuntimeError as e: assert "no network" in str(e) or "YY" in str(e)
    finally:
        R.os_product_info = orig

if __name__ == "__main__":
    ok = True
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try: fn(); print("PASS", name)
            except Exception as e:  # noqa: BLE001
                ok = False; print("FAIL", name, repr(e))
    sys.exit(0 if ok else 1)

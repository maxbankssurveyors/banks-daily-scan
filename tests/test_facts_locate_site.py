"""locate_site checks: grid refs, RPA parcel IDs, E/N pairs, BNG<->WGS84, WKT/GML polygons, UPRN file lookup,
choosing the point, the fallbacks and error paths, and the CLI. Invented data only, no network (a fake HTTP object).
Run from the emailsync folder: python tests/test_facts_locate_site.py"""
import contextlib
import io
import json
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from agents.facts import locate_site as L  # noqa: E402

ok = True


def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok &= bool(cond)


TMP = Path(tempfile.mkdtemp())


class Resp:
    def __init__(self, status, data):
        self.status_code, self._d = status, data

    def json(self):
        return self._d


class FakeHTTP:
    """Answers postcodes.io, Nominatim and planning.data from a dict; records calls."""
    def __init__(self, postcode=None, nominatim=None, titles=None, fail=False):
        self.postcode, self.nominatim, self.titles, self.fail, self.calls = postcode, nominatim, titles, fail, []

    def get(self, url, params=None, timeout=None, headers=None):
        self.calls.append((url, dict(params or {})))
        if self.fail:
            raise ConnectionError("offline")
        if "postcodes.io" in url:
            return Resp(404, {"status": 404}) if self.postcode is None else Resp(200, {"result": self.postcode})
        if "nominatim" in url:
            return Resp(200, self.nominatim or [])
        if "planning.data" in url:
            return Resp(200, {"entities": self.titles or []})
        return Resp(500, {})


L.time.sleep = lambda s: None          # no rate-limit waits in tests

# ---- grid squares and grid refs --------------------------------------------------------------------------------
check("SD square offset", L.square_offset("SD") == (300000, 400000))
check("SJ square offset", L.square_offset("SJ") == (300000, 300000))
check("TQ square offset", L.square_offset("TQ") == (500000, 100000))
check("invalid square", L.square_offset("SI") is None and L.square_offset("Z1") is None)
check("10-figure NGR exact", L.parse_ngr("SD 12345 67890") == (312345, 467890, 1))
check("compact 10-figure NGR", L.parse_ngr("SD1234567890") == (312345, 467890, 1))
check("6-figure NGR centred in its 100 m square", L.parse_ngr("SD 123 678") == (312350, 467850, 100))
check("odd digit count rejected", L.parse_ngr("SD 12345 6789") is None)

# ---- RPA parcel IDs are not grid refs ------------------------------------------------------------------------
check("RPA parcel SD1234 5678 -> sheet + parcel centroid", L.rpa_parcel_to_en("SD", "1234", "5678") == (312565, 434785, 10))
g = L.find_grid_refs("Field SD1234 5678 arable 2.1 ha")
check("compact 4+4 read as RPA parcel", len(g) == 1 and g[0]["kind"] == "rpa_parcel" and g[0]["easting"] == 312565)
g = L.find_grid_refs("Item RP9 SD1234 5678 120m")
check("compact 4+4 without parcel words still RPA, flagged ambiguous with the grid-ref reading",
      g[0]["kind"] == "rpa_parcel" and "E 312345 N 456785" in g[0]["ambiguous"])
g = L.find_grid_refs("Grid reference: SD12345678")
check("labelled compact 8-figure is a grid ref", g[0]["kind"] == "ngr" and (g[0]["easting"], g[0]["northing"]) == (312345, 456785))
g = L.find_grid_refs("Site centred on SD 1234 5678")
check("spaced 8-figure is a grid ref, labelled", g[0]["kind"] == "ngr" and g[0]["labelled"] and g[0]["precision_m"] == 10)
g = L.find_grid_refs("Feature 2001 0.45km NE SD 123 678 possible enclosure")
check("heritage-table ref flagged as a nearby feature", g[0].get("nearby_feature") is True)
check("4-figure unlabelled ignored", L.find_grid_refs("Sheet SD12 and SD 12 34") == [])
check("lowercase words not read as refs", L.find_grid_refs("send 1234 5678") == [])

# ---- E/N pairs, lat/lon, UPRN, postcode -----------------------------------------------------------------------
e = L.find_en_pairs("Description\nEasting (x)\n312345\nNorthing (y)\n456789\nPlanning")
check("application-form E/N pair", len(e) == 1 and (e[0]["easting"], e[0]["northing"]) == (312345, 456789))
e = L.find_en_pairs("Location E: 312345 N: 456789.")
check("E: / N: pair", e and e[0]["labelled"])
e = L.find_en_pairs("extent 312345/456789 Location (easting/northing)")
check("slash pair with E/N context, unlabelled", e and not e[0]["labelled"])
check("bare number pair without context ignored", L.find_en_pairs("Invoice 312345, 456789") == [])
check("lat/lon pair", L.find_latlon("at 53.80123, -2.70456 on the map")[0]["lat"] == 53.80123)
check("UPRN found", L.find_uprns("UPRN: 100012345678 and UPRN 100012345678") == ["100012345678"])
check("postcode found", L.find_postcode("Example Farm, Exampletown, ZZ9 9ZZ") == "ZZ9 9ZZ")

# ---- coordinates ----------------------------------------------------------------------------------------------
lat, lon = L.bng_to_wgs84(350000, 430000)
e2, n2 = L.wgs84_to_bng(lat, lon)
check("BNG -> WGS84 -> BNG round trip within 2 m", abs(e2 - 350000) <= 2 and abs(n2 - 430000) <= 2)
check("BNG point lands in north-west England", 53.5 < lat < 54.0 and -3.0 < lon < -2.5)
lat0, lon0 = L.bng_to_wgs84(400000, -100000)
check("true origin is about 49N 2W", abs(lat0 - 49) < 0.01 and abs(lon0 + 2) < 0.01)
check("haversine 1 degree latitude ~111 km", 110000 < L.distance_m(53, -2, 54, -2) < 112000)

# ---- polygons -------------------------------------------------------------------------------------------------
sq = "POLYGON ((0 0, 100 0, 100 100, 0 100, 0 0), (40 40, 60 40, 60 60, 40 60, 40 40))"
polys = L.parse_wkt(sq)
check("WKT polygon with hole parsed", len(polys) == 1 and len(polys[0]) == 2)
check("point inside", L.point_in_rings(10, 10, polys))
check("point in hole is outside", not L.point_in_rings(50, 50, polys))
check("point outside", not L.point_in_rings(150, 50, polys))
check("BNG area minus hole", L.polygon_area_m2(polys, "EPSG:27700") == 10000 - 400)
mp = L.parse_wkt("MULTIPOLYGON (((0 0, 1 0, 1 1, 0 0)), ((5 5, 6 5, 6 6, 5 5)))")
check("MULTIPOLYGON parsed into 2 polygons", len(mp) == 2 and len(mp[1][0]) == 4)
check("bad WKT -> []", L.parse_wkt("POINT (1 2)") == [] and L.parse_wkt("") == [])

GML = """<?xml version="1.0"?>
<wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs" xmlns:gml="http://www.opengis.net/gml"
  xmlns:LR="www.landregistry.gov.uk">
 <gml:featureMember><LR:PREDEFINED gml:id="x1"><LR:INSPIREID>11111111</LR:INSPIREID>
  <LR:GEOMETRY><gml:Polygon><gml:exterior><gml:LinearRing><gml:posList>
   350000 430000 350100 430000 350100 430100 350000 430100 350000 430000</gml:posList></gml:LinearRing></gml:exterior>
  </gml:Polygon></LR:GEOMETRY></LR:PREDEFINED></gml:featureMember>
 <gml:featureMember><LR:PREDEFINED gml:id="x2"><LR:INSPIREID>22222222</LR:INSPIREID>
  <LR:GEOMETRY><gml:Polygon><gml:exterior><gml:LinearRing><gml:posList>
   360000 440000 360100 440000 360100 440100 360000 440000</gml:posList></gml:LinearRing></gml:exterior>
  </gml:Polygon></LR:GEOMETRY></LR:PREDEFINED></gml:featureMember>
</wfs:FeatureCollection>"""
gml = TMP / "inspire.gml"
gml.write_text(GML, encoding="utf-8")
found, err = L.title_polygon_gml(gml, 350050, 430050)
check("local INSPIRE GML polygon found", err is None and found[0]["inspire_id"] == "11111111"
      and found[0]["area_m2"] == 10000 and found[0]["source"]["retrieved"])
found, err = L.title_polygon_gml(gml, 355000, 435000)
check("GML: point in no polygon -> not_found", not found and err["status"] == "not_found")
found, err = L.title_polygon_gml(TMP / "missing.gml", 1, 1)
check("GML: missing file -> unavailable", err["status"] == "unavailable")

# ---- UPRN file --------------------------------------------------------------------------------------------------
csvtxt = "UPRN,X_COORDINATE,Y_COORDINATE,LATITUDE,LONGITUDE\n999000000001,350000.00,430000.00,53.7,-2.7\n" \
         "999000000002,360000.00,440000.00,53.8,-2.6\n"
csvp = TMP / "uprn.csv"
csvp.write_text(csvtxt, encoding="utf-8")
zp = TMP / "uprn.zip"
with zipfile.ZipFile(zp, "w") as z:
    z.writestr("osopenuprn_test.csv", csvtxt)
f, err = L.uprn_lookup(["999000000002"], csvp)
check("UPRN found in CSV", err is None and f["999000000002"]["easting"] == 360000 and f["999000000002"]["confidence"] == "high")
f, err = L.uprn_lookup(["999000000001"], zp)
check("UPRN found in zip", err is None and f["999000000001"]["lat"] == 53.7)
f, err = L.uprn_lookup(["999000000009"], csvp)
check("UPRN missing -> not_found", not f and err["status"] == "not_found")
f, err = L.uprn_lookup(["999000000001"], None)
check("no UPRN file -> unavailable with reason", err["status"] == "unavailable" and "download" in err["reason"])

# ---- address handling ------------------------------------------------------------------------------------------
v = L.address_variants("Example Farm, Sample Lane, Testville, Exampletown, ZZ9 9ZZ")
check("address variants drop postcode and trailing parts", v[0] == "Example Farm, Sample Lane, Testville, Exampletown"
      and "Example Farm" in v and "Example Farm, Testville" in v and all("ZZ9" not in q for q in v))
check("OSM match needs every word", L.osm_match_ok({"display_name": "Example Farm, Sample Lane"}, "Example Farm")
      and not L.osm_match_ok({"display_name": "Example Hall, Sample Lane"}, "Example Farm"))
check("OSM match needs the house number",
      L.osm_match_ok({"display_name": "12, Sample Lane", "address": {"house_number": "12"}}, "12 Sample Lane")
      and not L.osm_match_ok({"display_name": "Sample Lane", "address": {}}, "12 Sample Lane"))

# ---- choosing --------------------------------------------------------------------------------------------------
def C(method, e, n, conf, **kw):
    la, lo = L.bng_to_wgs84(e, n)
    c = L._cand(method, la, lo, e, n, 10, conf, None, L._src("test"))
    c.update(kw)
    return c

pc = C("postcode_centroid", 350000, 430000, "low")
ch, w = L.choose([pc], pc)
check("postcode only -> centroid, low, warned", ch["method"] == "postcode_centroid" and ch["confidence"] == "low"
      and any("1 km" in x for x in w))
ch, w = L.choose([C("rpa_parcel", 350200, 430200, "medium"), C("document_en", 350900, 430900, "high"), pc], pc)
check("high document E/N beats medium parcel", ch["method"] == "document_en" and ch["distance_from_postcode_m"] > 1000)
ch, w = L.choose([C("document_ngr", 351000, 431000, "high"), C("document_ngr", 351050, 431020, "high"),
                  C("document_ngr", 356000, 436000, "high")], None)
check("largest cluster wins, spread warned", ch["easting"] == 351000 and ch["supporting"] == 2 and w)
ch, w = L.choose([C("document_en", 380000, 460000, "high"), pc], pc)
check(">10 km from the postcode downgrades to medium", ch["confidence"] == "medium" and any("km" in x for x in w))
ch, w = L.choose([C("document_ngr", 351000, 431000, "low", nearby_feature=True),
                  C("address_geocode", 350100, 430100, "low", road_only=True), pc], pc)
check("nearby features and road-only matches never chosen", ch["method"] == "postcode_centroid")
check("nothing at all -> None", L.choose([], None)[0] is None)

# ---- locate(): end to end with a fake network ------------------------------------------------------------------
la, lo = L.bng_to_wgs84(350000, 430000)
PC = {"postcode": "ZZ9 9ZZ", "latitude": la, "longitude": lo, "eastings": 350000, "northings": 430000,
      "admin_district": "Exampleshire"}
sla, slo = L.bng_to_wgs84(350800, 430600)
ring = ", ".join(f"{x:.6f} {y:.6f}" for y, x in (L.bng_to_wgs84(350700, 430500), L.bng_to_wgs84(350900, 430500),
                                                  L.bng_to_wgs84(350900, 430700), L.bng_to_wgs84(350700, 430700),
                                                  L.bng_to_wgs84(350700, 430500)))
TITLE = [{"entity": 1, "reference": "33333333", "geometry": f"MULTIPOLYGON ((({ring})))", "entry-date": "2026-01-01",
          "start-date": "2010-01-01", "end-date": ""}]
http = FakeHTTP(postcode=PC, titles=TITLE)
r = L.locate(postcode="ZZ9 9ZZ", texts=["Easting (x) 350800 Northing (y) 430600"], http=http)
check("locate: document E/N chosen, high", r["status"] == "found" and r["method"] == "document_en"
      and r["confidence"] == "high" and r["point"]["easting"] == 350800)
check("locate: distance from postcode reported", 900 < r["point"]["distance_from_postcode_m"] < 1100)
check("locate: INSPIRE polygon attached with source", r["polygon"]["inspire_id"] == "33333333"
      and r["polygon"]["contains_point"] and abs(r["polygon"]["area_m2"] - 40000) < 100
      and r["polygon"]["source"]["url"].endswith("/entity/1") and r["polygon"]["source"]["retrieved"])
check("locate: admin areas from postcodes.io", r["admin"]["value"]["admin_district"] == "Exampleshire")
check("locate: no geocode call when a strong document point exists",
      not any("nominatim" in u for u, _ in http.calls))
check("locate: every candidate has a dataset and date", all(c["source"]["dataset"] and c["source"]["retrieved"]
                                                           for c in r["candidates"]))
json.dumps(r)

nom = [{"lat": str(sla), "lon": str(slo), "display_name": "Example Farm, Sample Lane, Testville",
        "addresstype": "farm", "category": "place", "type": "farm", "osm_type": "node", "osm_id": 1}]
r = L.locate(address="Example Farm, Sample Lane, Testville, ZZ9 9ZZ", http=FakeHTTP(PC, nom, TITLE))
check("locate: address geocoded near the postcode, medium", r["method"] == "address_geocode"
      and r["confidence"] == "medium" and r["point"]["source"]["dataset"].startswith("OpenStreetMap"))

far = [dict(nom[0], lat="55.0", lon="-3.5")]
r = L.locate(address="Example Farm, Sample Lane, Testville, ZZ9 9ZZ", http=FakeHTTP(PC, far, []))
check("locate: far OSM match rejected -> centroid, low, polygon not_found",
      r["method"] == "postcode_centroid" and r["confidence"] == "low" and r["polygon"] is None
      and any(e["step"] == "inspire_polygon" and e["status"] == "not_found" for e in r["errors"]))

r = L.locate(postcode="ZZ9 9ZZ", http=FakeHTTP(postcode=None))
check("locate: unknown postcode -> not_found with reason", r["status"] == "not_found"
      and any(e["step"] == "postcode" and e["status"] == "not_found" for e in r["errors"]))
r = L.locate(postcode="ZZ9 9ZZ", http=FakeHTTP(fail=True))
check("locate: network down -> postcode unavailable", any(e["step"] == "postcode" and e["status"] == "unavailable"
                                                          for e in r["errors"]))
r = L.locate()
check("locate: no inputs -> unavailable", r["status"] == "unavailable")
r = L.locate(postcode="not a postcode", http=FakeHTTP(PC))
check("locate: invalid postcode rejected", any("not a valid postcode" in e["reason"] for e in r["errors"]))
r = L.locate(texts=["Grid reference SD 50800 30600"], offline=True)
check("locate offline: grid ref found, polygon skipped, no crash", r["status"] == "found"
      and r["method"] == "document_ngr" and r["polygon"] is None)
r = L.locate(en=(350800, 430600), offline=True, polygon=False)
check("locate: given E/N is used as is", r["method"] == "point_given" and r["point"]["northing"] == 430600)
r = L.locate(texts=["UPRN: 999000000002"], uprn_csv=str(csvp), offline=True)
check("locate: UPRN in text resolved from file", r["method"] == "uprn" and r["point"]["easting"] == 360000)
r = L.locate(texts=["no locations here"], inspire_gml=str(gml), offline=True)
check("locate: nothing found -> not_found", r["status"] == "not_found" and r["point"] is None)
r = L.locate(en=(350050, 430050), inspire_gml=str(gml), offline=True)
check("locate: local GML polygon used", r["polygon"]["inspire_id"] == "11111111")

# ---- documents ---------------------------------------------------------------------------------------------------
import docx  # noqa: E402
d = docx.Document()
d.add_paragraph("Site plan")
t = d.add_table(rows=1, cols=2)
t.rows[0].cells[0].text = "Grid reference"
t.rows[0].cells[1].text = "SD 50800 30600"
dp = TMP / "plan.docx"
d.save(str(dp))
(TMP / "note.txt").write_text("Location E: 350800 N: 430600", encoding="utf-8")
(TMP / "photo.jpg").write_bytes(b"\xff\xd8")
cands, read, errs = L.candidates_from_files([dp, TMP / "note.txt", TMP / "photo.jpg"])
check("docx table grid ref read", any(c["method"] == "document_ngr" and c["easting"] == 350800 for c in cands))
check("txt E/N read with file source", any(c["method"] == "document_en" and c["source"]["file"].endswith("note.txt")
                                           for c in cands))
check("unsupported file reported, not fatal", len(read) == 2 and errs and errs[0]["status"] == "unavailable")
(TMP / "bad.pdf").write_bytes(b"not a pdf")
_, _, errs = L.candidates_from_files([TMP / "bad.pdf"])
check("corrupt PDF -> unavailable with reason", errs and "could not read" in errs[0]["reason"])

# ---- CLI ---------------------------------------------------------------------------------------------------------
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    code = L.main(["--text", "Grid reference SD 50800 30600", "--offline", "--brief"])
out = json.loads(buf.getvalue())
check("CLI exit 0 and JSON", code == 0 and out["status"] == "found" and "candidates" not in out)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    code = L.main(["--text", "nothing", "--offline"])
check("CLI exit 2 when not found", code == 2 and json.loads(buf.getvalue())["status"] == "not_found")

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

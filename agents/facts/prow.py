"""
prow.py - public rights of way (footpaths, bridleways, byways) near a site, from the highway authority's own
definitive map layer where a free one exists, else OpenStreetMap tags flagged 'not definitive'.

Why: a public right of way across or beside a building or yard changes what can be built (Class Q / Part 6 access,
diversion orders, s.130 obstruction) and must be in the planning statement and the valuation. The legal record is the
authority's definitive map and statement; anything else is a pointer only.

Sources (all free, no sign-up):
  Lancashire County Council   ArcGIS feature service 'Public_Rights_of_Way' (LCC open data; the working copy of the
                              definitive map with DEFINITIVE flag, DMMO status, closures) + 'PROW_Applications_for_
                              Legal_Orders' (pending modification/diversion applications). Covers the 12 Lancashire
                              districts. NOT Blackburn with Darwen or Blackpool (unitary authorities).
  Yorkshire Dales NPA         ArcGIS 'ProW_within_the_Yorkshire_Dales' (route number + designation; the national park
                              manages rights of way inside the park, including the Lancashire and Cumbria extensions).
  North Yorkshire Council     monthly OGL shapefile on hub.datanorthyorkshire.org. 6.8 MB download, so it is only fetched
                              with --allow-download (cached under output/cache/prow/). Without it: 'unavailable'.
  Blackburn with Darwen,      no free definitive map layer found (Dec 2026). 'unavailable' + OSM fallback.
  Blackpool
  OpenStreetMap (Overpass)    fallback everywhere: ways with designation=public_footpath|public_bridleway|byway_open_
                              to_all_traffic|restricted_byway (and prow_ref). Every OSM result carries
                              definitive=False and 'not definitive'.

CLI (run from the emailsync folder):
  python -m agents.facts.prow --postcode "ZZ9 9ZZ" [--radius 250]
  python -m agents.facts.prow --lat 53.9 --lon -2.6
  python -m agents.facts.prow --en 352000 432000
  python -m agents.facts.prow --polygon "352000,432000;352050,432000;352050,432040"   (BNG site edge)
  python -m agents.facts.prow --geojson site.geojson
  ... [--authority lancashire|ydnpa|north_yorkshire|blackburn|blackpool] [--no-osm] [--allow-download] [--out F]

Output: JSON. status ok | not_found | partial (OSM only) | unavailable. Each route: ref, type, distance_m (from site
edge; 0 = crosses/inside), definitive (True/False/None), source {dataset, url, retrieved, official}.
Cutoff: the layers are today's map; --cutoff only adds a note (a path added/diverted after the cutoff cannot be
removed from the answer: check START_DATE/EDIT_DATE where given).
Pure functions (no network): parse_arcgis_features, lancs_route, ydnpa_route, nyc_route, osm_route, rank_routes,
authorities_for, summarise.
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import math
import os
import sys
import zipfile
from pathlib import Path

from agents.facts import road_class as RC

ROOT = Path(__file__).resolve().parent.parent.parent
CACHE = Path(os.environ.get("PROW_CACHE") or ROOT / "output" / "cache" / "prow")
UA = {"User-Agent": "prow-fact-tool/1.0 (python-requests)"}
TIMEOUT = 40
DEFAULT_RADIUS = 250.0

LCC_BASE = "https://services-eu1.arcgis.com/9MmxkLJT84uEwsJx/arcgis/rest/services/"
LCC_PROW = LCC_BASE + "Public_Rights_of_Way/FeatureServer/0"
LCC_ORDERS = LCC_BASE + "PROW_Applications_for_Legal_Orders/FeatureServer/0"
YDNPA_PROW = ("https://services-eu1.arcgis.com/cpz9eVqWZG2uIQFC/arcgis/rest/services/"
              "ProW_within_the_Yorkshire_Dales/FeatureServer/0")
NYC_DATASET = "https://hub.datanorthyorkshire.org/dataset/north-yorkshire-county-council-public-rights-of-way"
NYC_API = "https://hub.datanorthyorkshire.org/api/3/action/package_show?id=north-yorkshire-county-council-public-rights-of-way"
OSM_DESIGNATIONS = ("public_footpath", "public_bridleway", "byway_open_to_all_traffic", "restricted_byway",
                    "public_byway", "byway")

AUTHORITIES = {
    "lancashire": {"name": "Lancashire County Council", "official": True,
                   "fallback": ["LCC online definitive map (MARIO) and the definitive statement",
                                "ask LCC Public Rights of Way team for a definitive map extract"]},
    "ydnpa": {"name": "Yorkshire Dales National Park Authority", "official": True,
              "fallback": ["YDNPA definitive map viewer", "ask the YDNPA rights of way team"]},
    "north_yorkshire": {"name": "North Yorkshire Council", "official": True,
                        "fallback": ["run again with --allow-download (monthly OGL shapefile, 6.8 MB)",
                                     "North Yorkshire Council rights of way map: https://www.northyorks.gov.uk/rights-way-maps"]},
    "blackburn": {"name": "Blackburn with Darwen Borough Council", "official": None,
                  "fallback": ["no free online layer found; ask the council PROW officer for a definitive map extract",
                               "OSM result below is a pointer only"]},
    "blackpool": {"name": "Blackpool Council", "official": None,
                  "fallback": ["no free online layer found; ask the council for a definitive map extract",
                               "OSM result below is a pointer only"]},
}
LANCS_DISTRICTS = {"Burnley", "Chorley", "Fylde", "Hyndburn", "Lancaster", "Pendle", "Preston", "Ribble Valley",
                   "Rossendale", "South Ribble", "West Lancashire", "Wyre"}


def today():
    return dt.date.today().isoformat()


def src(dataset, url, official, **extra):
    return {"dataset": dataset, "url": url, "retrieved": today(), "official": official, **extra}


# ------------------------------------------------------------------------------------------------ pure helpers
def authorities_for(district: str | None, county: str | None = None) -> list[str]:
    """postcodes.io admin_district/admin_county -> authority keys to query (official first). Pure."""
    d = (district or "").strip()
    if d in LANCS_DISTRICTS or (county or "") == "Lancashire":
        keys = ["lancashire"]
        if d == "Lancaster":
            keys.append("ydnpa")        # Dales extension (Leck/Casterton fells side) lies partly in Lancaster district
        return keys
    if d == "Blackburn with Darwen": return ["blackburn"]
    if d == "Blackpool": return ["blackpool"]
    if d in ("North Yorkshire", "Craven", "Richmondshire", "Harrogate"): return ["ydnpa", "north_yorkshire"]
    if d in ("Westmorland and Furness",): return ["ydnpa"]
    return []


def _epoch_date(ms):
    """ArcGIS epoch ms -> YYYY-MM-DD; None for null or the 1899/1900 'no date' sentinel. Pure."""
    if ms is None: return None
    try:
        d = dt.datetime(1970, 1, 1) + dt.timedelta(milliseconds=int(ms))
    except (TypeError, ValueError, OverflowError):
        return None
    return None if d.year < 1901 else d.date().isoformat()


def parse_arcgis_features(js: dict) -> list[dict]:
    """ArcGIS query JSON (outSR 27700) -> [{'attrs':{}, 'lines':[[(e,n),...],...]}]. Raises ValueError on an error
    payload. Pure."""
    if not isinstance(js, dict): raise ValueError("not a JSON object")
    if js.get("error"): raise ValueError(f"arcgis error: {js['error'].get('message') or js['error']}")
    out = []
    for f in js.get("features", []) or []:
        g = f.get("geometry") or {}
        paths = g.get("paths") or ([[[g["x"], g["y"]]]] if "x" in g else [])
        out.append({"attrs": f.get("attributes") or {}, "lines": [[tuple(p[:2]) for p in path] for path in paths]})
    return out


def _dist(geom, lines):
    return min((RC.dist_geom_to_line(geom, ln) for ln in lines if ln), default=math.inf)


def _clean(v):
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


def lancs_route(feat: dict, geom: dict, source: dict) -> dict:
    """One LCC feature -> route record. Pure."""
    a = {k: _clean(v) for k, v in feat["attrs"].items()}
    definitive = {"Y": True, "N": False}.get((a.get("DEFINITIVE") or "").upper())
    rec = {"ref": a.get("PathRefLong") or a.get("FP_UNIQUE"), "ref_short": a.get("PathRefShort"),
           "type": a.get("PATH_TYPE"), "district": a.get("D_DISTRICT"), "parish": a.get("D_PARISH"),
           "number": a.get("PATH_NUMBE"), "definitive": definitive,
           "public_status": a.get("PUB_STAT"), "dmmo_status": a.get("DMMOSTATUS"), "dmmo_url": a.get("DMMOUrl"),
           "temporary_closure": a.get("TempClosureSummary"), "width_m": a.get("PATH_WIDTH") or None,
           "start_date": _epoch_date(a.get("START_DATE")), "end_date": _epoch_date(a.get("END_DATE")),
           "edit_date": _epoch_date(a.get("EDIT_DATE")),
           "distance_m": round(_dist(geom, feat["lines"]), 1), "source": source}
    flags = []
    if definitive is False: flags.append("not on the definitive map (LCC DEFINITIVE=N): check status")
    if rec["dmmo_status"]: flags.append(f"modification order {rec['dmmo_status'].lower()}")
    if rec["end_date"]: flags.append(f"end date {rec['end_date']} (stopped up/diverted?)")
    if rec["temporary_closure"]: flags.append("temporary closure recorded")
    if a.get("PATH_TYPE") and "Application" in a["PATH_TYPE"]: flags.append("public path order application")
    rec["flags"] = flags
    return {k: v for k, v in rec.items() if v not in (None, [], "")} | {"definitive": definitive}


def ydnpa_route(feat: dict, geom: dict, source: dict) -> dict:
    a = {k: _clean(v) for k, v in feat["attrs"].items()}
    return {"ref": a.get("number"), "type": a.get("designatio"), "definitive": None,
            "definitive_note": "YDNPA published layer; the sealed definitive map is the legal record",
            "distance_m": round(_dist(geom, feat["lines"]), 1), "source": source}


def nyc_route(rec: dict, geom: dict, source: dict) -> dict:
    """North Yorkshire shapefile record (field names vary by release; read what is there). Pure."""
    low = {k.lower(): _clean(v) for k, v in rec.items() if k != "coords"}
    pick = lambda *ks: next((low[k] for k in ks if low.get(k)), None)  # noqa: E731
    return {"ref": pick("prow_ref", "routecode", "route_code", "path_ref", "ref", "row_number", "number", "name"),
            "type": pick("status", "prow_type", "type", "designatio", "category", "row_type"),
            "parish": pick("parish", "parishname", "parish_nam"), "definitive": None,
            "definitive_note": "NYC open data extract of the definitive map; the sealed map is the legal record",
            "attributes": {k: v for k, v in low.items() if v is not None},
            "distance_m": round(RC.dist_geom_to_line(geom, rec["coords"]), 1), "source": source}


def osm_route(way: dict, geom: dict, source: dict) -> dict | None:
    """Overpass way (out tags geom) -> route, flagged not definitive. None if it is not a public right of way. Pure."""
    t = way.get("tags") or {}
    des = t.get("designation")
    if des not in OSM_DESIGNATIONS and not t.get("prow_ref"):
        return None
    coords = [RC.wgs84_to_bng(g["lat"], g["lon"]) for g in way.get("geometry", [])]
    if not coords: return None
    return {"ref": t.get("prow_ref"), "type": des or "unknown (prow_ref only)", "name": t.get("name"),
            "osm_highway": t.get("highway"), "osm_id": way.get("id"), "definitive": False,
            "warning": "not definitive: OpenStreetMap tag only; confirm on the authority's definitive map",
            "distance_m": round(RC.dist_geom_to_line(geom, coords), 1), "source": source}


def rank_routes(routes: list[dict], radius: float, max_routes: int = 25) -> list[dict]:
    """Keep routes within radius, merge duplicate refs (keep the nearest piece), nearest first. Pure."""
    best = {}
    for r in routes:
        if r.get("distance_m") is None or r["distance_m"] > radius: continue
        k = (r.get("ref") or r.get("name") or r.get("osm_id") or f"_{id(r)}", r.get("type"))
        if k not in best or r["distance_m"] < best[k]["distance_m"]:
            best[k] = r
    out = sorted(best.values(), key=lambda r: r["distance_m"])
    for r in out:
        r["crosses_or_inside_site"] = r["distance_m"] == 0
    return out[:max_routes]


def summarise(routes: list[dict]) -> dict:
    """Headline facts. Pure."""
    if not routes: return {"nearest": None, "crossing": [], "count": 0}
    return {"nearest": {k: routes[0].get(k) for k in ("ref", "type", "distance_m", "definitive")},
            "crossing": [r.get("ref") or r.get("type") for r in routes if r["distance_m"] == 0],
            "count": len(routes), "any_not_definitive": any(r.get("definitive") is False for r in routes)}


# ------------------------------------------------------------------------------------------------ network
def _http():
    import requests
    return requests


def arcgis_query(url: str, geom: dict, radius: float) -> list[dict]:
    """Spatial query in BNG (EPSG:27700). Raises on network/HTTP/ArcGIS errors."""
    e0, n0, e1, n1 = RC.geom_bbox(geom)
    params = {"f": "json", "geometry": f"{e0 - radius},{n0 - radius},{e1 + radius},{n1 + radius}",
              "geometryType": "esriGeometryEnvelope", "inSR": 27700, "outSR": 27700,
              "spatialRel": "esriSpatialRelIntersects", "outFields": "*", "returnGeometry": "true",
              "resultRecordCount": 500}
    r = _http().get(url + "/query", params=params, headers=UA, timeout=TIMEOUT)
    r.raise_for_status()
    return parse_arcgis_features(r.json())


def layer_edit_date(url: str) -> str | None:
    try:
        js = _http().get(url, params={"f": "json"}, headers=UA, timeout=TIMEOUT).json()
        return _epoch_date((js.get("editingInfo") or {}).get("dataLastEditDate"))
    except Exception:  # noqa: BLE001
        return None


def query_lancashire(geom, radius):
    data_date = layer_edit_date(LCC_PROW)
    s = src("Lancashire County Council Public Rights of Way (ArcGIS open data)", LCC_PROW, True,
            data_last_edited=data_date)
    routes = [lancs_route(f, geom, s) for f in arcgis_query(LCC_PROW, geom, radius)]
    orders = []
    try:
        so = src("LCC PROW applications for legal orders (ArcGIS open data)", LCC_ORDERS, True)
        orders = [lancs_route(f, geom, so) for f in arcgis_query(LCC_ORDERS, geom, radius)]
    except Exception as e:  # noqa: BLE001
        orders = [{"status": "unavailable", "reason": f"{type(e).__name__}: {str(e)[:120]}"}]
    return routes, orders


def query_ydnpa(geom, radius):
    s = src("Yorkshire Dales NPA rights of way (ArcGIS)", YDNPA_PROW, True, data_last_edited=layer_edit_date(YDNPA_PROW))
    return [ydnpa_route(f, geom, s) for f in arcgis_query(YDNPA_PROW, geom, radius)]


def nyc_shapefile(allow_download: bool, cache: Path = CACHE):
    """-> (zip path, resource url, last_modified). Downloads the monthly zip once per release when allowed."""
    js = _http().get(NYC_API, headers=UA, timeout=TIMEOUT).json()["result"]
    res = next((x for x in js["resources"] if (x.get("format") or "").upper() in ("SHP", "SHAPE", "ZIP")
                and x["url"].lower().endswith(".zip") and "shape" in x["url"].lower()), None)
    if not res: raise RuntimeError("no shapefile resource on the NYC dataset page")
    path = cache / "north_yorkshire" / res["url"].rsplit("/", 1)[-1]
    if not path.exists():
        if not allow_download:
            raise PermissionError(f"needs --allow-download ({res['url']}, about 7 MB)")
        path.parent.mkdir(parents=True, exist_ok=True)
        r = _http().get(res["url"], headers=UA, timeout=180)
        r.raise_for_status()
        path.write_bytes(r.content)
    return path, res["url"], res.get("last_modified")


def read_shapefile_lines(zpath: Path, bbox) -> list[dict]:
    """Polyline records (all DBF fields) meeting bbox, from a zipped shapefile. Uses road_class's reader."""
    import tempfile
    with zipfile.ZipFile(zpath) as z, tempfile.TemporaryDirectory() as td:
        names = z.namelist()
        shp = next(n for n in names if n.lower().endswith(".shp"))
        stem = shp[:-4]
        for ext in (".shp", ".shx", ".dbf"):
            m = next(n for n in names if n.lower() == (stem + ext).lower())
            (Path(td) / ("x" + ext)).write_bytes(z.read(m))
        with open(Path(td) / "x.dbf", "rb") as fd:
            fields = {n for n, _o, _l in RC._dbf_header(fd)[3]}
        old = RC.DBF_WANT
        try:
            RC.DBF_WANT = fields
            return RC.read_links(Path(td) / "x.shp", Path(td) / "x.shx", Path(td) / "x.dbf", bbox)
        finally:
            RC.DBF_WANT = old


def query_nyc(geom, radius, allow_download):
    zpath, url, lm = nyc_shapefile(allow_download)
    e0, n0, e1, n1 = RC.geom_bbox(geom)
    recs = read_shapefile_lines(zpath, (e0 - radius, n0 - radius, e1 + radius, n1 + radius))
    s = src("North Yorkshire Council Public Rights of Way (OGL shapefile)", url, True, dataset_page=NYC_DATASET,
            data_last_modified=(lm or "")[:10] or None)
    return [nyc_route(r, geom, s) for r in recs]


def overpass(q, rounds=2):
    """POST to the Overpass mirrors in turn (two rounds). Busy mirrors answer with HTML or 429/504: skip them."""
    import time
    err = None
    for k in range(rounds):
        for url in RC.OVERPASS_MIRRORS:
            try:
                r = _http().post(url, data={"data": q}, headers=UA, timeout=60)
                if r.status_code != 200 or "json" not in (r.headers.get("content-type") or ""):
                    err = RuntimeError(f"{url}: HTTP {r.status_code} {(r.headers.get('content-type') or '')[:30]}")
                    continue
                return r.json(), url
            except Exception as e:  # noqa: BLE001
                err = e
        if k + 1 < rounds:
            time.sleep(5)
    raise err


def query_osm(geom, radius, latlon):
    lat, lon = latlon
    e0, n0, e1, n1 = RC.geom_bbox(geom)
    rad = radius + math.hypot(e1 - e0, n1 - n0) / 2
    des = "|".join(OSM_DESIGNATIONS)
    q = (f"[out:json][timeout:50];(way(around:{int(rad)},{lat},{lon})[designation~\"^({des})$\"];"
         f"way(around:{int(rad)},{lat},{lon})[prow_ref];);out tags geom;")
    js, used = overpass(q)
    s = src("OpenStreetMap via Overpass (ODbL) - NOT DEFINITIVE", used, False)
    return [r for r in (osm_route(w, geom, s) for w in js.get("elements", [])) if r]


def lookup(geom, radius=DEFAULT_RADIUS, latlon=None, district=None, county=None, authority=None, use_osm=True,
           allow_download=False, cutoff=None, input_note=None):
    """Network entry point. geom in BNG. Never raises for data problems."""
    keys = [authority] if authority else authorities_for(district, county)
    out = {"tool": "agents.facts.prow", "run_date": today(),
           "input": {"geometry": geom, "radius_m": radius, "district": district, "note": input_note},
           "authorities": {}, "routes": [], "legal_orders": []}
    official = []
    for k in keys:
        a = AUTHORITIES.get(k, {"name": k, "fallback": []})
        try:
            if k == "lancashire":
                routes, orders = query_lancashire(geom, radius)
                out["legal_orders"] = rank_routes(orders, radius) if orders and "status" not in orders[0] else orders
            elif k == "ydnpa":
                routes = query_ydnpa(geom, radius)
            elif k == "north_yorkshire":
                routes = query_nyc(geom, radius, allow_download)
            else:
                out["authorities"][k] = {"status": "unavailable", "name": a["name"], "reason": "no_free_layer",
                                         "fallback": a["fallback"]}
                continue
            kept = rank_routes(routes, radius)
            official += kept
            out["authorities"][k] = {"status": "ok" if kept else "not_found", "name": a["name"], "count": len(kept)}
        except PermissionError as e:
            out["authorities"][k] = {"status": "unavailable", "name": a["name"], "reason": "download_needed",
                                     "detail": str(e), "fallback": a["fallback"]}
        except Exception as e:  # noqa: BLE001
            out["authorities"][k] = {"status": "unavailable", "name": a["name"], "reason": "unreachable",
                                     "detail": f"{type(e).__name__}: {str(e)[:160]}", "fallback": a["fallback"]}
    if not keys:
        out["authorities"]["unknown"] = {"status": "unavailable", "reason": "no_authority_for_location",
                                         "detail": f"district '{district}' not mapped; pass --authority"}
    got_official = any(v.get("status") in ("ok", "not_found") for v in out["authorities"].values())
    osm = []
    if use_osm and (not got_official or authority is None and any(
            v.get("status") == "unavailable" for v in out["authorities"].values())):
        try:
            ll = latlon or RC.bng_to_wgs84_rough(*(geom["coords"] if geom["type"] == "Point" else geom["coords"][0]))
            osm = rank_routes(query_osm(geom, radius, ll), radius)
            out["osm_fallback"] = {"status": "ok" if osm else "not_found", "count": len(osm),
                                   "warning": "not definitive: OpenStreetMap tags only"}
        except Exception as e:  # noqa: BLE001
            out["osm_fallback"] = {"status": "unavailable", "reason": f"{type(e).__name__}: {str(e)[:160]}"}
    out["routes"] = sorted(official, key=lambda r: r["distance_m"])
    if osm:
        out["osm_routes"] = osm
    any_unavail = any(v.get("status") == "unavailable" for v in out["authorities"].values())
    if official:
        out["status"] = "ok"
        if any_unavail:
            out["warning"] = "one authority layer was unavailable: routes from it may be missing"
    elif got_official and not any_unavail:
        out["status"] = "not_found"
        out["reason"] = f"no recorded right of way within {radius:.0f} m on the authority layer"
    elif osm:
        out["status"] = "partial"
        out["reason"] = "official layer missing or unavailable; OSM routes shown are NOT definitive"
    else:
        out["status"] = "unavailable"
        out["reason"] = ("official layer missing or unavailable and no OSM route found "
                         f"(OSM: {out.get('osm_fallback', {}).get('status', 'not run')}); not proof that none exists")
    out["summary"] = summarise(out["routes"] or osm)
    notes = ["The sealed definitive map and statement are the legal record; online layers can lag orders.",
             "Distances are to the mapped line (path centre); widths are rarely recorded."]
    if cutoff:
        notes.append(f"Cutoff {cutoff}: layers show today's network; check start/edit dates on any route that matters.")
    out["notes"] = notes
    return out


# ------------------------------------------------------------------------------------------------ CLI
def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m agents.facts.prow", description="Public rights of way near a site. JSON.")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--postcode"); g.add_argument("--lat", type=float); g.add_argument("--en", nargs=2, type=float)
    g.add_argument("--polygon", help="BNG 'e,n;e,n;...'"); g.add_argument("--geojson")
    p.add_argument("--lon", type=float)
    p.add_argument("--radius", type=float, default=DEFAULT_RADIUS)
    p.add_argument("--authority", choices=sorted(AUTHORITIES))
    p.add_argument("--no-osm", action="store_true", help="do not use the OpenStreetMap fallback")
    p.add_argument("--allow-download", action="store_true", help="allow the North Yorkshire 7 MB shapefile download")
    p.add_argument("--cutoff")
    p.add_argument("--out")
    a = p.parse_args(argv)
    note, latlon, district, county = None, None, None, None
    try:
        if a.postcode:
            pc = RC.postcode_lookup(a.postcode)
            if not pc:
                res = {"status": "not_found", "reason": "postcode not recognised", "source": RC.POSTCODES_URL}
                print(json.dumps(res, indent=2)); return 2
            geom = {"type": "Point", "coords": (pc["e"], pc["n"])}
            latlon, district, county = (pc["lat"], pc["lon"]), pc["district"], pc["county"]
            note = "postcode centroid: rural postcodes can be 100s of m from the site; use --polygon or --en"
        elif a.lat is not None:
            if a.lon is None: p.error("--lat needs --lon")
            geom = {"type": "Point", "coords": RC.wgs84_to_bng(a.lat, a.lon)}; latlon = (a.lat, a.lon)
        elif a.en:
            geom = {"type": "Point", "coords": tuple(a.en)}
        elif a.polygon:
            geom = {"type": "Polygon", "coords": RC.parse_polygon(a.polygon)}
        else:
            geom, _approx, latlon = RC.parse_geojson(json.loads(Path(a.geojson).read_text(encoding="utf-8")))
        if district is None and not a.authority:
            ll = latlon or RC.bng_to_wgs84_rough(*(geom["coords"] if geom["type"] == "Point" else geom["coords"][0]))
            r = RC._http().get(RC.POSTCODES_URL.replace("/postcodes/", "/postcodes"),
                               params={"lat": ll[0], "lon": ll[1], "limit": 1, "radius": 2000}, headers=UA, timeout=30)
            hit = ((r.json() or {}).get("result") or [None])[0] if r.ok else None
            if hit: district, county = hit.get("admin_district"), hit.get("admin_county")
    except Exception as e:  # noqa: BLE001
        res = {"status": "unavailable", "reason": "input_lookup_failed", "detail": f"{type(e).__name__}: {e}"}
        print(json.dumps(res, indent=2)); return 2
    res = lookup(geom, a.radius, latlon, district, county, a.authority, not a.no_osm, a.allow_download, a.cutoff, note)
    txt = json.dumps(res, indent=2, ensure_ascii=False, default=str)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(txt, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(txt)
    return 0 if res["status"] == "ok" else 2


if __name__ == "__main__":
    sys.exit(main())

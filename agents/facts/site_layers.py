"""site_layers: more free public-data readers for site_facts (designations, land, surface water, parcels,
amenities, EPC).

Each reader takes the located site dict from site_facts._site and returns (facts, failed), the same shape as the
other readers. site_facts adds READERS below to its own READERS, so `site_facts(..., readers=["designations"])`
and `python -m agents.facts.site_facts --only designations` work.

Sources (free, Open Government Licence or ODbL; only EPC needs a free key):
  designations   planning.data.gov.uk entity API (Historic England, Natural England and council datasets)
  land           Natural England open data on ArcGIS Online: ALC (provisional and post-1988), Nitrate Vulnerable
                 Zones 2025-2028, Priority Habitats Inventory, SSSI Impact Risk Zones, GCN district licensing
                 risk zones (only the counties that have a scheme)
  surface_water  EA Risk of Flooding from Surface Water (whole site, via surface_water.py) and EA Risk of
                 Flooding from Rivers and Sea (NaFRA2, long term, 4 bands), Defra Data Services Platform
  parcels        RPA Parcel Points (England), Defra Data Services Platform. Parcel boundaries, areas and land
                 covers are not published as a free public query, so that part always fails with the reason.
  amenities      OpenStreetMap via Overpass: one query, straight-line distances
  epc            Energy certificate data API (get-energy-performance-data.communities.gov.uk); needs
                 EPC_API_KEY (the bearer token from the account page). The old opendatacommunities API is closed.

Every answer is cached on disk (output/cache/site_layers, or SITE_LAYERS_CACHE) so a second run is quick and kind
to the services. Only good answers are cached. Network calls go through _fetch, which tests replace.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agents.facts import road_class as RC
from agents.facts import surface_water as SW

ROOT = Path(__file__).resolve().parent.parent.parent
CACHE = Path(os.environ.get("SITE_LAYERS_CACHE") or ROOT / "output" / "cache" / "site_layers")
UA = "banks-job-board"
TIMEOUT = 20

PLANNING_DATA = "https://www.planning.data.gov.uk/entity.json"
NE = "https://services.arcgis.com/JJzESW51TqeY9uat/arcgis/rest/services"
NE_LAYERS = {
    "alc_post1988": NE + "/Agricultural_Land_Classification_Post_1988/FeatureServer/0",
    "alc_provisional": NE + "/Provisional%20Agricultural%20Land%20Classification%20(ALC)%20(England)/FeatureServer/0",
    "nvz": NE + "/Nitrate_Vulnerable_Zones_2025___2028/FeatureServer/0",
    "phi": NE + "/Priority_Habitats_Inventory_England/FeatureServer/0",
    "irz": NE + "/SSSI_Impact_Risk_Zones_England/FeatureServer/0",
}
DSP = "https://environment.data.gov.uk/geoservices/datasets/"
ROFRS = DSP + "96ab4342-82c1-4095-87f1-0082e8d84ef1/ogc/features/v1/collections/rofrs_4band/items"
ROFRS_PAGE = "https://environment.data.gov.uk/dataset/96ab4342-82c1-4095-87f1-0082e8d84ef1"
PARCEL_POINTS = ("https://environment.data.gov.uk/spatialdata/rpa-parcel-points-england/ogc/features/v1/"
                 "collections/RPA_Parcel_Points_England/items")
OVERPASS = ("https://overpass-api.de/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter")
EPC_API = "https://api.get-energy-performance-data.communities.gov.uk/api"
EPC_SITE = "https://get-energy-performance-data.communities.gov.uk/"

# dataset -> (words used in the text, national dataset?). Council datasets are often incomplete.
DESIGNATIONS = {
    "conservation-area": ("conservation area", False),
    "scheduled-monument": ("scheduled monument", True),
    "area-of-outstanding-natural-beauty": ("National Landscape (formerly AONB)", True),
    "national-park": ("national park", True),
    "site-of-special-scientific-interest": ("SSSI", True),
    "green-belt": ("green belt", False),
    "tree-preservation-zone": ("tree preservation order area", False),
    "special-protection-area": ("Special Protection Area (SPA)", True),
    "special-area-of-conservation": ("Special Area of Conservation (SAC)", True),
    "ramsar": ("Ramsar site", True),
    "battlefield": ("registered battlefield", True),
    "park-and-garden": ("registered park and garden", True),
    "ancient-woodland": ("ancient woodland", True),
    "world-heritage-site": ("World Heritage Site", True),
}
LISTED_M = 50.0               # look this far round the site for listed buildings


def today():
    return dt.date.today().isoformat()


def _fact(topic, text, source, confidence):
    return {"topic": topic, "text": text, "source": source, "confidence": confidence}


def _src(name, url=None, retrieved=None):
    return ", ".join(x for x in (name, url, f"retrieved {(retrieved or today())[:10]}") if x)


def _why(e):
    return f"{type(e).__name__}: {str(e)[:160]}" if not isinstance(e, RuntimeError) else str(e)[:200]


# ------------------------------------------------------------------------------------------------ network + cache
def _fetch(url, params=None, data=None, headers=None, timeout=TIMEOUT):
    """GET (or POST when data is given) -> parsed JSON. Raises RuntimeError with a plain reason."""
    import requests
    h = {"User-Agent": UA, "Accept": "application/json", **(headers or {})}
    host = url.split("/")[2]
    try:
        r = (requests.post(url, data=data, headers=h, timeout=timeout) if data is not None
             else requests.get(url, params=params, headers=h, timeout=timeout))
    except requests.RequestException as e:
        raise RuntimeError(f"{host} did not answer ({type(e).__name__})") from None
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} from {host}")
    try:
        return r.json()
    except ValueError:
        raise RuntimeError(f"{host} did not send JSON") from None


_MEM = {}


def _cached(key, days, fn):
    """-> (value, retrieved date). Reads the disk cache if fresh, else calls fn() and stores a good answer."""
    h = hashlib.sha1(key.encode()).hexdigest()[:20]
    hit = _MEM.get(h)
    if hit is None:
        p = Path(CACHE) / f"{h}.json"
        try:
            hit = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            hit = None
    if hit and (dt.date.today() - dt.date.fromisoformat(hit["_retrieved"])).days <= days:
        _MEM[h] = hit
        return hit["data"], hit["_retrieved"]
    val = fn()
    hit = {"_retrieved": today(), "_key": key[:200], "data": val}
    _MEM[h] = hit
    try:
        Path(CACHE).mkdir(parents=True, exist_ok=True)
        (Path(CACHE) / f"{h}.json").write_text(json.dumps(hit), encoding="utf-8")
    except OSError:
        pass
    return val, hit["_retrieved"]


# ------------------------------------------------------------------------------------------------ geometry
def _where(s):
    return "the site boundary" if s.get("is_polygon") else "the site point"


def _ring_en(s):
    return [tuple(p) for p in s["geom_bng"]["coords"]] if s.get("is_polygon") else None


def _key(s):
    r = _ring_en(s)
    return ("poly:" + ";".join(f"{e:.0f},{n:.0f}" for e, n in r)) if r else f"pt:{s['e']:.0f},{s['n']:.0f}"


def _wkt(ring_ll):
    pts = list(ring_ll) + [ring_ll[0]]
    return "POLYGON((" + ",".join(f"{lon:.6f} {lat:.6f}" for lat, lon in pts) + "))"


def _circle_ll(lat, lon, r_m, n=24):
    out = []
    for i in range(n):
        a = 2 * math.pi * i / n
        out.append((lat + r_m * math.cos(a) / 111320.0,
                    lon + r_m * math.sin(a) / (111320.0 * math.cos(math.radians(lat)))))
    return out


def _haversine_m(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * 6371008.8 * math.asin(math.sqrt(a))


def _dist_to_site_m(s, lat, lon):
    """Straight-line metres from a lat/lon to the site (0 inside a polygon)."""
    ring = _ring_en(s)
    if not ring:
        return _haversine_m(s["lat"], s["lon"], lat, lon)
    x, y = RC.wgs84_to_bng(lat, lon)
    if SW.point_in_rings(x, y, [ring]):
        return 0.0
    return min(SW._pt_seg(x, y, ring[i], ring[(i + 1) % len(ring)]) for i in range(len(ring)))


def _km_mi(m):
    return f"{m / 1000:.1f} km ({m / 1609.344:.1f} miles)"


# ------------------------------------------------------------------------------------------------ designations
def _pd_query(s, datasets, geom_ll=None):
    params = [("dataset", d) for d in datasets] + [("limit", 100), ("exclude_field", "geometry")]
    if geom_ll:
        params += [("geometry", _wkt(geom_ll)), ("geometry_relation", "intersects")]
    else:
        params += [("latitude", f"{s['lat']:.6f}"), ("longitude", f"{s['lon']:.6f}")]
    return _fetch(PLANNING_DATA, params=params).get("entities", [])


def _site_ring_ll(s):
    ring = _ring_en(s)
    return [RC.bng_to_wgs84_rough(e, n) for e, n in ring] if ring else None


def _r_designations(s, cache=None):
    """planning.data.gov.uk: inside or not inside each designation, and listed buildings within 50 m."""
    facts, failed = [], []
    ring_ll = _site_ring_ll(s)
    where = _where(s)
    try:
        ents, got = _cached("designations:" + _key(s), 30, lambda: _pd_query(s, list(DESIGNATIONS), ring_ll))
        src = _src("planning.data.gov.uk entity API (Historic England, Natural England and council data)",
                   PLANNING_DATA, got)
        hits = {}
        for e in ents:
            hits.setdefault(e.get("dataset"), []).append(e.get("name") or e.get("reference") or "unnamed")
        for national, topic in ((True, "Planning designations"), (False, "Local planning designations")):
            ins, outs = [], []
            for d, (words, nat) in DESIGNATIONS.items():
                if nat != national:
                    continue
                if d in hits:
                    ins.append(f"{words}: " + ", ".join(sorted(set(hits[d]))[:4]))
                else:
                    outs.append(words)
            text = (f"{where.capitalize()} is in: " + "; ".join(ins) + "." if ins
                    else f"{where.capitalize()} is not in any of these designations.")
            if outs:
                text += " Not in: " + ", ".join(outs) + "."
            if not national:
                text += (" These layers come from councils and some have not sent theirs to planning.data.gov.uk, "
                         "so a 'not in' needs checking with the council.")
            facts.append(_fact(topic, text, src, "high" if national else "medium"))
    except Exception as e:  # noqa: BLE001
        for t in ("Planning designations", "Local planning designations"):
            failed.append({"topic": t, "reason": f"planning.data.gov.uk: {_why(e)}"})
    try:
        if ring_ll:
            cx, cy = s["lat"], s["lon"]
            reach = max(_haversine_m(cx, cy, la, lo) for la, lo in ring_ll) + LISTED_M
        else:
            cx, cy, reach = s["lat"], s["lon"], LISTED_M
        ents, got = _cached("listed:" + _key(s), 30,
                            lambda: _pd_query(s, ["listed-building"], _circle_ll(cx, cy, reach)))
        near = []
        for e in ents:
            m = re.match(r"POINT \(([-\d.]+) ([-\d.]+)\)", e.get("point") or "")
            if m:
                near.append((_dist_to_site_m(s, float(m.group(2)), float(m.group(1))), e))
        near = sorted([x for x in near if x[0] <= LISTED_M], key=lambda x: x[0])
        src = _src("planning.data.gov.uk listed-building (Historic England list)", PLANNING_DATA, got)
        if near:
            d, e = near[0]
            grade = e.get("listed-building-grade")
            text = (f"Nearest listed building {d:.0f} m from {where}: {e.get('name') or 'unnamed'}"
                    + (f" (Grade {grade}" if grade else " (") + f", list entry {e.get('reference')})."
                    + (f" {len(near)} listed buildings within {LISTED_M:.0f} m." if len(near) > 1 else "")
                    + (" It may be on the site itself: check." if d < 15 else ""))
        else:
            text = f"No listed building within {LISTED_M:.0f} m of {where}."
        facts.append(_fact("Listed buildings nearby", text, src, "high"))
    except Exception as e:  # noqa: BLE001
        failed.append({"topic": "Listed buildings nearby", "reason": f"planning.data.gov.uk: {_why(e)}"})
    return facts, failed


# ------------------------------------------------------------------------------------------------ land
def _arcgis(layer_url, s, fields):
    """Features (attributes only) of an ArcGIS layer that touch the site point or polygon."""
    ring = _ring_en(s)
    if ring:
        geom, gtype = json.dumps({"rings": [[list(p) for p in ring + [ring[0]]]]}), "esriGeometryPolygon"
    else:
        geom, gtype = json.dumps({"x": round(s["e"], 1), "y": round(s["n"], 1)}), "esriGeometryPoint"
    d = _fetch(layer_url + "/query", params={"geometry": geom, "geometryType": gtype, "inSR": 27700,
                                             "spatialRel": "esriSpatialRelIntersects", "outFields": fields,
                                             "returnGeometry": "false", "f": "json"})
    if "error" in d:
        raise RuntimeError(f"ArcGIS error: {(d['error'] or {}).get('message')}")
    return [f.get("attributes") or {} for f in d.get("features", [])]


def _layer(name, s, fields):
    return _cached(f"land:{name}:" + _key(s), 90, lambda: _arcgis(NE_LAYERS[name], s, fields))


def _gcn_layers():
    """-> [(service name, layer url, extent dict)] for every GCN risk zone service (cached for 30 days)."""
    def load():
        names = [x["name"] for x in _fetch(NE, params={"f": "json"}).get("services", [])
                 if x.get("name", "").startswith("GCN_Risk_Zones_")]

        def ext(n):
            url = f"{NE}/{n}/FeatureServer/0"
            try:
                return [n, url, _fetch(url, params={"f": "json"}).get("extent")]
            except Exception:  # noqa: BLE001 - one county missing never stops the others
                return [n, url, None]
        with ThreadPoolExecutor(8) as pool:
            return list(pool.map(ext, names))
    return _cached("gcn_layers", 30, load)


def _r_land(s, cache=None):
    """Natural England land layers: ALC grade, NVZ, priority habitat, SSSI impact risk zone, GCN risk zone."""
    facts, failed = [], []
    where = _where(s)
    ne = "Natural England open data (ArcGIS Online)"

    topic = "Agricultural land classification"
    try:
        prov, got = _layer("alc_provisional", s, "ALC_GRADE")
        post, _got2 = _layer("alc_post1988", s, "ALC_GRADE,RPT_JOBNUM,HECTARES")
        g1 = sorted({str(a.get("ALC_GRADE")).strip() for a in prov if a.get("ALC_GRADE")})
        g2 = sorted({str(a.get("ALC_GRADE")).strip() for a in post if a.get("ALC_GRADE")})
        text = (f"Provisional ALC grade at {where}: " + (", ".join(g1) if g1 else "not mapped") + " (1:250,000 "
                "provisional map, not a field survey; Grade 3 is not split into 3a and 3b).")
        text += (" Post-1988 detailed survey: " + ", ".join(g2) + "." if g2
                 else " No post-1988 detailed ALC survey covers it.")
        facts.append(_fact(topic, text, _src(f"{ne}: ALC provisional and post-1988 (ADAS and Defra)",
                                             NE_LAYERS["alc_provisional"], got), "high" if g2 else "medium"))
    except Exception as e:  # noqa: BLE001
        failed.append({"topic": topic, "reason": f"Natural England ALC layer: {_why(e)}"})

    topic = "Nitrate Vulnerable Zone"
    try:
        rows, got = _layer("nvz", s, "nvz_name,nvz_type,nvz_id")
        if rows:
            text = f"{where.capitalize()} is in a Nitrate Vulnerable Zone (2025 to 2028): " + "; ".join(
                f"{r.get('nvz_name') or 'unnamed'} ({r.get('nvz_type') or 'type not given'}, id {r.get('nvz_id')})"
                for r in rows[:3]) + "."
        else:
            text = f"{where.capitalize()} is not in a Nitrate Vulnerable Zone (2025 to 2028 designations)."
        facts.append(_fact(topic, text, _src(f"{ne}: Nitrate Vulnerable Zones 2025 to 2028 (Defra and EA)",
                                             NE_LAYERS["nvz"], got), "high"))
    except Exception as e:  # noqa: BLE001
        failed.append({"topic": topic, "reason": f"NVZ layer: {_why(e)}"})

    topic = "Priority habitat"
    try:
        rows, got = _layer("phi", s, "MainHabs,AreaHa")
        habs = sorted({h.strip() for r in rows for h in str(r.get("MainHabs") or "").split(",") if h.strip()})
        text = (f"Priority habitat mapped at {where}: " + "; ".join(habs[:6]) + "." if habs
                else f"No priority habitat is mapped at {where} in the Priority Habitats Inventory.")
        facts.append(_fact(topic, text, _src(f"{ne}: Priority Habitats Inventory (England)", NE_LAYERS["phi"], got),
                           "medium"))
    except Exception as e:  # noqa: BLE001
        failed.append({"topic": topic, "reason": f"Priority Habitats Inventory: {_why(e)}"})

    topic = "SSSI impact risk zone"
    try:
        rows, got = _layer("irz", s, "IRZURL")
        if rows:
            url = (rows[0].get("IRZURL") or "").split(" ")[0]
            if re.search(r"irzcode=0+(&|$)", url):
                text = (f"{where.capitalize()} is in an SSSI Impact Risk Zone, but its code lists no kind of "
                        f"development that needs Natural England to be consulted ({url}).")
            else:
                text = (f"{where.capitalize()} is in an SSSI Impact Risk Zone. Which kinds of development need "
                        "Natural England to be consulted are set out at " + (url or "the IRZ guidance") + ".")
        else:
            text = f"{where.capitalize()} is not in any SSSI Impact Risk Zone."
        facts.append(_fact(topic, text, _src(f"{ne}: SSSI Impact Risk Zones (England)", NE_LAYERS["irz"], got),
                           "high"))
    except Exception as e:  # noqa: BLE001
        failed.append({"topic": topic, "reason": f"SSSI Impact Risk Zones: {_why(e)}"})

    topic = "Great crested newt risk zone"
    try:
        layers, _g = _gcn_layers()
        x, y = s["e"], s["n"]
        cover = [(n, u) for n, u, ex in layers if ex and ex.get("xmin", 1e9) <= x <= ex.get("xmax", -1)
                 and ex.get("ymin", 1e9) <= y <= ex.get("ymax", -1)]
        zones, got, used = [], None, []
        for n, u in cover:
            rows, got = _cached(f"land:{n}:" + _key(s), 90, lambda u=u: _arcgis(u, s, "Risk_Zone"))
            if rows:
                used.append(n.replace("GCN_Risk_Zones_", "").replace("_", " "))
                zones += [str(r.get("Risk_Zone")) for r in rows if r.get("Risk_Zone")]
        if zones:
            text = (f"Great crested newt district licensing risk zone at {where}: " + ", ".join(sorted(set(zones)))
                    + f" ({', '.join(used)} scheme).")
            conf = "high"
        else:
            text = (f"No great crested newt district licensing risk zone covers {where}: Natural England schemes "
                    "cover only some counties, so newts may still need a survey.")
            conf = "medium"
        facts.append(_fact(topic, text, _src(f"{ne}: GCN Risk Zones (district level licensing)", NE, got), conf))
    except Exception as e:  # noqa: BLE001
        failed.append({"topic": topic, "reason": f"GCN risk zone layers: {_why(e)}"})
    return facts, failed


# ------------------------------------------------------------------------------------------------ surface water
SW_MEANING = {"high": "more than 3.3% chance each year", "medium": "between 1% and 3.3% each year",
              "low": "between 0.1% and 1% each year", "very low": "less than 0.1% each year"}


def _rofrs(site):
    """EA Rivers and Sea long-term risk (NaFRA2) on the site area -> {"worst", "shares", "url"}."""
    geo = SW._site_geometry(site)
    bbox, metric, polys_m, _area, _cen = geo
    crs = site["crs"]
    b = SW._pad(bbox, crs, 5.0)
    d = _fetch(ROFRS, params={"bbox": SW._bbox_str(b), "bbox-crs": SW.OGC_CRS[crs], "crs": SW.OGC_CRS[crs],
                              "f": "json", "limit": 500, "properties": "risk_band"}, timeout=30)
    feats = d.get("features", [])
    layers, _unknown = SW._layers_from(feats, "risk_band", SW.sw_band, metric)
    res = SW.classify_area(polys_m, layers)
    return {"worst": SW.SW_NAMES[res["worst"]], "features": len(feats),
            "shares": {SW.SW_NAMES[r]: round(res["share"].get(r, 0.0), 4) for r in (3, 2, 1, 0)}}


def _pct(v):
    return "under 1%" if 0 < v < 0.005 else f"{100 * v:.0f}%"


def _r_surface_water(s, cache=None):
    """EA surface water risk across the whole site, and EA rivers and sea long-term risk."""
    facts, failed = [], []
    site = s["sw_site"]
    topic = "Surface water flood risk"
    sw_ok = False
    try:
        r, got = _cached("rofsw:" + _key(s), 30, lambda: _sw_only(site))
        if r.get("status") not in ("ok", "partial"):
            raise RuntimeError(f"{r.get('status')}: {r.get('reason') or 'no answer'}"
                               + (f" (check {r['manual_check']})" if r.get("manual_check") else ""))
        b = r["worst_band"]
        text = (f"Surface water flood risk (EA, mandatory check): the worst band touching the site is {b.upper()} "
                f"({SW_MEANING.get(b, b)}). Share of the checked area: "
                + ", ".join(f"{k} {_pct(v)}" for k, v in (r.get("shares") or {}).items() if v) + ".")
        if r.get("notes"):
            text += " " + r["notes"][0]
        src = r.get("source") or {}
        facts.append(_fact(topic, text, _src(src.get("dataset") or "EA Risk of Flooding from Surface Water",
                                             src.get("dataset_page") or src.get("url"), got),
                           "high" if r["status"] == "ok" else "medium"))
        sw_ok = True
    except Exception as e:  # noqa: BLE001
        failed.append({"topic": topic, "reason": f"EA surface water: {_why(e)} (check {SW.EA_SERVICE})"})

    topic = "Rivers and sea flood risk (long term)"
    try:
        r, got = _cached("rofrs:" + _key(s), 30, lambda: _rofrs(site))
        if not r["features"] and not sw_ok:
            raise RuntimeError("no EA polygons read near the site, so it may be outside England")
        b = r["worst"]
        text = (f"Rivers and sea flood risk (EA long-term, allows for defences): the worst band touching the site "
                f"is {b.upper()} ({SW_MEANING.get(b, b)}). Share of the checked area: "
                + ", ".join(f"{k} {_pct(v)}" for k, v in r["shares"].items() if v) + ".")
        facts.append(_fact(topic, text, _src("EA Risk of Flooding from Rivers and Sea (NaFRA2)", ROFRS_PAGE, got),
                           "high"))
    except Exception as e:  # noqa: BLE001
        failed.append({"topic": topic, "reason": f"EA rivers and sea risk: {_why(e)} (check {SW.EA_SERVICE})"})
    return facts, failed


def _sw_only(site):
    r = SW.check_site(site, do_fz=False)
    out = dict(r.get("surface_water") or {"status": r.get("status"), "reason": r.get("reason")})
    out.pop("attempts", None)
    return out


# ------------------------------------------------------------------------------------------------ parcels
def _parcel_points(s):
    ring = _ring_en(s)
    if ring:
        ll = [RC.bng_to_wgs84_rough(e, n) for e, n in ring]
        lats, lons = [p[0] for p in ll], [p[1] for p in ll]
        bb = (min(lons) - 0.001, min(lats) - 0.0007, max(lons) + 0.001, max(lats) + 0.0007)
    else:
        bb = (s["lon"] - 0.0045, s["lat"] - 0.0027, s["lon"] + 0.0045, s["lat"] + 0.0027)   # about 300 m each way
    d = _fetch(PARCEL_POINTS, params={"bbox": ",".join(f"{v:.6f}" for v in bb), "limit": 200, "f": "json"},
               timeout=30)
    out = []
    for f in d.get("features", []):
        lon, lat = (f.get("geometry") or {}).get("coordinates") or (None, None)
        ref = (f.get("properties") or {}).get("parcel_reference")
        if ref and lat is not None:
            out.append({"ref": ref, "lat": lat, "lon": lon})
    return out


def _parcel_id(ref):
    return f"{ref[:6]} {ref[6:]}" if len(ref) == 10 else ref


def _r_parcels(s, cache=None):
    """RPA parcel ids (sheet + parcel) at or near the site. Areas and land covers have no free public query."""
    facts, failed = [], []
    topic = "RPA land parcels"
    try:
        pts, got = _cached("parcels:" + _key(s), 90, lambda: _parcel_points(s))
        src = _src("RPA Parcel Points (England), Defra Data Services Platform", PARCEL_POINTS, got)
        for p in pts:
            p["d"] = _dist_to_site_m(s, p["lat"], p["lon"])
        pts.sort(key=lambda p: p["d"])
        if s.get("is_polygon"):
            inside = [p for p in pts if p["d"] == 0]
            if inside:
                text = (f"{len(inside)} RPA parcel(s) have their centre point inside the site boundary: "
                        + ", ".join(_parcel_id(p["ref"]) for p in inside[:15]) + ".")
                conf = "medium"
            else:
                text = ("No RPA parcel centre point lies inside the site boundary. Nearest: "
                        + ", ".join(f"{_parcel_id(p['ref'])} ({p['d']:.0f} m)" for p in pts[:3]) + "."
                        if pts else "No RPA parcel point within about 100 m of the site boundary.")
                conf = "low"
        elif pts:
            text = ("Nearest RPA parcel centre points to the site point: "
                    + ", ".join(f"{_parcel_id(p['ref'])} ({p['d']:.0f} m)" for p in pts[:4])
                    + ". The parcel the site is in is usually one of these: confirm on the RPA map.")
            conf = "low"
        else:
            text = "No RPA parcel point within about 300 m of the site point (not registered farmland, or urban)."
            conf = "medium"
        text += " Parcel ids are sheet and parcel number (e.g. SD6053 4290)."
        facts.append(_fact(topic, text, src, conf))
    except Exception as e:  # noqa: BLE001
        failed.append({"topic": topic, "reason": f"RPA parcel points: {_why(e)}"})
    failed.append({"topic": "RPA parcel areas and land cover",
                   "reason": "no free public query: RPA parcel boundaries, areas and land covers are only in the "
                             "Rural Payments service or a Defra login, so ask the client for their land details"})
    return facts, failed


# ------------------------------------------------------------------------------------------------ amenities
# (label, Overpass filters, radius m)
AMENITIES = [
    ("school", ['nwr["amenity"="school"]'], 15000),
    ("railway station", ['node["railway"~"^(station|halt)$"]'], 30000),
    ("bus stop", ['node["highway"="bus_stop"]'], 3000),
    ("shop", ['nwr["shop"~"^(convenience|supermarket|general)$"]'], 10000),
    ("post office", ['nwr["amenity"="post_office"]'], 10000),
    ("pub", ['nwr["amenity"="pub"]'], 8000),
    ("GP surgery", ['nwr["amenity"="doctors"]', 'nwr["healthcare"="doctor"]'], 15000),
    ("place", ['node["place"~"^(village|town|city)$"]'], 30000),
]
ORDER = ["primary school", "secondary school", "railway station", "bus stop", "shop", "post office", "pub",
         "GP surgery", "village", "town"]
RADIUS = {"primary school": 15000, "secondary school": 15000, "village": 30000, "town": 30000,
          **{k: r for k, _f, r in AMENITIES}}


def _overpass_q(lat, lon):
    parts = [f"{f}(around:{r},{lat:.5f},{lon:.5f});" for _k, fs, r in AMENITIES for f in fs]
    return "[out:json][timeout:25];(" + "".join(parts) + ");out tags center;"


def _school_kinds(t):
    name = (t.get("name") or "").lower()
    kind = (t.get("school") or "").lower()
    isced = t.get("isced:level") or ""
    out = set()
    if "primary" in kind or re.search(r"\b1\b", isced) or re.search(r"primary|infant|junior|first school", name):
        out.add("primary school")
    if ("secondary" in kind or re.search(r"\b[23]\b", isced)
            or re.search(r"high school|secondary|grammar|upper school", name)
            or ("academy" in name and "primary" not in name) or name.endswith(" college")):
        out.add("secondary school")
    return out


def _kinds(t):
    if t.get("amenity") == "school":
        return _school_kinds(t)
    if t.get("railway") in ("station", "halt"):
        bad = t.get("usage") == "tourism" or t.get("railway:preserved") == "yes" or t.get("station") == "miniature"
        return set() if bad else {"railway station"}
    if t.get("highway") == "bus_stop":
        return {"bus stop"}
    if t.get("shop"):
        return {"shop"}
    if t.get("amenity") == "post_office":
        return {"post office"}
    if t.get("amenity") == "pub":
        return {"pub"}
    if t.get("amenity") == "doctors" or t.get("healthcare") == "doctor":
        return {"GP surgery"}
    if t.get("place") in ("town", "city"):
        return {"town"}
    if t.get("place") == "village":
        return {"village"}
    return set()


def _overpass(lat, lon, waits=(0, 8)):
    q = _overpass_q(lat, lon)
    errs = []
    for w in waits:                          # the main server is often at capacity: one short wait, then again
        if w:
            time.sleep(w)
        for url in OVERPASS:                 # the main server first; a mirror only if it fails
            try:
                d = _fetch(url, data={"data": q}, timeout=30)
                if d.get("remark") and not d.get("elements") and "error" in d["remark"].lower():
                    raise RuntimeError(d["remark"][:120])
                return {"elements": d.get("elements", []), "url": url}
            except Exception as e:  # noqa: BLE001
                errs.append(_why(e))
    raise RuntimeError("Overpass did not answer: " + "; ".join(errs[-2:]))


def _r_amenities(s, cache=None):
    """Nearest school, station, bus stop, shop, post office, pub, GP, village and town (straight line, OSM)."""
    topic = "Nearby amenities"
    try:
        d, got = _cached(f"amenities:{s['lat']:.4f},{s['lon']:.4f}", 30, lambda: _overpass(s["lat"], s["lon"]))
    except Exception as e:  # noqa: BLE001
        return [], [{"topic": topic, "reason": _why(e)}]
    best = {}
    for el in d["elements"]:
        t = el.get("tags") or {}
        c = el.get("center") or {}
        lat, lon = el.get("lat", c.get("lat")), el.get("lon", c.get("lon"))
        if lat is None or lon is None:
            continue
        m = _haversine_m(s["lat"], s["lon"], lat, lon)
        for k in _kinds(t):
            if m <= RADIUS[k] and (k not in best or m < best[k][0]):
                best[k] = (m, t.get("name") or "unnamed")
    have = [f"{k} {best[k][1]} {_km_mi(best[k][0])}" for k in ORDER if k in best]
    miss = [f"{k} (within {RADIUS[k] / 1000:.0f} km)" for k in ORDER if k not in best]
    text = ("Nearest by straight line from the site (OpenStreetMap): " + "; ".join(have) + "." if have
            else "OpenStreetMap shows none of the usual amenities near the site.")
    if miss:
        text += " None found: " + ", ".join(miss) + "."
    text += " Road distances are longer."
    return [_fact(topic, text, _src("OpenStreetMap via Overpass (ODbL)", d.get("url"), got), "medium")], []


# ------------------------------------------------------------------------------------------------ EPC
def _norm(a):
    return re.sub(r"[^a-z0-9 ]", " ", (a or "").lower()).split()


def _match_cert(rows, address):
    """-> the certificate row whose address best matches, or None. Needs the house number or name to agree."""
    want = _norm(address)
    if not want:
        return None
    nums = {w for w in want if w.isdigit()}
    best, score = None, 0
    for r in rows:
        line = " ".join(str(r.get(k) or "") for k in ("addressLine1", "addressLine2", "addressLine3"))
        got = _norm(line)
        if nums and not nums & {w for w in got if w.isdigit()}:
            continue
        sc = len(set(want) & set(got))
        if sc > score:
            best, score = r, sc
    return best if score >= 2 else None


def _descs(v):
    if isinstance(v, list):
        return "; ".join(str(x.get("description")) for x in v if isinstance(x, dict) and x.get("description"))
    if isinstance(v, dict):
        return str(v.get("description") or "")
    return str(v or "")


def _cert_facts(c):
    """Full certificate JSON -> short descriptions (keys differ by schema, so look in the usual places)."""
    tech = c.get("technical_information") or {}
    area = c.get("total_floor_area") or tech.get("floor_area")
    heat = _descs(c.get("main_heating")) or tech.get("main_heating_fuel")
    return {"area": area, "heating": heat, "walls": _descs(c.get("walls")), "roof": _descs(c.get("roofs") or
                                                                                          c.get("roof"))}


def _epc_search(kind, pc, token):
    d = _fetch(f"{EPC_API}/{kind}/search", params={"postcode": pc}, headers={"Authorization": f"Bearer {token}"})
    data = d.get("data")
    return data if isinstance(data, list) else (data or {}).get("certificates") or d.get("rows") or []


def _r_epc(s, cache=None):
    """EPC by postcode, matched to the address: rating, date, floor area, heating, walls and roof."""
    topic = "Energy Performance Certificate"
    token = (os.environ.get("EPC_API_KEY") or "").strip()
    if not token:
        return [], [{"topic": topic, "reason": "no EPC key set"}]
    if ":" in token and "@" in token:
        return [], [{"topic": topic, "reason": "EPC_API_KEY is an old opendatacommunities email:key, but that API "
                                               f"has closed: put the bearer token from {EPC_SITE} in EPC_API_KEY"}]
    pc = s.get("postcode") or s.get("postcode_near") or (s.get("admin") or {}).get("postcode")
    if not pc:
        return [], [{"topic": topic, "reason": "no postcode to search EPCs by"}]
    pc = pc.upper().strip()
    try:
        rows, got = _cached(f"epc:{pc}", 30, lambda: [dict(r, _kind=k) for k in ("domestic", "non-domestic")
                                                      for r in _epc_search(k, pc, token)])
    except Exception as e:  # noqa: BLE001
        return [], [{"topic": topic, "reason": f"EPC register: {_why(e)}"}]
    if not rows:
        return [_fact(topic, f"No EPC is lodged for any address in {pc}.", _src("EPC register", EPC_SITE, got),
                      "medium")], []
    rows.sort(key=lambda r: str(r.get("registrationDate") or ""), reverse=True)
    pick = _match_cert(rows, s.get("address"))
    if pick is None and len(rows) == 1:
        pick = rows[0]
    if pick is None:
        listed = "; ".join(f"{r.get('addressLine1')}: {r.get('currentEnergyEfficiencyBand')} "
                           f"({str(r.get('registrationDate'))[:10]})" for r in rows[:6])
        return [_fact(topic, f"{len(rows)} EPC(s) in {pc}, none matched to the site address: {listed}. Pick the "
                             "right one.", _src("EPC register", EPC_SITE, got), "low")], []
    num = pick.get("certificateNumber")
    text = (f"EPC for {pick.get('addressLine1')}, {pc}: rating {pick.get('currentEnergyEfficiencyBand')}, lodged "
            f"{str(pick.get('registrationDate'))[:10]} ({pick['_kind']}, certificate {num}).")
    try:
        full, _g = _cached(f"epc_cert:{num}", 90, lambda: _fetch(f"{EPC_API}/certificate",
                                                                params={"certificate_number": num},
                                                                headers={"Authorization": f"Bearer {token}"}))
        f = _cert_facts(full.get("data") or full)
        bits = [f"floor area {f['area']} m2" if f["area"] else "", f"main heating: {f['heating']}" if f["heating"]
                else "", f"walls: {f['walls']}" if f["walls"] else "", f"roof: {f['roof']}" if f["roof"] else ""]
        if any(bits):
            text += " " + "; ".join(b for b in bits if b) + "."
    except Exception as e:  # noqa: BLE001
        text += f" (Certificate details not read: {_why(e)}.)"
    conf = "high" if s.get("address") and len(rows) > 1 else "medium"
    return [_fact(topic, text, _src("EPC register (MHCLG)", EPC_SITE, got), conf)], []


READERS = {  # name -> (fn, topics it covers, fine-scale?)
    "designations": (_r_designations, ["Planning designations", "Local planning designations",
                                       "Listed buildings nearby"], True),
    "land": (_r_land, ["Agricultural land classification", "Nitrate Vulnerable Zone", "Priority habitat",
                       "SSSI impact risk zone", "Great crested newt risk zone"], True),
    "surface_water": (_r_surface_water, ["Surface water flood risk", "Rivers and sea flood risk (long term)"], True),
    "parcels": (_r_parcels, ["RPA land parcels", "RPA parcel areas and land cover"], True),
    "amenities": (_r_amenities, ["Nearby amenities"], False),
    "epc": (_r_epc, ["Energy Performance Certificate"], False),
}

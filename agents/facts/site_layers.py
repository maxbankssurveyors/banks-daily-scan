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
  population     Census 2021 usual residents (ONS TS001 via the Nomis API) for the 2022 ward, and for the parish as
                 the sum of its best-fit 2021 output areas (ONS Open Geography lookups on ArcGIS Online)
  neighbours     OpenStreetMap via Overpass: nearest homes (residential buildings, or anything with an address)
  aerodromes     config/aip_aerodromes.json (UK AIP AD 1.3: licensed and government aerodromes), no network
  radon          UKHSA maximum radon potential, 1 km squares (UKHSA ArcGIS Online)
  moorland       RPA Less Favoured Area and Moorland Line layer (Defra Data Services Platform WFS)
  council        planning.data.gov.uk: the local planning authority at the site (a National Park if it is one),
                 its website, and any CIL charging schedule it has sent in
  cs_targeting   Natural England open data: CSF air quality priority areas, GS9/GS10 eligibility, nutrient
                 neutrality catchments. Facts only: never says whether an item is eligible.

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


OVERPASS_TRY_S = 12.0     # each Overpass try, so the main server, the mirror and a retry fit in a reader's limit
OVERPASS_BUDGET_S = 28.0  # all tries of one search stop by this, inside site_facts' 30 s reader limit
OVERPASS_MIN_S = 4.0      # less time left than this: no further try


def _overpass(lat, lon, waits=(0, 8), q=None, budget=OVERPASS_BUDGET_S):
    q = q or _overpass_q(lat, lon)
    errs = []
    end = time.monotonic() + budget
    for w in waits:                          # the main server is often at capacity: one short wait, then again
        if w:
            if end - time.monotonic() < w + OVERPASS_MIN_S:
                break                        # no time for the wait and another try
            time.sleep(w)
        for url in OVERPASS:                 # the main server first; a mirror only if it fails
            left = end - time.monotonic()
            if left < OVERPASS_MIN_S:
                errs.append(f"{url.split('/')[2]} not tried (out of time)")
                break
            try:
                d = _fetch(url, data={"data": q}, timeout=min(OVERPASS_TRY_S, left))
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


# ------------------------------------------------------------------------------------------------ population
ONS = "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services"
ONS_OA = ONS + "/OA_2021_EW_BGC_V2_RUC/FeatureServer/0"
ONS_WARD = ONS + "/Wards_December_2022_Boundaries_UK_BGC/FeatureServer/0"
ONS_OA_PARISH = ONS + "/OA21_PARNCP25_LAD_CTYUA_RGN_CTRY_EW_LU/FeatureServer/0"
NOMIS = "https://www.nomisweb.co.uk/api/v01/dataset/NM_2021_1.data.json"    # Census 2021 TS001 usual residents
NOMIS_PAGE = "https://www.nomisweb.co.uk/datasets/c2021ts001"


def _ons(layer, **params):
    d = _fetch(layer + "/query", params={"f": "json", "returnGeometry": "false", **params})
    if "error" in d:
        raise RuntimeError(f"ONS ArcGIS error: {(d['error'] or {}).get('message')}")
    return [f.get("attributes") or {} for f in d.get("features", [])]


def _ons_at(layer, s, fields):
    return _ons(layer, geometry=f"{s['lon']:.6f},{s['lat']:.6f}", geometryType="esriGeometryPoint", inSR=4326,
                spatialRel="esriSpatialRelIntersects", outFields=fields)


def _nomis_residents(codes):
    """{GSS code: usual residents (Census 2021)} for wards, output areas and so on (200 codes a request)."""
    out = {}
    for i in range(0, len(codes), 200):
        d = _fetch(NOMIS, params={"geography": ",".join(codes[i:i + 200]), "measures": 20100, "c2021_restype_3": 0,
                                  "select": "geography_code,obs_value"})
        for o in d.get("obs") or []:
            out[(o.get("geography") or {}).get("geogcode")] = (o.get("obs_value") or {}).get("value")
    return out


def _population(s):
    oa = _ons_at(ONS_OA, s, "OA21CD")
    ward = _ons_at(ONS_WARD, s, "WD22CD,WD22NM")
    if not oa:
        raise RuntimeError("no 2021 output area at the site (outside England and Wales?)")
    par = _ons(ONS_OA_PARISH, where=f"OA21CD='{oa[0]['OA21CD']}'", outFields="PARNCP25CD,PARNCP25NM")
    out = {"oa": oa[0]["OA21CD"], "ward": ward[0] if ward else None, "parish": par[0] if par else None}
    codes = [out["ward"]["WD22CD"]] if out["ward"] else []
    if out["parish"]:
        pc = out["parish"]["PARNCP25CD"]
        rows = _ons(ONS_OA_PARISH, where=f"PARNCP25CD='{pc}'", outFields="OA21CD", resultRecordCount=2000)
        out["parish_oas"] = sorted({r["OA21CD"] for r in rows if r.get("OA21CD")})
        codes += out["parish_oas"]
    vals = _nomis_residents(codes)
    if out["ward"]:
        out["ward_pop"] = vals.get(out["ward"]["WD22CD"])
    if out.get("parish_oas"):
        got = [vals.get(c) for c in out["parish_oas"]]
        out["parish_pop"] = sum(v for v in got if v) if all(v is not None for v in got) else None
    return out


def _r_population(s, cache=None):
    """Census 2021 usual residents for the ward (2022 boundaries) and the parish (sum of best-fit output areas)."""
    facts, failed = [], []
    try:
        d, got = _cached(f"population:{s['lat']:.4f},{s['lon']:.4f}", 180, lambda: _population(s))
    except Exception as e:  # noqa: BLE001
        return [], [{"topic": t, "reason": f"ONS / Nomis: {_why(e)}"} for t in
                    ("Parish population (Census 2021)", "Ward population (Census 2021)")]
    src = _src("ONS Census 2021 TS001 usual residents (Nomis API); areas from ONS Open Geography lookups",
               NOMIS_PAGE, got)
    topic = "Parish population (Census 2021)"
    par = d.get("parish")
    if par and d.get("parish_pop") is not None:
        name, n_oa = par.get("PARNCP25NM") or "unnamed", len(d.get("parish_oas") or [])
        if str(par.get("PARNCP25CD", "")).startswith("E43") or "unparished" in name.lower():
            text = (f"The site is not in a civil parish ({name}). Census 2021 usual residents of that unparished "
                    f"area: {d['parish_pop']:,} (sum of its {n_oa} output areas).")
            conf = "medium"
        else:
            text = (f"Parish: {name}. Census 2021 usual residents: about {d['parish_pop']:,} (the sum of the {n_oa} "
                    "census output area(s) that ONS best-fits to the parish).")
            conf = "medium"
            if n_oa <= 3:
                text += (" A small parish can share an output area with its neighbours, so this may count people in "
                         "the next parish too: check the ONS parish profile if the figure matters.")
                conf = "low"
        facts.append(_fact(topic, text, src, conf))
    else:
        failed.append({"topic": topic, "reason": "the parish or its output areas were not found in the ONS lookup"})
    topic = "Ward population (Census 2021)"
    w = d.get("ward")
    if w and d.get("ward_pop") is not None:
        facts.append(_fact(topic, f"Ward (2022 boundaries): {w.get('WD22NM')} ({w.get('WD22CD')}). Census 2021 usual "
                                  f"residents: {d['ward_pop']:,}. Ward boundaries have changed in some districts "
                                  "since 2022.", src, "high"))
    else:
        failed.append({"topic": topic, "reason": "no 2022 ward with Census 2021 figures at the site"})
    return facts, failed


# ------------------------------------------------------------------------------------------------ neighbours
HOME_BUILDINGS = "house|detached|semidetached_house|terrace|residential|bungalow|farm|cottage|apartments"
NEIGHBOUR_RADII = (300, 1000)          # small search first; a wider one only if under 3 homes were found
NOT_HOME = ("shop", "amenity", "office", "craft", "tourism", "leisure", "industrial", "healthcare")


def _homes_q(lat, lon, r):
    a = f"(around:{r},{lat:.5f},{lon:.5f})"
    return (f'[out:json][timeout:20];(way["building"~"^({HOME_BUILDINGS})$"]{a};'
            f'nwr["addr:housenumber"]{a};nwr["addr:housename"]{a};);out tags center;')


def _bearing(lat1, lon1, lat2, lon2):
    y = math.sin(math.radians(lon2 - lon1)) * math.cos(math.radians(lat2))
    x = (math.cos(math.radians(lat1)) * math.sin(math.radians(lat2))
         - math.sin(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.cos(math.radians(lon2 - lon1)))
    deg = (math.degrees(math.atan2(y, x)) + 360) % 360
    return ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"][
        int((deg + 22.5) // 45) % 8]


def _homes(s):
    end = time.monotonic() + OVERPASS_BUDGET_S   # both searches share one reader's time
    for r in NEIGHBOUR_RADII:
        d = _overpass(s["lat"], s["lon"], waits=(0,), q=_homes_q(s["lat"], s["lon"], r),
                      budget=end - time.monotonic())
        found = []
        for el in d["elements"]:
            t = el.get("tags") or {}
            if (t.get("building") in ("barn", "farm_auxiliary", "shed", "garage", "industrial", "commercial", "retail")
                    or any(t.get(k) for k in NOT_HOME)):
                continue
            c = el.get("center") or {}
            lat, lon = el.get("lat", c.get("lat")), el.get("lon", c.get("lon"))
            if lat is None or lon is None or (el["type"] == "node" and not t.get("addr:street")
                                              and not t.get("addr:housename")):
                continue
            found.append({"lat": lat, "lon": lon, "name": t.get("addr:housename"),
                          "number": t.get("addr:housenumber"), "street": t.get("addr:street"),
                          "building": t.get("building")})
        if len(found) >= 3 or r == NEIGHBOUR_RADII[-1]:
            return {"radius": r, "homes": found, "url": d.get("url")}


def _r_neighbours(s, cache=None):
    """Nearest homes to the site from OpenStreetMap: distance, direction and street."""
    topic = "Nearest homes"
    try:
        d, got = _cached(f"neighbours:{_key(s)}", 30, lambda: _homes(s))
    except Exception as e:  # noqa: BLE001
        return [], [{"topic": topic, "reason": _why(e)}]
    where = _where(s)
    rows = []
    for h in d["homes"]:
        m = _dist_to_site_m(s, h["lat"], h["lon"])
        rows.append((m, h))
    rows.sort(key=lambda x: x[0])
    seen, picked = set(), []
    for m, h in rows:
        label = " ".join(x for x in (h.get("number"), h.get("name"), h.get("street")) if x) or "unnamed building"
        k = (label, round(m / 20))
        if k in seen:
            continue
        seen.add(k)
        picked.append(f"{label} {m:.0f} m {_bearing(s['lat'], s['lon'], h['lat'], h['lon'])}")
        if len(picked) == 4:
            break
    src = _src("OpenStreetMap via Overpass (ODbL)", d.get("url"), got)
    if not picked:
        return [_fact(topic, f"OpenStreetMap shows no home within {d['radius'] / 1000:.1f} km of {where}. Rural "
                             "buildings are often missing from OpenStreetMap, so check the map or the site visit.",
                      src, "low")], []
    text = (f"Nearest homes in OpenStreetMap (straight line from {where}): " + "; ".join(picked) + ". It cannot "
            "tell which are on the holding (the farmhouse, workers' dwellings), and rural homes are sometimes "
            "missing, so confirm on the site plan.")
    if rows and rows[0][0] < 30:
        text += " The nearest may be on the site itself."
    return [_fact(topic, text, src, "medium")], []


# ------------------------------------------------------------------------------------------------ aerodromes
AERODROMES_FILE = ROOT / "config" / "aip_aerodromes.json"
AERODROME_KM = 30.0
BIRDSTRIKE_KM = 13.0


def _r_aerodromes(s, cache=None):
    """Licensed and government aerodromes (UK AIP) within 30 km, straight line to the reference point."""
    topic = "Licensed aerodromes nearby"
    try:
        data = json.loads(Path(AERODROMES_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [], [{"topic": topic, "reason": f"aerodrome table not read: {_why(e)}"}]
    near = sorted(((_haversine_m(s["lat"], s["lon"], a["lat"], a["lon"]), a) for a in data.get("aerodromes", [])),
                  key=lambda x: x[0])
    src = _src("UK AIP AD 1.3 index of aerodromes (NATS); positions from OurAirports", "config/aip_aerodromes.json",
               data.get("_retrieved"))
    inside = [(m, a) for m, a in near if m <= AERODROME_KM * 1000]
    m0, a0 = near[0]
    if inside:
        text = ("Licensed or government aerodromes (UK AIP) within 30 km, straight line to the aerodrome reference "
                "point (its boundary is nearer): " + "; ".join(f"{a['name']} ({a['icao']}) {_km_mi(m)}"
                                                              for m, a in inside[:5]) + ".")
    else:
        text = (f"No licensed or government aerodrome (UK AIP) within 30 km. The nearest is {a0['name']} "
                f"({a0['icao']}), {_km_mi(m0)} to its reference point.")
    within = [a["name"] for m, a in near if m <= BIRDSTRIKE_KM * 1000]
    text += (f" Within {BIRDSTRIKE_KM:.0f} km (the bird-strike consultation distance): " + ", ".join(within) + "."
             if within else f" None within {BIRDSTRIKE_KM:.0f} km (the bird-strike consultation distance).")
    text += (" Smaller licensed airfields without an AIP entry, private strips and military airfields are not in "
             "this list (see MOD and aerodrome safeguarding).")
    return [_fact(topic, text, src, "medium")], []


# ------------------------------------------------------------------------------------------------ radon
RADON = ("https://services1.arcgis.com/0IrmI40n5ZYxTUrV/arcgis/rest/services/"
         "Maximum_radon_potential_UK_and_IoM/FeatureServer/0")
RADON_PAGE = "https://www.ukradon.org/information/ukmaps"
RADON_CLASS = {1: "less than 1%", 2: "1 to 3%", 3: "3 to 5%", 4: "5 to 10%", 5: "10 to 30%", 6: "30% or more"}


def _r_radon(s, cache=None):
    """UKHSA maximum radon potential of the 1 km square(s) the site is in."""
    topic = "Radon"
    try:
        rows, got = _cached("radon:" + _key(s), 180, lambda: _arcgis(RADON, s, "CLASS_MAX"))
    except Exception as e:  # noqa: BLE001
        return [], [{"topic": topic, "reason": f"UKHSA radon layer: {_why(e)}"}]
    classes = [int(r["CLASS_MAX"]) for r in rows if str(r.get("CLASS_MAX") or "").isdigit()]
    src = _src("UKHSA and BGS indicative atlas of radon, maximum radon potential by 1 km square", RADON_PAGE, got)
    if not classes:
        return [], [{"topic": topic, "reason": "no radon square at the site (outside the UK?)"}]
    c = max(classes)
    text = (f"Radon (UKHSA, 1 km square): maximum radon potential {RADON_CLASS.get(c, c)} of homes above the Action "
            f"Level (band {c} of 6). ")
    text += ("The site is in a radon Affected Area (1% or more)." if c >= 2 else "Not in a radon Affected Area.")
    if c >= 5:
        text += " New homes and extensions need full radon protection (BR211)."
    elif c >= 3:
        text += " New homes and extensions need basic radon protection (BR211)."
    text += " This is the highest band anywhere in the square: a ukradon.org address report gives the exact band."
    return [_fact(topic, text, src, "medium")], []


# ------------------------------------------------------------------------------------------------ moorland and LFA
LFA_WFS = "https://environment.data.gov.uk/spatialdata/lfa-and-moorland-lines-layer/wfs"
LFA_TYPE = "dataset-8dc2b71d-8cf5-427f-8af9-41a9dbba495a:rpa_lfa_moorland_lines"
LFA_PAGE = "https://environment.data.gov.uk/dataset/8dc2b71d-8cf5-427f-8af9-41a9dbba495a"
LFA_NAMES = {"D": "in a Disadvantaged Area (LFA, below the Moorland Line)",
             "S": "in a Severely Disadvantaged Area (LFA, below the Moorland Line)",
             "MS": "above the Moorland Line (moorland in the Severely Disadvantaged Area)",
             "MD": "above the Moorland Line (moorland in the Disadvantaged Area)"}


def _lfa(s):
    ring = _site_ring_ll(s)
    geom = (_wkt(ring) if ring else f"POINT({s['lon']:.6f} {s['lat']:.6f})")
    d = _fetch(LFA_WFS, params={"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": LFA_TYPE,
                                "outputFormat": "application/json", "propertyName": "name,ref_code",
                                "CQL_FILTER": f"INTERSECTS(shape, SRID=4326;{geom})"})
    return sorted({(f.get("properties") or {}).get("name") for f in d.get("features", [])} - {None})


def _r_moorland(s, cache=None):
    """RPA Less Favoured Area and Moorland Line: Disadvantaged, Severely Disadvantaged or moorland."""
    topic = "Moorland Line and Less Favoured Area"
    try:
        names, got = _cached("lfa:" + _key(s), 180, lambda: _lfa(s))
    except Exception as e:  # noqa: BLE001
        return [], [{"topic": topic, "reason": f"RPA LFA and Moorland Line layer: {_why(e)}"}]
    where = _where(s)
    src = _src("RPA Less Favoured Areas (LFA) and Moorland Lines layer, Defra Data Services Platform", LFA_PAGE, got)
    if not names:
        text = (f"{where.capitalize()} is not in a Less Favoured Area and not above the Moorland Line (lowland).")
    else:
        text = f"{where.capitalize()} is " + "; and partly ".join(LFA_NAMES.get(n, n) for n in names) + "."
        if s.get("is_polygon") and len(names) > 1:
            text += " The boundary crosses more than one zone: which fields are in which needs the RPA land map."
        elif not s.get("is_polygon"):
            text += " This is for the site point only: other fields on the holding may differ."
    return [_fact(topic, text, src, "high" if s.get("is_polygon") else "medium")], []


# ------------------------------------------------------------------------------------------------ council and CIL
ORG_DATASETS = ("local-authority", "national-park-authority")


def _orgs():
    d = _fetch(PLANNING_DATA, params=[("dataset", x) for x in ORG_DATASETS]
               + [("limit", 500), ("exclude_field", "geometry")])
    return [{k: e.get(k) for k in ("entity", "name", "website", "local-planning-authority", "end-date", "dataset")}
            for e in d.get("entities", [])]


def _cil_schedules():
    d = _fetch(PLANNING_DATA, params=[("dataset", "community-infrastructure-levy-schedule"), ("limit", 500),
                                      ("exclude_field", "geometry")])
    return [{k: e.get(k) for k in ("organisation-entity", "name", "adopted-date", "start-date", "end-date",
                                   "document-url", "documentation-url")} for e in d.get("entities", [])]


def _r_council(s, cache=None):
    """The local planning authority at the site (planning.data.gov.uk), its website, and its CIL schedule if any."""
    facts, failed = [], []
    try:
        lpa, got = _cached(f"lpa:{s['lat']:.4f},{s['lon']:.4f}", 90, lambda: [
            {"name": e.get("name"), "reference": e.get("reference")}
            for e in _fetch(PLANNING_DATA, params=[("dataset", "local-planning-authority"),
                                                   ("latitude", f"{s['lat']:.6f}"), ("longitude", f"{s['lon']:.6f}"),
                                                   ("exclude_field", "geometry")]).get("entities", [])])
        orgs, _g = _cached("orgs", 30, _orgs)
    except Exception as e:  # noqa: BLE001
        return [], [{"topic": t, "reason": f"planning.data.gov.uk: {_why(e)}"}
                    for t in ("Local planning authority", "CIL charging schedule")]
    if not lpa:
        return [], [{"topic": t, "reason": "no local planning authority at the site on planning.data.gov.uk "
                                           "(outside England?)"} for t in ("Local planning authority",
                                                                           "CIL charging schedule")]
    ref = lpa[0]["reference"]
    org = next((o for o in orgs if o.get("local-planning-authority") == ref and not o.get("end-date")), None)
    src = _src("planning.data.gov.uk local-planning-authority and organisation data", PLANNING_DATA, got)
    name = (org or {}).get("name") or (lpa[0]["name"] or "").replace(" LPA", "")
    text = f"Local planning authority for the site: {name}"
    text += f" ({org['website']})." if org and org.get("website") else "."
    if org and org.get("dataset") == "national-park-authority":
        text += " The site is in a National Park, so the park authority, not the district council, decides planning."
    text += (" Its postal address and planning contact are not in any open dataset: copy them from the council's "
             "website contact page.")
    facts.append(_fact("Local planning authority", text, src, "high"))
    topic = "CIL charging schedule"
    try:
        cil, got2 = _cached("cil_schedules", 30, _cil_schedules)
    except Exception as e:  # noqa: BLE001
        failed.append({"topic": topic, "reason": f"planning.data.gov.uk CIL schedules: {_why(e)}"})
        return facts, failed
    src2 = _src("planning.data.gov.uk community-infrastructure-levy-schedule",
                "https://www.planning.data.gov.uk/dataset/community-infrastructure-levy-schedule", got2)
    mine = [c for c in cil if org and c.get("organisation-entity") == org.get("entity") and not c.get("end-date")]
    if mine:
        text = f"{name} charges CIL: " + "; ".join(
            f"{c.get('name') or 'charging schedule'}" + (f", adopted {c['adopted-date']}" if c.get("adopted-date")
                                                         else "")
            + (f", in force from {c['start-date']}" if c.get("start-date") else "")
            + (f" ({c.get('document-url') or c.get('documentation-url')})"
               if c.get("document-url") or c.get("documentation-url") else "") for c in mine[:3]) + "."
        text += " The rate for a new dwelling is in the schedule; self-build and some conversions can be exempt."
        facts.append(_fact(topic, text, src2, "medium"))
    else:
        facts.append(_fact(topic, f"No CIL charging schedule for {name} is recorded on planning.data.gov.uk "
                                  f"({len({c.get('organisation-entity') for c in cil})} councils have sent theirs). "
                                  "Not proof that it charges no CIL: check the council's CIL page.", src2, "low"))
    return facts, failed


# ------------------------------------------------------------------------------------------------ CS targeting
CS_LAYERS = {  # key -> (layer url, fields, words)
    "csf_air": (NE + "/Catchment_Sensitive_Farming_Air_Quality_Priority_Areas_England_/FeatureServer/0",
                "OBJECTID", "a Catchment Sensitive Farming air quality priority area"),
    "gs9": (NE + "/GS9_10_Eligibility_for_CS/FeatureServer/0", "GS9_ELIG",
            "the GS9/GS10 (wet grassland) potential eligibility area for Countryside Stewardship"),
    "nn": (NE + "/Nutrient_Neutrality_Catchments_England/FeatureServer/0", "N2K_Site_N",
           "a nutrient neutrality catchment"),
}


def _r_cs_targeting(s, cache=None):
    """Natural England targeting layers at the site (facts only: never decides eligibility)."""
    topic = "Scheme targeting layers"
    where = _where(s)
    ins, outs, errs, got = [], [], [], None
    for k, (url, fields, words) in CS_LAYERS.items():
        try:
            rows, got = _cached(f"cs:{k}:" + _key(s), 90, lambda url=url, fields=fields: _arcgis(url, s, fields))
        except Exception as e:  # noqa: BLE001
            errs.append(f"{words}: {_why(e)}")
            continue
        if k == "gs9":
            rows = [r for r in rows if str(r.get("GS9_ELIG") or "").strip().lower() not in ("", "no", "n", "0")]
        if rows:
            extra = sorted({str(r.get("N2K_Site_N")) for r in rows if r.get("N2K_Site_N")}) if k == "nn" else []
            ins.append(words + (f" ({', '.join(extra[:3])})" if extra else ""))
        else:
            outs.append(words)
    if not ins and not outs:
        return [], [{"topic": topic, "reason": "Natural England layers: " + "; ".join(errs)}]
    text = (f"{where.capitalize()} is in " + "; ".join(ins) + "." if ins else f"{where.capitalize()} is in none of "
            "these targeting layers.")
    if outs and ins:
        text += " Not in " + "; ".join(outs) + "."
    elif outs:
        text += " Checked: " + "; ".join(outs) + "."
    if errs:
        text += " Not read: " + "; ".join(errs) + "."
    text += (" These are map facts only: whether an item or option is allowed is set by the scheme rules and the RPA, "
             "and a CSF water quality target is shown only by CSF.")
    return [_fact(topic, text, _src("Natural England open data (ArcGIS Online)", NE, got), "medium")], []


READERS = {  # name -> (fn, topics it covers, fine-scale?)
    "designations": (_r_designations, ["Planning designations", "Local planning designations",
                                       "Listed buildings nearby"], True),
    "land": (_r_land, ["Agricultural land classification", "Nitrate Vulnerable Zone", "Priority habitat",
                       "SSSI impact risk zone", "Great crested newt risk zone"], True),
    "surface_water": (_r_surface_water, ["Surface water flood risk", "Rivers and sea flood risk (long term)"], True),
    "parcels": (_r_parcels, ["RPA land parcels", "RPA parcel areas and land cover"], True),
    "amenities": (_r_amenities, ["Nearby amenities"], False),
    "epc": (_r_epc, ["Energy Performance Certificate"], False),
    "population": (_r_population, ["Parish population (Census 2021)", "Ward population (Census 2021)"], False),
    "neighbours": (_r_neighbours, ["Nearest homes"], True),
    "aerodromes": (_r_aerodromes, ["Licensed aerodromes nearby"], False),
    "radon": (_r_radon, ["Radon"], False),
    "moorland": (_r_moorland, ["Moorland Line and Less Favoured Area"], True),
    "council": (_r_council, ["Local planning authority", "CIL charging schedule"], False),
    "cs_targeting": (_r_cs_targeting, ["Scheme targeting layers"], True),
}

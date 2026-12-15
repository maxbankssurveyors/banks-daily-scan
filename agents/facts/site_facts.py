"""site_facts: one call that locates a site and runs every public-data reader in agents/facts/ that applies.

    from agents.facts.site_facts import site_facts
    bundle = site_facts(postcode="ZZ9 9ZZ")              # or address=, lat=/lon=, polygon=

Returns a compact bundle for the morning run (and for another model to answer site questions from):

    {"located": {"lat", "lon", "how", "confidence", ...} or None,
     "facts":   [{"topic", "text", "source", "confidence"}, ...],
     "failed":  [{"topic", "reason"}, ...]}

Each reader runs in its own daemon thread under one overall deadline (timeout_s). A reader that fails, raises or
times out only adds to "failed"; this function never raises for data problems. A postcode centroid or a weak
address match is flagged in every fact's text and caps its confidence at medium (low for fine-scale facts).

CLI (from the emailsync folder):
    python -m agents.facts.site_facts --postcode "ZZ9 9ZZ"
    python -m agents.facts.site_facts --lat 53.9 --lon -2.6 --timeout 60
    python -m agents.facts.site_facts --polygon "352000,432000;352050,432000;352050,432040"   # BNG or lat,lon
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import queue
import re
import sys
import threading
import time

from agents.facts import coal as COAL
from agents.facts import council_register as CR
from agents.facts import locate_site as LS
from agents.facts import mod_safeguarding as MOD
from agents.facts import postcode_at as PA
from agents.facts import prow as PROW
from agents.facts import road_class as RC
from agents.facts import road_distance as RD
from agents.facts import site_layers as SL
from agents.facts import surface_water as SW

RANK = {"low": 0, "medium": 1, "high": 2}
APPROX_NOTE = ("Location is approximate ({how}), so this may not describe the site itself: confirm with a grid "
               "reference or plan.")
HOW = {"point_given": "point given", "document_en": "easting/northing in a document",
       "document_ngr": "grid reference in a document", "uprn": "UPRN (OS Open UPRN)",
       "document_latlon": "lat/lon in a document", "rpa_parcel": "RPA parcel ID (a field in the holding)",
       "address_geocode": "address geocode (OpenStreetMap Nominatim)",
       "postcode_centroid": "postcode centroid (approximate)",
       "road_point": "the road named in the address (approximate: the property was not found)",
       "outcode_centroid": "postcode district centroid (very approximate: the full postcode was not found)"}
POINT_RADIUS_M = 50.0          # flood check radius round a precise point
APPROX_RADIUS_M = 100.0        # ... round a centroid or weak match
PRECISE_GRANULARITY = {"high"}  # locate confidences treated as the real site
READER_TIMEOUT_S = 30.0         # each reader gets this long, so one slow source never holds up the rest
READER_TIMEOUTS = {"register": 40.0,   # the council register opens several pages politely, one a second
                   "flood": 60.0, "surface_water": 60.0}   # the EA flood checks are mandatory and take 30 to 40 s
OUTCODES = "https://api.postcodes.io/outcodes/"


def today():
    return dt.date.today().isoformat()


def _cap(conf, cap):
    return conf if RANK.get(conf, 0) <= RANK[cap] else cap


def _src(name, url=None, retrieved=None):
    return ", ".join(x for x in (name, url, f"retrieved {(retrieved or today())[:10]}") if x)


def _pct(v):
    return "under 1%" if 0 < v < 0.005 else f"{100 * v:.0f}%"


def _km(x):
    return f"{x:.1f} km" if isinstance(x, (int, float)) else "?"


def _log(msg):
    print(msg, file=sys.stderr)


# ------------------------------------------------------------------------------------------------ geometry
def _pairs(polygon):
    """'a,b;c,d;...' or [(a, b), ...] -> list of float pairs."""
    if isinstance(polygon, str):
        polygon = [p.split(",") for p in polygon.replace("\n", ";").split(";") if p.strip()]
    return [(float(a), float(b)) for a, b in polygon]


def _site(postcode=None, address=None, lat=None, lon=None, polygon=None):
    """-> dict with lat, lon, e, n, how, confidence, approx, geom_bng, geom_wgs, sw_site, admin, postcode.
    Raises only for bad input; network failures come back as (None, reason)."""
    s = {"admin": None, "postcode": postcode, "address": address}
    if polygon:
        pts = _pairs(polygon)
        if len(pts) < 3:
            raise ValueError("polygon needs at least 3 points")
        if RC.looks_bng(*pts[0]):
            en = pts
            ll = [RC.bng_to_wgs84_rough(e, n) for e, n in en]
            s["sw_site"] = SW.site_from_en(en, kind="site polygon given (BNG)")
        else:
            ll = pts
            en = [RC.wgs84_to_bng(la, lo) for la, lo in ll]
            s["sw_site"] = SW.site_from_latlng(ll, kind="site polygon given (lat/lon)")
        s.update(lat=sum(p[0] for p in ll) / len(ll), lon=sum(p[1] for p in ll) / len(ll),
                 e=sum(p[0] for p in en) / len(en), n=sum(p[1] for p in en) / len(en),
                 how="site polygon given", confidence="high", approx=False, is_polygon=True,
                 geom_bng={"type": "Polygon", "srid": 27700, "coords": [tuple(p) for p in en]})
        return s, None
    if lat is not None and lon is not None:
        e, n = RC.wgs84_to_bng(float(lat), float(lon))
        s.update(lat=float(lat), lon=float(lon), e=e, n=n, how="point given", confidence="high", approx=False)
    elif postcode or address:
        res = LS.locate(address=address, postcode=postcode, polygon=False)
        if res.get("status") != "found":
            why = "; ".join(f"{x.get('step')}: {x.get('reason')}" for x in res.get("errors", [])) or res.get("status")
            res = _fallback_point(res, postcode or LS.find_postcode(address or ""))
            if res is None:
                return None, why
            s["locate_failed"] = why
        p = res["point"]
        s.update(lat=p["lat"], lon=p["lon"], e=p.get("easting"), n=p.get("northing"),
                 how=HOW.get(res["method"], res["method"]), confidence=res["confidence"] or "low",
                 approx=res["confidence"] not in PRECISE_GRANULARITY, method=res["method"],
                 locate_warnings=res.get("warnings", []))
        s["sure"] = not s["approx"]
        if s["e"] is None:
            s["e"], s["n"] = RC.wgs84_to_bng(s["lat"], s["lon"])
        adm = (res.get("admin") or {}).get("value")
        if adm and adm.get("admin_district"):
            s["admin"] = {**adm, "_source": _src("ONS Postcode Directory via postcodes.io",
                                                 "https://api.postcodes.io/postcodes/")}
    else:
        raise ValueError("give a postcode, an address, lat and lon, or a polygon")
    s["is_polygon"] = False
    s["geom_bng"] = {"type": "Point", "srid": 27700, "coords": (s["e"], s["n"])}
    s["sw_site"] = SW.site_from_point(lat=s["lat"], lng=s["lon"],
                                      radius_m=APPROX_RADIUS_M if s["approx"] else POINT_RADIUS_M,
                                      kind="postcode centroid + radius" if s["approx"] else "point + radius")
    if s["approx"]:
        s["sw_site"]["approx_m"] = APPROX_RADIUS_M
    return s, None


def _outcode_point(postcode):
    """postcodes.io outcode centroid for a postcode it does not know -> (lat, lon, outcode) or None."""
    import requests
    out = re.sub(r"\s+", "", postcode or "").upper()[:-3]
    if not re.fullmatch(r"[A-Z]{1,2}\d[A-Z\d]?", out):
        return None
    try:
        r = requests.get(OUTCODES + out, timeout=15, headers={"User-Agent": "banks-job-board"})
        res = r.json().get("result") if r.status_code == 200 else None
    except Exception:  # noqa: BLE001
        return None
    if not res or res.get("latitude") is None:
        return None
    return res["latitude"], res["longitude"], out


def _fallback_point(res, postcode):
    """When locate finds nothing sure: the road named in the address if OSM had it, else the postcode district
    centroid. Always approximate (sure is False) -> a locate-shaped dict, or None."""
    road = next((c for c in res.get("candidates") or [] if c.get("road_only")), None)
    if road:
        return {"status": "found", "method": "road_point", "confidence": "low", "admin": None,
                "point": {"lat": road["lat"], "lon": road["lon"], "easting": road.get("easting"),
                          "northing": road.get("northing")},
                "warnings": ["The property was not found; the road named in the address is used instead."]}
    oc = _outcode_point(postcode) if postcode else None
    if oc:
        return {"status": "found", "method": "outcode_centroid", "confidence": "low", "admin": None,
                "point": {"lat": oc[0], "lon": oc[1]},
                "warnings": [f"Postcode {postcode} was not found; the centre of {oc[2]} is used instead."]}
    return None


# ------------------------------------------------------------------------------------------------ fact builders
# Each builder takes the reader's own output and returns (facts, failed). fine=True means the fact depends on the
# exact position (flood, rights of way, road class); its confidence drops to low when the location is approximate.
def _fact(topic, text, source, confidence):
    return {"topic": topic, "text": text, "source": source, "confidence": confidence}


def facts_admin(s):
    a = s.get("admin")
    if not a:
        r = PA.reverse(s["lat"], s["lon"], limit=1)
        if r.get("status") != "ok":
            return [], [{"topic": "Local authority", "reason": r.get("reason") or r.get("status")}]
        row = r["postcodes"][0]
        a = {**row, "postcode": row["postcode"], "_source": _src(r["source"], r["url"], r["retrieved"]),
             "_near": f"nearest postcode centroid {row['postcode']} is {row['distance_m']:.0f} m away"}
        s["admin"] = a
        if not s.get("postcode"):
            s["postcode_near"] = row["postcode"]
    bits = [f"local authority {a.get('admin_district')}"]
    if a.get("admin_county"):
        bits.append(f"county {a['admin_county']}")
    if a.get("admin_ward"):
        bits.append(f"ward {a['admin_ward']}")
    if a.get("parish"):
        bits.append(f"parish {a['parish']}")
    text = "The site is in " + ", ".join(bits) + "."
    if a.get("_near"):
        text += f" ({a['_near']}.)"
    return [_fact("Local authority", text, a["_source"], "high")], []


def facts_flood(res):
    out, failed = [], []
    for key, topic in (("flood_zone", "Flood risk (rivers and sea)"), ("surface_water", "Flood risk (surface water)")):
        r = res.get(key) or {}
        if r.get("status") not in ("ok", "partial"):
            failed.append({"topic": topic, "reason": f"{r.get('status', res.get('status'))}: "
                                                     f"{r.get('reason') or res.get('reason') or 'no answer'}"
                                                     + (f" (check {r['manual_check']})" if r.get("manual_check") else "")})
            continue
        src = r.get("source") or {}
        source = _src(src.get("dataset"), src.get("dataset_page") or src.get("url"), src.get("retrieved"))
        if key == "flood_zone":
            z = r["worst_zone"]
            meaning = {1: "low probability, under 0.1% a year", 2: "medium probability, 0.1% to 1% a year (rivers) "
                       "or 0.1% to 0.5% (sea)", 3: "high probability, 1% a year or more (rivers) or 0.5% (sea)"}[z]
            shares = ", ".join(f"{k} {_pct(v)}" for k, v in r["shares"].items() if v)
            text = (f"The site is in Flood Zone {z} at worst ({meaning}), from the EA Flood Map for Planning (rivers "
                    f"and sea only; ignores defences). Share of the checked area: {shares}.")
            near = {k: v for k, v in (r.get("nearest_m") or {}).items() if v is not None and v > 0}
            if near:
                text += " Nearby but not on it: " + ", ".join(f"{k} {v:.0f} m away" for k, v in near.items()) + "."
        else:
            b = r["worst_band"]
            sh = r.get("shares", {})
            text = (f"Highest surface water flood risk band touching the site is {b.upper()} "
                    f"({r['meaning'][b]}), EA Risk of Flooding from Surface Water. Share of the checked area: "
                    + ", ".join(f"{k} {_pct(v)}" for k, v in sh.items() if v) + ".")
        if r.get("status") == "partial":
            text += " Partial: " + "; ".join(r.get("notes", [])[:1])
        out.append(_fact(topic, text, source, "high" if r["status"] == "ok" else "medium"))
    return out, failed


def facts_coal(res):
    topic = "Coal mining risk"
    dh, cr = res.get("development_high_risk_area", {}), res.get("coal_mining_reporting_area", {})
    if res.get("status") == "unavailable" or ("value" not in dh and "value" not in cr):
        return [], [{"topic": topic, "reason": f"unavailable: {dh.get('reason') or res.get('reason')} "
                                               f"(check {COAL.MANUAL_URL})"}]
    parts = []
    if "value" in dh:
        parts.append("The site is " + ("" if dh["value"] == "yes" else "not ")
                     + "in a Coal Authority Development High Risk Area"
                     + (" (a Coal Mining Risk Assessment is needed with a planning application)"
                        if dh["value"] == "yes" else "")
                     + (" but one lies within 100 m" if dh["value"] == "no" and dh.get("within_near_distance") else "")
                     + ".")
    else:
        parts.append("Development High Risk Area: not read.")
    if "value" in cr:
        parts.append("It is " + ("" if cr["value"] == "yes" else "not ") + "in the coal mining reporting area"
                     + (" (a CON29M coal mining report is advised on a purchase)" if cr["value"] == "yes" else "")
                     + ".")
    s = dh if "value" in dh else cr
    source = _src(f"Mining Remediation Authority (Coal Authority) layers, data date {s.get('data_date')}",
                  s.get("url"), s.get("retrieved"))
    return [_fact(topic, " ".join(parts), source, "high" if res["status"] == "ok" else "medium")], []


def facts_prow(res, s):
    topic = "Public rights of way"
    st = res.get("status")
    radius = (res.get("input") or {}).get("radius_m") or PROW.DEFAULT_RADIUS
    frm = "the site boundary" if s.get("is_polygon") else "the site point"
    auth = ", ".join(v.get("name", k) for k, v in (res.get("authorities") or {}).items()
                     if v.get("status") in ("ok", "not_found")) or "the highway authority"
    if st == "ok":
        routes = res["routes"]
        sm = res["summary"]
        near = routes[0]
        text = (f"{sm['count']} recorded public right(s) of way within {radius:.0f} m of {frm} on the {auth} layer. "
                f"Nearest: {near.get('type') or 'route'} {near.get('ref') or ''} at {near['distance_m']:.0f} m"
                + (" (crosses or lies inside the site)" if near["distance_m"] == 0 else "") + ".")
        if sm.get("crossing") and near["distance_m"] != 0:
            text += " Crossing the site: " + ", ".join(map(str, sm["crossing"])) + "."
        if sm.get("any_not_definitive"):
            text += " At least one is flagged as not on the definitive map."
        if res.get("legal_orders"):
            text += f" {len(res['legal_orders'])} modification/diversion order application(s) nearby."
        src = near.get("source") or {}
        return [_fact(topic, text, _src(src.get("dataset"), src.get("url"), src.get("retrieved")), "high")], []
    if st == "not_found":
        return [_fact(topic, f"No recorded public right of way within {radius:.0f} m of {frm} on the {auth} layer "
                             "(the sealed definitive map is the legal record).",
                      _src(f"{auth} public rights of way layer"), "high")], []
    if st == "partial" and res.get("osm_routes"):
        osm = res["osm_routes"]
        n = osm[0]
        text = (f"No official layer answered. OpenStreetMap (NOT the definitive map) shows {len(osm)} path(s) tagged "
                f"as public rights of way within {radius:.0f} m; nearest {n.get('type')} {n.get('ref') or ''} at "
                f"{n['distance_m']:.0f} m. Confirm with the highway authority.")
        return [_fact(topic, text, _src("OpenStreetMap via Overpass (ODbL)"), "low")], []
    return [], [{"topic": topic, "reason": f"{st}: {res.get('reason')}"}]


def facts_road_class(res, s):
    topic = "Road access and class"
    if res.get("status") not in ("ok", "partial"):
        return [], [{"topic": topic, "reason": f"{res.get('status')}: {res.get('reason')}"}]
    frm = "the site boundary" if s.get("is_polygon") else "the site point"

    def label(r):
        cls = r.get("class")
        cls = "C (classified unnumbered)" if cls == "C" else cls
        nm = " ".join(x for x in (r.get("road_number"), r.get("name")) if x) or "unnamed road"
        return f"{nm} ({cls} road{', trunk' if r.get('trunk') else ''})"
    roads = res.get("roads") or []
    if not roads:
        return [_fact(topic, f"No road within {res.get('search_radius_m', 500):.0f} m of {frm} in OS Open Roads.",
                      _src("OS Open Roads"), "medium")], []
    text = f"Nearest road: {label(roads[0])}, about {roads[0]['distance_centreline_m']:.0f} m from {frm} (centreline)."
    nc = res.get("nearest_classified")
    if nc and nc is not roads[0] and nc.get("os_link_id") != roads[0].get("os_link_id"):
        text += f" Nearest classified road: {label(nc)} at about {nc['distance_centreline_m']:.0f} m."
    elif not nc:
        text += f" No classified road within {res.get('search_radius_m', 500):.0f} m."
    a1 = res.get("a1h_25m") or {}
    if a1.get("within_25m"):
        text += f" Within 25 m of a classified or trunk road (Part 6 A.1(h) test): {a1['within_25m']}."
    others = [label(r) for r in roads[1:4]]
    if others:
        text += " Other roads nearby: " + "; ".join(others) + "."
    text += " C-road numbers are not published by OS: confirm with the highway authority."
    src = res.get("source") or roads[0].get("source") or {}
    source = _src(f"{src.get('dataset', 'OS Open Roads')} {src.get('version', '')}".strip(), src.get("url"),
                  src.get("retrieved"))
    return [_fact(topic, text, source, "high" if res["status"] == "ok" else "low")], []


def facts_road_distance(res):
    out, failed = [], []
    for key, topic in (("towns", "Distance to nearest towns"), ("motorway_junctions", "Distance to nearest "
                       "motorway junctions"), ("stations", "Distance to nearest railway stations")):
        g = res.get(key)
        if isinstance(g, dict) or g is None:
            failed.append({"topic": topic, "reason": (g or {}).get("reason") or res.get("reason") or "no answer"})
            continue
        if not g:
            failed.append({"topic": topic, "reason": "none found within the search radius"})
            continue
        items, est = [], False
        for d in g:
            if d.get("method") == "osrm":
                items.append(f"{d['name']} {_km(d['driving_km'])} by road (about {d['driving_min']} min, no traffic)"
                             + (" [check: route looks odd]" if d.get("warning") else ""))
            else:
                est = True
                items.append(f"{d['name']} about {_km(d.get('driving_km'))} (estimate: straight line x 1.3)")
        text = "Nearest " + {"towns": "towns/cities", "motorway_junctions": "motorway junctions",
                             "stations": "railway stations"}[key] + " from the site: " + "; ".join(items) + "."
        conf = "low" if est else ("medium" if any(d.get("warning") for d in g) else "high")
        out.append(_fact(topic, text, _src("OSRM routing on OpenStreetMap roads; destinations from OpenStreetMap "
                                           "via Overpass (ODbL)", RD.OSRM_URL, g[0].get("retrieved")), conf))
    return out, failed


def facts_mod(res):
    topic = "MOD and aerodrome safeguarding"
    if res.get("status") == "unavailable":
        return [], [{"topic": topic, "reason": res.get("reason") or "no source answered"}]
    official = res.get("official") or {}
    yes = [k for k, v in official.items() if v.get("value") == "yes"]
    no = [k for k, v in official.items() if v.get("value") == "no"]
    unk = [k for k, v in official.items() if "value" not in v]
    parts = []
    if yes:
        parts.append("Inside an official zone: " + ", ".join(yes).replace("_", " ") + ".")
    if no:
        parts.append("Not inside: " + ", ".join(no).replace("_", " ") + ".")
    if unk:
        parts.append("Not determined (no free official dataset): " + ", ".join(unk).replace("_", " ")
                     + "; check the council's safeguarding map.")
    nb = res.get("nearby_indicative")
    if isinstance(nb, list):
        if nb:
            parts.append("Indicative features nearby (OpenStreetMap, not zones): " + "; ".join(
                f"{n.get('name') or 'unnamed'} ({n['kind'].replace('_', ' ')}) {n['straight_line_km']:.1f} km"
                for n in nb[:5]) + ".")
        else:
            parts.append("No aerodrome or military feature found in OpenStreetMap within "
                         f"{(res.get('input') or {}).get('radius_m', MOD.DEFAULT_RADIUS) / 1000:.0f} km.")
    if any("13 km" in n for n in res.get("notes", [])):
        parts.append("An aerodrome lies within 13 km (bird-strike safeguarding radius) if it is safeguarded.")
    conf = "high" if res.get("status") == "ok" else "low"
    return [_fact(topic, " ".join(parts), _src("planning.data.gov.uk safeguarding datasets; OpenStreetMap via "
                                               "Overpass (indicative)", "https://www.planning.data.gov.uk/",
                                               res.get("run_date")), conf)], []


def facts_register(res, query):
    topic = "Planning history (council register)"
    st = res.get("status")
    if st == "ok":
        rows = res.get("table") or []
        total = res.get("total_on_register") or res.get("listed") or len(rows)
        items = []
        for r in rows[:6]:
            dec = r.get("decision") or r.get("status") or "undecided"
            items.append(f"{r.get('ref')}: {(r.get('proposal') or '')[:110]} - {dec}"
                         + (f" ({r['decision_date']})" if r.get("decision_date") else "")
                         + (f" [{', '.join(r['flags'])}]" if r.get("flags") else ""))
        text = (f"{total} application(s) on the {res.get('council_name') or res.get('council')} register matched "
                f"'{query}' (a postcode search covers every address in the postcode, not only the site). "
                + "; ".join(items) + ("." if items else ""))
        src = res.get("source")
        src = src if isinstance(src, str) else ", ".join(src or [])
        return [_fact(topic, text, _src(f"{res.get('council_name') or res.get('council')} planning register", src,
                                        res.get("retrieved")), "medium")], []
    if st == "not_found":
        return [_fact(topic, f"No application on the {res.get('council_name') or res.get('council')} register matched "
                             f"'{query}'. This is not proof of no history (the register may list the site under "
                             "another address).",
                      _src(f"{res.get('council_name') or res.get('council')} planning register",
                           res.get("source") if isinstance(res.get("source"), str) else None,
                           res.get("retrieved")), "low")], []
    return [], [{"topic": topic, "reason": f"{st}: {res.get('reason')} {res.get('detail') or ''}".strip()}]


def facts_article4(res):
    topic = "Article 4 direction"
    d = (res.get("datasets") or {}).get("article-4-direction-area") or {}
    if d.get("status") == "ok":
        names = [((e.get("name") or e.get("reference") or {}).get("value")) for e in d.get("entities", [])]
        return [_fact(topic, "The site point lies in an Article 4 direction area (removes some permitted development "
                             "rights): " + "; ".join(n for n in names if n) + ".",
                      _src("planning.data.gov.uk article-4-direction-area", d.get("source"), d.get("retrieved")),
                      "medium")], []
    if d.get("status") == "not_found":
        return [_fact(topic, "No Article 4 direction recorded at the site point on planning.data.gov.uk (coverage is "
                             "partial: not proof that none exists).",
                      _src("planning.data.gov.uk article-4-direction-area", d.get("source"), d.get("retrieved")),
                      "low")], []
    return [], [{"topic": topic, "reason": f"{d.get('status') or res.get('status')}: "
                                           f"{d.get('detail') or d.get('reason') or res.get('reason')}"}]


# ------------------------------------------------------------------------------------------------ readers
def _r_flood(s, cache):
    return facts_flood(SW.check_site(s["sw_site"]))


def _r_coal(s, cache):
    geom = s["geom_bng"] if s.get("is_polygon") else {"type": "Point", "srid": 4326, "coords": (s["lon"], s["lat"])}
    return facts_coal(COAL.lookup(geom, approximate=s["approx"], input_note=s["how"]))


def _r_prow(s, cache):
    a = s.get("admin") or {}
    return facts_prow(PROW.lookup(s["geom_bng"], latlon=(s["lat"], s["lon"]), district=a.get("admin_district"),
                                  county=a.get("admin_county"), input_note=s["how"]), s)


def _r_road_class(s, cache):
    approx = APPROX_RADIUS_M if s["approx"] else (0.0 if s.get("is_polygon") else 5.0)
    return facts_road_class(RC.lookup(s["geom_bng"], approx_m=approx, latlon=(s["lat"], s["lon"]), cache=cache,
                                      input_note=s["how"], log=_log), s)


def _r_road_distance(s, cache):
    return facts_road_distance(RD.lookup(s["lat"], s["lon"], nearest=3, input_note=s["how"]))


def _r_mod(s, cache):
    return facts_mod(MOD.lookup(s["lat"], s["lon"], input_note=s["how"]))


def _r_register(s, cache):
    pc = s.get("postcode") or s.get("postcode_near") or (s.get("admin") or {}).get("postcode")
    district = (s.get("admin") or {}).get("admin_district")
    key = CR.DISTRICTS.get(district) if district else None
    if not key and pc:
        w = CR.which_council(pc)
        key = w.get("council")
        if not key:
            return [], [{"topic": "Planning history (council register)",
                         "reason": f"{w.get('status')}: {w.get('reason') or 'council not known'}"}]
    if not key:
        return [], [{"topic": "Planning history (council register)",
                     "reason": f"council for district '{district}' not covered by council_register"}]
    if not pc:
        return [], [{"topic": "Planning history (council register)", "reason": "no postcode to search by"}]
    en = (s["e"], s["n"]) if key == "ribble_valley" else None
    return facts_register(CR.search(key, pc, details=5, conditions=False, en=en), pc)


def _r_article4(s, cache):
    return facts_article4(CR.planning_data_fallback(s["lat"], s["lon"]))


READERS = {  # name -> (fn, topics it covers, fine-scale?)
    "flood": (_r_flood, ["Flood risk (rivers and sea)", "Flood risk (surface water)"], True),
    "coal": (_r_coal, ["Coal mining risk"], False),
    "prow": (_r_prow, ["Public rights of way"], True),
    "road_class": (_r_road_class, ["Road access and class"], True),
    "road_distance": (_r_road_distance, ["Distance to nearest towns", "Distance to nearest motorway junctions",
                                         "Distance to nearest railway stations"], False),
    "mod": (_r_mod, ["MOD and aerodrome safeguarding"], False),
    "register": (_r_register, ["Planning history (council register)"], False),
    "article4": (_r_article4, ["Article 4 direction"], True),
}
READERS.update(SL.READERS)  # designations, land, surface_water, parcels, amenities, epc


def _run(fn, args, out_q, name):
    try:
        out_q.put((name, fn(*args), None))
    except Exception as e:  # noqa: BLE001
        out_q.put((name, None, f"{type(e).__name__}: {str(e)[:200]}"))


def _parallel(jobs, deadline, timeouts=None):
    """jobs: {name: (fn, args)}. One daemon thread each (a stuck reader never blocks exit). timeouts: optional
    {name: seconds}, each job's own limit inside the overall deadline; a job past it is given up and the rest go on.
    -> ({name: result}, {name: error}, [names timed out])."""
    q = queue.Queue()
    t0 = time.monotonic()
    ends = {n: min(deadline, t0 + (timeouts or {}).get(n, 1e9)) for n in jobs}
    for name, (fn, args) in jobs.items():
        threading.Thread(target=_run, args=(fn, args, q, name), daemon=True, name=f"site_facts:{name}").start()
    done, errs = {}, {}
    while len(done) + len(errs) < len(jobs):
        waiting = [ends[n] for n in jobs if n not in done and n not in errs]
        left = max(waiting) - time.monotonic()
        if left <= 0:
            break
        try:
            name, res, err = q.get(timeout=left)
        except queue.Empty:
            break
        if time.monotonic() > ends[name] + 0.05:
            continue                                     # it finished, but after its own time was up
        (errs.__setitem__(name, err) if err else done.__setitem__(name, res))
    late = [n for n in jobs if n not in done and n not in errs]
    return done, errs, late


def reader_timeout(name):
    return READER_TIMEOUTS.get(name, READER_TIMEOUT_S)


# ------------------------------------------------------------------------------------------------ main entry
def site_facts(postcode=None, address=None, lat=None, lon=None, polygon=None, timeout_s=90, cache=None,
               readers=None):
    """Locate the site and run every applicable reader. Never raises for data or network problems.
    polygon: [(lat, lon), ...] or [(e, n), ...] (BNG, detected) or 'a,b;c,d;...'. cache: road_class OS Open Roads
    cache folder (default output/cache/os_open_roads). readers: optional subset of READERS names."""
    t0 = time.monotonic()
    deadline = t0 + float(timeout_s)
    bundle = {"located": None, "facts": [], "failed": []}

    done, errs, late = _parallel({"locate": (_site, (postcode, address, lat, lon, polygon))},
                                 min(deadline, t0 + max(5.0, timeout_s * 0.4)))
    if "locate" not in done:
        bundle["failed"].append({"topic": "Site location",
                                 "reason": errs.get("locate") or "timed out while locating the site"})
        return _finish(bundle, t0)
    s, why = done["locate"]
    if s is None:
        bundle["failed"].append({"topic": "Site location", "reason": f"not located: {why}"})
        return _finish(bundle, t0)
    bundle["located"] = {"lat": round(s["lat"], 6), "lon": round(s["lon"], 6),
                         "easting": round(s["e"]), "northing": round(s["n"]), "how": s["how"],
                         "confidence": s["confidence"], "approximate": s["approx"]}
    if s.get("locate_warnings"):
        bundle["located"]["warnings"] = s["locate_warnings"]
    if "sure" in s:
        bundle["located"]["sure"] = s["sure"]

    # admin areas first (quick): prow and the register need the district
    d2, e2, l2 = _parallel({"admin": (facts_admin, (s,))}, min(deadline, time.monotonic() + 20))
    adm_facts, adm_failed = d2.get("admin") or ([], [{"topic": "Local authority",
                                                      "reason": e2.get("admin") or "timed out"}])

    names = [n for n in READERS if readers is None or n in readers]
    budget = deadline - time.monotonic()
    done, errs, late = _parallel({n: (READERS[n][0], (s, cache)) for n in names}, deadline,
                                 {n: reader_timeout(n) for n in names})
    results = [("admin", adm_facts, adm_failed, False)]
    for n in names:
        fn, topics, fine = READERS[n]
        if n in done:
            f, fl = done[n]
            results.append((n, f, fl, fine))
        else:
            reason = errs.get(n) or (f"timed out after {reader_timeout(n):g} s (its own limit)"
                                     if reader_timeout(n) < budget else f"timed out after {timeout_s:g} s")
            results.append((n, [], [{"topic": t, "reason": reason} for t in topics], fine))

    for n, facts, failed, fine in results:
        for f in facts:
            if s["approx"]:
                f["confidence"] = _cap(f["confidence"], "low" if fine else "medium")
                f["text"] = f["text"].rstrip() + " " + APPROX_NOTE.format(how=s["how"])
            else:
                f["confidence"] = _cap(f["confidence"], s["confidence"])
            bundle["facts"].append(f)
        bundle["failed"].extend(failed)
    return _finish(bundle, t0)


def _finish(bundle, t0):
    bundle["seconds"] = round(time.monotonic() - t0, 1)
    return bundle


# ------------------------------------------------------------------------------------------------ CLI
def main(argv=None):
    ap = argparse.ArgumentParser(description="Locate a site and gather public-data facts for it.")
    ap.add_argument("--postcode")
    ap.add_argument("--address")
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--polygon", help="'lat,lon;lat,lon;...' or BNG 'e,n;e,n;...'")
    ap.add_argument("--timeout", type=float, default=90)
    ap.add_argument("--cache", help="OS Open Roads cache folder for road_class")
    ap.add_argument("--only", action="append", choices=list(READERS), help="run only these readers")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        res = site_facts(a.postcode, a.address, a.lat, a.lon, a.polygon, a.timeout, a.cache, a.only)
    except ValueError as e:
        ap.error(str(e))
    txt = json.dumps(res, indent=2, ensure_ascii=False, default=str)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(txt)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(txt)
    return 0 if res["located"] else 2


if __name__ == "__main__":
    sys.exit(main())

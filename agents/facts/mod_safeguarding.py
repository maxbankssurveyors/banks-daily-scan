"""
mod_safeguarding.py - MOD and aerodrome safeguarding zones, and military explosives storage, at a site.

The official zones are drawn on safeguarding maps that the MOD (DIO) and aerodrome operators issue to each local
planning authority under the Town and Country Planning (Safeguarded Aerodromes, Technical Sites and Military
Explosives Storage Areas) Direction 2002 (ODPM Circular 01/2003). As at Dec 2026 NO free national machine-readable
copy exists: the planning.data.gov.uk datasets for them are defined but hold no records, and data.gov.uk has only a
few council layers (none national, none for Lancashire with data). So this tool:

  1. Queries the planning.data.gov.uk datasets safeguarded-aerodrome, safeguarded-military-explosives-site and
     public-safety-zone-around-airport. If any record covers the site, that is reported (official).
     If a dataset holds no records nationally, the answer is 'unavailable' (not 'no').
  2. Lists aerodromes, airfields, helipads and military land near the site from OpenStreetMap (Overpass), with
     straight-line distance. This is SCREENING ONLY, flagged 'indicative': it is not a safeguarding zone.
  3. Always gives the manual checks: the LPA's safeguarding map / constraint layer, and the MOD safeguarding page.

  python -m agents.facts.mod_safeguarding --lat 53.77 --lon -2.90
  python -m agents.facts.mod_safeguarding --en 343000 428000 --radius 20000
  python -m agents.facts.mod_safeguarding --postcode "PR4 1AA"

Pure functions (no network): haversine_m, classify_osm, summarise_osm, official_answer, assemble.
Never invents: anything it cannot get comes back as 'not_found' or 'unavailable' with a reason.
"""
import argparse
import datetime as dt
import json
import math
import sys
import time
from pathlib import Path

from agents.facts.road_class import bng_to_wgs84_rough

PLANNING_DATA = "https://www.planning.data.gov.uk"
DATASETS = {
    "safeguarded_aerodrome": "safeguarded-aerodrome",
    "military_explosives_storage": "safeguarded-military-explosives-site",
    "airport_public_safety_zone": "public-safety-zone-around-airport",
}
OVERPASS_MIRRORS = ("https://overpass-api.de/api/interpreter",
                    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
                    "https://overpass.kumi.systems/api/interpreter",
                    "https://overpass.private.coffee/api/interpreter")
POSTCODES_URL = "https://api.postcodes.io/postcodes/"
MANUAL = {
    "lpa_safeguarding_map": "Ask the local planning authority for its safeguarding maps / constraint layer "
                            "(issued under ODPM Circular 01/2003); most show them on the planning constraints map.",
    "mod_safeguarding": "https://www.gov.uk/government/publications/wind-farms-ministry-of-defence-safeguarding",
    "circular_01_2003": "https://www.gov.uk/government/publications/safeguarding-aerodromes-technical-sites-and-"
                        "military-explosives-storage-areas",
    "caa_aerodromes": "https://www.caa.co.uk/licences-and-other-approvals/",
    "uk_aip_aerodromes": "https://nats-uk.ead-it.com/cms-nats/opencms/en/Publications/AIP/",
}
UA = {"User-Agent": "mod-safeguarding-fact-tool/1.0 (python-requests)"}
DEFAULT_RADIUS = 15000.0     # 15 km: typical aerodrome height safeguarding reach; bird-strike zone is 13 km


def today():
    return dt.date.today().isoformat()


# ------------------------------------------------------------------------------------------------ pure helpers
def haversine_m(lat1, lon1, lat2, lon2):
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def classify_osm(tags):
    """OSM tags -> kind or None. Pure."""
    aw, mil, lu = tags.get("aeroway"), tags.get("military"), tags.get("landuse")
    if aw == "aerodrome":
        if tags.get("military") or tags.get("aerodrome:type") == "military" or tags.get("aerodrome") == "military":
            return "military_aerodrome"
        return "aerodrome"
    if aw == "heliport":
        return "heliport"
    if aw == "helipad":
        return "helipad"
    if mil in ("ammunition", "bunker", "danger_area", "range", "airfield", "naval_base", "barracks", "base",
               "training_area", "office", "checkpoint"):
        return "military_" + mil
    if lu == "military":
        return "military_land"
    return None


def summarise_osm(elements, lat, lon, retrieved, limit=15):
    """Overpass elements -> sorted list of indicative features. Pure."""
    out, seen = [], set()
    for e in elements:
        tags = e.get("tags") or {}
        kind = classify_osm(tags)
        if not kind:
            continue
        c = e.get("center") or ({"lat": e["lat"], "lon": e["lon"]} if "lat" in e else None)
        if not c:
            continue
        name = tags.get("name") or tags.get("operator")
        key = (kind, name, round(c["lat"], 3), round(c["lon"], 3))
        if key in seen:
            continue
        seen.add(key)
        d = haversine_m(lat, lon, c["lat"], c["lon"])
        out.append({"kind": kind, "name": name, "icao": tags.get("icao"), "operator": tags.get("operator"),
                    "lat": round(c["lat"], 5), "lon": round(c["lon"], 5),
                    "straight_line_km": round(d / 1000, 2),
                    "osm": f"https://www.openstreetmap.org/{e.get('type', 'node')}/{e.get('id')}",
                    "source": "OpenStreetMap via Overpass (ODbL) - indicative, not a safeguarding zone",
                    "retrieved": retrieved})
    out.sort(key=lambda x: x["straight_line_km"])
    return out[:limit]


def official_answer(name, dataset, ds_count, hits, retrieved):
    """One planning.data dataset -> fact. Pure.
    ds_count: records in the dataset nationally (None if unknown); hits: entities covering the site."""
    url = f"{PLANNING_DATA}/dataset/{dataset}"
    if hits:
        return {"value": "yes", "zones": [{"name": h.get("name"), "reference": h.get("reference"),
                                           "organisation": h.get("organisation-entity"),
                                           "entity": f"{PLANNING_DATA}/entity/{h.get('entity')}"} for h in hits],
                "source": f"planning.data.gov.uk dataset {dataset}", "url": url, "retrieved": retrieved}
    if ds_count:
        return {"value": "no", "basis": f"none of the {ds_count} records in the dataset covers the site; the dataset "
                                        "may not yet hold this area's zones - confirm with the LPA map",
                "source": f"planning.data.gov.uk dataset {dataset}", "url": url, "retrieved": retrieved}
    return {"status": "unavailable",
            "reason": f"no free machine-readable source: planning.data.gov.uk dataset '{dataset}' holds no records "
                      "nationally" + ("" if ds_count == 0 else " (count unknown)"),
            "manual_check": MANUAL["lpa_safeguarding_map"], "manual_url": MANUAL["mod_safeguarding"],
            "source_tried": url, "retrieved": retrieved}


def assemble(official, nearby, meta, osm_error=None):
    """Status: ok if every official fact answered; partial if some did or OSM screening worked; else unavailable."""
    answered = [v for v in official.values() if "value" in v]
    if len(answered) == len(official):
        status = "ok"
    elif answered or nearby is not None:
        status = "partial"
    else:
        status = "unavailable"
    notes = []
    if len(answered) < len(official):
        notes.append("Official safeguarding zones are not published as free open data: check the LPA's safeguarding "
                     "map or constraints layer before relying on this. MOD consultation triggers by height are "
                     "shown on those maps.")
    if nearby:
        near_aero = [n for n in nearby if n["kind"] in ("aerodrome", "military_aerodrome") and n["straight_line_km"] <= 13]
        if near_aero:
            notes.append(f"{len(near_aero)} aerodrome(s) within 13 km (typical bird-strike safeguarding radius): "
                         "if any is an officially safeguarded aerodrome (major airport, MOD airfield, some "
                         "licensed aerodromes; small farm strips usually are not), the site may be inside its "
                         "safeguarding zone for tall structures, wind turbines, water bodies or landfill.")
        if any(n["kind"].startswith("military") and n["kind"] != "military_aerodrome" and n["straight_line_km"] <= 5
               for n in nearby):
            notes.append("Military land within 5 km: check for an explosives storage or technical site "
                         "safeguarding zone on the LPA map.")
    res = {**meta, "status": status, "official": official,
           "nearby_indicative": nearby if nearby is not None else {"status": "unavailable", "reason": osm_error},
           "manual_checks": MANUAL, "notes": notes}
    if status == "unavailable":
        res["reason"] = "no source answered"
    return res


# ------------------------------------------------------------------------------------------------ network
def _http():
    import requests
    return requests


def dataset_count(dataset):
    r = _http().get(f"{PLANNING_DATA}/dataset/{dataset}.json", headers=UA, timeout=30)
    if r.status_code == 404:
        return 0
    r.raise_for_status()
    d = r.json()
    return int(d.get("entity-count") or 0)


def entities_at(dataset, lat, lon):
    r = _http().get(f"{PLANNING_DATA}/entity.json",
                    params={"dataset": dataset, "latitude": lat, "longitude": lon, "limit": 20},
                    headers=UA, timeout=40)
    r.raise_for_status()
    return r.json().get("entities", [])


def overpass_nearby(lat, lon, radius):
    q = (f"[out:json][timeout:40];("
         f"nwr(around:{int(radius)},{lat},{lon})[aeroway~\"^(aerodrome|heliport)$\"];"
         f"nwr(around:{int(min(radius, 5000))},{lat},{lon})[aeroway=helipad];"
         f"nwr(around:{int(radius)},{lat},{lon})[landuse=military];"
         f"nwr(around:{int(radius)},{lat},{lon})[military];"
         f");out tags center 200;")
    return overpass(q)


def overpass(q, waits=(0, 8, 20, 45), sleep=time.sleep):
    """POST an Overpass QL query to the mirrors, with backoff (the main server is often at capacity).
    Returns (elements, endpoint used). Raises RuntimeError listing every failure."""
    errors = []
    for w in waits:
        if w:
            sleep(w)
        for url in OVERPASS_MIRRORS:
            try:
                r = _http().post(url, data={"data": q}, headers=UA, timeout=90)
                if r.status_code != 200:
                    errors.append(f"HTTP {r.status_code} at {url}")
                    continue
                try:
                    d = r.json()
                except ValueError:
                    errors.append(f"non-JSON reply at {url}")
                    continue
                if d.get("remark") and "error" in d["remark"].lower() and not d.get("elements"):
                    errors.append(f"{url}: {d['remark'][:120]}")
                    continue
                return d.get("elements", []), url
            except Exception as e:  # noqa: BLE001
                errors.append(f"{url}: {e}")
    raise RuntimeError("Overpass unavailable after retries: " + "; ".join(errors[-4:]))


def postcode_lookup(pc):
    r = _http().get(POSTCODES_URL + pc.replace(" ", ""), headers=UA, timeout=30)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()["result"]


def lookup(lat, lon, radius=DEFAULT_RADIUS, input_note=None):
    meta = {"tool": "agents.facts.mod_safeguarding", "run_date": today(),
            "input": {"lat": lat, "lon": lon, "radius_m": radius, "note": input_note}}
    official = {}
    for name, ds in DATASETS.items():
        try:
            cnt = dataset_count(ds)
            hits = entities_at(ds, lat, lon) if cnt else []
            official[name] = official_answer(name, ds, cnt, hits, today())
        except Exception as e:  # noqa: BLE001
            official[name] = {"status": "unavailable", "reason": f"planning.data.gov.uk: {e}",
                              "manual_check": MANUAL["lpa_safeguarding_map"], "manual_url": MANUAL["mod_safeguarding"],
                              "retrieved": today()}
    nearby, osm_error = None, None
    try:
        els, used = overpass_nearby(lat, lon, radius)
        nearby = summarise_osm(els, lat, lon, today())
        meta["overpass_endpoint"] = used
    except Exception as e:  # noqa: BLE001
        osm_error = str(e)
    return assemble(official, nearby, meta, osm_error)


def main(argv=None):
    ap = argparse.ArgumentParser(description="MOD / aerodrome safeguarding and explosives storage screening.")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--lat", type=float, help="WGS84 latitude (with --lon)")
    g.add_argument("--en", nargs=2, type=float, metavar=("E", "N"), help="British National Grid point")
    g.add_argument("--postcode", help="postcode centroid (approximate; flagged)")
    ap.add_argument("--lon", type=float)
    ap.add_argument("--radius", type=float, default=DEFAULT_RADIUS, help="screening radius in m (default 15000)")
    ap.add_argument("--out", help="write JSON here as well as stdout")
    a = ap.parse_args(argv)
    note = None
    try:
        if a.lat is not None:
            if a.lon is None:
                raise ValueError("--lat needs --lon")
            lat, lon = a.lat, a.lon
        elif a.en:
            lat, lon = bng_to_wgs84_rough(*a.en)
            note = "BNG converted to WGS84 (about 5 m)"
        else:
            pc = postcode_lookup(a.postcode)
            if not pc:
                print(json.dumps({"status": "not_found", "reason": f"postcode not found at {POSTCODES_URL}",
                                  "run_date": today()}, indent=1))
                return 3
            lat, lon = pc["latitude"], pc["longitude"]
            note = f"postcode centroid from postcodes.io, retrieved {today()}: screening only"
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"status": "unavailable", "reason": f"bad input: {e}", "run_date": today()}, indent=1))
        return 2
    res = lookup(lat, lon, a.radius, note)
    txt = json.dumps(res, indent=1, default=str)
    print(txt)
    if a.out:
        Path(a.out).write_text(txt)
    return {"ok": 0, "partial": 0, "unavailable": 2}.get(res["status"], 3)


if __name__ == "__main__":
    sys.exit(main())

"""
road_distance.py - driving distance and time from a site to towns, motorway junctions and railway stations.

Routing: the free public OSRM demo server (router.project-osrm.org, OpenStreetMap road data, car profile, free-flow
speeds: no traffic). One 'table' request per run, at most 1 request a second, answers cached on disk.
Fallback when OSRM cannot be had: straight-line distance x 1.3 (typical road detour factor) at an assumed 50 km/h,
flagged method 'straight_line_estimate'. OS Open Roads routing is NOT implemented (see road_distance.md).

Destinations:
  * --to NAME     a named place (OS Open Names via postcodes.io /places; the match nearest the site is used)
  * --to POSTCODE a postcode centroid (postcodes.io)
  * --to LAT,LON  a point you give
  * nearest N towns/cities, motorway junctions and railway stations found from OpenStreetMap (Overpass), unless
    --no-nearest. Junctions are labelled with the motorway number from OSM (e.g. 'M65 J10').

  python -m agents.facts.road_distance --lat 53.789 --lon -2.248
  python -m agents.facts.road_distance --postcode "PR3 1AA" --to Preston --to Lancaster --nearest 2
  python -m agents.facts.road_distance --en 352000 432000 --to "53.757,-2.703" --no-nearest

Pure functions (no network): haversine_m, pick_place, label_junctions, nearest_unique, estimate, combine.
Never invents: anything it cannot get comes back as 'not_found' or 'unavailable' with a reason.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

from agents.facts.mod_safeguarding import haversine_m, overpass
from agents.facts.road_class import bng_to_wgs84_rough

ROOT = Path(__file__).resolve().parent.parent.parent
CACHE = Path(os.environ.get("ROAD_DISTANCE_CACHE") or ROOT / "output" / "cache" / "road_distance")
OSRM_URL = "https://router.project-osrm.org/table/v1/driving/"
POSTCODES = "https://api.postcodes.io"
UA = {"User-Agent": "road-distance-fact-tool/1.0 (python-requests)"}
DETOUR = 1.3
FALLBACK_KMH = 50.0
MIN_GAP_S = 1.1               # OSRM demo policy: at most 1 request a second
CACHE_DAYS = 30
SNAP_WARN_M = 300.0
PLACE_TYPES = ("City", "Town", "Village", "Hamlet", "Suburban Area", "Other Settlement")
POSTCODE_RE = re.compile(r"^[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}$", re.I)
_last_call = [0.0]


def today():
    return dt.date.today().isoformat()


# ------------------------------------------------------------------------------------------------ pure helpers
def pick_place(results, lat, lon, name):
    """postcodes.io /places results -> nearest exact-name settlement to the site, or None. Pure."""
    want = name.strip().lower()
    cands = [r for r in results if (r.get("name_1") or "").lower() == want and r.get("local_type") in PLACE_TYPES]
    if not cands:
        cands = [r for r in results if r.get("local_type") in PLACE_TYPES and want in (r.get("name_1") or "").lower()]
    if not cands:
        return None
    best = min(cands, key=lambda r: haversine_m(lat, lon, r["latitude"], r["longitude"]))
    return {"name": best["name_1"], "kind": "named_place", "place_type": best.get("local_type"),
            "area": best.get("district_borough") or best.get("county_unitary"),
            "lat": best["latitude"], "lon": best["longitude"],
            "location_source": "OS Open Names via postcodes.io /places (place centre)", "retrieved": today(),
            "other_matches": len(cands) - 1}


def label_junctions(elements):
    """Overpass elements (junction nodes + motorway ways with node lists) -> junction dicts with 'M65 J10'. Pure."""
    refs, slip_end, coords = {}, {}, {}
    for e in elements:
        if e.get("type") == "node" and "lat" in e:
            coords[e["id"]] = (e["lat"], e["lon"])
    starts, on_motorway = {}, set()
    for e in elements:
        hw = (e.get("tags") or {}).get("highway")
        if e.get("type") == "way" and hw == "motorway_link" and e.get("nodes"):
            starts.setdefault(e["nodes"][0], []).append(e["nodes"][-1])
        elif e.get("type") == "way" and hw == "motorway":
            on_motorway.update(e.get("nodes", []))
    for start in starts:
        # an off-slip starts at the junction node; follow the link ways to where one meets a non-motorway road
        todo, seen = list(starts[start]), {start}
        while todo:
            node = todo.pop(0)
            if node in seen:
                continue
            seen.add(node)
            if node in starts:
                todo.extend(starts[node])
            elif node not in on_motorway:
                slip_end[start] = node
                break
    for e in elements:
        if e.get("type") == "way" and (e.get("tags") or {}).get("highway") == "motorway":
            r = (e.get("tags") or {}).get("ref")
            for n in e.get("nodes", []):
                if r:
                    refs.setdefault(n, set()).update(x.strip() for x in r.split(";"))
    out = []
    for e in elements:
        if e.get("type") != "node":
            continue
        t = e.get("tags") or {}
        if t.get("highway") != "motorway_junction":
            continue
        mways = sorted(x for x in refs.get(e["id"], ()) if x.upper().startswith("M"))
        jref = t.get("ref")
        label = (f"{'/'.join(mways)} J{jref}" if mways and jref else
                 (f"{'/'.join(mways)} junction" if mways else (f"J{jref}" if jref else "motorway junction")))
        if t.get("name"):
            label += f" ({t['name']})"
        j = {"name": label, "kind": "motorway_junction", "motorway": mways, "junction": jref,
             "lat": e["lat"], "lon": e["lon"], "osm": f"https://www.openstreetmap.org/node/{e['id']}"}
        end = coords.get(slip_end.get(e["id"]))
        if end:
            # route to the local-road end of the slip, so the drive is 'to the junction', not along the motorway
            j["route_to"] = {"lat": end[0], "lon": end[1], "basis": "local-road end of the off-slip (OSM)"}
        out.append(j)
    return out


def nearest_unique(items, lat, lon, n, key=lambda x: x["name"]):
    """Sort by straight line, drop repeats of the same key (e.g. both carriageways of one junction). Pure."""
    for it in items:
        it["straight_line_km"] = round(haversine_m(lat, lon, it["lat"], it["lon"]) / 1000, 2)
    seen, out = set(), []
    for it in sorted(items, key=lambda x: x["straight_line_km"]):
        k = key(it)
        if k in seen:
            continue
        seen.add(k)
        out.append(it)
        if len(out) >= n:
            break
    return out


def estimate(straight_km):
    """Flagged fallback figures. Pure."""
    km = straight_km * DETOUR
    return {"driving_km": round(km, 1), "driving_min": round(km / FALLBACK_KMH * 60), "method": "straight_line_estimate",
            "basis": f"straight line x {DETOUR} at {FALLBACK_KMH:.0f} km/h - estimate only, not a route",
            "source": "computed", "retrieved": today()}


def route_point(d):
    """Where to route to: the slip-road end for junctions when known, else the destination point. Pure."""
    rt = d.get("route_to")
    return (rt["lat"], rt["lon"]) if rt else (d["lat"], d["lon"])


def combine(origin, dests, table, osrm_error=None):
    """Attach OSRM table figures (or flagged estimates) to each destination. Pure.
    table: OSRM table JSON (sources=0) or None."""
    out = []
    for i, d in enumerate(dests):
        d = dict(d)
        d.setdefault("straight_line_km", round(haversine_m(origin[0], origin[1], d["lat"], d["lon"]) / 1000, 2))
        fig = None
        if table and table.get("code") == "Ok":
            try:
                dist = table["distances"][0][i + 1]
                dur = table["durations"][0][i + 1]
                snap = table["destinations"][i + 1].get("distance")
                if dist is not None and dur is not None:
                    fig = {"driving_km": round(dist / 1000, 1), "driving_min": round(dur / 60),
                           "method": "osrm", "source": "OSRM demo server (OpenStreetMap roads, car profile, "
                                                       "free-flow: no traffic)", "url": OSRM_URL,
                           "retrieved": table.get("_retrieved", today())}
                    if snap is not None and snap > SNAP_WARN_M:
                        fig["warning"] = f"destination snapped {round(snap)} m to the nearest road"
                    elif fig["driving_km"] > max(3 * d["straight_line_km"], d["straight_line_km"] + 5):
                        fig["warning"] = ("route is much longer than the straight line: the point may have "
                                          "snapped to the wrong road (e.g. a motorway under a junction "
                                          "roundabout) - check on a map")
            except (KeyError, IndexError, TypeError):
                fig = None
        if fig is None:
            fig = estimate(d["straight_line_km"])
            fig["reason"] = osrm_error or "OSRM returned no route for this destination"
        d.update(fig)
        out.append(d)
    return out


# ------------------------------------------------------------------------------------------------ network
def _http():
    import requests
    return requests


def _cache_get(key):
    p = CACHE / f"{key}.json"
    if not p.exists():
        return None
    try:
        d = json.loads(p.read_text())
    except (OSError, ValueError):
        return None
    if (dt.date.today() - dt.date.fromisoformat(d.get("_retrieved", "1970-01-01"))).days > CACHE_DAYS:
        return None
    return d


def _cache_put(key, d):
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        (CACHE / f"{key}.json").write_text(json.dumps(d))
    except OSError:
        pass


def osrm_table(origin, dests):
    """One OSRM table call: origin + destinations, sources=0. Cached; rate-limited."""
    pts = [origin] + [route_point(d) for d in dests]
    coords = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in pts)
    key = "osrm_" + hashlib.sha1(coords.encode()).hexdigest()[:16]
    hit = _cache_get(key)
    if hit:
        hit["_cached"] = True
        return hit
    gap = time.time() - _last_call[0]
    if gap < MIN_GAP_S:
        time.sleep(MIN_GAP_S - gap)
    err = None
    for attempt in range(3):
        _last_call[0] = time.time()
        r = _http().get(OSRM_URL + coords, params={"sources": "0", "annotations": "duration,distance"},
                        headers=UA, timeout=60)
        if r.status_code == 429:
            err = "HTTP 429 (rate limited)"
            time.sleep(2 * (attempt + 1))
            continue
        r.raise_for_status()
        d = r.json()
        if d.get("code") != "Ok":
            raise RuntimeError(f"OSRM: {d.get('code')} {d.get('message', '')}")
        d["_retrieved"] = today()
        _cache_put(key, d)
        return d
    raise RuntimeError(f"OSRM: {err}")


def geocode_place(name, lat, lon):
    r = _http().get(f"{POSTCODES}/places", params={"q": name, "limit": 100}, headers=UA, timeout=30)
    r.raise_for_status()
    return pick_place(r.json().get("result") or [], lat, lon, name)


def postcode(pc):
    r = _http().get(f"{POSTCODES}/postcodes/{pc.replace(' ', '')}", headers=UA, timeout=30)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()["result"]


def resolve_to(text, lat, lon):
    """A --to value -> destination dict, or {'name':..., 'status':'not_found', ...}."""
    t = text.strip()
    m = re.match(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$", t)
    if m:
        return {"name": t, "kind": "point", "lat": float(m.group(1)), "lon": float(m.group(2)),
                "location_source": "given by user", "retrieved": today()}
    if POSTCODE_RE.match(t):
        pc = postcode(t)
        if not pc:
            return {"name": t, "status": "not_found", "reason": "postcode not found at postcodes.io"}
        return {"name": pc["postcode"], "kind": "postcode", "lat": pc["latitude"], "lon": pc["longitude"],
                "location_source": "postcodes.io (ONS Postcode Directory centroid)", "retrieved": today()}
    p = geocode_place(t, lat, lon)
    return p or {"name": t, "status": "not_found", "reason": "no settlement of that name in OS Open Names"}


def nearest_osm(lat, lon, n, town_r=25000, junction_r=40000, station_r=15000):
    q = (f"[out:json][timeout:60];"
         f"(node(around:{town_r},{lat},{lon})[place~\"^(city|town)$\"];"
         f"node(around:{station_r},{lat},{lon})[railway=station];)->.a;.a out body;"
         f"way(around:{junction_r},{lat},{lon})[highway=motorway]->.m;"
         f"node(w.m)[highway=motorway_junction]->.j;.j out body;.m out body;"
         f"way(bn.j)[highway=motorway_link]->.l1;node(w.l1)->.n1;way(bn.n1)[highway=motorway_link]->.l2;"
         f"node(w.l2)->.n2;way(bn.n2)[highway=motorway_link]->.l3;node(w.l3)->.n3;"
         f"way(bn.n3)[highway=motorway_link]->.l4;(.l1;.l2;.l3;.l4;)->.l;"
         f".l out body;node(w.l)->.ln;.ln out skel;")
    els, used = overpass(q)
    src = {"location_source": "OpenStreetMap via Overpass (ODbL)", "retrieved": today()}
    towns, stations = [], []
    for e in els:
        t = e.get("tags") or {}
        if e.get("type") != "node" or "lat" not in e:
            continue
        if t.get("place") in ("city", "town") and t.get("name"):
            towns.append({"name": t["name"], "kind": "town" if t["place"] == "town" else "city",
                          "lat": e["lat"], "lon": e["lon"], **src})
        elif t.get("railway") == "station" and t.get("name"):
            if t.get("usage") == "tourism" or t.get("railway:preserved") == "yes" or t.get("station") in (
                    "subway", "light_rail", "miniature") or "heritage" in t:
                continue
            stations.append({"name": t["name"], "kind": "railway_station", "lat": e["lat"], "lon": e["lon"],
                             "crs": t.get("ref:crs"), **src})
    junctions = [{**j, **src} for j in label_junctions(els)]
    return {"towns": nearest_unique(towns, lat, lon, n),
            "motorway_junctions": nearest_unique(junctions, lat, lon, n,
                                                 key=lambda x: (tuple(x["motorway"]), x["junction"] or x["name"])),
            "stations": nearest_unique(stations, lat, lon, n)}, used


def lookup(lat, lon, to=(), nearest=3, input_note=None):
    meta = {"tool": "agents.facts.road_distance", "run_date": today(),
            "input": {"lat": lat, "lon": lon, "to": list(to), "nearest": nearest, "note": input_note}}
    named, missing = [], []
    for t in to:
        try:
            d = resolve_to(t, lat, lon)
        except Exception as e:  # noqa: BLE001
            d = {"name": t, "status": "unavailable", "reason": f"geocoding failed: {e}"}
        (missing if d.get("status") else named).append(d)
    groups = {"named": named}
    near_err = None
    if nearest:
        try:
            got, used = nearest_osm(lat, lon, nearest)
            groups.update(got)
            meta["overpass_endpoint"] = used
        except Exception as e:  # noqa: BLE001
            near_err = str(e)
    flat = [d for g in groups.values() for d in g]
    table, osrm_err = None, None
    if flat:
        try:
            table = osrm_table((lat, lon), flat)
            if table.get("_cached"):
                meta["osrm_cached"] = True
        except Exception as e:  # noqa: BLE001
            osrm_err = f"OSRM unavailable: {e}"
    done = combine((lat, lon), flat, table, osrm_err)
    i, out = 0, {}
    for k, g in groups.items():
        out[k] = done[i:i + len(g)]
        i += len(g)
    if nearest and near_err:
        for k in ("towns", "motorway_junctions", "stations"):
            out[k] = {"status": "unavailable", "reason": near_err}
    if missing:
        out["not_resolved"] = missing
    any_osrm = any(d["method"] == "osrm" for d in done)
    if not done:
        status = "unavailable" if (near_err or not missing) else "not_found"
    elif (any_osrm and not osrm_err and not near_err and not missing
          and all(d["method"] == "osrm" and not d.get("warning") for d in done)):
        status = "ok"
    else:
        status = "partial"
    res = {**meta, "status": status, **out,
           "caveats": ["OSRM times are free-flow car times with no traffic or junction delays: real peak times "
                       "are longer.", "Town distances are to the OSM/OS place centre point, not the town centre "
                       "car park or station.",
                       "Motorway junction figures are routed to the local-road end of an off-slip ('route_to'). "
                       "Where no slip was found they go to the junction node and may include a run along the "
                       "motorway."]}
    if osrm_err:
        res["osrm_error"] = osrm_err
    if not done:
        res["reason"] = near_err or "no destination resolved"
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description="Driving distance and time to towns, motorway junctions and stations.")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--lat", type=float, help="WGS84 latitude (with --lon)")
    g.add_argument("--en", nargs=2, type=float, metavar=("E", "N"), help="British National Grid point")
    g.add_argument("--postcode", help="postcode centroid (approximate; flagged)")
    ap.add_argument("--lon", type=float)
    ap.add_argument("--to", action="append", default=[], help="place name, postcode or 'lat,lon' (repeatable)")
    ap.add_argument("--nearest", type=int, default=3, help="nearest N of each kind from OSM (default 3)")
    ap.add_argument("--no-nearest", action="store_true", help="only the --to destinations")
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
            pc = postcode(a.postcode)
            if not pc:
                print(json.dumps({"status": "not_found", "reason": "postcode not found at postcodes.io",
                                  "run_date": today()}, indent=1))
                return 3
            lat, lon = pc["latitude"], pc["longitude"]
            note = f"postcode centroid from postcodes.io, retrieved {today()}"
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"status": "unavailable", "reason": f"bad input: {e}", "run_date": today()}, indent=1))
        return 2
    res = lookup(lat, lon, a.to, 0 if a.no_nearest else a.nearest, note)
    txt = json.dumps(res, indent=1, default=str)
    print(txt)
    if a.out:
        Path(a.out).write_text(txt)
    return {"ok": 0, "partial": 0, "unavailable": 2}.get(res["status"], 3)


if __name__ == "__main__":
    sys.exit(main())

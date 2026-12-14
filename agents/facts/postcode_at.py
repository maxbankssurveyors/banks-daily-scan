"""
postcode_at.py - postcode at a point (reverse) and point for a postcode (forward), from postcodes.io (free, no key).

postcodes.io serves the ONS Postcode Directory (OGL; contains OS and Royal Mail data). Positions are postcode
CENTROIDS (the mean of the delivery points), not property boundaries: a site can sit nearer another postcode's
centroid than its own. So reverse lookup gives the nearest few, with distance, never one 'answer'.

  python -m agents.facts.postcode_at --lat 53.789 --lon -2.248               (reverse: nearest 5 within 500 m)
  python -m agents.facts.postcode_at --en 383700 432500 --limit 3 --radius 1000
  python -m agents.facts.postcode_at --postcode "BB11 1AA"                    (forward)

Pure functions (no network): normalise_postcode, valid_postcode, shape_reverse, shape_forward, quality_note.
Never invents: anything it cannot get comes back as 'not_found' or 'unavailable' with a reason.
"""
import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

from agents.facts.road_class import bng_to_wgs84_rough

API = "https://api.postcodes.io"
UA = {"User-Agent": "postcode-at-fact-tool/1.0 (python-requests)"}
SOURCE = "postcodes.io (ONS Postcode Directory; OGL)"
PC_RE = re.compile(r"^([A-Z]{1,2}\d[A-Z\d]?)\s*(\d[A-Z]{2})$")
MAX_RADIUS = 2000      # postcodes.io limit
MAX_LIMIT = 100
# ONSPD positional quality indicator (osgrdind)
QUALITY = {1: "within the building of the matched address closest to the postcode mean",
           2: "within the building of the matched address closest to the postcode mean, by visual inspection",
           3: "approximate to within 50 m", 4: "postcode unit mean (mean of matched addresses)",
           5: "imputed by ONS from nearby postcodes", 6: "postcode sector mean (low accuracy)",
           8: "terminated before grid references were held", 9: "no grid reference available"}


def today():
    return dt.date.today().isoformat()


# ------------------------------------------------------------------------------------------------ pure helpers
def normalise_postcode(text):
    """'bb111ha' -> 'BB11 1HA' or None if not postcode-shaped. Pure."""
    t = re.sub(r"\s+", "", (text or "").upper())
    m = PC_RE.match(t)
    return f"{m.group(1)} {m.group(2)}" if m else None


def valid_postcode(text):
    return normalise_postcode(text) is not None


def quality_note(q):
    try:
        return QUALITY.get(int(q), "unknown quality code")
    except (TypeError, ValueError):
        return "unknown quality code"


def _areas(r):
    return {"admin_district": r.get("admin_district"), "admin_county": r.get("admin_county"),
            "admin_ward": r.get("admin_ward"), "parish": r.get("parish"), "region": r.get("region"),
            "country": r.get("country"), "parliamentary_constituency": r.get("parliamentary_constituency_2024")
            or r.get("parliamentary_constituency")}


def shape_reverse(results, lat, lon, radius, limit):
    """postcodes.io reverse results -> fact. Pure."""
    rows = []
    for r in results or []:
        rows.append({"postcode": r.get("postcode"), "distance_m": round(float(r.get("distance") or 0), 1),
                     "lat": r.get("latitude"), "lon": r.get("longitude"),
                     "eastings": r.get("eastings"), "northings": r.get("northings"),
                     "centroid_quality": {"code": r.get("quality"), "meaning": quality_note(r.get("quality"))},
                     **_areas(r)})
    rows.sort(key=lambda x: x["distance_m"])
    base = {"query": {"lat": lat, "lon": lon, "radius_m": radius, "limit": limit},
            "source": SOURCE, "url": f"{API}/postcodes?lon={lon}&lat={lat}", "retrieved": today()}
    if not rows:
        return {"status": "not_found", "reason": f"no live postcode centroid within {radius} m", **base}
    return {"status": "ok", "nearest": rows[0]["postcode"], "nearest_distance_m": rows[0]["distance_m"],
            "postcodes": rows[:limit],
            "caveat": "Nearest centroid is not proof of the site's postcode: confirm against the title, a "
                      "council tax/VOA record or Royal Mail's address finder.", **base}


def shape_forward(result, pc, terminated=None):
    """postcodes.io /postcodes/{pc} result (or terminated record) -> fact. Pure."""
    url = f"{API}/postcodes/{pc.replace(' ', '')}"
    if result:
        return {"status": "ok", "postcode": result.get("postcode"), "lat": result.get("latitude"),
                "lon": result.get("longitude"), "eastings": result.get("eastings"),
                "northings": result.get("northings"),
                "centroid_quality": {"code": result.get("quality"), "meaning": quality_note(result.get("quality"))},
                "date_of_introduction": result.get("date_of_introduction"), **_areas(result),
                "source": SOURCE, "url": url, "retrieved": today(),
                "caveat": "A postcode centroid is not the site: use for screening only."}
    if terminated:
        return {"status": "not_found", "postcode": pc, "terminated": True,
                "terminated_year": terminated.get("year_terminated"),
                "terminated_month": terminated.get("month_terminated"),
                "last_lat": terminated.get("latitude"), "last_lon": terminated.get("longitude"),
                "reason": "postcode is terminated (no longer in use)", "source": SOURCE,
                "url": f"{API}/terminated_postcodes/{pc.replace(' ', '')}", "retrieved": today()}
    return {"status": "not_found", "postcode": pc, "reason": "postcode not in the ONS Postcode Directory",
            "source": SOURCE, "url": url, "retrieved": today()}


# ------------------------------------------------------------------------------------------------ network
def _http():
    import requests
    return requests


def _get(path, params=None):
    r = _http().get(API + path, params=params, headers=UA, timeout=30)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json().get("result")


def reverse(lat, lon, radius=500, limit=5, widen=True):
    radius, limit = min(int(radius), MAX_RADIUS), min(int(limit), MAX_LIMIT)
    meta = {"tool": "agents.facts.postcode_at", "mode": "reverse", "run_date": today()}
    try:
        res = _get("/postcodes", {"lon": lon, "lat": lat, "radius": radius, "limit": limit})
    except Exception as e:  # noqa: BLE001
        return {**meta, "status": "unavailable", "reason": f"postcodes.io: {e}", "retrieved": today()}
    out = shape_reverse(res, lat, lon, radius, limit)
    if out["status"] == "not_found" and widen and radius < MAX_RADIUS:
        # rural sites: centroids can be over 500 m away; widen once to the service maximum and say so
        try:
            res2 = _get("/postcodes", {"lon": lon, "lat": lat, "radius": MAX_RADIUS, "limit": limit})
        except Exception as e:  # noqa: BLE001
            out["widen_error"] = f"postcodes.io: {e}"
        else:
            out2 = shape_reverse(res2, lat, lon, MAX_RADIUS, limit)
            out2["widened_from_m"] = radius
            out = out2
    return {**meta, **out}


def forward(text):
    meta = {"tool": "agents.facts.postcode_at", "mode": "forward", "run_date": today()}
    pc = normalise_postcode(text)
    if not pc:
        return {**meta, "status": "not_found", "postcode": text, "reason": "not a valid UK postcode format",
                "retrieved": today()}
    try:
        res = _get(f"/postcodes/{pc.replace(' ', '')}")
        term = None if res else _get(f"/terminated_postcodes/{pc.replace(' ', '')}")
    except Exception as e:  # noqa: BLE001
        return {**meta, "status": "unavailable", "postcode": pc, "reason": f"postcodes.io: {e}",
                "retrieved": today()}
    return {**meta, **shape_forward(res, pc, term)}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Postcode at a point (reverse) or point for a postcode (forward).")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--lat", type=float, help="WGS84 latitude (with --lon)")
    g.add_argument("--en", nargs=2, type=float, metavar=("E", "N"), help="British National Grid point")
    g.add_argument("--postcode", help="forward lookup")
    ap.add_argument("--lon", type=float)
    ap.add_argument("--radius", type=float, default=500, help="reverse search radius in m (max 2000)")
    ap.add_argument("--limit", type=int, default=5, help="reverse: how many postcodes (max 100)")
    ap.add_argument("--no-widen", action="store_true", help="reverse: do not retry at 2000 m when none found")
    ap.add_argument("--out", help="write JSON here as well as stdout")
    a = ap.parse_args(argv)
    if a.postcode:
        res = forward(a.postcode)
    else:
        if a.lat is not None and a.lon is None:
            print(json.dumps({"status": "unavailable", "reason": "--lat needs --lon", "run_date": today()}))
            return 2
        lat, lon = (a.lat, a.lon) if a.lat is not None else bng_to_wgs84_rough(*a.en)
        res = reverse(round(lat, 6), round(lon, 6), a.radius, a.limit, not a.no_widen)
        if a.en:
            res["input_note"] = "BNG converted to WGS84 (about 5 m)"
    txt = json.dumps(res, indent=1, default=str)
    print(txt)
    if a.out:
        Path(a.out).write_text(txt)
    return {"ok": 0, "partial": 0, "unavailable": 2}.get(res["status"], 3)


if __name__ == "__main__":
    sys.exit(main())

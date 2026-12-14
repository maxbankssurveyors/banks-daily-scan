"""
coal.py - Coal mining risk at a site from the Mining Remediation Authority (formerly the Coal Authority), free.

Answers two planning questions for a point or a site polygon:
  * Is it in a Development High Risk Area (DHRA)?  (a Coal Mining Risk Assessment is needed with a planning application)
  * Is it in the coal mining reporting area (the coalfield)?  (a CON29M coal mining report is advised on a purchase)

  python -m agents.facts.coal --lat 53.789 --lon -2.248
  python -m agents.facts.coal --en 383700 432500
  python -m agents.facts.coal --polygon "383700,432500;383760,432500;383760,432550"     (BNG, site edge)
  python -m agents.facts.coal --latlng "53.789,-2.248;53.7895,-2.248;53.7895,-2.247"     (WGS84, site edge)
  python -m agents.facts.coal --postcode "BB11 1AA"                                      (centroid only: flagged)
  python -m agents.facts.coal ... --near 100     (also says if an area lies within 100 m when the site is outside it)

Sources, in order:
  1. Mining Remediation Authority ArcGIS Online feature layers DevelopmentHighRiskArea and DevelopmentLowRiskArea
     (published by the authority's own account; OGL). Reporting area = High risk area + Low risk area (the coalfield).
  2. Fallback: BGS-hosted Coal Authority "planning policy constraints" MapServer (same data, different host).
  3. Else status 'unavailable' with the manual map URL.
Pure functions (no network): parse_*, esri_geometry, decide, assemble.
Never invents: anything it cannot get comes back as 'not_found' or 'unavailable' with a reason.
"""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from agents.facts.road_class import wgs84_to_bng, parse_polygon  # noqa: F401  (re-exported for callers)

MRA_BASE = "https://services-eu1.arcgis.com/Qn4lKcPDVHNivEyr/arcgis/rest/services"
MRA_LAYERS = {"high": MRA_BASE + "/DevelopmentHighRiskArea/FeatureServer/0",
              "low": MRA_BASE + "/DevelopmentLowRiskArea/FeatureServer/0"}
BGS_MAPSERVER = ("https://map.bgs.ac.uk/arcgis/rest/services/CoalAuthority/"
                 "coalauthority_planning_policy_constraints/MapServer")
MANUAL_URL = "https://mapapps2.bgs.ac.uk/coalauthority/home.html"
GUIDANCE_URL = "https://www.gov.uk/guidance/planning-applications-coal-mining-risk-assessments"
POSTCODES_URL = "https://api.postcodes.io/postcodes/"
UA = {"User-Agent": "coal-fact-tool/1.0 (python-requests)"}
DEFAULT_NEAR_M = 100.0


def today():
    return dt.date.today().isoformat()


# ------------------------------------------------------------------------------------------------ pure helpers
def parse_latlng_polygon(text):
    """'lat,lon;lat,lon;...' -> list of (lat, lon). Pure. Raises ValueError."""
    pts = [tuple(float(v) for v in p.split(",")) for p in text.replace(" ", "").split(";") if p]
    if len(pts) < 3 or any(len(p) != 2 for p in pts):
        raise ValueError("polygon needs 3+ 'lat,lon' pairs separated by ';'")
    if any(not (-90 <= la <= 90 and -180 <= lo <= 180) for la, lo in pts):
        raise ValueError("lat/lon out of range")
    return pts


def esri_geometry(geom):
    """Internal geom -> (geometryType, geometry JSON string, inSR). Pure.
    geom = {"type": "Point"|"Polygon", "srid": 4326|27700, "coords": (x,y) | [(x,y),...]} with x=lon or E."""
    sr = geom["srid"]
    if geom["type"] == "Point":
        x, y = geom["coords"]
        return "esriGeometryPoint", json.dumps({"x": x, "y": y, "spatialReference": {"wkid": sr}}), sr
    ring = [list(p) for p in geom["coords"]]
    if ring[0] != ring[-1]:
        ring.append(ring[0])
    return "esriGeometryPolygon", json.dumps({"rings": [ring], "spatialReference": {"wkid": sr}}), sr


def epoch_ms_to_date(ms):
    """ArcGIS epoch milliseconds -> ISO date or None. Pure."""
    try:
        return dt.datetime.fromtimestamp(int(ms) / 1000, dt.timezone.utc).date().isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def decide(high, low):
    """Combine the two layer answers into the facts. Pure.
    high/low: {"status": "ok", "intersects": bool, "near": bool|None, "features": [...], "source": {...}}
              or {"status": "unavailable", "reason": str}."""
    out = {}
    if high.get("status") == "ok":
        out["development_high_risk_area"] = {
            "value": "yes" if high["intersects"] else "no",
            "within_near_distance": high.get("near"),
            "feature_types": sorted({f.get("FEATURE_TY") for f in high.get("features", []) if f.get("FEATURE_TY")}),
            "source": high["source"]["name"], "url": high["source"]["url"],
            "data_date": high["source"].get("data_date"), "retrieved": high["source"]["retrieved"]}
    else:
        out["development_high_risk_area"] = {"status": "unavailable", "reason": high.get("reason"),
                                             "manual_url": MANUAL_URL, "retrieved": today()}
    if high.get("status") == "ok" and high["intersects"]:
        # Every high risk area lies inside the coalfield, so the reporting area answer is yes without the low layer.
        out["coal_mining_reporting_area"] = {
            "value": "yes", "basis": "inside a Development High Risk Area (always within the reporting area)",
            "source": high["source"]["name"], "url": high["source"]["url"],
            "data_date": high["source"].get("data_date"), "retrieved": high["source"]["retrieved"]}
    elif high.get("status") == "ok" and low.get("status") == "ok":
        inside = low["intersects"]
        out["coal_mining_reporting_area"] = {
            "value": "yes" if inside else "no",
            "basis": ("inside a Development Low Risk Area (coalfield)" if inside else
                      "outside both the Development High and Low Risk Areas (outside the coalfield)"),
            "within_near_distance": low.get("near") or high.get("near"),
            "source": low["source"]["name"], "url": low["source"]["url"],
            "data_date": low["source"].get("data_date"), "retrieved": low["source"]["retrieved"]}
    else:
        out["coal_mining_reporting_area"] = {"status": "unavailable",
                                             "reason": low.get("reason") or high.get("reason"),
                                             "manual_url": MANUAL_URL, "retrieved": today()}
    return out


def assemble(facts, meta):
    """Status and advice from the facts. Pure."""
    dh, cr = facts["development_high_risk_area"], facts["coal_mining_reporting_area"]
    got = [f for f in (dh, cr) if "value" in f]
    status = "ok" if len(got) == 2 else ("partial" if got else "unavailable")
    advice = []
    if dh.get("value") == "yes":
        advice.append("Site is in a Development High Risk Area: a Coal Mining Risk Assessment is needed with any "
                      "planning application (except exempt types). See " + GUIDANCE_URL)
    elif dh.get("value") == "no" and dh.get("within_near_distance"):
        advice.append("A Development High Risk Area lies within the near distance: check the exact boundary on "
                      "the map before relying on 'no'. " + MANUAL_URL)
    if cr.get("value") == "yes":
        advice.append("Site is in the coal mining reporting area: a CON29M coal mining report is advised.")
    if meta.get("input", {}).get("approximate"):
        advice.append("Input is a postcode centroid, not the site: screening only.")
    res = {**meta, "status": status, **facts, "advice": advice}
    if status == "unavailable":
        res["reason"] = "no coal source answered"
        res["manual_url"] = MANUAL_URL
    return res


# ------------------------------------------------------------------------------------------------ network
def _http():
    import requests
    return requests


def _get_json(url, params=None, timeout=40):
    r = _http().get(url, params=params, headers=UA, timeout=timeout)
    r.raise_for_status()
    d = r.json()
    if isinstance(d, dict) and d.get("error"):
        raise RuntimeError(f"ArcGIS error: {d['error'].get('message') or d['error']}")
    return d


def layer_meta(url):
    d = _get_json(url, {"f": "json"})
    ed = d.get("editingInfo") or {}
    return {"name": d.get("name"), "data_date": epoch_ms_to_date(ed.get("dataLastEditDate") or ed.get("lastEditDate"))}


def query_layer(url, geom, near_m, label):
    """Intersect test, then a buffered test (near_m) if outside. Returns the layer answer dict (see decide)."""
    gtype, gjson, sr = esri_geometry(geom)
    base = {"geometry": gjson, "geometryType": gtype, "inSR": sr, "spatialRel": "esriSpatialRelIntersects",
            "f": "json"}
    d = _get_json(url + "/query", {**base, "outFields": "*", "returnGeometry": "false"})
    feats = [f.get("attributes", {}) for f in d.get("features", [])]
    near = None
    if not feats and near_m:
        c = _get_json(url + "/query", {**base, "distance": near_m, "units": "esriSRUnit_Meter",
                                        "returnCountOnly": "true"})
        near = bool(c.get("count"))
    try:
        m = layer_meta(url)
    except Exception:  # noqa: BLE001
        m = {"name": None, "data_date": None}
    src = {"name": f"Mining Remediation Authority (formerly Coal Authority) - {label}", "url": url,
           "data_date": m["data_date"], "retrieved": today(), "licence": "OGL v3"}
    return {"status": "ok", "intersects": bool(feats), "near": near, "features": feats[:5], "source": src}


def bgs_fallback(geom, near_m):
    """Same data on the BGS MapServer. Finds the layers by name. Returns (high, low)."""
    d = _get_json(BGS_MAPSERVER, {"f": "json"}, timeout=30)
    ids = {"high": None, "low": None}
    for lyr in d.get("layers", []):
        n = (lyr.get("name") or "").lower()
        if "high risk" in n and ids["high"] is None:
            ids["high"] = lyr["id"]
        elif ("low risk" in n or "reporting area" in n) and ids["low"] is None:
            ids["low"] = lyr["id"]
    out = []
    for key in ("high", "low"):
        if ids[key] is None:
            out.append({"status": "unavailable", "reason": f"BGS MapServer has no '{key} risk' layer"})
            continue
        try:
            r = query_layer(f"{BGS_MAPSERVER}/{ids[key]}", geom, near_m, f"{key} layer via BGS")
            r["source"]["name"] = f"Coal Authority data via BGS MapServer (fallback) - layer {ids[key]}"
            out.append(r)
        except Exception as e:  # noqa: BLE001
            out.append({"status": "unavailable", "reason": f"BGS fallback: {e}"})
    return out[0], out[1]


def postcode_lookup(pc):
    r = _http().get(POSTCODES_URL + pc.replace(" ", ""), headers=UA, timeout=30)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()["result"]


def lookup(geom, near_m=DEFAULT_NEAR_M, input_note=None, approximate=False):
    meta = {"tool": "agents.facts.coal", "run_date": today(),
            "input": {"geometry": geom, "note": input_note, "approximate": approximate}}
    answers = {}
    errors = []
    for key, label in (("high", "Development High Risk Area"), ("low", "Development Low Risk Area")):
        try:
            answers[key] = query_layer(MRA_LAYERS[key], geom, near_m, label)
        except Exception as e:  # noqa: BLE001
            answers[key] = {"status": "unavailable", "reason": f"MRA feature layer: {e}"}
            errors.append(key)
    if errors:
        try:
            bh, bl = bgs_fallback(geom, near_m)
            if "high" in errors and bh.get("status") == "ok":
                answers["high"] = bh
            if "low" in errors and bl.get("status") == "ok":
                answers["low"] = bl
        except Exception as e:  # noqa: BLE001
            for k in errors:
                answers[k]["reason"] += f"; BGS fallback: {e}"
    return assemble(decide(answers["high"], answers["low"]), meta)


def build_geom(a):
    """CLI args -> (geom, note, approximate) or raises ValueError / returns None for unknown postcode."""
    if a.lat is not None:
        if a.lon is None:
            raise ValueError("--lat needs --lon")
        return {"type": "Point", "srid": 4326, "coords": (a.lon, a.lat)}, None, False
    if a.en:
        return {"type": "Point", "srid": 27700, "coords": tuple(a.en)}, None, False
    if a.polygon:
        return {"type": "Polygon", "srid": 27700, "coords": parse_polygon(a.polygon)}, None, False
    if a.latlng:
        pts = parse_latlng_polygon(a.latlng)
        return {"type": "Polygon", "srid": 4326, "coords": [(lo, la) for la, lo in pts]}, None, False
    pc = postcode_lookup(a.postcode)
    if not pc:
        return None
    note = (f"postcode centroid from postcodes.io (ONS Postcode Directory), retrieved {today()}. "
            "A centroid is NOT the site: screening only.")
    return {"type": "Point", "srid": 4326, "coords": (pc["longitude"], pc["latitude"])}, note, True


def main(argv=None):
    ap = argparse.ArgumentParser(description="Coal mining risk (DHRA, reporting area) at a point or polygon.")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--lat", type=float, help="WGS84 latitude (with --lon)")
    g.add_argument("--en", nargs=2, type=float, metavar=("E", "N"), help="British National Grid point")
    g.add_argument("--polygon", help="site edge in BNG: 'e,n;e,n;e,n'")
    g.add_argument("--latlng", help="site edge in WGS84: 'lat,lon;lat,lon;lat,lon'")
    g.add_argument("--postcode", help="postcode centroid (approximate; flagged)")
    ap.add_argument("--lon", type=float)
    ap.add_argument("--near", type=float, default=DEFAULT_NEAR_M, help="near distance in m (default 100, 0 = off)")
    ap.add_argument("--out", help="write JSON here as well as stdout")
    a = ap.parse_args(argv)
    try:
        built = build_geom(a)
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"status": "unavailable", "reason": f"bad input or postcode lookup failed: {e}",
                          "run_date": today()}, indent=1))
        return 2
    if built is None:
        print(json.dumps({"status": "not_found", "reason": f"postcode not found at {POSTCODES_URL}",
                          "run_date": today()}, indent=1))
        return 3
    geom, note, approx = built
    res = lookup(geom, a.near, note, approx)
    txt = json.dumps(res, indent=1, default=str)
    print(txt)
    if a.out:
        Path(a.out).write_text(txt)
    return {"ok": 0, "partial": 0, "unavailable": 2}.get(res["status"], 3)


if __name__ == "__main__":
    sys.exit(main())

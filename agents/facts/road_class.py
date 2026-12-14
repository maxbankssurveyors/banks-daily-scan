"""
road_class.py - nearest roads to a site, with their OFFICIAL classification, from OS Open Roads (free, OGL).

Why: Part 6 Class A.1(h) (and similar tests) turn on whether a building is within 25 m of the metalled part of a
trunk or classified road. OSM 'highway' tags do not say whether a road is classified: a C road is often tagged
'unclassified' there. OS Open Roads carries the highway authority's class (A Road, B Road, Classified Unnumbered = C,
Unclassified, Not Classified, Motorway) and a trunk-road flag.

  python -m agents.facts.road_class --en 352000 432000
  python -m agents.facts.road_class --lat 53.79 --lon -2.70 --radius 300
  python -m agents.facts.road_class --postcode "PR3 0XX"            (centroid only: flagged approximate)
  python -m agents.facts.road_class --polygon "352000,432000;352050,432000;352050,432040"   (BNG, site edge)
  python -m agents.facts.road_class --geojson site.geojson           (Polygon/Point, WGS84 or BNG)
  python -m agents.facts.road_class ... --allow-osm                  (OSM fallback if OS data cannot be had; flagged)

Pure functions (no network): wgs84_to_bng, tiles_for_bbox, classify, dist_geom_to_line, assess, parse_*.
Network: OS Downloads API (only the needed 100 km tile is range-read out of the GB zip and cached under
output/cache/os_open_roads/<version>/), postcodes.io (postcode -> E/N), Overpass (fallback only).
Never invents: anything it cannot get comes back with status 'not_found' or 'unavailable' and a reason.
"""
import argparse
import datetime as dt
import io
import json
import math
import os
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
CACHE = Path(os.environ.get("ROAD_CLASS_CACHE") or ROOT / "output" / "cache" / "os_open_roads")

OS_PRODUCT_URL = "https://api.os.uk/downloads/v1/products/OpenRoads"
OS_DOWNLOAD_URL = OS_PRODUCT_URL + "/downloads?area=GB&format=ESRI%C2%AE+Shapefile&redirect"
OS_DATASET = "OS Open Roads (Ordnance Survey, Open Government Licence)"
OS_SPEC_URL = ("https://docs.os.uk/os-downloads/products/transport-network-portfolio/os-open-roads/"
               "os-open-roads-technical-specification")
POSTCODES_URL = "https://api.postcodes.io/postcodes/"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
OVERPASS_MIRRORS = (OVERPASS_URL, "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
                    "https://overpass.kumi.systems/api/interpreter",
                    "https://overpass.private.coffee/api/interpreter")
UA = {"User-Agent": "road-class-fact-tool/1.0 (python-requests)"}

THRESHOLD_M = 25.0          # Part 6 A.1(h): within 25 m of the metalled portion of a trunk or classified road
DEFAULT_RADIUS = 500.0
# Below 25 m + this margin (after the edge estimate) the answer is 'borderline': OS centreline tolerance (~5 m),
# unknown real carriageway width and verge (~5 m). A building just over 25 m back must not read 'no'.
BORDER_MARGIN_M = 10.0
# Assumed half carriageway widths, used ONLY for the labelled 'edge estimate' (OS Open Roads is a centreline).
HALF_WIDTH = {"Motorway": 11.0, "A": 3.65, "B": 3.0, "C": 2.75, "Unclassified": 2.5, "Not Classified": 2.0,
              "Unknown": 2.0}
CLASSIFIED = {"Motorway", "A", "B", "C"}
OS_CLASS = {"Motorway": "Motorway", "A Road": "A", "B Road": "B", "Classified Unnumbered": "C",
            "Unclassified": "Unclassified", "Not Classified": "Not Classified", "Unknown": "Unknown"}

# ------------------------------------------------------------------------------------------------ coordinates
def wgs84_to_bng(lat, lon):
    """WGS84 lat/lon (degrees) -> OSGB36 British National Grid (E, N) by Helmert + Transverse Mercator.
    Accurate to about 5 m (no OSTN15 grid); callers flag that. Pure."""
    a, b = 6378137.0, 6356752.3141                      # WGS84 -> cartesian
    e2 = 1 - (b * b) / (a * a)
    phi, lam = math.radians(lat), math.radians(lon)
    nu = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
    x, y, z = nu * math.cos(phi) * math.cos(lam), nu * math.cos(phi) * math.sin(lam), (1 - e2) * nu * math.sin(phi)
    tx, ty, tz, s = -446.448, 125.157, -542.060, 20.4894e-6   # Helmert WGS84 -> OSGB36 (OS guide)
    rx, ry, rz = (math.radians(v / 3600) for v in (-0.1502, -0.2470, -0.8421))
    x2 = tx + (1 + s) * x - rz * y + ry * z
    y2 = ty + rz * x + (1 + s) * y - rx * z
    z2 = tz - ry * x + rx * y + (1 + s) * z
    a, b = 6377563.396, 6356256.909                     # Airy 1830
    e2 = 1 - (b * b) / (a * a)
    p = math.hypot(x2, y2)
    phi = math.atan2(z2, p * (1 - e2))
    for _ in range(10):
        nu = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
        phi = math.atan2(z2 + e2 * nu * math.sin(phi), p)
    lam = math.atan2(y2, x2)
    F0, phi0, lam0, N0, E0 = 0.9996012717, math.radians(49), math.radians(-2), -100000, 400000
    n = (a - b) / (a + b)
    sp, cp = math.sin(phi), math.cos(phi)
    nu = a * F0 / math.sqrt(1 - e2 * sp * sp)
    rho = a * F0 * (1 - e2) / (1 - e2 * sp * sp) ** 1.5
    eta2 = nu / rho - 1
    dp, sp_ = phi - phi0, phi + phi0
    M = b * F0 * ((1 + n + 1.25 * n * n + 1.25 * n ** 3) * dp - (3 * n + 3 * n * n + 2.625 * n ** 3) * math.sin(dp) * math.cos(sp_)
                  + (1.875 * n * n + 1.875 * n ** 3) * math.sin(2 * dp) * math.cos(2 * sp_)
                  - (35 / 24) * n ** 3 * math.sin(3 * dp) * math.cos(3 * sp_))
    tp = math.tan(phi)
    I, II = M + N0, nu / 2 * sp * cp
    III = nu / 24 * sp * cp ** 3 * (5 - tp * tp + 9 * eta2)
    IIIA = nu / 720 * sp * cp ** 5 * (61 - 58 * tp * tp + tp ** 4)
    IV, V = nu * cp, nu / 6 * cp ** 3 * (nu / rho - tp * tp)
    VI = nu / 120 * cp ** 5 * (5 - 18 * tp * tp + tp ** 4 + 14 * eta2 - 58 * tp * tp * eta2)
    dl = lam - lam0
    N = I + II * dl ** 2 + III * dl ** 4 + IIIA * dl ** 6
    E = E0 + IV * dl + V * dl ** 3 + VI * dl ** 5
    return round(E, 1), round(N, 1)

LETTERS = "ABCDEFGHJKLMNOPQRSTUVWXYZ"   # no I

def tile_of(e, n):
    """BNG easting/northing -> 100 km square letters (e.g. 'SD'). None if off the grid. Pure."""
    if not (0 <= e < 700000 and 0 <= n < 1300000): return None
    e100, n100 = int(e // 100000), int(n // 100000)
    l1 = (19 - n100) - (19 - n100) % 5 + (e100 + 10) // 5
    l2 = (19 - n100) * 5 % 25 + e100 % 5
    return LETTERS[l1] + LETTERS[l2]

def tiles_for_bbox(e0, n0, e1, n1):
    """All 100 km squares touched by a bbox. Pure."""
    out = []
    for ee in range(int(e0 // 100000), int(e1 // 100000) + 1):
        for nn in range(int(n0 // 100000), int(n1 // 100000) + 1):
            t = tile_of(ee * 100000 + 1, nn * 100000 + 1)
            if t and t not in out: out.append(t)
    return out

# ------------------------------------------------------------------------------------------------ geometry
def _seg_pt(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))

def _cross(ax, ay, bx, by, cx, cy):
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)

def _seg_seg(a, b, c, d):
    d1, d2 = _cross(*c, *d, *a), _cross(*c, *d, *b)
    d3, d4 = _cross(*a, *b, *c), _cross(*a, *b, *d)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) and d1 and d2 and d3 and d4: return 0.0
    return min(_seg_pt(*a, *c, *d), _seg_pt(*b, *c, *d), _seg_pt(*c, *a, *b), _seg_pt(*d, *a, *b))

def point_in_poly(x, y, ring):
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]; xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi: inside = not inside
        j = i
    return inside

def dist_geom_to_line(geom, line):
    """Shortest distance (m) from a site to a road centreline. geom = {'type':'Point','coords':(e,n)} or
    {'type':'Polygon','coords':[(e,n),...]} (BNG). Distance is from the site EDGE; 0 if the road crosses or lies in
    the site. Pure."""
    if geom["type"] == "Point":
        px, py = geom["coords"]
        if len(line) == 1: return math.hypot(px - line[0][0], py - line[0][1])
        return min(_seg_pt(px, py, *line[i], *line[i + 1]) for i in range(len(line) - 1))
    ring = list(geom["coords"])
    if ring[0] != ring[-1]: ring.append(ring[0])
    if any(point_in_poly(x, y, ring) for x, y in line): return 0.0
    best = math.inf
    for i in range(len(ring) - 1):
        for j in range(max(1, len(line) - 1)):
            c, d = line[j], line[min(j + 1, len(line) - 1)]
            best = min(best, _seg_seg(ring[i], ring[i + 1], c, d))
            if best == 0: return 0.0
    return best

def geom_bbox(geom):
    pts = [geom["coords"]] if geom["type"] == "Point" else list(geom["coords"])
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)

# ------------------------------------------------------------------------------------------------ classification
def _truthy(v):
    return str(v).strip().lower() in ("true", "t", "1", "y", "yes")

def classify(link):
    """OS Open Roads attributes -> {'class','official_class','road_number','trunk','classified'}. Pure.
    'Classified Unnumbered' is reported as C (that is how highway authorities hold it)."""
    raw = (link.get("class") or "").strip()
    cls = OS_CLASS.get(raw, "Unknown")
    trunk = _truthy(link.get("trunkRoad"))
    return {"class": cls, "official_class": raw or None, "road_number": (link.get("roadNumber") or "").strip() or None,
            "trunk": trunk, "classified": cls in CLASSIFIED or trunk}

def assess(geom, links, source, radius=DEFAULT_RADIUS, approx_m=0.0, max_roads=8, keep_coords=False):
    """Pure core: site geometry (BNG) + road links (dicts with attributes and 'coords') -> result dict.
    source: dict describing the dataset (name, url, version, retrieved). approx_m: input position uncertainty."""
    roads = {}
    for lk in links:
        c = classify(lk)
        d = dist_geom_to_line(geom, lk["coords"])
        if d > radius: continue
        name = (lk.get("name1") or "").strip() or None
        key = (c["road_number"] or name or lk.get("identifier"), c["class"])
        if key in roads and roads[key]["distance_centreline_m"] <= d: continue
        hw = HALF_WIDTH.get(c["class"], 2.0)
        roads[key] = {**c, "name": name, "function": lk.get("function") or None, "form_of_way": lk.get("formOfWay") or None,
                      "os_link_id": lk.get("identifier") or None,
                      "distance_centreline_m": round(d, 1),
                      "distance_edge_estimate_m": round(max(0.0, d - hw), 1),
                      "edge_assumption": f"centreline minus assumed half-width {hw} m",
                      "source": source, "_coords": lk["coords"]}
    ordered = sorted(roads.values(), key=lambda r: (r["distance_centreline_m"], not r["classified"]))
    nearest_classified = next((r for r in ordered if r["classified"]), None)
    for r in ordered[max_roads:]: r.pop("_coords", None)
    out = {"status": "ok" if ordered else "not_found", "roads": ordered[:max_roads],
           "nearest_classified": nearest_classified, "search_radius_m": radius, "source": source}
    if not ordered:
        out["reason"] = f"no road links within {radius:g} m in {source.get('dataset')}"
    out["a1h_25m"] = a1h_test(nearest_classified, geom, approx_m, radius)
    return out if keep_coords else strip_internal(out)

def strip_internal(res):
    for r in res.get("roads", []): r.pop("_coords", None)
    if res.get("nearest_classified"): res["nearest_classified"].pop("_coords", None)
    return res

def a1h_test(road, geom, approx_m, radius):
    """25 m test against the nearest classified/trunk road. Pure. Uses the centreline AND the edge estimate; if they
    straddle 25 m (or input uncertainty could), says 'borderline - measure on site'."""
    caveats = ["OS Open Roads is a centreline network; 'metalled portion' starts at the carriageway edge, "
               "so the true distance is less than the centreline figure."]
    if geom["type"] == "Point":
        caveats.append("Input is a point, not the building footprint: distance is to that point, not the building edge.")
    if approx_m: caveats.append(f"Input position uncertain by about {approx_m:g} m.")
    if road is None:
        return {"status": "not_found",
                "within_25m": "no" if radius >= THRESHOLD_M + BORDER_MARGIN_M + approx_m else "unknown",
                "reason": f"no classified or trunk road within {radius:g} m", "caveats": caveats}
    lo = road["distance_edge_estimate_m"] - approx_m - BORDER_MARGIN_M
    hi = road["distance_centreline_m"] + approx_m
    verdict = "yes" if hi <= THRESHOLD_M else "no" if lo > THRESHOLD_M else "borderline"
    label = road["road_number"] or road["name"] or f"unnamed (OS link {road['os_link_id']})"
    return {"status": "ok", "within_25m": verdict, "road": label,
            "road_class": road["class"], "trunk": road["trunk"],
            "distance_centreline_m": road["distance_centreline_m"],
            "distance_edge_estimate_m": road["distance_edge_estimate_m"],
            "note": {"yes": "within 25 m even on the centreline figure",
                     "no": "beyond 25 m even allowing for carriageway width and tolerance",
                     "borderline": "measure from the building to the carriageway edge on site or on a scaled plan"}[verdict],
            "caveats": caveats, "source": road["source"]}

# ------------------------------------------------------------------------------------------------ shapefile reading
def _dbf_header(f):
    f.seek(0)
    h = f.read(32)
    nrec, hlen, rlen = struct.unpack("<IHH", h[4:12])
    fields, off = [], 1
    while True:
        d = f.read(32)
        if d[0] == 0x0D: break
        name = d[:11].split(b"\0")[0].decode("ascii")
        fields.append((name, off, d[16]))
        off += d[16]
    return nrec, hlen, rlen, fields

def _dbf_record(f, hdr, i, want):
    nrec, hlen, rlen, fields = hdr
    f.seek(hlen + i * rlen)
    rec = f.read(rlen)
    return {n: rec[o:o + l].decode("utf-8", "replace").strip() for n, o, l in fields if n in want}

DBF_WANT = {"identifier", "class", "roadNumber", "name1", "function", "formOfWay", "trunkRoad", "primary"}

def read_links(shp, shx, dbf, bbox):
    """Read OS Open Roads RoadLink records whose bbox meets `bbox` (e0,n0,e1,n1). Returns attribute dicts + coords."""
    e0, n0, e1, n1 = bbox
    data = Path(shp).read_bytes()
    idx = Path(shx).read_bytes()
    out = []
    with open(dbf, "rb") as fd:
        hdr = _dbf_header(fd)
        for i in range((len(idx) - 100) // 8):
            off = struct.unpack_from(">i", idx, 100 + i * 8)[0] * 2 + 8
            stype = struct.unpack_from("<i", data, off)[0]
            if stype not in (3, 13, 23): continue
            xmin, ymin, xmax, ymax = struct.unpack_from("<4d", data, off + 4)
            if xmax < e0 or xmin > e1 or ymax < n0 or ymin > n1: continue
            nparts, npts = struct.unpack_from("<2i", data, off + 36)
            p0 = off + 44 + 4 * nparts
            pts = [struct.unpack_from("<2d", data, p0 + 16 * k) for k in range(npts)]
            rec = _dbf_record(fd, hdr, i, DBF_WANT)
            rec["coords"] = pts
            out.append(rec)
    return out

# ------------------------------------------------------------------------------------------------ OS download + cache
def _http():
    import requests
    return requests

def os_product_info():
    r = _http().get(OS_PRODUCT_URL, headers=UA, timeout=30)
    r.raise_for_status()
    return r.json()

def _central_directory(url, size):
    """Read the zip central directory by HTTP range. -> {name: (local_header_offset, comp_size, size, method)}"""
    rq = _http()
    tail = rq.get(url, headers={**UA, "Range": f"bytes={max(0, size - 65536)}-{size - 1}"}, timeout=60).content
    eocd = tail.rfind(b"PK\x05\x06")
    if eocd < 0: raise RuntimeError("zip end record not found")
    cd_size, cd_off = struct.unpack_from("<II", tail, eocd + 12)
    if cd_off == 0xFFFFFFFF or cd_size == 0xFFFFFFFF:       # zip64
        loc = tail.rfind(b"PK\x06\x07")
        z64 = struct.unpack_from("<Q", tail, loc + 8)[0]
        rec = rq.get(url, headers={**UA, "Range": f"bytes={z64}-{z64 + 55}"}, timeout=60).content
        cd_size, cd_off = struct.unpack_from("<QQ", rec, 40)
    cd = rq.get(url, headers={**UA, "Range": f"bytes={cd_off}-{cd_off + cd_size - 1}"}, timeout=120).content
    out, p = {}, 0
    while p + 46 <= len(cd) and cd[p:p + 4] == b"PK\x01\x02":
        method = struct.unpack_from("<H", cd, p + 10)[0]
        csize, usize = struct.unpack_from("<II", cd, p + 20)
        nlen, xlen, clen = struct.unpack_from("<HHH", cd, p + 28)
        hoff = struct.unpack_from("<I", cd, p + 42)[0]
        name = cd[p + 46:p + 46 + nlen].decode("utf-8", "replace")
        extra = cd[p + 46 + nlen:p + 46 + nlen + xlen]
        q = 0
        while q + 4 <= len(extra):                          # zip64 extra field
            hid, hl = struct.unpack_from("<HH", extra, q)
            if hid == 1:
                vals, r = [], q + 4
                for cur in (usize, csize, hoff):
                    if cur == 0xFFFFFFFF: vals.append(struct.unpack_from("<Q", extra, r)[0]); r += 8
                    else: vals.append(cur)
                usize, csize, hoff = vals
            q += 4 + hl
        out[name] = (hoff, csize, usize, method)
        p += 46 + nlen + xlen + clen
    return out

def _fetch_member(url, entry):
    hoff, csize, usize, method = entry
    rq = _http()
    lh = rq.get(url, headers={**UA, "Range": f"bytes={hoff}-{hoff + 29}"}, timeout=60).content
    nlen, xlen = struct.unpack_from("<HH", lh, 26)
    start = hoff + 30 + nlen + xlen
    raw = rq.get(url, headers={**UA, "Range": f"bytes={start}-{start + csize - 1}"}, timeout=600).content
    if len(raw) != csize: raise RuntimeError(f"short read {len(raw)} of {csize}")
    data = raw if method == 0 else zlib.decompress(raw, -15)
    if len(data) != usize: raise RuntimeError("size mismatch after inflate")
    return data

def ensure_tile(tile, cache=None, log=print):
    """Make sure RoadLink shp/shx/dbf for one 100 km tile are cached. -> (paths dict, meta dict).
    Uses the newest cached version if the OS API cannot be reached. Raises RuntimeError with a reason if neither."""
    cache = Path(cache or CACHE)
    version, err = None, None
    try:
        version = os_product_info().get("version")
    except Exception as e:  # noqa: BLE001
        err = f"OS Downloads API unreachable: {e}"
    versions = [version] if version else sorted((p.name for p in cache.glob("*") if p.is_dir()), reverse=True)
    for v in versions:
        d = cache / v
        paths = {ext: d / f"{tile}_RoadLink.{ext}" for ext in ("shp", "shx", "dbf")}
        meta_p = d / f"{tile}_meta.json"
        if all(p.exists() for p in paths.values()) and meta_p.exists():
            return paths, json.loads(meta_p.read_text())
    if not version: raise RuntimeError(err or "no cached OS Open Roads data and no version from the API")
    rq = _http()
    r = rq.get(OS_DOWNLOAD_URL, headers=UA, allow_redirects=False, timeout=60)
    url = r.headers.get("Location")
    if not url: raise RuntimeError(f"OS download redirect missing (HTTP {r.status_code})")
    size = int(rq.head(url, headers=UA, timeout=60).headers["Content-Length"])
    cd = _central_directory(url, size)
    d = cache / version
    d.mkdir(parents=True, exist_ok=True)
    paths = {}
    for ext in ("shx", "shp", "dbf"):
        name = next((n for n in cd if n.endswith(f"/{tile}_RoadLink.{ext}") or n == f"data/{tile}_RoadLink.{ext}"), None)
        if not name: raise RuntimeError(f"tile {tile} not in OS Open Roads zip")
        log(f"[road_class] fetching {name} ({cd[name][1] / 1e6:.1f} MB compressed) from OS Open Roads {version}")
        p = d / f"{tile}_RoadLink.{ext}"
        p.write_bytes(_fetch_member(url, cd[name]))
        paths[ext] = p
    meta = {"dataset": OS_DATASET, "version": version, "tile": tile, "url": OS_PRODUCT_URL,
            "download": OS_DOWNLOAD_URL, "spec": OS_SPEC_URL, "retrieved": dt.date.today().isoformat(),
            "licence": "Contains OS data (c) Crown copyright and database right; Open Government Licence v3"}
    (d / f"{tile}_meta.json").write_text(json.dumps(meta, indent=1))
    return paths, meta

def os_links_for(geom, radius, cache=None, log=print):
    """-> (links, source) from OS Open Roads for the site bbox + radius. Raises RuntimeError on failure."""
    e0, n0, e1, n1 = geom_bbox(geom)
    bbox = (e0 - radius, n0 - radius, e1 + radius, n1 + radius)
    links, metas = [], []
    for t in tiles_for_bbox(*bbox):
        paths, meta = ensure_tile(t, cache, log)
        links += read_links(paths["shp"], paths["shx"], paths["dbf"], bbox)
        metas.append(meta)
    m = metas[0]
    source = {"dataset": m["dataset"], "version": m["version"], "url": m["url"], "spec": m["spec"],
              "tiles": [x["tile"] for x in metas], "retrieved": m["retrieved"], "official": True}
    return links, source

# ------------------------------------------------------------------------------------------------ OSM fallback (flagged)
def _overpass(q):
    """POST to Overpass, trying mirrors in turn. -> (json, url used). Raises the last error."""
    err = None
    for url in OVERPASS_MIRRORS:
        try:
            r = _http().post(url, data={"data": q}, headers=UA, timeout=25)
            r.raise_for_status()
            return r.json(), url
        except Exception as e:  # noqa: BLE001
            err = e
    raise err

def osm_fallback(lat, lon, radius):
    """Overpass query. NOT an official classification: OSM 'highway' does not record classified status. Returns
    roads with their ref/name and the OSM tag only, every one flagged unverified."""
    q = (f"[out:json][timeout:25];way(around:{int(radius)},{lat},{lon})[highway~\"^(motorway|trunk|primary|"
         f"secondary|tertiary|unclassified|residential|service|track)(_link)?$\"];out tags geom;")
    js, used = _overpass(q)
    today = dt.date.today().isoformat()
    src = {"dataset": "OpenStreetMap via Overpass (ODbL) - FALLBACK, not an official classification",
           "url": used, "retrieved": today, "official": False}
    pe, pn = wgs84_to_bng(lat, lon)
    roads = {}
    for w in js.get("elements", []):
        t = w.get("tags", {})
        coords = [wgs84_to_bng(g["lat"], g["lon"]) for g in w.get("geometry", [])]
        if not coords: continue
        d = dist_geom_to_line({"type": "Point", "coords": (pe, pn)}, coords)
        key = t.get("ref") or t.get("name") or w["id"]
        if key in roads and roads[key]["distance_centreline_m"] <= d: continue
        roads[key] = {"class": "unverified", "osm_highway": t.get("highway"), "osm_ref": t.get("ref"),
                      "name": t.get("name"), "distance_centreline_m": round(d, 1), "source": src,
                      "warning": "OSM tags do not give official class; confirm with OS Open Roads or the highway authority"}
    return {"status": "partial" if roads else "not_found",
            "reason": "OS Open Roads unavailable; OSM fallback used, classification NOT verified",
            "roads": sorted(roads.values(), key=lambda x: x["distance_centreline_m"])[:8], "source": src,
            "a1h_25m": {"status": "unavailable", "reason": "no official classification (OSM fallback)"}}

def osm_name_hints(result, lat, lon, radius, max_gap=15.0):
    """Unnamed OS links: attach the name of the nearest OSM way (within max_gap m of the link's nearest point) as a
    flagged 'name_hint'. Classification stays OS. Mutates and returns result."""
    unnamed = [r for r in result.get("roads", []) if not r.get("name")]
    if not unnamed: return result
    q = (f"[out:json][timeout:25];way(around:{int(radius)},{lat},{lon})[highway][name];out tags geom;")
    js, used = _overpass(q)
    ways = [(w["tags"]["name"], [wgs84_to_bng(g["lat"], g["lon"]) for g in w.get("geometry", [])])
            for w in js.get("elements", []) if w.get("geometry")]
    src = {"dataset": "OpenStreetMap via Overpass (ODbL) - name hint only", "url": used,
           "retrieved": dt.date.today().isoformat(), "official": False}
    for road in unnamed:
        pts = road.pop("_coords", None)
        if not pts: continue
        best = None
        for name, coords in ways:
            d = max(min(dist_geom_to_line({"type": "Point", "coords": p}, coords) for p in pts[::max(1, len(pts) // 5)]), 0)
            if d <= max_gap and (best is None or d < best[1]): best = (name, d)
        if best: road["name_hint"] = {"value": best[0], "match_m": round(best[1], 1), "source": src}
    return result

# ------------------------------------------------------------------------------------------------ inputs
def parse_polygon(text):
    """'e,n;e,n;...' -> list of (e,n) floats. Pure. Raises ValueError."""
    pts = [tuple(float(v) for v in p.split(",")) for p in text.replace(" ", "").split(";") if p]
    if len(pts) < 3 or any(len(p) != 2 for p in pts): raise ValueError("polygon needs 3+ 'e,n' pairs separated by ';'")
    return pts

def looks_bng(x, y):
    return 0 <= x <= 700000 and 0 <= y <= 1300000 and not (abs(x) <= 180 and abs(y) <= 90)

def parse_geojson(obj):
    """GeoJSON (Feature/FeatureCollection/Geometry; Point or Polygon/MultiPolygon outer ring) -> (geom BNG, approx_m,
    centre lat/lon or None). WGS84 is converted (about 5 m). Pure."""
    if obj.get("type") == "FeatureCollection": obj = obj["features"][0]
    if obj.get("type") == "Feature": obj = obj["geometry"]
    t, c = obj["type"], obj["coordinates"]
    if t == "MultiPolygon": t, c = "Polygon", c[0]
    if t == "Point": pts = [c]
    elif t == "Polygon": pts = c[0]
    else: raise ValueError(f"unsupported geometry {t}")
    if looks_bng(*pts[0][:2]):
        conv, approx, ll = [tuple(p[:2]) for p in pts], 0.0, None
    else:
        conv, approx = [wgs84_to_bng(p[1], p[0]) for p in pts], 5.0
        ll = (sum(p[1] for p in pts) / len(pts), sum(p[0] for p in pts) / len(pts))
    if t == "Point": return {"type": "Point", "coords": conv[0]}, approx, ll
    return {"type": "Polygon", "coords": conv}, approx, ll

def postcode_lookup(pc):
    r = _http().get(POSTCODES_URL + pc.replace(" ", ""), headers=UA, timeout=30)
    if r.status_code == 404: return None
    r.raise_for_status()
    res = r.json()["result"]
    return {"e": res["eastings"], "n": res["northings"], "lat": res["latitude"], "lon": res["longitude"],
            "district": res.get("admin_district"), "county": res.get("admin_county")}

def bng_to_wgs84_rough(e, n):
    """Inverse by iterating the forward transform (good to well under 1 m vs the forward). Pure."""
    lat, lon = 54.0, -2.0
    for _ in range(30):
        e1, n1 = wgs84_to_bng(lat, lon)
        lat += (n - n1) / 111200.0
        lon += (e - e1) / (111320.0 * math.cos(math.radians(lat)))
    return lat, lon

# ------------------------------------------------------------------------------------------------ main entry
def lookup(geom, radius=DEFAULT_RADIUS, approx_m=0.0, allow_osm=False, latlon=None, cache=None, input_note=None,
           log=print):
    """Network entry point. geom in BNG. Returns the JSON-ready result; never raises for data problems."""
    meta = {"input": {"geometry": geom, "position_uncertainty_m": approx_m, "note": input_note},
            "run_date": dt.date.today().isoformat(), "tool": "agents.facts.road_class"}
    try:
        links, source = os_links_for(geom, radius, cache, log)
        res = assess(geom, links, source, radius, approx_m, keep_coords=True)
        if allow_osm:
            try:
                ll = latlon or bng_to_wgs84_rough(*(geom["coords"] if geom["type"] == "Point" else geom["coords"][0]))
                osm_name_hints(res, ll[0], ll[1], radius + 200)
                nc = res.get("nearest_classified") or {}
                if nc.get("name_hint") and res["a1h_25m"].get("status") == "ok":
                    res["a1h_25m"]["road_name_hint"] = nc["name_hint"]
            except Exception as e:  # noqa: BLE001
                res["name_hint_error"] = f"OSM name hints unavailable: {e}"
        strip_internal(res)
        return {**meta, **res}
    except Exception as e:  # noqa: BLE001
        reason = f"OS Open Roads unavailable: {e}"
    if not allow_osm:
        return {**meta, "status": "unavailable", "reason": reason + " (rerun with --allow-osm for a flagged fallback)"}
    try:
        if latlon is None:
            c = geom["coords"] if geom["type"] == "Point" else geom["coords"][0]
            latlon = bng_to_wgs84_rough(*c)
        res = osm_fallback(latlon[0], latlon[1], radius)
        res["reason"] = reason + "; " + res["reason"]
        return {**meta, **res}
    except Exception as e:  # noqa: BLE001
        return {**meta, "status": "unavailable", "reason": f"{reason}; OSM fallback failed: {e}"}

def main(argv=None):
    ap = argparse.ArgumentParser(description="Nearest roads and official classification (OS Open Roads).")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--en", nargs=2, type=float, metavar=("E", "N"), help="British National Grid point")
    g.add_argument("--lat", type=float, help="WGS84 latitude (with --lon)")
    g.add_argument("--postcode", help="postcode centroid (approximate; flagged)")
    g.add_argument("--polygon", help="site edge in BNG: 'e,n;e,n;e,n'")
    g.add_argument("--geojson", help="GeoJSON file (Point/Polygon, WGS84 or BNG)")
    ap.add_argument("--lon", type=float)
    ap.add_argument("--radius", type=float, default=DEFAULT_RADIUS, help="search radius in m (default 500)")
    ap.add_argument("--allow-osm", action="store_true",
                    help="use OSM (flagged) for name hints on unnamed OS links and as fallback if OS data cannot be had")
    ap.add_argument("--out", help="write JSON here as well as stdout")
    a = ap.parse_args(argv)
    log = lambda m: print(m, file=sys.stderr)
    latlon, approx, note = None, 0.0, None
    try:
        if a.en: geom = {"type": "Point", "coords": tuple(a.en)}
        elif a.lat is not None:
            if a.lon is None: ap.error("--lat needs --lon")
            geom, approx, latlon = {"type": "Point", "coords": wgs84_to_bng(a.lat, a.lon)}, 5.0, (a.lat, a.lon)
            note = "WGS84 converted by Helmert transform (about 5 m)"
        elif a.polygon: geom = {"type": "Polygon", "coords": parse_polygon(a.polygon)}
        elif a.geojson:
            geom, approx, latlon = parse_geojson(json.loads(Path(a.geojson).read_text()))
        else:
            pc = postcode_lookup(a.postcode)
            if not pc:
                res = {"status": "not_found", "reason": f"postcode not found at {POSTCODES_URL}",
                       "run_date": dt.date.today().isoformat()}
                print(json.dumps(res, indent=1)); return 2
            geom, latlon, approx = {"type": "Point", "coords": (pc["e"], pc["n"])}, (pc["lat"], pc["lon"]), 100.0
            note = (f"postcode centroid from postcodes.io (ONS Postcode Directory), retrieved {dt.date.today()}; "
                    f"district {pc['district']}. A centroid is NOT the site: use for screening only.")
    except (ValueError, KeyError, OSError, json.JSONDecodeError) as e:
        print(json.dumps({"status": "unavailable", "reason": f"bad input: {e}"}, indent=1)); return 2
    res = lookup(geom, a.radius, approx, a.allow_osm, latlon, input_note=note, log=log)
    txt = json.dumps(res, indent=1, default=str)
    print(txt)
    if a.out: Path(a.out).write_text(txt)
    return 0 if res.get("status") in ("ok", "partial") else 1

if __name__ == "__main__":
    sys.exit(main())

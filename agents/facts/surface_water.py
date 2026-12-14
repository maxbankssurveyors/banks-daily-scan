"""
surface_water.py - worst Environment Agency surface water band and Flood Map for Planning zone across a WHOLE site.

Why: three valuations in a row missed HIGH surface water risk because only the address point was read.
Surface water risk is patchy (a ditch, a hollow, a yard corner). This tool reads every EA polygon that falls on the
site and reports the WORST band that touches the land, plus the share of the site in each band.

  python -m agents.facts.surface_water --en "352000,432000;352080,432000;352080,432060;352000,432060"
  python -m agents.facts.surface_water --latlng "53.79,-2.70;53.791,-2.70;53.791,-2.698"
  python -m agents.facts.surface_water --point 53.79,-2.70 --radius 60
  python -m agents.facts.surface_water --point-en 352000,432000 --radius 60
  python -m agents.facts.surface_water --geojson site.geojson          (Polygon/MultiPolygon/Feature; WGS84 or BNG)
  python -m agents.facts.surface_water --bbox-en 352000,432000,352200,432150
  python -m agents.facts.surface_water --os-sheet SD5329NE              (whole title-plan sheet: coarse, flagged)
  python -m agents.facts.surface_water --drawing "0,0;40,0;40,25;0,25" --control "0,0=352000,432000;40,0=352040,432000"
  python -m agents.facts.surface_water --drawing "0,0;40,0;40,25" --origin-en 352000,432000 --rotation 10 --scale 1
  python -m agents.facts.surface_water --postcode "PR1 1AA" --radius 50 (centroid only: flagged approximate)
  add --out result.json to save, --address-point LAT,LNG to show the point-only reading next to the area reading,
  --buffer 25 (default) to report how far each worse band lies outside the boundary (never counted as on site).

Sources (free, no key, Open Government Licence):
  * EA Risk of Flooding from Surface Water (NaFRA2), OGC API Features, collection 'rofsw' (field risk_band).
  * EA Flood Map for Planning - Flood Zones 2 and 3 (Rivers and Sea), OGC API Features (field flood_zone).
  Fallbacks: same datasets over WFS 2.0; then the superseded 2024 RoFSW extents (EA ArcGIS Online) and
  planning.data.gov.uk 'flood-risk-zone' (older copy). Fallback results are flagged.

Pure functions (no network): parse/convert/geometry/sample/classify. Network only in fetch_* and check_site().
Never invents: anything it cannot read comes back with status 'not_found' or 'unavailable' and a reason.
"""
import argparse
import datetime as dt
import json
import math
import re
import sys
import time

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None

UA = {"User-Agent": "surface-water-fact-tool/1.0 (python-requests)"}
CRS_BNG = "EPSG:27700"
CRS_WGS = "CRS84"           # lon, lat order
OGC_CRS = {CRS_BNG: "http://www.opengis.net/def/crs/EPSG/0/27700",
           CRS_WGS: "http://www.opengis.net/def/crs/OGC/1.3/CRS84"}

DSP = "https://environment.data.gov.uk/geoservices/datasets/"
ROFSW_ID = "b5aaa28d-6eb9-460e-8d6f-43caa71fbe0e"
FZ_ID = "04532375-a198-476e-985e-0579a0a11b47"
DATASETS = {
    "rofsw": {
        "name": "Environment Agency - Risk of Flooding from Surface Water (NaFRA2), risk band",
        "id": ROFSW_ID, "collection": "rofsw", "field": "risk_band",
        "ogc": DSP + ROFSW_ID + "/ogc/features/v1/collections/rofsw/items",
        "wfs": DSP + ROFSW_ID + "/wfs", "wfs_type": "dataset-" + ROFSW_ID + ":rofsw",
        "page": "https://environment.data.gov.uk/dataset/" + ROFSW_ID,
        "ckan": "risk-of-flooding-from-surface-water3",
    },
    "fz": {
        "name": "Environment Agency - Flood Map for Planning, Flood Zones 2 and 3 (Rivers and Sea)",
        "id": FZ_ID, "collection": "Flood_Zones_2_3_Rivers_and_Sea", "field": "flood_zone",
        "ogc": DSP + FZ_ID + "/ogc/features/v1/collections/Flood_Zones_2_3_Rivers_and_Sea/items",
        "wfs": DSP + FZ_ID + "/wfs", "wfs_type": "dataset-" + FZ_ID + ":Flood_Zones_2_3_Rivers_and_Sea",
        "page": "https://environment.data.gov.uk/dataset/" + FZ_ID,
        "ckan": "flood-map-for-planning-flood-zones1",
    },
}
LEGACY_ROFSW = ("https://services1.arcgis.com/JZM7qJpmv7vJ0Hzx/arcgis/rest/services/"
                "Risk_of_Flooding_from_Surface_Water_Extents/FeatureServer")
LEGACY_ROFSW_LAYERS = {0: "high", 1: "medium", 2: "low"}     # 3.3 %, 1 %, 0.1 % annual chance extents
PLANNING_DATA = "https://www.planning.data.gov.uk/entity.json"
CKAN = "https://ckan.publishing.service.gov.uk/api/3/action/package_show"
POSTCODES = "https://api.postcodes.io/postcodes/"
EA_SERVICE = "https://check-long-term-flood-risk.service.gov.uk/"
FMFP_SERVICE = "https://flood-map-for-planning.service.gov.uk/"

SW_RANK = {"very low": 0, "low": 1, "medium": 2, "high": 3}
SW_NAMES = {v: k for k, v in SW_RANK.items()}
FZ_NAMES = {1: "Flood Zone 1", 2: "Flood Zone 2", 3: "Flood Zone 3"}
MAX_SAMPLES = 40000
DEFAULT_BUFFER = 25.0      # metres round the site searched for the 'nearest_m' distances (not counted as on site)
PAGE_LIMIT = 500
MAX_PAGES = 40


def now_iso():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


# ================================================================================================ coordinates
def wgs84_to_bng(lat, lon):
    """WGS84 lat/lon -> OSGB36 National Grid (E, N). Helmert + Transverse Mercator, accurate to about 5 m. Pure."""
    a, b = 6378137.0, 6356752.3141
    e2 = 1 - (b * b) / (a * a)
    phi, lam = math.radians(lat), math.radians(lon)
    nu = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
    x, y, z = nu * math.cos(phi) * math.cos(lam), nu * math.cos(phi) * math.sin(lam), (1 - e2) * nu * math.sin(phi)
    tx, ty, tz, s = -446.448, 125.157, -542.060, 20.4894e-6
    rx, ry, rz = (math.radians(v / 3600) for v in (-0.1502, -0.2470, -0.8421))
    x2, y2, z2 = tx + (1 + s) * x - rz * y + ry * z, ty + rz * x + (1 + s) * y - rx * z, tz - ry * x + rx * y + (1 + s) * z
    a, b = 6377563.396, 6356256.909
    e2 = 1 - (b * b) / (a * a)
    p = math.hypot(x2, y2)
    phi = math.atan2(z2, p * (1 - e2))
    for _ in range(10):
        nu = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
        phi = math.atan2(z2 + e2 * nu * math.sin(phi), p)
    return _tm_forward(phi, math.atan2(y2, x2))


def _tm_consts():
    a, b = 6377563.396, 6356256.909
    return a, b, 1 - (b * b) / (a * a), 0.9996012717, math.radians(49), math.radians(-2), -100000.0, 400000.0


def _meridional(b, F0, n, phi, phi0):
    return b * F0 * ((1 + n + 1.25 * n ** 2 + 1.25 * n ** 3) * (phi - phi0)
                     - (3 * n + 3 * n ** 2 + 2.625 * n ** 3) * math.sin(phi - phi0) * math.cos(phi + phi0)
                     + (1.875 * n ** 2 + 1.875 * n ** 3) * math.sin(2 * (phi - phi0)) * math.cos(2 * (phi + phi0))
                     - (35 / 24) * n ** 3 * math.sin(3 * (phi - phi0)) * math.cos(3 * (phi + phi0)))


def _tm_forward(phi, lam):
    a, b, e2, F0, phi0, lam0, N0, E0 = _tm_consts()
    n = (a - b) / (a + b)
    sp, cp, tp = math.sin(phi), math.cos(phi), math.tan(phi)
    nu = a * F0 / math.sqrt(1 - e2 * sp * sp)
    rho = a * F0 * (1 - e2) / (1 - e2 * sp * sp) ** 1.5
    eta2 = nu / rho - 1
    M = _meridional(b, F0, n, phi, phi0)
    I, II = M + N0, nu / 2 * sp * cp
    III = nu / 24 * sp * cp ** 3 * (5 - tp ** 2 + 9 * eta2)
    IIIA = nu / 720 * sp * cp ** 5 * (61 - 58 * tp ** 2 + tp ** 4)
    IV, V = nu * cp, nu / 6 * cp ** 3 * (nu / rho - tp ** 2)
    VI = nu / 120 * cp ** 5 * (5 - 18 * tp ** 2 + tp ** 4 + 14 * eta2 - 58 * tp ** 2 * eta2)
    d = lam - lam0
    return E0 + IV * d + V * d ** 3 + VI * d ** 5, I + II * d ** 2 + III * d ** 4 + IIIA * d ** 6


def bng_to_wgs84(e, n_):
    """OSGB36 National Grid (E, N) -> WGS84 (lat, lon). Inverse TM + Helmert, about 5 m. Pure."""
    a, b, e2, F0, phi0, lam0, N0, E0 = _tm_consts()
    n = (a - b) / (a + b)
    phi, M = phi0, 0.0
    while True:
        phi = (n_ - N0 - M) / (a * F0) + phi
        M = _meridional(b, F0, n, phi, phi0)
        if abs(n_ - N0 - M) < 0.00001:
            break
    sp, cp, tp = math.sin(phi), math.cos(phi), math.tan(phi)
    nu = a * F0 / math.sqrt(1 - e2 * sp * sp)
    rho = a * F0 * (1 - e2) / (1 - e2 * sp * sp) ** 1.5
    eta2 = nu / rho - 1
    sec = 1 / cp
    VII, VIII = tp / (2 * rho * nu), tp / (24 * rho * nu ** 3) * (5 + 3 * tp ** 2 + eta2 - 9 * tp ** 2 * eta2)
    IX = tp / (720 * rho * nu ** 5) * (61 + 90 * tp ** 2 + 45 * tp ** 4)
    X, XI = sec / nu, sec / (6 * nu ** 3) * (nu / rho + 2 * tp ** 2)
    XII = sec / (120 * nu ** 5) * (5 + 28 * tp ** 2 + 24 * tp ** 4)
    XIIA = sec / (5040 * nu ** 7) * (61 + 662 * tp ** 2 + 1320 * tp ** 4 + 720 * tp ** 6)
    dE = e - E0
    phi_ = phi - VII * dE ** 2 + VIII * dE ** 4 - IX * dE ** 6
    lam_ = lam0 + X * dE - XI * dE ** 3 + XII * dE ** 5 - XIIA * dE ** 7
    # OSGB36 -> cartesian -> WGS84 (inverse Helmert)
    nu = a / math.sqrt(1 - e2 * math.sin(phi_) ** 2)
    x, y, z = nu * math.cos(phi_) * math.cos(lam_), nu * math.cos(phi_) * math.sin(lam_), (1 - e2) * nu * math.sin(phi_)
    tx, ty, tz, s = 446.448, -125.157, 542.060, -20.4894e-6
    rx, ry, rz = (math.radians(v / 3600) for v in (0.1502, 0.2470, 0.8421))
    x2, y2, z2 = tx + (1 + s) * x - rz * y + ry * z, ty + rz * x + (1 + s) * y - rx * z, tz - ry * x + rx * y + (1 + s) * z
    a, b = 6378137.0, 6356752.3141
    e2 = 1 - (b * b) / (a * a)
    p = math.hypot(x2, y2)
    phi = math.atan2(z2, p * (1 - e2))
    for _ in range(10):
        nu = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
        phi = math.atan2(z2 + e2 * nu * math.sin(phi), p)
    return math.degrees(phi), math.degrees(math.atan2(y2, x2))


_LETTERS = "ABCDEFGHJKLMNOPQRSTUVWXYZ"   # no I


def gridref_to_en(ref):
    """OS grid reference ('SD 4930 2560', 'SD5329') -> (E, N, size_m) of the square's SW corner. Pure."""
    s = re.sub(r"\s+", "", str(ref).upper())
    m = re.fullmatch(r"([A-HJ-Z])([A-HJ-Z])(\d*)", s)
    if not m or len(m.group(3)) % 2 or len(m.group(3)) > 10:
        raise ValueError("not an OS grid reference: %r" % ref)
    l1, l2 = _LETTERS.index(m.group(1)), _LETTERS.index(m.group(2))
    e100 = ((l1 - 2) % 5) * 5 + (l2 % 5)
    n100 = (19 - (l1 // 5) * 5) - (l2 // 5)
    digits = m.group(3)
    k = len(digits) // 2
    size = 100000 / (10 ** k) if k else 100000
    e = e100 * 100000 + (int(digits[:k]) * size if k else 0)
    n = n100 * 100000 + (int(digits[k:]) * size if k else 0)
    return float(e), float(n), float(size)


# ================================================================================================ site building
def _ring_close(ring):
    ring = [(float(x), float(y)) for x, y in ring]
    if len(ring) >= 2 and ring[0] == ring[-1]:
        ring = ring[:-1]
    if len(ring) < 3:
        raise ValueError("a polygon ring needs at least 3 distinct points")
    return ring


def _looks_bng(pairs):
    return all(abs(a) > 1000 and abs(b) > 1000 for a, b in pairs)


def make_site(polys, crs, kind, notes=None, approx_m=0.0):
    """polys: list of polygons, each a list of rings (outer first, then holes), points (x, y) in crs."""
    polys = [[_ring_close(r) for r in p] for p in polys]
    if crs not in (CRS_BNG, CRS_WGS):
        raise ValueError("crs must be EPSG:27700 or CRS84")
    return {"crs": crs, "polygons": polys, "input_kind": kind, "notes": list(notes or []), "approx_m": approx_m}


def site_from_latlng(points, kind="polygon (lat/lng list)"):
    """[(lat, lng), ...] -> site (CRS84 lon/lat inside)."""
    return make_site([[[(float(lng), float(lat)) for lat, lng in points]]], CRS_WGS, kind)


def site_from_en(points, kind="polygon (BNG E/N list)"):
    return make_site([[[(float(e), float(n)) for e, n in points]]], CRS_BNG, kind)


def site_from_geojson(gj):
    """GeoJSON Polygon / MultiPolygon / Feature / FeatureCollection (first polygonal features merged).
    Coordinates may be lon/lat (WGS84) or E/N (BNG); BNG is detected from magnitudes or a crs member."""
    if isinstance(gj, str):
        gj = json.loads(gj)
    geoms = []

    def walk(o):
        t = o.get("type")
        if t == "FeatureCollection":
            for f in o.get("features", []):
                walk(f)
        elif t == "Feature":
            if o.get("geometry"):
                walk(o["geometry"])
        elif t == "GeometryCollection":
            for g in o.get("geometries", []):
                walk(g)
        elif t in ("Polygon", "MultiPolygon"):
            geoms.append(o)
        elif t == "Point":
            raise ValueError("GeoJSON Point given: use point + radius instead")
    walk(gj)
    if not geoms:
        raise ValueError("no Polygon or MultiPolygon in the GeoJSON")
    polys = []
    for g in geoms:
        polys.extend([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"])
    polys = [[[(c[0], c[1]) for c in ring] for ring in p] for p in polys]
    crs_name = json.dumps(gj.get("crs", "")) if isinstance(gj, dict) else ""
    bng = "27700" in crs_name or _looks_bng([pt for p in polys for r in p for pt in r])
    return make_site(polys, CRS_BNG if bng else CRS_WGS, "GeoJSON polygon")


def circle_points(cx, cy, radius_m, crs, n=72):
    """Polygon approximating a circle of radius_m metres round (cx, cy) in crs ((lon, lat) for CRS84)."""
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        dx, dy = radius_m * math.cos(t), radius_m * math.sin(t)
        if crs == CRS_BNG:
            pts.append((cx + dx, cy + dy))
        else:
            pts.append((cx + dx / (111320.0 * math.cos(math.radians(cy))), cy + dy / 110574.0))
    return pts


def site_from_point(lat=None, lng=None, radius_m=50.0, e=None, n=None, kind="point + radius"):
    if radius_m is None or radius_m <= 0:
        raise ValueError("radius must be > 0 metres")
    if e is not None and n is not None:
        return make_site([[circle_points(float(e), float(n), radius_m, CRS_BNG)]], CRS_BNG,
                         "%s (%g m, BNG)" % (kind, radius_m))
    return make_site([[circle_points(float(lng), float(lat), radius_m, CRS_WGS)]], CRS_WGS,
                     "%s (%g m)" % (kind, radius_m))


def polygon_from_bbox(min_x, min_y, max_x, max_y):
    """Rectangle ring from a bounding box. Works for E/N or lon/lat. Pure."""
    if min_x >= max_x or min_y >= max_y:
        raise ValueError("bbox min must be below max")
    return [(min_x, min_y), (max_x, min_y), (max_x, max_y), (min_x, max_y)]


def site_from_title_plan_bbox(min_e, min_n, max_e, max_n):
    """Title plan extent read as E/N (e.g. from the plan's grid ticks or the map frame). Whole-frame check."""
    return make_site([[polygon_from_bbox(min_e, min_n, max_e, max_n)]], CRS_BNG, "title plan bounding box",
                     notes=["Bounding box of the title plan, not the red line: the result covers more land than the "
                            "title. A HIGH band here must be confirmed against the red line."])


def os_sheet_bbox(sheet):
    """OS sheet / title plan map reference -> (minE, minN, maxE, maxN).
    'SD5329' = 1 km square; 'SD5329NE' = its 500 m quarter (1:1250 / 1:2500 title plan sheets). Pure."""
    s = re.sub(r"\s+", "", str(sheet).upper())
    m = re.fullmatch(r"([A-HJ-Z]{2}\d{2,10})(NE|NW|SE|SW)?", s)
    if not m:
        raise ValueError("not an OS sheet reference: %r" % sheet)
    e, n, size = gridref_to_en(m.group(1))
    q = m.group(2)
    if q:
        size /= 2
        e += size if q[1] == "E" else 0
        n += size if q[0] == "N" else 0
    return e, n, e + size, n + size


def site_from_os_sheet(sheet):
    b = os_sheet_bbox(sheet)
    return make_site([[polygon_from_bbox(*b)]], CRS_BNG, "OS sheet %s" % sheet.upper().replace(" ", ""),
                     notes=["Whole OS sheet, not the title red line: far larger than the site. Use only to screen; "
                            "re-run with the red line (drawing coordinates or a polygon)."])


def drawing_to_en(points, origin_en=None, scale=1.0, rotation_deg=0.0, control=None):
    """Drawing (CAD / scaled plan) coordinates -> BNG E/N. Pure.
    Either give control = [((x1, y1), (E1, N1)), ((x2, y2), (E2, N2))] (two known points: similarity fit,
    scale and rotation solved), or origin_en (E, N of drawing 0,0) with scale (metres per drawing unit) and
    rotation_deg (anticlockwise from drawing x-axis to grid east). Drawings already in BNG: origin (0, 0), scale 1."""
    pts = [(float(x), float(y)) for x, y in points]
    if control:
        (p1, g1), (p2, g2) = control[0], control[1]
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        dE, dN = g2[0] - g1[0], g2[1] - g1[1]
        d2 = dx * dx + dy * dy
        if d2 == 0:
            raise ValueError("control points must differ")
        a = (dE * dx + dN * dy) / d2          # s*cos
        b = (dN * dx - dE * dy) / d2          # s*sin
        return [(g1[0] + a * (x - p1[0]) - b * (y - p1[1]), g1[1] + b * (x - p1[0]) + a * (y - p1[1])) for x, y in pts]
    if origin_en is None:
        raise ValueError("give origin_en or two control points")
    t = math.radians(rotation_deg)
    c, s = math.cos(t) * scale, math.sin(t) * scale
    return [(origin_en[0] + c * x - s * y, origin_en[1] + s * x + c * y) for x, y in pts]


def site_from_drawing(points, **kw):
    return make_site([[drawing_to_en(points, **kw)]], CRS_BNG, "drawing coordinates",
                     notes=["Converted from drawing coordinates: check the georeference against the title plan."])


# ================================================================================================ geometry
class Metric:
    """Projects site CRS to metres. BNG: identity. CRS84: local equirectangular about the site centre
    (error well under 0.1 % across a few km)."""

    def __init__(self, crs, x0=0.0, y0=0.0):
        self.crs, self.x0, self.y0 = crs, x0, y0
        self.kx = 1.0 if crs == CRS_BNG else 111320.0 * math.cos(math.radians(y0))
        self.ky = 1.0 if crs == CRS_BNG else 110574.0

    def fwd(self, x, y):
        if self.crs == CRS_BNG:
            return x, y
        return (x - self.x0) * self.kx, (y - self.y0) * self.ky

    def ring(self, ring):
        return [self.fwd(x, y) for x, y in ring]


def ring_area(ring):
    s = 0.0
    for i in range(len(ring)):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % len(ring)]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2


def poly_area(poly):
    return max(0.0, ring_area(poly[0]) - sum(ring_area(h) for h in poly[1:]))


def rings_bbox(rings):
    xs = [x for r in rings for x, _ in r]
    ys = [y for r in rings for _, y in r]
    return min(xs), min(ys), max(xs), max(ys)


def bbox_overlap(a, b):
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def point_in_rings(x, y, rings):
    """Even-odd test over all rings (outer + holes, or many non-overlapping polygons). Pure."""
    inside = False
    for ring in rings:
        n = len(ring)
        j = n - 1
        for i in range(n):
            xi, yi = ring[i]
            xj, yj = ring[j]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                inside = not inside
            j = i
    return inside


def _segs_cross(p1, p2, p3, p4):
    def orient(a, b, c):
        v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return 0 if abs(v) < 1e-12 else (1 if v > 0 else -1)
    o1, o2, o3, o4 = orient(p1, p2, p3), orient(p1, p2, p4), orient(p3, p4, p1), orient(p3, p4, p2)
    return o1 != o2 and o3 != o4 and 0 not in (o1, o2, o3, o4)


def rings_intersect(site_rings, feat_rings):
    """True if the area of feat_rings overlaps the site interior (exact, not sampled). Boundary-only touches
    are not counted. Pure."""
    sb, fb = rings_bbox(site_rings), rings_bbox(feat_rings)
    if not bbox_overlap(sb, fb):
        return False
    for r in feat_rings:
        for x, y in r:
            if sb[0] < x < sb[2] and sb[1] < y < sb[3] and point_in_rings(x, y, site_rings):
                return True
    for r in site_rings:
        for x, y in r:
            if point_in_rings(x, y, feat_rings):
                return True
    site_edges = [(r[i], r[(i + 1) % len(r)]) for r in site_rings for i in range(len(r))]
    for r in feat_rings:
        for i in range(len(r)):
            a, b = r[i], r[(i + 1) % len(r)]
            if max(a[0], b[0]) < sb[0] or min(a[0], b[0]) > sb[2] or max(a[1], b[1]) < sb[1] or min(a[1], b[1]) > sb[3]:
                continue
            for c, d in site_edges:
                if _segs_cross(a, b, c, d):
                    return True
    return False


class Grid:
    """Regular sample grid over the site bbox (metres). Cell centres; mask = inside site."""

    def __init__(self, site_rings_m, spacing=None, max_samples=MAX_SAMPLES):
        self.bbox = rings_bbox(site_rings_m)
        w, h = self.bbox[2] - self.bbox[0], self.bbox[3] - self.bbox[1]
        if spacing is None:
            spacing = max(0.5, math.sqrt(max(w * h, 1e-6) / max_samples))
        self.s = spacing
        self.nx, self.ny = max(1, int(math.ceil(w / spacing))), max(1, int(math.ceil(h / spacing)))
        self.site = self.fill(site_rings_m)

    def fill(self, rings):
        """Set of (i, j) cells whose centre is inside rings (even-odd scanline). Pure."""
        x0, y0, s = self.bbox[0], self.bbox[1], self.s
        rows = {}
        for ring in rings:
            n = len(ring)
            for k in range(n):
                xa, ya = ring[k]
                xb, yb = ring[(k + 1) % n]
                if ya == yb:
                    continue
                lo, hi = min(ya, yb), max(ya, yb)
                j0 = max(0, int(math.ceil((lo - y0) / s - 0.5)))
                j1 = min(self.ny - 1, int(math.floor((hi - y0) / s - 0.5)))
                for j in range(j0, j1 + 1):
                    yc = y0 + (j + 0.5) * s
                    if (ya > yc) != (yb > yc):
                        rows.setdefault(j, []).append(xa + (yc - ya) * (xb - xa) / (yb - ya))
        cells = set()
        for j, xs in rows.items():
            xs.sort()
            for a, b in zip(xs[0::2], xs[1::2]):
                i0 = max(0, int(math.ceil((a - x0) / s - 0.5)))
                i1 = min(self.nx - 1, int(math.floor((b - x0) / s - 0.5)))
                cells.update((i, j) for i in range(i0, i1 + 1))
        return cells


def classify_area(site_polys_m, layers, spacing=None):
    """Core, pure. layers: list of (rank:int, rings_list) where rings_list are feature polygons (each a list
    of rings, metres). Returns dict: samples, spacing, share[rank], touches[rank] (exact), worst (exact).
    Rank 0 = the background (very low / Flood Zone 1)."""
    site_rings = [r for p in site_polys_m for r in p]
    grid = Grid(site_rings, spacing)
    site_cells = grid.site
    sb = grid.bbox
    best = {}
    touches = {}
    for rank, polys in layers:
        for poly in polys:
            if not poly:
                continue
            if not bbox_overlap(rings_bbox(poly), sb):
                continue
            hit = grid.fill(poly) & site_cells
            for c in hit:
                if best.get(c, 0) < rank:
                    best[c] = rank
            if not touches.get(rank):
                if hit or rings_intersect(site_rings, poly):
                    touches[rank] = True
    total = len(site_cells)
    ranks = sorted({0} | {r for r, _ in layers})
    counts = {r: 0 for r in ranks}
    for c in site_cells:
        counts[best.get(c, 0)] += 1
    share = {r: (counts[r] / total if total else 0.0) for r in ranks}
    worst = max([r for r in ranks if r and touches.get(r)] or [0])
    return {"samples": total, "spacing_m": round(grid.s, 2), "share": share,
            "touches": {r: bool(touches.get(r)) for r in ranks if r}, "worst": worst}


def _pt_seg(px, py, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def polygon_distance(site_rings, feat_rings):
    """Shortest distance (metres) between two polygon areas; 0 if they overlap. Pure."""
    if rings_intersect(site_rings, feat_rings):
        return 0.0
    best = float("inf")
    for A, B in ((site_rings, feat_rings), (feat_rings, site_rings)):
        edges = [(r[i], r[(i + 1) % len(r)]) for r in B for i in range(len(r))]
        for r in A:
            for x, y in r:
                for a, b in edges:
                    d = _pt_seg(x, y, a, b)
                    if d < best:
                        best = d
    return best


def nearby_bands(site_polys_m, layers, buffer_m):
    """For each rank: shortest distance from the site to that band, if within buffer_m (else None). Pure."""
    site_rings = [r for p in site_polys_m for r in p]
    sb = rings_bbox(site_rings)
    zone = (sb[0] - buffer_m, sb[1] - buffer_m, sb[2] + buffer_m, sb[3] + buffer_m)
    out = {}
    for rank, polys in layers:
        best = None
        for poly in polys:
            if not poly or not bbox_overlap(rings_bbox(poly), zone):
                continue
            d = polygon_distance(site_rings, poly)
            if d <= buffer_m and (best is None or d < best):
                best = d
                if d == 0:
                    break
        out[rank] = None if best is None else round(best, 1)
    return out


def explode_feature_geometry(geom):
    """GeoJSON (Multi)Polygon -> list of polygons (list of rings of (x, y)). Pure."""
    if not geom:
        return []
    t, c = geom.get("type"), geom.get("coordinates") or []
    if t == "Polygon":
        c = [c]
    elif t != "MultiPolygon":
        return []
    out = []
    for p in c:
        rings = [[(pt[0], pt[1]) for pt in r] for r in p if len(r) >= 3]
        if rings:
            out.append(rings)
    return out


def parse_wkt_multipolygon(wkt):
    """Minimal WKT POLYGON / MULTIPOLYGON parser -> list of polygons (rings of (x, y)). Pure."""
    s = wkt.strip()
    body = s[s.index("("):]
    polys, depth, cur_poly, cur_ring, num = [], 0, None, None, ""
    is_multi = s.upper().startswith("MULTIPOLYGON")
    ring_depth = 3 if is_multi else 2
    for ch in body:
        if ch == "(":
            depth += 1
            if depth == ring_depth - 1:
                cur_poly = []
            if depth == ring_depth:
                cur_ring, num = [], ""
        elif ch == ")":
            if depth == ring_depth:
                if num.strip():
                    x, y = num.split()[:2]
                    cur_ring.append((float(x), float(y)))
                cur_poly.append(cur_ring)
                num = ""
            if depth == ring_depth - 1:
                polys.append(cur_poly)
            depth -= 1
        elif ch == "," and depth == ring_depth:
            x, y = num.split()[:2]
            cur_ring.append((float(x), float(y)))
            num = ""
        elif depth == ring_depth:
            num += ch
    return polys


def sw_band(value):
    v = (value or "").strip().lower().replace("_", " ")
    return SW_RANK.get(v)


def fz_rank(value):
    m = re.search(r"([123])", str(value or ""))
    return int(m.group(1)) if m else None


# ================================================================================================ network
def _get(url, params=None, timeout=90, tries=2):
    if requests is None:
        raise RuntimeError("python 'requests' is not installed")
    last = None
    for k in range(tries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=timeout)
            if r.status_code == 200:
                return r
            last = RuntimeError("HTTP %s from %s" % (r.status_code, r.url[:200]))
            if r.status_code in (400, 404):
                break
        except Exception as e:  # network error
            last = e
        time.sleep(1.5 * (k + 1))
    raise last


def _bbox_str(bbox):
    return ",".join("%.6f" % v if abs(v) < 1000 else "%.1f" % v for v in bbox)


def fetch_ogc(ds, bbox, crs):
    """All features of dataset ds intersecting bbox. Returns (features, query_url, complete)."""
    params = {"bbox": _bbox_str(bbox), "bbox-crs": OGC_CRS[crs], "crs": OGC_CRS[crs], "f": "json",
              "limit": PAGE_LIMIT, "properties": ds["field"]}
    r = _get(ds["ogc"], params)
    first_url = r.url
    feats, pages = [], 0
    while True:
        j = r.json()
        feats.extend(j.get("features", []))
        pages += 1
        nxt = [l["href"] for l in j.get("links", []) if l.get("rel") == "next"]
        if not nxt or not j.get("features"):
            return feats, first_url, True
        if pages >= MAX_PAGES:
            return feats, first_url, False
        r = _get(nxt[0])


def fetch_wfs(ds, bbox, crs):
    srs = "urn:ogc:def:crs:EPSG::27700" if crs == CRS_BNG else "urn:ogc:def:crs:OGC:1.3:CRS84"
    feats, start, url = [], 0, None
    while True:
        params = {"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": ds["wfs_type"],
                  "outputFormat": "application/json", "srsName": srs, "bbox": _bbox_str(bbox) + "," + srs,
                  "count": PAGE_LIMIT, "startIndex": start}
        r = _get(ds["wfs"], params)
        url = url or r.url
        got = r.json().get("features", [])
        feats.extend(got)
        if len(got) < PAGE_LIMIT:
            return feats, url, True
        start += PAGE_LIMIT
        if start >= PAGE_LIMIT * MAX_PAGES:
            return feats, url, False


def fetch_legacy_rofsw(bbox, crs):
    """Superseded 2024 RoFSW extents (EA ArcGIS Online). Returns (features as GeoJSON-like, url)."""
    sr = 27700 if crs == CRS_BNG else 4326
    feats, url = [], None
    for layer, band in LEGACY_ROFSW_LAYERS.items():
        offset = 0
        while True:
            params = {"geometry": _bbox_str(bbox), "geometryType": "esriGeometryEnvelope", "inSR": sr,
                      "spatialRel": "esriSpatialRelIntersects", "outFields": "OBJECTID", "returnGeometry": "true",
                      "outSR": sr, "f": "json", "resultOffset": offset, "resultRecordCount": 1000}
            r = _get("%s/%d/query" % (LEGACY_ROFSW, layer), params)
            url = url or r.url
            j = r.json()
            if "error" in j:
                raise RuntimeError("ArcGIS error: %s" % j["error"].get("message"))
            for f in j.get("features", []):
                rings = (f.get("geometry") or {}).get("rings") or []
                feats.append({"properties": {"risk_band": band},
                              "geometry": {"type": "Polygon", "coordinates": rings}})
            if not j.get("exceededTransferLimit"):
                break
            offset += 1000
    return feats, url


def fetch_planning_data_fz(site):
    """Older copy of Flood Zones 2/3 on planning.data.gov.uk (WGS84 only). Returns (features, url, entry_dates)."""
    ring = site["polygons"][0][0]
    if site["crs"] == CRS_BNG:
        ring = [tuple(reversed(bng_to_wgs84(e, n))) for e, n in ring]
    wkt = "POLYGON((" + ",".join("%.6f %.6f" % p for p in ring + [ring[0]]) + "))"
    feats, dates, url, offset = [], set(), None, 0
    while True:
        r = _get(PLANNING_DATA, {"dataset": "flood-risk-zone", "geometry": wkt, "geometry_relation": "intersects",
                                 "limit": 100, "offset": offset})
        url = url or r.url
        ents = r.json().get("entities", [])
        for e in ents:
            if not e.get("geometry"):
                continue
            polys = parse_wkt_multipolygon(e["geometry"])
            if site["crs"] == CRS_BNG:
                polys = [[[wgs84_to_bng(lat, lon) for lon, lat in r_] for r_ in p] for p in polys]
            feats.append({"properties": {"flood_zone": "FZ" + str(e.get("flood-risk-level", ""))},
                          "geometry": {"type": "MultiPolygon", "coordinates": polys}})
            dates.add(e.get("entry-date"))
        if len(ents) < 100:
            return feats, url, sorted(d for d in dates if d)
        offset += 100


def dataset_dates(ds):
    """Dataset publication / revision dates from the data.gov.uk catalogue (best effort)."""
    try:
        j = _get(CKAN, {"id": ds["ckan"]}, timeout=30, tries=1).json()["result"]
        for e in j.get("extras", []):
            if e.get("key") == "dataset-reference-date":
                return {d["type"]: d["value"] for d in json.loads(e["value"])}
    except Exception:
        pass
    return None


def postcode_point(pc):
    r = _get(POSTCODES + requests.utils.quote(pc.strip()), timeout=30)
    res = r.json().get("result") or {}
    if res.get("latitude") is None:
        raise ValueError("postcode not found: %s" % pc)
    return res["latitude"], res["longitude"], r.url


# ================================================================================================ assessment
def _site_geometry(site):
    polys = site["polygons"]
    b = rings_bbox([r for p in polys for r in p])
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    m = Metric(site["crs"], cx, cy)
    polys_m = [[m.ring(r) for r in p] for p in polys]
    area = sum(poly_area(p) for p in polys_m)
    if site["crs"] == CRS_BNG:
        lat, lon = bng_to_wgs84(cx, cy)
        cen = {"e": round(cx, 1), "n": round(cy, 1), "lat": round(lat, 6), "lon": round(lon, 6)}
    else:
        e, n = wgs84_to_bng(cy, cx)
        cen = {"lat": round(cy, 6), "lon": round(cx, 6), "e": round(e, 1), "n": round(n, 1)}
    return b, m, polys_m, area, cen


def _layers_from(features, field, ranker, metric):
    by_rank = {}
    unknown = set()
    for f in features:
        val = (f.get("properties") or {}).get(field)
        rank = ranker(val)
        if rank is None:
            unknown.add(str(val))
            continue
        polys = explode_feature_geometry(f.get("geometry"))
        by_rank.setdefault(rank, []).extend([[metric.ring(r) for r in p] for p in polys])
    return sorted(by_rank.items()), unknown


def _point_rank(layers, x, y):
    best = 0
    for rank, polys in layers:
        for p in polys:
            b = rings_bbox(p)
            if b[0] <= x <= b[2] and b[1] <= y <= b[3] and point_in_rings(x, y, p):
                best = max(best, rank)
    return best


def _pad(bbox, crs, metres=5.0):
    d = metres if crs == CRS_BNG else metres / 111000.0
    return (bbox[0] - d, bbox[1] - d, bbox[2] + d, bbox[3] + d)


def _fetch_chain(kind, site, bbox, attempts):
    """Try OGC, then WFS, then the flagged fallback. Returns (features, source dict) or raises with all reasons."""
    ds = DATASETS[kind]
    errors = []
    for how in ("ogc", "wfs", "fallback"):
        try:
            if how == "ogc":
                feats, url, complete = fetch_ogc(ds, bbox, site["crs"])
                src = {"dataset": ds["name"], "service": "OGC API Features", "url": url, "dataset_page": ds["page"]}
            elif how == "wfs":
                feats, url, complete = fetch_wfs(ds, bbox, site["crs"])
                src = {"dataset": ds["name"], "service": "WFS 2.0", "url": url, "dataset_page": ds["page"]}
            elif kind == "rofsw":
                feats, url = fetch_legacy_rofsw(bbox, site["crs"])
                complete = True
                src = {"dataset": "Environment Agency - Risk of Flooding from Surface Water extents (2024, "
                                  "SUPERSEDED by NaFRA2 Jan 2025)", "service": "ArcGIS FeatureServer", "url": url,
                       "fallback": True, "superseded": True}
            else:
                feats, url, dates = fetch_planning_data_fz(site)
                complete = True
                src = {"dataset": "planning.data.gov.uk flood-risk-zone (older copy of EA Flood Map for Planning)",
                       "service": "planning.data.gov.uk entity API", "url": url, "fallback": True,
                       "entry_dates": dates}
            src["retrieved"] = now_iso()
            src["complete"] = complete
            if how != "ogc":
                src["primary_errors"] = list(errors)
            attempts.append({"source": how, "ok": True})
            return feats, src
        except Exception as e:
            errors.append("%s: %s" % (how, e))
            attempts.append({"source": how, "ok": False, "error": str(e)[:300]})
    raise RuntimeError("; ".join(errors))


_COVERAGE = {}


def in_england_coverage(cen):
    """True if any EA surface water polygon lies within 1 km of the centre (cached). Errors count as True
    (cannot tell; the caller still has the empty primary result)."""
    key = (round(cen.get("e", 0), -2), round(cen.get("n", 0), -2))
    if key not in _COVERAGE:
        try:
            e, n = cen["e"], cen["n"]
            feats = fetch_ogc(DATASETS["rofsw"], (e - 1000, n - 1000, e + 1000, n + 1000), CRS_BNG)[0]
            _COVERAGE[key] = bool(feats)
        except Exception:
            return True
    return _COVERAGE[key]


def _assess(kind, site, geo, spacing=None, address_point=None, buffer_m=DEFAULT_BUFFER):
    bbox, metric, polys_m, area, cen = geo
    attempts = []
    field = DATASETS[kind]["field"]
    ranker = sw_band if kind == "rofsw" else fz_rank
    try:
        feats, src = _fetch_chain(kind, site, _pad(bbox, site["crs"], max(5.0, buffer_m + 2)), attempts)
    except Exception as e:
        return {"status": "unavailable", "reason": "all sources failed: %s" % e, "attempts": attempts,
                "manual_check": EA_SERVICE if kind == "rofsw" else FMFP_SERVICE}
    ds_dates = None if src.get("fallback") else dataset_dates(DATASETS[kind])
    if ds_dates:
        src["dataset_dates"] = ds_dates
    layers, unknown = _layers_from(feats, field, ranker, metric)
    res = classify_area(polys_m, layers, spacing)
    near = nearby_bands(polys_m, layers, buffer_m) if buffer_m > 0 else {}
    out = {"status": "ok", "source": src, "attempts": attempts, "features_read": len(feats),
           "sampling": {"samples": res["samples"], "spacing_m": res["spacing_m"],
                        "note": "Shares are sampled on a grid; 'worst' uses an exact polygon overlap test, so "
                                "slivers smaller than the grid still count."}}
    notes = []
    if unknown:
        notes.append("Ignored unrecognised %s values: %s" % (field, ", ".join(sorted(unknown))))
    if not src.get("complete", True):
        out["status"] = "partial"
        notes.append("Too many features: page cap reached, some polygons not read. Split the site.")
    if src.get("fallback"):
        out["status"] = "partial"
        notes.append("Primary EA service failed; fallback source used (older data). Confirm on %s"
                     % (EA_SERVICE if kind == "rofsw" else FMFP_SERVICE))
    if not feats:
        # Absence means very low / Zone 1 only inside England. Surface water polygons are dense everywhere in
        # England, so none within 1 km means the site is outside coverage (Wales, Scotland, sea) or misplaced.
        if not in_england_coverage(cen):
            return {"status": "not_found", "source": src, "attempts": attempts,
                    "reason": "No EA surface water polygons within 1 km of the site: it is probably outside England "
                              "(these EA datasets cover England only; Wales = NRW) or the location is wrong. "
                              "Not reported as %s." % ("very low" if kind == "rofsw" else "Flood Zone 1"),
                    "manual_check": EA_SERVICE if kind == "rofsw" else FMFP_SERVICE}
    if kind == "rofsw":
        out["worst_band"] = SW_NAMES[res["worst"]]
        out["shares"] = {SW_NAMES[r]: round(res["share"].get(r, 0.0), 4) for r in (3, 2, 1, 0)}
        out["touches"] = {SW_NAMES[r]: v for r, v in res["touches"].items()}
        out["meaning"] = {"high": "more than 3.3% chance each year", "medium": "between 1% and 3.3% each year",
                          "low": "between 0.1% and 1% each year", "very low": "less than 0.1% each year"}
        out["very_low_basis"] = "Land not covered by any High/Medium/Low polygon is Very Low (EA definition)."
        if buffer_m > 0:
            out["nearest_m"] = {SW_NAMES[r]: near.get(r) for r in (3, 2, 1)}
            out["nearby_buffer_m"] = buffer_m
            worse = [SW_NAMES[r] for r in (3, 2) if near.get(r) is not None and r > res["worst"]]
            if worse:
                notes.append("'%s' surface water lies %.1f m from the boundary (not on the site). The GOV.UK "
                             "long-term flood risk service may report the area round a property: say which."
                             % (worse[0], near[SW_RANK[worse[0]]]))
        if address_point is not None:
            out["address_point_band"] = SW_NAMES[_point_rank(layers, *metric.fwd(*address_point))]
        out["centre_point_band"] = SW_NAMES[_point_rank(layers, *metric.fwd((bbox[0] + bbox[2]) / 2,
                                                                               (bbox[1] + bbox[3]) / 2))]
        if out["worst_band"] in ("high", "medium") and out["centre_point_band"] != out["worst_band"]:
            notes.append("The centre point reads '%s' but part of the site is '%s': report the worst band."
                         % (out["centre_point_band"], out["worst_band"]))
    else:
        out["worst_zone"] = res["worst"] or 1
        out["worst_zone_name"] = FZ_NAMES[out["worst_zone"]]
        sh = {1: res["share"].get(0, 0.0)}
        for r, v in res["share"].items():
            if r:
                sh[r] = v
        out["shares"] = {FZ_NAMES[z]: round(sh.get(z, 0.0), 4) for z in (3, 2, 1)}
        out["touches"] = {FZ_NAMES[r]: v for r, v in res["touches"].items()}
        out["zone1_basis"] = "Land outside the Flood Zone 2 and 3 polygons is Flood Zone 1 (rivers and sea only)."
        if buffer_m > 0:
            out["nearest_m"] = {FZ_NAMES[r]: near.get(r) for r in (3, 2)}
            out["nearby_buffer_m"] = buffer_m
        if address_point is not None:
            out["address_point_zone"] = _point_rank(layers, *metric.fwd(*address_point)) or 1
    if notes:
        out["notes"] = notes
    return out


def check_site(site, spacing=None, address_point_latlng=None, do_sw=True, do_fz=True, buffer_m=None):
    """Main entry. site from site_from_* helpers. Returns a JSON-ready dict."""
    geo = _site_geometry(site)
    bbox, metric, polys_m, area, cen = geo
    ap = None
    if address_point_latlng:
        lat, lon = address_point_latlng
        ap = wgs84_to_bng(lat, lon) if site["crs"] == CRS_BNG else (lon, lat)
    out = {"tool": "agents.facts.surface_water", "run_at": now_iso(),
           "site": {"input_kind": site["input_kind"], "crs": site["crs"], "area_m2": round(area, 1),
                    "area_ha": round(area / 10000, 3), "bbox": [round(v, 6) for v in bbox], "centre": cen,
                    "notes": site["notes"]}}
    if site.get("approx_m"):
        out["site"]["position_uncertainty_m"] = site["approx_m"]
    if area <= 0:
        out.update(status="unavailable", reason="site polygon has no area")
        return out
    buffer_m = DEFAULT_BUFFER if buffer_m is None else float(buffer_m)
    if do_sw:
        out["surface_water"] = _assess("rofsw", site, geo, spacing, ap, buffer_m)
    if do_fz:
        out["flood_zone"] = _assess("fz", site, geo, spacing, ap, buffer_m)
    sts = [out[k]["status"] for k in ("surface_water", "flood_zone") if k in out]
    if all(s == "ok" for s in sts):
        out["status"] = "ok"
    elif any(s in ("ok", "partial") for s in sts):
        out["status"] = "partial"
    else:
        out["status"] = "not_found" if "not_found" in sts else "unavailable"
    out["summary"] = summary_line(out)
    return out


def summary_line(out):
    parts = []
    sw = out.get("surface_water") or {}
    if sw.get("status") in ("ok", "partial"):
        sh = sw.get("shares", {})
        parts.append("Surface water (whole site): worst %s; high %.1f%%, medium %.1f%%, low %.1f%%, very low %.1f%%"
                     % (sw["worst_band"].upper(), 100 * sh.get("high", 0), 100 * sh.get("medium", 0),
                        100 * sh.get("low", 0), 100 * sh.get("very low", 0)))
    elif sw:
        parts.append("Surface water: %s (%s)" % (sw.get("status"), sw.get("reason", "")[:120]))
    fz = out.get("flood_zone") or {}
    if fz.get("status") in ("ok", "partial"):
        parts.append("Rivers/sea: worst %s (%s)" % (fz["worst_zone_name"], ", ".join(
            "%s %.1f%%" % (k.replace("Flood Zone ", "FZ"), 100 * v) for k, v in fz["shares"].items())))
    elif fz:
        parts.append("Flood zone: %s (%s)" % (fz.get("status"), fz.get("reason", "")[:120]))
    return ". ".join(parts)


# ================================================================================================ CLI
def _pairs(s):
    out = []
    for chunk in re.split(r"[;\n]+", s.strip()):
        if chunk.strip():
            a, b = [float(v) for v in re.split(r"[,\s]+", chunk.strip())[:2]]
            out.append((a, b))
    return out


def _pair(s):
    return _pairs(s)[0]


def build_site(a):
    if a.geojson:
        txt = a.geojson
        if not txt.lstrip().startswith("{"):
            with open(txt, encoding="utf-8") as fh:
                txt = fh.read()
        return site_from_geojson(txt)
    if a.latlng:
        return site_from_latlng(_pairs(a.latlng))
    if a.en:
        return site_from_en(_pairs(a.en))
    if a.point:
        lat, lng = _pair(a.point)
        return site_from_point(lat, lng, a.radius)
    if a.point_en:
        e, n = _pair(a.point_en)
        return site_from_point(e=e, n=n, radius_m=a.radius)
    if a.bbox_en:
        v = [float(x) for x in a.bbox_en.split(",")]
        return site_from_title_plan_bbox(*v)
    if a.os_sheet:
        return site_from_os_sheet(a.os_sheet)
    if a.drawing:
        kw = {}
        if a.control:
            kw["control"] = [tuple(_pair(side) for side in c.split("=")) for c in a.control.split(";") if c.strip()]
        else:
            if not a.origin_en:
                raise ValueError("--drawing needs --control or --origin-en")
            kw.update(origin_en=_pair(a.origin_en), scale=a.scale, rotation_deg=a.rotation)
        return site_from_drawing(_pairs(a.drawing), **kw)
    if a.postcode:
        lat, lng, url = postcode_point(a.postcode)
        s = site_from_point(lat, lng, a.radius, kind="postcode centroid + radius")
        s["notes"].append("Postcode centroid from %s: position approximate (rural centroids can be far out). "
                          "Re-run with the title red line before relying on it." % url)
        s["approx_m"] = 100
        return s
    raise ValueError("give a site: --geojson, --latlng, --en, --point, --point-en, --bbox-en, --os-sheet, "
                     "--drawing or --postcode")


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m agents.facts.surface_water",
                                description="Worst EA surface water band and flood zone across a whole site.")
    g = p.add_argument_group("site (one of)")
    g.add_argument("--geojson", help="GeoJSON file or inline text (Polygon/MultiPolygon, WGS84 or BNG)")
    g.add_argument("--latlng", help="polygon 'lat,lng;lat,lng;...'")
    g.add_argument("--en", help="polygon in BNG 'E,N;E,N;...'")
    g.add_argument("--point", help="'lat,lng' with --radius")
    g.add_argument("--point-en", help="'E,N' with --radius")
    g.add_argument("--bbox-en", help="title plan bounding box 'minE,minN,maxE,maxN'")
    g.add_argument("--os-sheet", help="OS / title plan sheet, e.g. SD5329NE (coarse)")
    g.add_argument("--drawing", help="drawing coordinates 'x,y;x,y;...'")
    g.add_argument("--control", help="two control points 'x,y=E,N;x,y=E,N' for --drawing")
    g.add_argument("--origin-en", help="'E,N' of drawing origin for --drawing")
    g.add_argument("--scale", type=float, default=1.0, help="metres per drawing unit (default 1)")
    g.add_argument("--rotation", type=float, default=0.0, help="degrees anticlockwise, drawing x to grid east")
    g.add_argument("--postcode", help="postcode centroid + --radius (approximate, flagged)")
    p.add_argument("--radius", type=float, default=50.0, help="metres (default 50)")
    p.add_argument("--address-point", help="'lat,lng' to show the point-only reading too")
    p.add_argument("--spacing", type=float, help="sample spacing in metres (default auto)")
    p.add_argument("--buffer", type=float, default=DEFAULT_BUFFER,
                   help="metres round the site to report nearest bands (default 25; 0 = off)")
    p.add_argument("--no-flood-zone", action="store_true")
    p.add_argument("--no-surface-water", action="store_true")
    p.add_argument("--out", help="write JSON here as well as stdout")
    a = p.parse_args(argv)
    try:
        site = build_site(a)
        ap = _pair(a.address_point) if a.address_point else None
        out = check_site(site, a.spacing, ap, not a.no_surface_water, not a.no_flood_zone, a.buffer)
    except Exception as e:
        out = {"tool": "agents.facts.surface_water", "run_at": now_iso(), "status": "unavailable",
               "reason": "%s: %s" % (type(e).__name__, e)}
    txt = json.dumps(out, indent=2, ensure_ascii=False)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(txt)
    print(txt)
    return 0 if out.get("status") in ("ok", "partial") else (3 if out.get("status") == "not_found" else 2)


if __name__ == "__main__":
    sys.exit(main())

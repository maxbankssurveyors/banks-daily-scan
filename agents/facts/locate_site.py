"""
locate_site.py - find the actual site (point, and title polygon where one exists), not the postcode centroid.

Why: rural postcode centroids can sit 1 km+ from the land. Every location-based fact (flood zone, designations,
ALC, nearest road) is wrong if the point is wrong.

Order of evidence (stop at the best that works; every candidate is kept in the output):
  1. A point given by the surveyor (--en / --point)                                    high
  2. Easting/Northing pairs in documents (application forms, flood maps)               high
  3. OS grid references in documents (SD 12345 67890 etc.)                            high/medium by precision
  4. UPRN (from text or --uprn) looked up in a local OS Open UPRN CSV                  high
  5. RPA land parcel IDs in documents (SD1234 5678 = sheet + parcel centroid)          medium (holding, maybe not site)
  6. Address geocoded with OSM Nominatim, checked against the postcode                 medium/low
  7. Postcode centroid (postcodes.io)                                                  low, always flagged
Then: HMLR INSPIRE index polygon containing the chosen point (planning.data.gov.uk title-boundary, or a local
INSPIRE GML downloaded per council), and a distance check against the postcode centroid.

  python -m agents.facts.locate_site --postcode "ZZ9 9ZZ" --address "Example Farm, Exampletown"
  python -m agents.facts.locate_site --dir path/to/inputs --postcode "ZZ9 9ZZ"
  python -m agents.facts.locate_site --file plan.pdf --file form.pdf
  python -m agents.facts.locate_site --text "Grid reference SD 12345 67890"
  python -m agents.facts.locate_site --en 312345 467890          (or --point 53.80,-2.70)
  python -m agents.facts.locate_site --uprn 1000XXXXXXXX --uprn-csv osopenuprn_202611.csv   (CSV or the zip)
  python -m agents.facts.locate_site ... --inspire-gml Land_Registry_Cadastral_Parcels.gml --offline

Pure functions (no network): parse_ngr, ngr_to_en, rpa_parcel_to_en, find_*_in_text, bng_to_wgs84, wgs84_to_bng,
parse_wkt, point_in_rings, polygon_area_m2, choose. Network: postcodes.io, Nominatim, planning.data.gov.uk.
Never invents: a step that cannot run returns status 'unavailable' or 'not_found' with a reason.
Output is JSON. Every value carries source, dataset, url and the date retrieved.
"""
import argparse
import csv
import datetime as dt
import io
import json
import math
import re
import sys
import time
import zipfile
from pathlib import Path

POSTCODES_URL = "https://api.postcodes.io/postcodes/"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
TITLE_URL = "https://www.planning.data.gov.uk/entity.json"
ENTITY_URL = "https://www.planning.data.gov.uk/entity/"
OPEN_UPRN_URL = "https://www.ordnancesurvey.co.uk/products/os-open-uprn"
INSPIRE_URL = "https://use-land-property-data.service.gov.uk/datasets/inspire/download"
UA = {"User-Agent": "banks-facts-locate-site/1.0 (python-requests; free public data only)"}

DS_POSTCODE = "ONS Postcode Directory via postcodes.io (OGL)"
DS_NOMINATIM = "OpenStreetMap Nominatim (ODbL)"
DS_TITLE = "HM Land Registry INSPIRE Index Polygons via planning.data.gov.uk title-boundary (OGL)"
DS_TITLE_GML = "HM Land Registry INSPIRE Index Polygons, local GML download (OGL)"
DS_UPRN = "OS Open UPRN (Ordnance Survey, OGL), local CSV"
DS_DOC = "document supplied for the job"
DS_GIVEN = "point given by the user"

CONF_RANK = {"high": 3, "medium": 2, "low": 1}
# lower number = stronger method when confidence ties
METHOD_RANK = {"point_given": 0, "document_en": 1, "document_ngr": 2, "uprn": 3, "document_latlon": 4,
               "rpa_parcel": 5, "address_geocode": 6, "postcode_centroid": 7}
CLUSTER_M = 250.0          # candidates of one method within this distance agree
WARN_FROM_POSTCODE_M = 3000.0
DOWNGRADE_FROM_POSTCODE_M = 10000.0


def today():
    return dt.date.today().isoformat()


def _src(dataset, url=None, **extra):
    d = {"dataset": dataset, "url": url, "retrieved": today()}
    d.update({k: v for k, v in extra.items() if v is not None})
    return d


# ---------------------------------------------------------------------------------------------------------------
# British National Grid <-> WGS84 (Helmert, about 5 m accuracy; enough to pick a parcel, not to set out a boundary)
# ---------------------------------------------------------------------------------------------------------------
_AIRY = (6377563.396, 6356256.909)
_GRS80 = (6378137.0, 6356752.3141)
_F0, _LAT0, _LON0, _N0, _E0 = 0.9996012717, math.radians(49.0), math.radians(-2.0), -100000.0, 400000.0
_HELMERT = dict(tx=-446.448, ty=125.157, tz=-542.060, s=20.4894, rx=-0.1502, ry=-0.2470, rz=-0.8421)  # WGS84->OSGB36


def _meridional(b, n, lat):
    dl, sl = lat - _LAT0, lat + _LAT0
    return b * _F0 * ((1 + n + 1.25 * n * n + 1.25 * n ** 3) * dl
                      - (3 * n + 3 * n * n + 21 / 8 * n ** 3) * math.sin(dl) * math.cos(sl)
                      + (15 / 8 * n * n + 15 / 8 * n ** 3) * math.sin(2 * dl) * math.cos(2 * sl)
                      - 35 / 24 * n ** 3 * math.sin(3 * dl) * math.cos(3 * sl))


def _helmert(x, y, z, p, sign):
    tx, ty, tz = sign * p["tx"], sign * p["ty"], sign * p["tz"]
    s = sign * p["s"] / 1e6
    rx, ry, rz = (math.radians(sign * p[k] / 3600) for k in ("rx", "ry", "rz"))
    return (tx + x * (1 + s) - y * rz + z * ry,
            ty + x * rz + y * (1 + s) - z * rx,
            tz - x * ry + y * rx + z * (1 + s))


def _to_cart(lat, lon, ell):
    a, b = ell
    e2 = 1 - b * b / (a * a)
    nu = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
    return (nu * math.cos(lat) * math.cos(lon), nu * math.cos(lat) * math.sin(lon), (1 - e2) * nu * math.sin(lat))


def _from_cart(x, y, z, ell):
    a, b = ell
    e2 = 1 - b * b / (a * a)
    p = math.hypot(x, y)
    lat = math.atan2(z, p * (1 - e2))
    for _ in range(10):
        nu = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
        lat = math.atan2(z + e2 * nu * math.sin(lat), p)
    return lat, math.atan2(y, x)


def bng_to_wgs84(e, n):
    """OSGB36 easting/northing (EPSG:27700) -> (lat, lon) WGS84 degrees."""
    a, b = _AIRY
    e2 = 1 - b * b / (a * a)
    nn = (a - b) / (a + b)
    lat, m = _LAT0, 0.0
    while True:
        lat = (n - _N0 - m) / (a * _F0) + lat
        m = _meridional(b, nn, lat)
        if abs(n - _N0 - m) < 1e-5:
            break
    sl, cl, tl = math.sin(lat), math.cos(lat), math.tan(lat)
    nu = a * _F0 / math.sqrt(1 - e2 * sl * sl)
    rho = a * _F0 * (1 - e2) / (1 - e2 * sl * sl) ** 1.5
    eta2 = nu / rho - 1
    vii = tl / (2 * rho * nu)
    viii = tl / (24 * rho * nu ** 3) * (5 + 3 * tl ** 2 + eta2 - 9 * tl ** 2 * eta2)
    ix = tl / (720 * rho * nu ** 5) * (61 + 90 * tl ** 2 + 45 * tl ** 4)
    x_ = 1 / (cl * nu)
    xi = 1 / (cl * 6 * nu ** 3) * (nu / rho + 2 * tl ** 2)
    xii = 1 / (cl * 120 * nu ** 5) * (5 + 28 * tl ** 2 + 24 * tl ** 4)
    xiia = 1 / (cl * 5040 * nu ** 7) * (61 + 662 * tl ** 2 + 1320 * tl ** 4 + 720 * tl ** 6)
    de = e - _E0
    lat_o = lat - vii * de ** 2 + viii * de ** 4 - ix * de ** 6
    lon_o = _LON0 + x_ * de - xi * de ** 3 + xii * de ** 5 - xiia * de ** 7
    x, y, z = _helmert(*_to_cart(lat_o, lon_o, _AIRY), _HELMERT, -1)
    lat_w, lon_w = _from_cart(x, y, z, _GRS80)
    return round(math.degrees(lat_w), 6), round(math.degrees(lon_w), 6)


def wgs84_to_bng(lat, lon):
    """WGS84 degrees -> (easting, northing) OSGB36 metres, rounded to 1 m."""
    x, y, z = _helmert(*_to_cart(math.radians(lat), math.radians(lon), _GRS80), _HELMERT, 1)
    lat, lon = _from_cart(x, y, z, _AIRY)
    a, b = _AIRY
    e2 = 1 - b * b / (a * a)
    nn = (a - b) / (a + b)
    sl, cl, tl = math.sin(lat), math.cos(lat), math.tan(lat)
    nu = a * _F0 / math.sqrt(1 - e2 * sl * sl)
    rho = a * _F0 * (1 - e2) / (1 - e2 * sl * sl) ** 1.5
    eta2 = nu / rho - 1
    m = _meridional(b, nn, lat)
    i = m + _N0
    ii = nu / 2 * sl * cl
    iii = nu / 24 * sl * cl ** 3 * (5 - tl ** 2 + 9 * eta2)
    iiia = nu / 720 * sl * cl ** 5 * (61 - 58 * tl ** 2 + tl ** 4)
    iv = nu * cl
    v = nu / 6 * cl ** 3 * (nu / rho - tl ** 2)
    vi = nu / 120 * cl ** 5 * (5 - 18 * tl ** 2 + tl ** 4 + 14 * eta2 - 58 * tl ** 2 * eta2)
    dl = lon - _LON0
    n = i + ii * dl ** 2 + iii * dl ** 4 + iiia * dl ** 6
    e = _E0 + iv * dl + v * dl ** 3 + vi * dl ** 5
    return round(e), round(n)


def distance_m(lat1, lon1, lat2, lon2):
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


# ---------------------------------------------------------------------------------------------------------------
# Grid references, RPA parcel IDs, E/N pairs, lat/lon, UPRNs in text
# ---------------------------------------------------------------------------------------------------------------
def square_offset(letters):
    """'SD' -> (300000, 400000); None if not a GB 100 km square."""
    letters = letters.upper()
    if len(letters) != 2 or "I" in letters or not letters.isalpha():
        return None
    l1, l2 = ord(letters[0]) - 65, ord(letters[1]) - 65
    l1 -= l1 > 7
    l2 -= l2 > 7
    e = ((l1 - 2) % 5) * 5 + (l2 % 5)
    n = (19 - (l1 // 5) * 5) - (l2 // 5)
    if not (0 <= e <= 6 and 0 <= n <= 12):
        return None
    return e * 100000, n * 100000


def ngr_to_en(letters, e_digits, n_digits):
    """('SD','12345','67890') -> (312345, 467890, precision_m). Returns None if invalid."""
    off = square_offset(letters)
    if off is None or len(e_digits) != len(n_digits) or not 1 <= len(e_digits) <= 5:
        return None
    k = len(e_digits)
    prec = 10 ** (5 - k)
    e = off[0] + int(e_digits) * prec
    n = off[1] + int(n_digits) * prec
    # a grid ref names the SW corner of its square; use the centre so the error is at most half the square
    if prec > 1:
        e, n = e + prec // 2, n + prec // 2
    return e, n, prec


def parse_ngr(s):
    """Parse one grid reference string ('SD 12345 67890', 'SD1234567890', 'SD 123 678'). -> (e, n, prec) or None."""
    m = re.fullmatch(r"\s*([A-Za-z]{2})\s*(\d+)\s*(\d*)\s*", s or "")
    if not m:
        return None
    letters, a, b = m.groups()
    if not b:
        if len(a) % 2:
            return None
        a, b = a[:len(a) // 2], a[len(a) // 2:]
    return ngr_to_en(letters, a, b)


def rpa_parcel_to_en(letters, sheet, parcel):
    """RPA land parcel ID: OS 1 km sheet (e.g. SD1234) + 4-digit parcel number = parcel centroid to 10 m within it.
    'SD','1234','5678' -> E 312565, N 434785 (NOT the grid ref SD 1234 5678, which is 22 km away)."""
    off = square_offset(letters)
    if off is None or len(sheet) != 4 or len(parcel) != 4 or not (sheet + parcel).isdigit():
        return None
    e = off[0] + int(sheet[:2]) * 1000 + int(parcel[:2]) * 10 + 5
    n = off[1] + int(sheet[2:]) * 1000 + int(parcel[2:]) * 10 + 5
    return e, n, 10


_NGR_RE = re.compile(r"(?<![A-Za-z0-9])([HNOST][A-HJ-Z])(\s?)(\d{2,5})(\s?)(\d{2,5})(?![0-9])|"
                     r"(?<![A-Za-z0-9])([HNOST][A-HJ-Z])\s?(\d{4}|\d{6}|\d{8}|\d{10})(?![0-9 ]\d)")
_NGR_CONTEXT = re.compile(r"grid\s*ref|ngr|\bos\s*ref|national\s+grid|centred\s+on|site\s+location", re.I)
_RPA_CONTEXT = re.compile(r"parcel|\brle\b|\bsfi\b|land\s*cover|\bsbi\b|rural\s+payments|field\s*(no|number|id)|"
                          r"capital\s+grant|countryside\s+stewardship|\bcs\b|sheet", re.I)
_NEARBY_RE = re.compile(r"\d+(?:\.\d+)?\s?k?m\s+(?:N|S|E|W|NE|NW|SE|SW|NNE|ENE|ESE|SSE|SSW|WSW|WNW|NNW)\b|"
                        r"\b(?:HER|MLA\d*|MME\d*|NHLE|listed\s+building)\b")
_EN_RE = re.compile(
    r"East(?:ing)?s?\s*(?:\(x\))?\s*[:=\-]?\s*(\d{5,6}(?:\.\d+)?)\s*(?:m\b)?[\s,;/]{0,6}(?:[A-Za-z()\s]{0,25}?)"
    r"North(?:ing)?s?\s*(?:\(y\))?\s*[:=\-]?\s*(\d{5,7}(?:\.\d+)?)", re.I)
_EN_SHORT_RE = re.compile(r"(?<![A-Za-z0-9])E\s*[:=]?\s*(\d{6}(?:\.\d+)?)\s*[,;/]?\s*N\s*[:=]?\s*(\d{6,7}(?:\.\d+)?)(?!\d)")
_EN_PAIR_RE = re.compile(r"(?<![\d.])(\d{6})\s*[/,]\s*(\d{6,7})(?![\d.])")
_EN_PAIR_CONTEXT = re.compile(r"easting|northing|\be\s*/\s*n\b|x\s*/\s*y|location|grid|coordinates?", re.I)
_LATLON_RE = re.compile(r"(?<![\d.])(4[9]|5[0-9]|60)\.(\d{4,})\s*[,;/ ]\s*(-?[0-9])\.(\d{4,})(?![\d.])")
_UPRN_RE = re.compile(r"\bUPRN\s*(?:no\.?|number)?\s*[:#]?\s*(\d{6,12})\b", re.I)
_POSTCODE_RE = re.compile(r"\b([A-Z]{1,2}\d[A-Z\d]?)\s*(\d[A-Z]{2})\b", re.I)


def _in_gb(e, n):
    return 0 <= e <= 700000 and 0 <= n <= 1300000


def _ctx(text, start, end, before=120, after=40):
    return text[max(0, start - before):min(len(text), end + after)]


def _snip(text, start, end):
    return re.sub(r"\s+", " ", text[max(0, start - 50):end + 30]).strip()


def find_grid_refs(text):
    """All OS grid refs and RPA parcel IDs in text -> list of dicts (kind 'ngr' or 'rpa_parcel')."""
    out = []
    has_parcel_word = bool(re.search(r"parcel", text or "", re.I))
    for m in _NGR_RE.finditer(text or ""):
        if m.group(1):
            letters, sp1, a, sp2, b = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)
            if not sp2:                     # "SD1234567890" or "SD123678" matched as two groups -> split evenly
                digits = a + b
                if len(digits) % 2:
                    continue
                a, b = digits[:len(digits) // 2], digits[len(digits) // 2:]
                sp1_spaced, compact = bool(sp1), True
            else:
                sp1_spaced, compact = bool(sp1), False
        else:
            letters, digits = m.group(6), m.group(7)
            a, b = digits[:len(digits) // 2], digits[len(digits) // 2:]
            sp1_spaced, compact = bool(re.match(r"[A-Z]{2}\s", m.group(0))), True
        if len(a) != len(b):
            continue
        ctx = _ctx(text, m.start(), m.end())
        labelled = bool(_NGR_CONTEXT.search(ctx))
        rpa_ctx = bool(_RPA_CONTEXT.search(ctx)) or has_parcel_word
        # RPA style: no space after the letters, 4 + 4 digits ("SD1234 5678", "SD12345678"). Grid refs are
        # normally written "SD 1234 5678". Unlabelled compact 4+4 is read as a parcel ID (farm documents are
        # full of them: RLE1, SFI and CS agreements, capital item tables).
        if len(a) == 4 and not sp1_spaced and not labelled:
            r = rpa_parcel_to_en(letters, a, b)
            if r:
                item = {"kind": "rpa_parcel", "raw": m.group(0).strip(), "easting": r[0], "northing": r[1],
                        "precision_m": r[2], "labelled": False, "context": _snip(text, m.start(), m.end())}
                if not rpa_ctx:
                    g = ngr_to_en(letters, a, b)
                    item["ambiguous"] = (f"read as an RPA parcel ID; if it is a grid reference the point is "
                                         f"E {g[0]} N {g[1]}") if g else None
                out.append(item)
            continue
        if len(a) < 3 and not labelled:     # 4-figure refs are 1 km squares; keep only when clearly labelled
            continue
        r = ngr_to_en(letters, a, b)
        if not r or not _in_gb(r[0], r[1]):
            continue
        item = {"kind": "ngr", "raw": m.group(0).strip(), "easting": r[0], "northing": r[1], "precision_m": r[2],
                "labelled": labelled, "context": _snip(text, m.start(), m.end())}
        # heritage / ecology tables list features "0.57km SW ... SJ 593 931": a nearby feature, not the site
        if _NEARBY_RE.search(_ctx(text, m.start(), m.end(), 60, 0)):
            item["nearby_feature"] = True
            item["labelled"] = False
        out.append(item)
    return out


def find_en_pairs(text):
    """Easting/Northing pairs: 'Easting (x) 312345 Northing (y) 467890', 'E: 312345 N: 467890', '312345/467890'."""
    out, seen = [], set()
    text = text or ""
    for rx, labelled in ((_EN_RE, True), (_EN_SHORT_RE, True), (_EN_PAIR_RE, False)):
        for m in rx.finditer(text):
            e, n = float(m.group(1)), float(m.group(2))
            if not _in_gb(e, n) or e < 1000 or n < 1000:
                continue
            if not labelled and not _EN_PAIR_CONTEXT.search(_ctx(text, m.start(), m.end(), 80, 80)):
                continue
            key = (round(e), round(n))
            if key in seen:
                continue
            seen.add(key)
            out.append({"kind": "en", "raw": m.group(0).strip(), "easting": round(e), "northing": round(n),
                        "precision_m": 1, "labelled": labelled, "context": _snip(text, m.start(), m.end())})
    return out


def find_latlon(text):
    out = []
    for m in _LATLON_RE.finditer(text or ""):
        lat = float(m.group(1) + "." + m.group(2))
        lon = float(m.group(3) + "." + m.group(4))
        if 49 <= lat <= 61 and -9 <= lon <= 2.5:
            out.append({"kind": "latlon", "raw": m.group(0), "lat": lat, "lon": lon,
                        "context": _snip(text, m.start(), m.end())})
    return out


def find_uprns(text):
    return sorted({m.group(1) for m in _UPRN_RE.finditer(text or "")})


def find_postcode(text):
    m = _POSTCODE_RE.search(text or "")
    return (m.group(1) + " " + m.group(2)).upper() if m else None


# ---------------------------------------------------------------------------------------------------------------
# Reading documents
# ---------------------------------------------------------------------------------------------------------------
TEXT_EXT = {".txt", ".md", ".eml", ".csv", ".json", ".html", ".htm"}
DOC_EXT = TEXT_EXT | {".pdf", ".docx"}


_TEXT_CACHE = {}


def read_text(path):
    """-> (pages: list[str], error or None). Pages for PDFs, one page for anything else. Cached per run."""
    key = str(path)
    if key not in _TEXT_CACHE:
        _TEXT_CACHE[key] = _read_text(path)
    return _TEXT_CACHE[key]


def _read_text(path):
    p = Path(path)
    ext = p.suffix.lower()
    try:
        if ext == ".pdf":
            try:
                import pymupdf as fitz        # noqa: F401
            except ImportError:
                try:
                    import fitz               # noqa: F401
                except ImportError:
                    fitz = None
            if fitz is not None:
                try:
                    fitz.TOOLS.mupdf_display_errors(False)
                except Exception:
                    pass
                with fitz.open(str(p)) as doc:
                    return [pg.get_text() for pg in doc], None
            from pypdf import PdfReader
            return [pg.extract_text() or "" for pg in PdfReader(str(p)).pages], None
        if ext == ".docx":
            import docx
            d = docx.Document(str(p))
            parts = [para.text for para in d.paragraphs]
            for t in d.tables:
                for row in t.rows:
                    parts.append(" | ".join(c.text for c in row.cells))
            return ["\n".join(parts)], None
        if ext in TEXT_EXT:
            return [p.read_text(encoding="utf-8", errors="ignore")], None
        return [], f"unsupported file type {ext}"
    except Exception as ex:                    # corrupt file, locked file, cloud placeholder not synced
        return [], f"could not read: {type(ex).__name__}: {ex}"


def candidates_from_text(text, source):
    """Turn one text into location candidates. source: dict describing where the text came from."""
    cands = []
    for g in find_en_pairs(text):
        lat, lon = bng_to_wgs84(g["easting"], g["northing"])
        cands.append(_cand("document_en", lat, lon, g["easting"], g["northing"], 1,
                           "high" if g["labelled"] else "medium", g, source))
    for g in find_grid_refs(text):
        lat, lon = bng_to_wgs84(g["easting"], g["northing"])
        if g["kind"] == "rpa_parcel":
            cands.append(_cand("rpa_parcel", lat, lon, g["easting"], g["northing"], 10, "medium", g, source))
        else:
            conf = "high" if g["precision_m"] <= 10 else ("medium" if g["precision_m"] <= 100 else "low")
            if g.get("nearby_feature"):
                conf = "low"
            cands.append(_cand("document_ngr", lat, lon, g["easting"], g["northing"], g["precision_m"], conf, g,
                               source))
    for g in find_latlon(text):
        e, n = wgs84_to_bng(g["lat"], g["lon"])
        cands.append(_cand("document_latlon", g["lat"], g["lon"], e, n, 10, "medium", g, source))
    return cands


def _cand(method, lat, lon, e, n, prec, conf, found, source):
    c = {"method": method, "lat": lat, "lon": lon, "easting": e, "northing": n, "precision_m": prec,
         "confidence": conf, "source": dict(source)}
    for k in ("raw", "context", "ambiguous", "nearby_feature", "road_only"):
        if found and found.get(k):
            c[k] = found[k]
    return c


def candidates_from_files(paths):
    cands, read, errors = [], [], []
    for path in paths:
        pages, err = read_text(path)
        if err:
            errors.append({"step": "read_document", "status": "unavailable", "file": str(path), "reason": err})
            continue
        read.append(str(path))
        mtime = dt.datetime.fromtimestamp(Path(path).stat().st_mtime).date().isoformat()
        for i, page in enumerate(pages, 1):
            src = _src(DS_DOC, None, file=str(path), page=i if len(pages) > 1 else None, file_modified=mtime)
            cands.extend(candidates_from_text(page, src))
    return cands, read, errors


def files_in_dir(d):
    return sorted(p for p in Path(d).rglob("*") if p.is_file() and p.suffix.lower() in DOC_EXT)


# ---------------------------------------------------------------------------------------------------------------
# Polygons (WKT from planning.data, GML from the HMLR per-council download)
# ---------------------------------------------------------------------------------------------------------------
def _ring(s):
    pts = []
    for pair in s.split(","):
        xy = pair.split()
        if len(xy) >= 2:
            pts.append((float(xy[0]), float(xy[1])))
    return pts


def parse_wkt(wkt):
    """POLYGON / MULTIPOLYGON WKT -> list of polygons, each a list of rings [(x, y), ...] (first ring = outer)."""
    if not wkt:
        return []
    w = wkt.strip()
    up = w.upper()
    body = w[w.index("(") :].strip()
    if up.startswith("MULTIPOLYGON"):
        body = body[1:-1].strip()               # drop the outer ( )
        polys = re.split(r"\)\s*\)\s*,\s*\(\s*\(", body)
    elif up.startswith("POLYGON"):
        polys = [body]
    else:
        return []
    out = []
    for p in polys:
        p = p.strip().strip("()")
        rings = re.split(r"\)\s*,\s*\(", p)
        out.append([_ring(r.strip("() ")) for r in rings if r.strip("() ")])
    return out


def point_in_rings(x, y, polys):
    """Even-odd test over every ring of every polygon (holes handled)."""
    inside = False
    for poly in polys:
        for ring in poly:
            n = len(ring)
            j = n - 1
            for i in range(n):
                xi, yi = ring[i]
                xj, yj = ring[j]
                if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                    inside = not inside
                j = i
    return inside


def _shoelace(ring):
    return abs(sum(ring[i][0] * ring[i - 1][1] - ring[i - 1][0] * ring[i][1] for i in range(len(ring)))) / 2


def polygon_area_m2(polys, crs="EPSG:4326"):
    """Area in m2. WGS84 rings are projected to BNG first (Helmert; fine for area to about 0.1 %)."""
    total = 0.0
    for poly in polys:
        for k, ring in enumerate(poly):
            r = [wgs84_to_bng(y, x) for x, y in ring] if crs == "EPSG:4326" else ring
            a = _shoelace(r)
            total += a if k == 0 else -a
    return round(total, 1)


def title_polygon_online(lat, lon, http=None):
    """HMLR INSPIRE polygon(s) containing the point, via planning.data.gov.uk. -> (list of polygons, error)."""
    http = http or _session()
    params = {"dataset": "title-boundary", "longitude": f"{lon:.6f}", "latitude": f"{lat:.6f}", "limit": 10}
    data, err = _get_json(http, TITLE_URL, params, timeout=60)
    if err:
        return [], {"step": "inspire_polygon", "status": "unavailable", "reason": err, "url": TITLE_URL}
    ents = data.get("entities") or []
    if not ents:
        return [], {"step": "inspire_polygon", "status": "not_found",
                    "reason": "no INSPIRE polygon contains this point (unregistered land, road, river, or edge)",
                    "url": _url(TITLE_URL, params)}
    out = []
    for e in ents:
        polys = parse_wkt(e.get("geometry"))
        if not polys:
            continue
        out.append({
            "inspire_id": e.get("reference"), "wkt": e.get("geometry"), "crs": "EPSG:4326",
            "area_m2": polygon_area_m2(polys, "EPSG:4326"), "contains_point": point_in_rings(lon, lat, polys),
            "start_date": e.get("start-date") or None, "end_date": e.get("end-date") or None,
            "source": _src(DS_TITLE, ENTITY_URL + str(e.get("entity")), query=_url(TITLE_URL, params),
                           entry_date=e.get("entry-date")),
        })
    return out, None


def title_polygon_gml(path, e, n):
    """Search a local HMLR INSPIRE GML (EPSG:27700) for polygons containing (e, n). -> (list, error)."""
    import xml.etree.ElementTree as ET
    p = Path(path)
    if not p.exists():
        return [], {"step": "inspire_gml", "status": "unavailable", "reason": f"file not found: {path}"}
    out = []
    try:
        for _, el in ET.iterparse(str(p), events=("end",)):
            if not el.tag.endswith("PREDEFINED"):
                continue
            iid = None
            rings = []
            for sub in el.iter():
                t = sub.tag.rsplit("}", 1)[-1]
                if t == "INSPIREID" and sub.text:
                    iid = sub.text.strip()
                elif t == "posList" and sub.text:
                    v = [float(x) for x in sub.text.split()]
                    rings.append(list(zip(v[0::2], v[1::2])))
            el.clear()
            if not rings:
                continue
            xs = [x for x, _ in rings[0]]
            ys = [y for _, y in rings[0]]
            if not (min(xs) <= e <= max(xs) and min(ys) <= n <= max(ys)):
                continue
            polys = [rings]
            if point_in_rings(e, n, polys):
                wkt = "POLYGON (" + ", ".join("(" + ", ".join(f"{x:.2f} {y:.2f}" for x, y in r) + ")"
                                              for r in rings) + ")"
                mtime = dt.datetime.fromtimestamp(p.stat().st_mtime).date().isoformat()
                out.append({"inspire_id": iid, "wkt": wkt, "crs": "EPSG:27700",
                            "area_m2": polygon_area_m2(polys, "EPSG:27700"), "contains_point": True,
                            "source": _src(DS_TITLE_GML, INSPIRE_URL, file=str(p), file_modified=mtime)})
    except ET.ParseError as ex:
        return out, {"step": "inspire_gml", "status": "unavailable", "reason": f"GML parse error: {ex}"}
    if not out:
        return [], {"step": "inspire_gml", "status": "not_found", "reason": "no polygon in the GML contains the point"}
    return out, None


# ---------------------------------------------------------------------------------------------------------------
# UPRN (OS Open UPRN, local CSV or the zip; columns UPRN,X_COORDINATE,Y_COORDINATE,LATITUDE,LONGITUDE)
# ---------------------------------------------------------------------------------------------------------------
def uprn_lookup(uprns, csv_path):
    """-> ({uprn: candidate}, error). Streams the file once; ~600 MB for GB, so give it a regional extract if you can."""
    want = {str(u) for u in uprns}
    if not csv_path:
        return {}, {"step": "uprn", "status": "unavailable",
                    "reason": "no OS Open UPRN file given (--uprn-csv); it is a free ~600 MB download, not fetched "
                              "automatically", "url": OPEN_UPRN_URL}
    p = Path(csv_path)
    if not p.exists():
        return {}, {"step": "uprn", "status": "unavailable", "reason": f"file not found: {csv_path}"}
    found = {}
    try:
        if p.suffix.lower() == ".zip":
            z = zipfile.ZipFile(str(p))
            name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
            fh = io.TextIOWrapper(z.open(name), encoding="utf-8", newline="")
        else:
            fh = open(p, encoding="utf-8", newline="")
        with fh:
            rd = csv.reader(fh)
            head = [h.strip().upper() for h in next(rd)]
            iu, ix, iy = head.index("UPRN"), head.index("X_COORDINATE"), head.index("Y_COORDINATE")
            ilat = head.index("LATITUDE") if "LATITUDE" in head else None
            ilon = head.index("LONGITUDE") if "LONGITUDE" in head else None
            for row in rd:
                if row and row[iu] in want:
                    e, n = float(row[ix]), float(row[iy])
                    if ilat is not None and ilon is not None:
                        lat, lon = float(row[ilat]), float(row[ilon])
                    else:
                        lat, lon = bng_to_wgs84(e, n)
                    found[row[iu]] = _cand("uprn", lat, lon, round(e), round(n), 1, "high", {"raw": row[iu]},
                                           _src(DS_UPRN, OPEN_UPRN_URL, file=str(p), uprn=row[iu]))
                    if len(found) == len(want):
                        break
    except (StopIteration, ValueError, KeyError, OSError, zipfile.BadZipFile) as ex:
        return found, {"step": "uprn", "status": "unavailable", "reason": f"could not read UPRN file: {ex}"}
    missing = want - set(found)
    if missing:
        return found, {"step": "uprn", "status": "not_found", "reason": f"UPRN not in file: {sorted(missing)}"}
    return found, None


# ---------------------------------------------------------------------------------------------------------------
# Network helpers: postcodes.io, Nominatim
# ---------------------------------------------------------------------------------------------------------------
def _session():
    import requests
    s = requests.Session()
    s.headers.update(UA)
    return s


def _url(base, params):
    from urllib.parse import urlencode
    return base + ("?" + urlencode(params) if params else "")


def _get_json(http, url, params=None, timeout=30, tries=2):
    last = None
    for i in range(tries):
        try:
            r = http.get(url, params=params, timeout=timeout, headers=UA)
            if r.status_code == 404:
                return None, "404 not found"
            if r.status_code >= 500 or r.status_code == 429:
                last = f"HTTP {r.status_code}"
                time.sleep(1.5 * (i + 1))
                continue
            if r.status_code != 200:
                return None, f"HTTP {r.status_code}"
            return r.json(), None
        except Exception as ex:          # offline, DNS, timeout, bad JSON
            last = f"{type(ex).__name__}: {ex}"
            time.sleep(1.0)
    return None, last


def postcode_centroid(postcode, http=None):
    """-> (candidate with admin areas, error)."""
    pc = re.sub(r"\s+", "", postcode or "").upper()
    if not re.fullmatch(r"[A-Z]{1,2}\d[A-Z\d]?\d[A-Z]{2}", pc):
        return None, {"step": "postcode", "status": "not_found", "reason": f"not a valid postcode: {postcode!r}"}
    url = POSTCODES_URL + pc
    data, err = _get_json(http or _session(), url)
    if err == "404 not found":
        # terminated postcodes still have a centroid
        data, err2 = _get_json(http or _session(), "https://api.postcodes.io/terminated_postcodes/" + pc)
        if data and data.get("result"):
            r = data["result"]
            c = _cand("postcode_centroid", r["latitude"], r["longitude"], *wgs84_to_bng(r["latitude"], r["longitude"]),
                      100, "low", None, _src(DS_POSTCODE + " (terminated postcode)",
                                             "https://api.postcodes.io/terminated_postcodes/" + pc))
            c["admin"] = {"terminated": True}
            return c, None
        return None, {"step": "postcode", "status": "not_found", "reason": f"postcode not found: {postcode}", "url": url}
    if err:
        return None, {"step": "postcode", "status": "unavailable", "reason": err, "url": url}
    r = (data or {}).get("result") or {}
    if r.get("latitude") is None:
        return None, {"step": "postcode", "status": "not_found", "reason": "postcode has no centroid", "url": url}
    c = _cand("postcode_centroid", r["latitude"], r["longitude"], r.get("eastings"), r.get("northings"), 100, "low",
              None, _src(DS_POSTCODE, url))
    c["admin"] = {k: r.get(k) for k in ("postcode", "admin_district", "admin_ward", "parish", "admin_county", "region")}
    return c, None


_last_nominatim = [0.0]
_PRECISE_TYPES = {"building", "house", "farm", "isolated_dwelling", "farmyard", "residential", "detached", "barn",
                  "semidetached_house", "terrace", "bungalow", "hamlet", "locality"}
_ROAD_TYPES = {"road", "tertiary", "secondary", "primary", "unclassified", "residential_road", "service", "track",
               "trunk", "motorway"}


_STREET_RE = re.compile(r"\b(lane|road|street|avenue|drive|close|way|row|brow|hill|green|terrace|crescent|"
                        r"place|gardens|grove|court|walk|square|mews|fold|gate|bank|side)\b", re.I)


def address_variants(address, postcode=None):
    """'House, Lane, Village, Town, PC' -> queries from most to least specific (postcode removed: OSM rarely has it).
    Pure."""
    parts = [p.strip() for p in re.split(r"[,\n]", address or "") if p.strip()]
    parts = [p for p in parts if not _POSTCODE_RE.fullmatch(p.upper())]
    parts = [_POSTCODE_RE.sub("", p).strip() for p in parts]
    parts = [p for p in parts if p]
    out = []
    for k in range(len(parts), 0, -1):          # drop trailing parts (town, county) one at a time
        out.append(", ".join(parts[:k]))
    if len(parts) >= 3:                         # house name + village, without the lane
        out.append(f"{parts[0]}, {parts[2]}")
    if len(parts) >= 2:                         # the lane + village, for a road-level fallback
        out.append(", ".join(parts[1:3]))
    seen, uniq = set(), []
    for q in out:
        if q.lower() not in seen:
            seen.add(q.lower())
            uniq.append(q)
    return uniq


def _viewbox(lat, lon, km=WARN_FROM_POSTCODE_M / 1000):
    dlat = km / 111.0
    dlon = km / (111.0 * math.cos(math.radians(lat)))
    return f"{lon - dlon:.5f},{lat + dlat:.5f},{lon + dlon:.5f},{lat - dlat:.5f}"


def _is_precise(r):
    return bool({r.get("addresstype"), r.get("type"), r.get("category")} & _PRECISE_TYPES) and \
        r.get("category") not in ("highway",)


def _words(s):
    return [w for w in re.findall(r"[a-z]+", (s or "").lower()) if len(w) > 1]


def osm_match_ok(r, first_part):
    """Is the OSM result really the named property? Pure. first_part: 'Example Farm' or '12 Sample Lane'.
    Every word must appear in the OSM name/address; a leading house number must equal OSM's house number."""
    disp = (r.get("display_name") or "").lower()
    m = re.match(r"\s*(\d+[a-z]?)\s+(.*)", (first_part or "").lower())
    if m:
        hn = ((r.get("address") or {}).get("house_number") or "").lower()
        return hn == m.group(1) and all(w in disp for w in _words(m.group(2)))
    return all(w in disp for w in _words(first_part))


def geocode_address(address, postcode=None, near=None, http=None, max_queries=5):
    """OSM Nominatim (1 req/s), tried from the full address down to shorter forms. near: (lat, lon) of the postcode
    centroid; when given, the search is bounded to a box round it. A building / farm / house match is medium (low if
    far from the postcode); a road-only match is returned flagged road_only and is never chosen over the centroid.
    -> (candidate or None, error or None)."""
    http = http or _session()
    tried, road = [], None
    variants = address_variants(address, postcode)
    parts = variants[0].split(", ") if variants else []
    first = parts[0] if parts else ""
    street = next((re.sub(r"^\s*\d+[a-zA-Z]?\s+", "", p) for p in parts if _STREET_RE.search(p)), None)
    for q in variants[:max_queries]:
        params = {"q": q, "format": "jsonv2", "limit": 5, "countrycodes": "gb", "addressdetails": 1}
        if near:
            params.update(viewbox=_viewbox(*near), bounded=1)
        wait = 1.1 - (time.time() - _last_nominatim[0])
        if wait > 0:
            time.sleep(wait)
        data, err = _get_json(http, NOMINATIM_URL, params)
        _last_nominatim[0] = time.time()
        url = _url(NOMINATIM_URL, params)
        tried.append(url)
        if err:
            return None, {"step": "address_geocode", "status": "unavailable", "reason": err, "url": url}
        for r in data or []:
            lat, lon = float(r["lat"]), float(r["lon"])
            d = distance_m(lat, lon, *near) if near else None
            if d is not None and d > WARN_FROM_POSTCODE_M:
                continue
            e, n = wgs84_to_bng(lat, lon)
            src = _src(DS_NOMINATIM, url, osm=f"{r.get('osm_type')}/{r.get('osm_id')}", query=q,
                       matched=r.get("display_name"), osm_class=f"{r.get('category')}/{r.get('type')}")
            if _is_precise(r) and osm_match_ok(r, first):
                conf = "medium" if (d is None or d < 1500) else "low"
                return _cand("address_geocode", lat, lon, e, n, 50, conf, {"raw": r.get("display_name")}, src), None
            is_road = r.get("category") == "highway" or r.get("addresstype") in _ROAD_TYPES
            if road is None and is_road and street and _words(r.get("name")) == _words(street):
                road = _cand("address_geocode", lat, lon, e, n, 500, "low", {"raw": r.get("display_name")}, src)
                road["road_only"] = True
    if road:
        return road, {"step": "address_geocode", "status": "not_found",
                      "reason": "OSM has the road but not the property; road point kept as a candidate only",
                      "queries": tried}
    return None, {"step": "address_geocode", "status": "not_found",
                  "reason": "no OSM building, farm or house match for the address"
                  + (f" within {WARN_FROM_POSTCODE_M / 1000:.0f} km of the postcode" if near else ""),
                  "queries": tried}


# ---------------------------------------------------------------------------------------------------------------
# Choosing the point
# ---------------------------------------------------------------------------------------------------------------
def _cluster(cands):
    """Group candidates that lie within CLUSTER_M of each other (greedy). -> list of groups, largest first."""
    groups = []
    for c in cands:
        for g in groups:
            if distance_m(c["lat"], c["lon"], g[0]["lat"], g[0]["lon"]) <= CLUSTER_M:
                g.append(c)
                break
        else:
            groups.append([c])
    return sorted(groups, key=len, reverse=True)


def choose(cands, centroid=None):
    """Pick the best candidate. -> (chosen or None, warnings). Pure."""
    warnings = []
    pool = [c for c in cands if c["method"] != "postcode_centroid" and not c.get("nearby_feature")
            and not c.get("road_only")]
    if not pool:
        if centroid:
            warnings.append("only the postcode centroid is known: the site may be 1 km or more away; "
                            "ask for a grid reference or marked plan")
            return dict(centroid), warnings
        return None, warnings
    if centroid:
        for c in pool:
            c["distance_from_postcode_m"] = round(distance_m(c["lat"], c["lon"], centroid["lat"], centroid["lon"]))
    key = lambda c: (-CONF_RANK[c["confidence"]], METHOD_RANK[c["method"]])     # noqa: E731
    best_key = min(key(c) for c in pool)
    tier = [c for c in pool if key(c) == best_key]
    groups = _cluster(tier)
    if len(groups) > 1:
        if centroid and len(groups[0]) == len(groups[1]):
            groups.sort(key=lambda g: (-len(g), g[0].get("distance_from_postcode_m", 0)))
        warnings.append(f"{len(groups)} different {tier[0]['method']} locations found (more than {CLUSTER_M:.0f} m "
                        f"apart); chose the one mentioned most{' / nearest the postcode' if centroid else ''}. "
                        "Check it is the site, not other land.")
    chosen = dict(groups[0][0])
    chosen["supporting"] = len(groups[0])
    if chosen["method"] == "rpa_parcel":
        warnings.append("point is an RPA land parcel centroid: it shows the holding, not necessarily the site")
    if chosen.get("ambiguous"):
        warnings.append(chosen["ambiguous"])
    d = chosen.get("distance_from_postcode_m")
    if d is not None and d > WARN_FROM_POSTCODE_M:
        warnings.append(f"chosen point is {d / 1000:.1f} km from the postcode centroid: confirm the document "
                        "refers to this site")
        if d > DOWNGRADE_FROM_POSTCODE_M and chosen["confidence"] == "high":
            chosen["confidence"] = "medium"
    return chosen, warnings


# ---------------------------------------------------------------------------------------------------------------
# Main entry
# ---------------------------------------------------------------------------------------------------------------
def locate(address=None, postcode=None, files=(), texts=(), uprns=(), en=None, point=None, uprn_csv=None,
           inspire_gml=None, offline=False, polygon=True, http=None):
    """Locate a site. Returns a JSON-ready dict (see module docstring)."""
    res = {"status": "not_found", "method": None, "confidence": None, "point": None, "polygon": None,
           "other_polygons": [], "candidates": [], "warnings": [], "errors": [], "documents_read": [],
           "run_date": today(),
           "inputs": {"address": address, "postcode": postcode, "files": len(files), "texts": len(texts),
                      "uprns": list(uprns), "en": en, "point": point}}
    http = None if offline else (http or _session())
    cands = []

    if en:
        e, n = float(en[0]), float(en[1])
        lat, lon = bng_to_wgs84(e, n)
        cands.append(_cand("point_given", lat, lon, round(e), round(n), 1, "high", None, _src(DS_GIVEN)))
    if point:
        lat, lon = float(point[0]), float(point[1])
        cands.append(_cand("point_given", lat, lon, *wgs84_to_bng(lat, lon), 1, "high", None, _src(DS_GIVEN)))

    fc, read, ferr = candidates_from_files(files)
    cands += fc
    res["documents_read"] = read
    res["errors"] += ferr
    all_text = []
    for i, t in enumerate(texts):
        cands += candidates_from_text(t, _src("text supplied", None, text_index=i))
        all_text.append(t)
    for f in read:
        pages, _ = read_text(f)
        all_text.extend(pages)

    if not postcode and address:
        postcode = find_postcode(address)
    uprns = set(uprns) | set(find_uprns("\n".join(all_text)))
    if uprns:
        found, err = uprn_lookup(uprns, uprn_csv)
        cands += list(found.values())
        if err:
            res["errors"].append(err)

    centroid = None
    if postcode:
        if offline:
            res["errors"].append({"step": "postcode", "status": "unavailable", "reason": "offline"})
        else:
            centroid, err = postcode_centroid(postcode, http)
            if err:
                res["errors"].append(err)
            else:
                cands.append(centroid)
                res["admin"] = {"value": centroid.get("admin"), "source": centroid["source"]}

    strong = [c for c in cands if c["method"] in ("point_given", "document_en", "document_ngr", "uprn")
              and c["confidence"] == "high"]
    if address and not strong:
        if offline:
            res["errors"].append({"step": "address_geocode", "status": "unavailable", "reason": "offline"})
        else:
            near = (centroid["lat"], centroid["lon"]) if centroid else None
            g, err = geocode_address(address, postcode, near, http)
            if g:
                cands.append(g)
            if err:
                res["errors"].append(err)

    res["candidates"] = cands
    chosen, warns = choose(cands, centroid)
    res["warnings"] += warns
    if not chosen:
        res["status"] = "not_found" if (files or texts or address or postcode or uprns) else "unavailable"
        res["errors"].append({"step": "choose", "status": res["status"],
                              "reason": "no location evidence found" if res["status"] == "not_found"
                              else "no inputs given"})
        return res

    res["status"] = "found"
    res["method"] = chosen["method"]
    res["confidence"] = chosen["confidence"]
    res["point"] = {k: chosen.get(k) for k in ("lat", "lon", "easting", "northing", "precision_m", "raw", "context",
                                              "supporting", "distance_from_postcode_m", "source")
                    if chosen.get(k) is not None}
    res["point"]["crs"] = "lat/lon WGS84 (EPSG:4326); easting/northing OSGB36 (EPSG:27700)"

    if polygon:
        polys, perr = [], None
        if inspire_gml:
            polys, perr = title_polygon_gml(inspire_gml, chosen["easting"], chosen["northing"])
            if perr:
                res["errors"].append(perr)
        if not polys and not offline:
            polys, perr = title_polygon_online(chosen["lat"], chosen["lon"], http)
            if perr:
                res["errors"].append(perr)
        polys = sorted(polys, key=lambda p: (not p["contains_point"], p["area_m2"]))
        if polys:
            res["polygon"] = polys[0]
            res["other_polygons"] = [{k: p[k] for k in ("inspire_id", "area_m2", "contains_point", "source")}
                                     for p in polys[1:]]
            if chosen["method"] == "postcode_centroid":
                res["warnings"].append("polygon is the title under the postcode centroid: it may not be the site")
        if chosen["precision_m"] >= 100:
            res["warnings"].append(f"point precision is {chosen['precision_m']} m: the polygon may be a neighbour's")
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m agents.facts.locate_site", description=__doc__.split("\n\n")[1])
    ap.add_argument("--address")
    ap.add_argument("--postcode")
    ap.add_argument("--file", action="append", default=[], help="PDF, DOCX, TXT, MD, EML (repeatable)")
    ap.add_argument("--dir", action="append", default=[], help="read every document in this folder (recursive)")
    ap.add_argument("--text", action="append", default=[])
    ap.add_argument("--uprn", action="append", default=[])
    ap.add_argument("--uprn-csv", help="OS Open UPRN CSV or zip (free download)")
    ap.add_argument("--inspire-gml", help="HMLR INSPIRE GML for the council (free download)")
    ap.add_argument("--en", nargs=2, type=float, metavar=("EASTING", "NORTHING"))
    ap.add_argument("--point", help="lat,lon")
    ap.add_argument("--offline", action="store_true", help="no network calls")
    ap.add_argument("--no-polygon", action="store_true")
    ap.add_argument("--brief", action="store_true", help="omit candidates and polygon WKT")
    ap.add_argument("--out", help="write JSON here as well as stdout")
    a = ap.parse_args(argv)
    files = list(a.file)
    for d in a.dir:
        files += [str(p) for p in files_in_dir(d)]
    point = None
    if a.point:
        try:
            point = [float(x) for x in a.point.split(",")]
            assert len(point) == 2
        except (ValueError, AssertionError):
            ap.error("--point must be lat,lon")
    res = locate(a.address, a.postcode, files, a.text, a.uprn, a.en, point, a.uprn_csv, a.inspire_gml,
                 a.offline, not a.no_polygon)
    if a.brief:
        res.pop("candidates", None)
        if res.get("polygon"):
            res["polygon"] = {k: v for k, v in res["polygon"].items() if k != "wkt"}
    s = json.dumps(res, indent=2, ensure_ascii=False)
    if a.out:
        Path(a.out).write_text(s, encoding="utf-8")
    try:
        sys.stdout.write(s + "\n")
    except UnicodeEncodeError:
        sys.stdout.buffer.write((s + "\n").encode("utf-8"))
    return 0 if res["status"] == "found" else 2


if __name__ == "__main__":
    sys.exit(main())

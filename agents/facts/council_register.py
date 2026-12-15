"""
council_register.py - planning history from council registers (Idox Public Access for most of Lancashire, Blackpool
and Craven; published weekly lists for Preston and Ribble Valley, which do not run Idox).

What it does
  search(council, query, cutoff=None)    simple search by address, postcode, keyword or reference; lists applications with
                                         ref, proposal, status, decision, decision date, received and validated dates
  application(council, ref|keyval)       one application: summary, application type, documents list
  decision_notice(council, ...)          finds the decision notice in the documents, downloads it, extracts numbered
                                         conditions (or refusal reasons) and flags conditions that restrict PD rights
  which_council(postcode)                postcodes.io (free) -> council key
  flags(app)                             permission in principle, certificate of lawfulness, prior approval, Class Q,
                                         refused, withdrawn, approved

Rules
  - Free sources only. Read-only GET/POST of the public search form; no login, no sign-up, never bypasses a CAPTCHA or bot
    check (returns status 'unavailable' with the reason instead).
  - Never invents: anything not found is status 'not_found' or 'unavailable' with a reason and the fallback to use.
  - Every value is a fact: {"value": ..., "source": <url or dataset>, "retrieved": <UTC ISO time>}.
  - Cutoff (blind tests): applications received on or after the cutoff are dropped; decisions and documents dated on or
    after the cutoff are hidden ("decided after cutoff").

CLI (run from the emailsync folder)
  python -m agents.facts.council_register councils [--probe]
  python -m agents.facts.council_register which "ZZ9 9ZZ"
  python -m agents.facts.council_register search wyre "ZZ9 9ZZ" [--cutoff 2025-01-06] [--details 25] [--conditions]
  python -m agents.facts.council_register app lancaster --ref YY/NNNNN/FUL [--conditions] [--save-dir DIR]
  python -m agents.facts.council_register fallback --postcode "ZZ9 9ZZ" [--cutoff 2025-01-06]
  python -m agents.facts.council_register search ribble_valley "ZZ9 9ZZ" [--weeks 26] [--radius 150] [--en E N]
  python -m agents.facts.council_register search preston "Testfarm Nowhere Lane" [--weeks 12]
  add --out FILE to write the JSON to a file (put client material only under output/blindtests/).
"""
from __future__ import annotations

import argparse
import datetime as dt
import html as htmllib
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse, parse_qs

try:
    import requests
except ImportError:  # pure functions still work without requests
    requests = None

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/120.0 Safari/537.36")
TIMEOUT = 30
PAUSE = 1.0          # seconds between requests to one council (be polite; Lancaster rate-limits at ~0.4 s)

# ---------------------------------------------------------------------------------------------------------------------
# Councils. "idox" = Idox Public Access (online-applications). Tested state is recorded in council_register.md.
# ---------------------------------------------------------------------------------------------------------------------
COUNCILS = {
    "wyre": {"name": "Wyre Council", "system": "idox",
             "base": "https://publicaccess.wyre.gov.uk/online-applications/"},
    "fylde": {"name": "Fylde Borough Council", "system": "idox",
              "base": "https://pa.fylde.gov.uk/online-applications/",
              "fallback": ["https://new.fylde.gov.uk/resident/planning/"]},
    "preston": {"name": "Preston City Council", "system": "preston_weekly",
                "search_url": "https://selfservice.preston.gov.uk/service/planning/search.aspx",
                "weekly_url": "https://www.preston.gov.uk/article/1036/Weekly-lists",
                "note": "Own ASP.NET system with an image CAPTCHA on search and on every application page. Only the "
                        "published weekly lists (about 12 weeks, received applications, no decisions) are readable.",
                "fallback": ["https://www.preston.gov.uk/weekly-lists",
                             "search by hand at selfservice.preston.gov.uk (CAPTCHA: a person must do it)"]},
    "ribble_valley": {"name": "Ribble Valley Borough Council", "system": "rv_lists",
                      "search_url": "https://webportal.ribblevalley.gov.uk/planningApplication/search",
                      "lists": {"registered": "https://www.ribblevalley.gov.uk/downloads/download/235/"
                                              "weekly-lists-of-planning-applications-registered",
                                "decided": "https://www.ribblevalley.gov.uk/downloads/download/249/"
                                           "weekly-lists-of-planning-decisions"},
                      "note": "Own web portal (unreachable from the tool: connect timeout). Weekly PDF lists of "
                              "registered and decided applications from July 2024 are read instead; each has a grid "
                              "reference, so sites are matched by distance.",
                      "fallback": ["https://www.ribblevalley.gov.uk/planning-applications/"
                                   "planning-applications-registered-decided-week",
                                   "https://www.ribblevalley.gov.uk/planning-applications/planning-history"]},
    "lancaster": {"name": "Lancaster City Council", "system": "idox",
                  "base": "https://planning.lancaster.gov.uk/online-applications/"},
    "chorley": {"name": "Chorley Council", "system": "idox",
                "base": "https://planning.chorleysouthribble.gov.uk/online-applications/",
                "note": "Shared Chorley/South Ribble register: results cover both councils.",
                "fallback": ["https://chorley.gov.uk/planninghistory"]},
    "south_ribble": {"name": "South Ribble Borough Council", "system": "idox",
                     "base": "https://planning.chorleysouthribble.gov.uk/online-applications/",
                     "note": "Shared Chorley/South Ribble register: results cover both councils.",
                     "fallback": ["https://southribble.gov.uk/planninghistory"]},
    "west_lancashire": {"name": "West Lancashire Borough Council", "system": "idox",
                        "base": "https://pa.westlancs.gov.uk/online-applications/"},
    "blackburn": {"name": "Blackburn with Darwen Borough Council", "system": "idox",
                  "base": "https://planning.blackburn.gov.uk/online-applications/",
                  "search_url": "https://online.blackburn.gov.uk/planning/index.html",
                  "fallback": ["https://www.blackburn.gov.uk/planning/planning-applications/search-planning-application"]},
    "blackpool": {"name": "Blackpool Council", "system": "idox",
                  "base": "https://idoxpa.blackpool.gov.uk/online-applications/"},
    "craven": {"name": "North Yorkshire Council (Craven area)", "system": "idox",
               "base": "https://publicaccess.northyorks.gov.uk/online-applications/",
               "note": "North Yorkshire register covers former Craven district; Craven refs now start CRA (e.g. CRAZA..)."},
}
ALIASES = {"ribble": "ribble_valley", "ribblevalley": "ribble_valley", "southribble": "south_ribble",
           "westlancs": "west_lancashire", "west_lancs": "west_lancashire", "blackburn_with_darwen": "blackburn",
           "north_yorkshire": "craven", "northyorks": "craven"}
# postcodes.io admin_district -> council key
DISTRICTS = {"Wyre": "wyre", "Fylde": "fylde", "Preston": "preston", "Ribble Valley": "ribble_valley",
             "Lancaster": "lancaster", "Chorley": "chorley", "South Ribble": "south_ribble",
             "West Lancashire": "west_lancashire", "Blackburn with Darwen": "blackburn",
             "North Yorkshire": "craven", "Craven": "craven", "Blackpool": "blackpool"}

GENERIC_FALLBACK = [
    "Idox weekly/monthly lists on the council portal (search.do?action=weeklyList) when the simple search is too broad",
    "council planning pages (weekly lists of received / decided applications)",
    "planning.data.gov.uk dataset 'planning-application' (held 0 records when last checked; use for constraints only)",
    "ask the council planning department (planning history search) or the client for old decision notices",
]


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def fact(value, source, retrieved):
    return {"value": value, "source": source, "retrieved": retrieved}


def council_key(name: str) -> str | None:
    k = re.sub(r"[^a-z]+", "_", (name or "").lower()).strip("_")
    k = ALIASES.get(k, k)
    if k in COUNCILS:
        return k
    for key, c in COUNCILS.items():
        if k and k.replace("_", " ") in c["name"].lower():
            return key
    return None


def unavailable(reason, detail="", council=None, source=None, extra=None):
    out = {"status": "unavailable", "reason": reason, "detail": detail, "retrieved": now_iso()}
    if source: out["source"] = source
    if council:
        c = COUNCILS.get(council, {})
        out["council"] = council
        out["fallback"] = c.get("fallback", []) + GENERIC_FALLBACK
    if extra: out.update(extra)
    return out


# ---------------------------------------------------------------------------------------------------------------------
# Pure parsers (no network). All take HTML text and the page URL.
# ---------------------------------------------------------------------------------------------------------------------
def _text(fragment: str) -> str:
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", fragment or "")
    t = re.sub(r"(?i)<br\s*/?>", "\n", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = htmllib.unescape(t).replace("\xa0", " ")
    return re.sub(r"[ \t\r\f\v]+", " ", t).strip()


def parse_idox_date(s: str | None) -> str | None:
    """'Mon 24 Apr 2017' / '24 Apr 2017' / '24/04/2017' -> '2017-04-24'. None if not a date."""
    if not s: return None
    s = re.sub(r"\s+", " ", s.strip())
    s = re.sub(r"^(Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*\.?,? ", "", s, flags=re.I)
    for f in ("%d %b %Y", "%d %B %Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return dt.datetime.strptime(s, f).date().isoformat()
        except ValueError:
            pass
    return None


def page_problem(html: str, status_code: int = 200) -> str | None:
    """Reason code if the page is not a usable register page; None if fine."""
    h = html or ""
    low = h.lower()
    if "awswaf" in low or "verify that you're not a robot" in low or "verify that you&rsquo;re not a robot" in low:
        return "bot_check"
    if re.search(r'class="g-recaptcha"|data-sitekey=|recaptcha.*(failed|invalid|required)', h, re.I) \
            and "searchresult" not in low and "simpleDetailsTable" not in h:
        return "captcha"
    if "site maintenance" in low or "performing some maintenance" in low:
        return "maintenance"
    if status_code >= 500 or "server unavailable" in low:
        return "server_unavailable"
    if status_code == 404:
        return "not_found_page"
    if status_code >= 400:
        return f"http_{status_code}"
    return None


def search_message(html: str) -> str | None:
    """'too_many_results' | 'no_results' | None."""
    low = _text(html).lower()
    if "too many results" in low:
        return "too_many_results"
    if "no results found" in low or "no applications found" in low or "did not return any results" in low:
        return "no_results"
    return None


def parse_total(html: str) -> int | None:
    m = re.search(r"Showing\s*\d+\s*-\s*\d+\s*</strong>\s*of\s*(\d+)", html or "", re.I) \
        or re.search(r"Showing\s*\d+\s*-\s*\d+\s*of\s*(\d+)", _text(html or ""), re.I)
    return int(m.group(1)) if m else None


def keyval_from_url(url: str) -> str | None:
    q = parse_qs(urlparse(htmllib.unescape(url or "")).query)
    return (q.get("keyVal") or [None])[0]


def keyval_from_html(html: str) -> str | None:
    m = re.search(r"keyVal=([A-Za-z0-9_]+)", html or "")
    return m.group(1) if m else None


def parse_search_results(html: str, page_url: str) -> list[dict]:
    """Result cards from an Idox results page (old '|' skin and new badge skin). Plain values, no sources."""
    out = []
    for li in re.findall(r'(?is)<li class="searchresult[^"]*">(.*?)</li>', html or ""):
        a = re.search(r'(?is)<a href="([^"]*applicationDetails\.do[^"]*)"[^>]*>(.*?)</a>', li)
        if not a:
            continue
        url = urljoin(page_url, htmllib.unescape(a.group(1)))
        addr = re.search(r'(?is)<p class="address">(.*?)</p>', li)
        meta = _text((re.search(r'(?is)<p class="metaInfo">(.*?)</p>', li) or [None, ""])[1]) if \
            re.search(r'(?is)<p class="metaInfo">(.*?)</p>', li) else ""
        def grab(label):
            m = re.search(label + r"\s*:\s*(.*?)\s*(?:[|·]|$)", meta, re.I)
            return m.group(1).strip() if m else None
        status = grab("Status")
        badge = re.search(r'(?is)<div class="badge-status">.*?<div class="value">(.*?)</div>', li)
        if not status and badge:
            status = _text(badge.group(1))
        out.append({
            "ref": grab(r"Ref\.?\s*No"),
            "proposal": _text(a.group(2)),
            "address": _text(addr.group(1)) if addr else None,
            "received": parse_idox_date(grab("Received")),
            "validated": parse_idox_date(grab("Validated")),
            "status": status,
            "keyval": keyval_from_url(url),
            "url": url,
        })
    return out


def parse_table(html: str, table_id: str | None = None) -> dict:
    """<th>label</th><td>value</td> rows -> {label: value}. 'Not Available' -> None."""
    src = html or ""
    if table_id:
        m = re.search(r'(?is)<table[^>]*id="%s"[^>]*>(.*?)</table>' % re.escape(table_id), src)
        src = m.group(1) if m else ""
    rows = {}
    for th, td in re.findall(r"(?is)<th[^>]*>(.*?)</th>\s*<td[^>]*>(.*?)</td>", src):
        k, v = _text(th), _text(td)
        rows[k] = None if v.lower() in ("", "not available", "n/a") else v
    return rows


SUMMARY_MAP = {"Reference": "ref", "Alternative Reference": "alt_ref", "Application Received": "received",
               "Application Received Date": "received", "Application Validated": "validated",
               "Application Validated Date": "validated", "Address": "address", "Proposal": "proposal",
               "Status": "status", "Decision": "decision", "Decision Issued Date": "decision_date",
               "Decision Made Date": "decision_made", "Appeal Status": "appeal_status",
               "Appeal Decision": "appeal_decision", "Application Type": "application_type",
               "Case Officer": "case_officer", "Parish": "parish", "Ward": "ward"}
DATE_KEYS = {"received", "validated", "decision_date", "decision_made"}


def parse_summary(html: str) -> dict:
    """Summary tab (simpleDetailsTable) or details/dates tabs -> normalised dict of plain values."""
    rows = parse_table(html, "simpleDetailsTable") or parse_table(html, "applicationDetails") or parse_table(html)
    out = {}
    for label, val in rows.items():
        key = SUMMARY_MAP.get(label)
        if not key:
            continue
        out[key] = parse_idox_date(val) if key in DATE_KEYS else val
    return out


def parse_documents(html: str, page_url: str) -> dict:
    """Documents tab -> {"documents": [...], "external": url|None}. Each doc: date, type, description, url."""
    docs = []
    table = re.search(r'(?is)<table[^>]*id="Documents"[^>]*>(.*?)</table>', html or "")
    body = table.group(1) if table else ""
    for tr in re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", body):
        tds = re.findall(r"(?is)<td[^>]*>(.*?)</td>|<td\s*/>", tr)
        cells = re.findall(r"(?is)<td[^>]*/>|<td[^>]*>.*?</td>", tr)
        link = re.search(r'(?is)<a href="([^"]*(?:/files/|ViewDocument|document)[^"]*)"', tr)
        if not cells or not link:
            continue
        vals = [_text(c) for c in cells]
        date = next((parse_idox_date(v) for v in vals if parse_idox_date(v)), None)
        rest = [v for v in vals if v and not parse_idox_date(v) and v.lower() != "select this document"]
        docs.append({"date": date, "type": rest[0] if rest else None,
                     "description": rest[-1] if len(rest) > 1 else (rest[0] if rest else None),
                     "url": urljoin(page_url, htmllib.unescape(link.group(1)))})
    ext = None
    if not docs:
        m = re.search(r'(?is)<a[^>]*href="([^"]+)"[^>]*>[^<]*(view associated documents|documents)[^<]*</a>', html or "")
        if m and "applicationDetails.do" not in m.group(1):
            ext = urljoin(page_url, htmllib.unescape(m.group(1)))
    return {"documents": docs, "external": ext}


DN_RE = re.compile(r"decision\s*(notice|letter|document)|notice of decision|approval notice|refusal notice|"
                   r"permission notice|grant of (planning )?permission|prior approval (decision|notice)|"
                   r"^decision$|certificate of lawful", re.I)
NOT_DN_RE = re.compile(r"report|consult|comment|draft|appeal statement|objection|representation", re.I)


def pick_decision_notices(docs: list[dict]) -> list[dict]:
    """Decision notices first (type or description match), newest first."""
    hits = []
    for d in docs:
        parts = [x.strip() for x in (d.get("type"), d.get("description")) if x]
        label = " ".join(parts)
        if any(DN_RE.search(x) for x in parts) and not NOT_DN_RE.search(label):
            hits.append(d)
    return sorted(hits, key=lambda d: d.get("date") or "", reverse=True)


# --- conditions ------------------------------------------------------------------------------------------------------
COND_START = re.compile(r"(?i)(subject to (compliance with )?(the |these )?(following )?conditions?|"
                        r"conditions? (stated|set out|listed|specified) below|the following conditions?|"
                        r"conditions? and reasons?|^\s*conditions?\s*(\(s\))?\s*:?\s*$|schedule of conditions)")
NOTES_START = re.compile(r"(?i)^\s*notes?\s*(\(s\))?\s*:?\s*$")
REASONS_BLOCK = re.compile(r"(?i)^\s*(the )?reasons? for (the )?(above |these |imposing (the )?(above )?)?conditions?")
REFUSAL_START = re.compile(r"(?i)(for the following reasons?(\(s\))?|reasons?(\(s\))? for (the )?refusal|"
                           r"refuse[sd]? .{0,60}reasons?(\(s\))?)")
SECTION_END = re.compile(r"(?i)^\s*(informatives?\b|note[s]?\s*(to (the )?applicant)?\s*:?\s*$|notes? to applicant|"
                         r"important notes?|signed\b|dated?\s*:|your attention is drawn|positive and proactive|"
                         r"statement (of|under) article|head of planning|chief planning|planning manager|"
                         r"notes?\s*:|attention is drawn)")
ITEM = re.compile(r"^\s*(?:condition\s*(?:no\.?)?\s*)?\(?(\d{1,2})\s*[.):\-]?(?:\s+(.*)|\s*$)", re.I)
PD_RISK = re.compile(r"(?i)(permitted development|development order|notwithstanding the provisions|use classes order|class\s+q\b|schedule\s*2|"
                     r"part\s*3\b|part\s*6\b|no (further )?(alterations?|extensions?|(out)?buildings?)\b[^.]{0,60}?\b(erected|constructed|carried out|built|added|placed)\b|"
                     r"(used|use) (solely |only )?for (the purposes of )?agricultur|agricultural (purposes|use) only|"
                     r"removed? (when|if) no longer (required|needed)|occupancy|holiday|tied|personal permission)")


NOISE = re.compile(r"(?i)^(page \d+( of \d+)?|\d+ of \d+|-\s*\d+\s*-)$")


def _numbered(lines: list[str]) -> list[dict]:
    items, cur, want = [], None, 1
    for ln in lines:
        m = ITEM.match(ln)
        if m and int(m.group(1)) == want:
            if cur: items.append(cur)
            cur = {"number": want, "lines": [m.group(2) or ""]}
            want += 1
        elif cur is not None:
            cur["lines"].append(ln)
    if cur: items.append(cur)
    out = []
    for it in items:
        body = re.sub(r"\s+", " ", " ".join(it["lines"])).strip()
        parts = re.split(r"(?i)\breasons?\s*(?:for (?:the )?condition)?\s*[:\-]\s*", body, maxsplit=1)
        text = parts[0].strip()
        reason = parts[1].strip() if len(parts) > 1 else None
        out.append({"number": it["number"], "text": text, "reason": reason,
                    "pd_risk": bool(PD_RISK.search(text))})
    return out


def _starts(lines: list[str], start_re):
    """Every (line index, text after the heading) where a section heading matches, in order."""
    out = []
    for i, ln in enumerate(lines):
        m = start_re.search(ln)
        if m:
            out.append((i, ln[m.end():]))
            continue
        if i + 1 < len(lines):          # heading wrapped over two lines
            joined = ln + " " + lines[i + 1]
            m = start_re.search(joined)
            if m and m.end() > len(ln) + 1:
                out.append((i + 1, joined[m.end():]))
    return out


def _section_items(lines: list[str], start: int, tail: str, kind: str) -> list[dict]:
    section = []
    # the start line may carry text after the colon, e.g. "subject to the following conditions: 1. The ..."
    tail = re.sub(r"^[\s:;,.()-]+", "", tail or "")
    if tail: section.append(tail)
    for ln in lines[start + 1:]:
        if SECTION_END.search(ln) and section and not (kind == "notes" and re.match(r"(?i)^\s*notes?\b", ln)):
            break
        section.append(ln)
    rb = next((i for i, ln in enumerate(section) if REASONS_BLOCK.search(ln)), None)
    if kind == "conditions" and rb is not None:
        # conditions listed first, then "The reasons for the above conditions are:" numbered again from 1
        items = _numbered(section[:rb])
        reasons = {r["number"]: r["text"] for r in _numbered(section[rb + 1:])}
        for it in items:
            if not it["reason"] and it["number"] in reasons:
                it["reason"] = reasons[it["number"]]
        return items
    return _numbered(section)


def extract_conditions(text: str, ref: str | None = None) -> dict:
    """Decision notice text -> {"status", "kind": conditions|refusal_reasons, "items": [...], "reason"}.
    Only numbered items that run 1, 2, 3 ... inside a conditions or refusal section are returned (never guessed)."""
    if not text or len(text.strip()) < 40:
        return {"status": "unavailable", "reason": "no_text_layer",
                "detail": "PDF has no text layer (scanned); read it by eye or OCR", "items": []}
    lines = [ln.strip() for ln in text.replace("\r", "").split("\n")]
    lines = [ln for ln in lines if ln and not NOISE.match(ln)]
    if ref:   # running header/footer carrying the application reference
        r0 = re.sub(r"\s+", "", ref).upper()
        lines = [ln for ln in lines if not re.sub(r"\s+", "", ln).upper().startswith(r0)]
    for kind, start_re in (("conditions", COND_START), ("refusal_reasons", REFUSAL_START), ("notes", NOTES_START)):
        # try every heading match in turn: a cover-page line such as "subject to the conditions listed on the
        # attached sheet" matches first but holds no numbered items; the real list follows a later heading
        for start, tail in _starts(lines, start_re):
            items = _section_items(lines, start, tail, kind)
            if items and kind != "conditions":   # PD-rights risk only applies to conditions
                for it in items: it["pd_risk"] = False
            if items:
                out = {"status": "ok", "kind": kind, "items": items,
                       "pd_risk_numbers": [i["number"] for i in items if i["pd_risk"]]}
                if kind == "notes":
                    out["note"] = ("numbered notes, not conditions (a permission in principle cannot carry "
                                   "conditions); conditions come with technical details consent")
                return out
    low = text.lower()
    if "prior approval is not required" in low or "prior approval not required" in low:
        return {"status": "ok", "kind": "none", "items": [], "reason": "prior approval not required (no conditions)",
                "pd_risk_numbers": []}
    return {"status": "not_found", "reason": "no_numbered_conditions",
            "detail": "no numbered conditions or refusal reasons found; read the notice", "items": []}


# --- flags -----------------------------------------------------------------------------------------------------------
def flags(app: dict) -> dict:
    """Plain flags from ref, proposal, application type, status and decision."""
    ref = (app.get("ref") or "").upper()
    words = " ".join(str(app.get(k) or "") for k in ("proposal", "application_type")).lower()
    outcome = " ".join(str(app.get(k) or "") for k in ("decision", "status")).lower()
    suffix = ref.rsplit("/", 1)[-1] if "/" in ref else ""
    tdc = suffix == "TDC" or "technical details consent" in words
    f = {
        "permission_in_principle": suffix in ("PIP", "PIPA") or (
            "permission in principle" in words and not tdc and not re.search(r"(further to|following|pursuant to)"
                                                                            r"[^.]{0,40}permission in principle", words)),
        "technical_details_consent": tdc,
        "certificate_of_lawfulness": bool(re.search(r"lawful|certificate of lawfulness|\bldc\b|cleud|clopud", words))
                                     or suffix in ("LUE", "LUP", "CLE", "CLP", "LDC", "CLEUD", "CLOPUD", "LAWE", "LAWP",
                                                   "CLU", "CLD", "CPE", "CPL"),
        "prior_approval": bool(re.search(r"prior (approval|notification)|determination as to whether prior|"
                                         r"part (3|6|1|16)\b|class (q|r|ma|t|a|b)\b", words))
                          or suffix in ("PA", "PNA", "AGR", "AGRIC", "PAQ", "COUQ", "COUT", "PRIOR", "PDQ", "PNQ",
                                        "PNH", "PAH", "PD", "CPA", "PNDEM", "PAMA", "PAR", "PNP", "PNA", "PNT", "PNDM"),
        "class_q": bool(re.search(r"class q\b|agricultural building(s)? to (a )?dwelling", words))
                   or suffix in ("PAQ", "COUQ", "PDQ", "PNQ"),
        "refused": "refus" in outcome,
        "withdrawn": "withdraw" in outcome,
        "approved": bool(re.search(r"grant|approv|permit|not required|lawful|consent", outcome))
                    and "refus" not in outcome and "withdraw" not in outcome,
        "appeal": bool(app.get("appeal_status") or app.get("appeal_decision")),
    }
    return f


# --- cutoff ----------------------------------------------------------------------------------------------------------
def _cut(cutoff) -> str | None:
    if not cutoff: return None
    return str(cutoff)[:10]


def apply_cutoff(app: dict, cutoff) -> dict | None:
    """None if the application was received on/after the cutoff. Else a copy with post-cutoff decisions hidden."""
    c = _cut(cutoff)
    if not c: return dict(app)
    first = app.get("received") or app.get("validated")
    if first and first >= c:
        return None
    a = dict(app)
    if first is None:
        a["cutoff_note"] = "received date unknown; check it predates the cutoff"
    dd = a.get("decision_date") or a.get("decision_made")
    if dd and dd >= c:
        for k in ("decision", "decision_date", "decision_made", "appeal_status", "appeal_decision"):
            a[k] = None
        a["status"] = "undecided at cutoff"
        a["cutoff_note"] = "decided after cutoff; decision hidden"
    return a


def compact(rec: dict) -> dict:
    """One-line view of an as_facts record (values only; sources stay in the full record)."""
    def v(k):
        x = rec.get(k)
        return x.get("value") if isinstance(x, dict) else None
    fl = v("flags") or {}
    row = {k: v(k) for k in ("ref", "received", "decision", "decision_date", "status", "application_type", "proposal")}
    row["flags"] = [k for k, on in fl.items() if on]
    dn = rec.get("decision_notice")
    if dn:
        c = (dn.get("conditions") or {}).get("value") or {}
        row["notice"] = c.get("status") or dn.get("status")
        row["conditions"] = len(c.get("items", []))
        row["pd_risk_conditions"] = c.get("pd_risk_numbers", [])
    return row


def as_facts(app: dict, source_map: dict, retrieved: str) -> dict:
    """Plain app dict -> {field: fact}. source_map: field -> url (default key '*')."""
    skip = {"url", "keyval"}
    out = {}
    for k, v in app.items():
        if k in skip or v is None or k == "cutoff_note":
            continue
        out[k] = fact(v, source_map.get(k, source_map.get("*")), retrieved)
    out["flags"] = fact(flags(app), "derived from ref, proposal, type and decision above", retrieved)
    if app.get("cutoff_note"):
        out["cutoff_note"] = app["cutoff_note"]
    out["url"] = app.get("url")
    out["keyval"] = app.get("keyval")
    return out


# ---------------------------------------------------------------------------------------------------------------------
# Network: Idox client
# ---------------------------------------------------------------------------------------------------------------------
class RegisterError(Exception):
    def __init__(self, reason, detail="", url=None):
        super().__init__(f"{reason}: {detail}")
        self.reason, self.detail, self.url = reason, detail, url


# Some council servers send their certificate without the intermediate one (browsers and Windows curl fetch it
# themselves; Python does not), so requests fails with "unable to get local issuer certificate". The fallback reads
# the intermediate's address from the server certificate (Authority Information Access) and downloads it. That
# address comes from a certificate read without checking and is often plain http, so a man in the middle could send
# anything: the download is only used when it is a CA certificate, not self-signed, and its signature verifies
# against one of certifi's roots (needs the cryptography package; without it the fallback is refused). It is then
# added beside certifi's roots for requests to that host only, so the chain still ends at a certifi root and
# verification is never switched off. Only the checked intermediate is cached, and it is checked again on every read.
CA_CACHE = Path(__file__).resolve().parent.parent.parent / "output" / "cache" / "ca_bundles"
AIA_WHY = {}   # host -> why its missing intermediate certificate could not be used (for the error message)


def _is_ssl_error(e) -> bool:
    return requests is not None and isinstance(e, requests.exceptions.SSLError)


def _server_cert_der(host: str, port: int = 443) -> bytes:
    import socket
    import ssl
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE            # only to read the certificate; it is verified when the page is fetched
    with socket.create_connection((host, port), timeout=10) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as s:
            return s.getpeercert(binary_form=True)


def aia_issuer_urls(der: bytes) -> list[str]:
    """CA Issuers addresses written in a DER certificate (pure)."""
    return [u.decode("ascii") for u in re.findall(rb"https?://[\x21-\x7e]+?\.(?:crt|cer|der)", der or b"")]


def _certifi_roots():
    import certifi
    from cryptography import x509
    return x509.load_pem_x509_certificates(Path(certifi.where()).read_bytes())


def check_intermediate(body: bytes, roots=None, server_der: bytes | None = None) -> tuple[str | None, str]:
    """-> (PEM, "") when body (PEM or DER) is a CA certificate, not self-signed, whose signature verifies against one
    of the roots (default: certifi's); else (None, plain reason). With server_der it must also be the site
    certificate's issuer."""
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives.serialization import Encoding
    except ImportError:
        return None, ("the cryptography package is not installed, so the fetched intermediate certificate cannot "
                      "be checked and was not used")
    try:
        body = body or b""
        cert = (x509.load_pem_x509_certificate(body) if body.lstrip().startswith(b"-----BEGIN")
                else x509.load_der_x509_certificate(body))
    except Exception:  # noqa: BLE001
        return None, "the fetched intermediate certificate could not be read"
    if cert.issuer == cert.subject:
        return None, "the fetched intermediate certificate is self-signed, so it was refused"
    try:
        if not cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:
            return None, "the fetched intermediate certificate is not a CA certificate, so it was refused"
    except x509.ExtensionNotFound:
        return None, "the fetched intermediate certificate is not marked as a CA certificate, so it was refused"
    if server_der:
        try:
            if x509.load_der_x509_certificate(server_der).issuer != cert.subject:
                return None, "the fetched intermediate certificate did not issue the site's certificate"
        except Exception:  # noqa: BLE001 - the site certificate is checked in full when the page is fetched
            pass
    try:
        roots = _certifi_roots() if roots is None else roots
    except Exception:  # noqa: BLE001
        return None, "the trusted root certificates (certifi) could not be read"
    for root in roots:
        if root.subject != cert.issuer:
            continue
        try:
            cert.verify_directly_issued_by(root)
        except Exception:  # noqa: BLE001 - wrong key or unsupported signature: try the next root of that name
            continue
        return cert.public_bytes(Encoding.PEM).decode("ascii"), ""
    return None, "the fetched intermediate certificate is not signed by a trusted root certificate, so it was refused"


def aia_bundle(host: str, session=None, cert_der: bytes | None = None) -> str | None:
    """-> path of a CA bundle for requests to this host: certifi's roots plus the server's missing intermediate, only
    once check_intermediate passes it. None when it cannot be built; the reason is left in AIA_WHY[host]."""
    safe = re.sub(r"[^a-z0-9.-]", "_", host.lower())
    keep = CA_CACHE / f"{safe}.intermediate.pem"     # the checked intermediate alone, checked again when read
    out = CA_CACHE / f"{safe}.pem"
    AIA_WHY.pop(host, None)
    try:
        import certifi
        pem = None
        if keep.exists() and time.time() - keep.stat().st_mtime < 30 * 86400:
            pem, _why = check_intermediate(keep.read_bytes())
        if not pem:
            der = cert_der if cert_der is not None else _server_cert_der(host)
            whys = []
            for url in aia_issuer_urls(der)[:2]:
                r = (session or requests).get(url, timeout=15, headers={"User-Agent": UA})
                if r.status_code != 200 or not r.content:
                    whys.append(f"HTTP {r.status_code} fetching the intermediate certificate")
                    continue
                pem, why = check_intermediate(r.content, server_der=der)
                if pem:
                    break
                whys.append(why)
            if not pem:
                AIA_WHY[host] = whys[0] if whys else "the site's certificate names no intermediate certificate"
                return None
            CA_CACHE.mkdir(parents=True, exist_ok=True)
            keep.write_text(pem, encoding="utf-8")
        CA_CACHE.mkdir(parents=True, exist_ok=True)
        out.write_text(Path(certifi.where()).read_text(encoding="utf-8") + "\n" + pem, encoding="utf-8")
        return str(out)
    except Exception as e:  # noqa: BLE001 - the caller reports the original SSL error
        AIA_WHY[host] = f"the intermediate certificate could not be fetched ({type(e).__name__})"
        return None


def _ssl_detail(host: str) -> str:
    why = AIA_WHY.get(host)
    return ("the council's site certificate could not be verified" + (f" ({why})" if why else
            " (even with its intermediate certificate fetched)") + "; search the register by hand")


class Idox:
    def __init__(self, council: str, session=None, pause=PAUSE):
        if requests is None:
            raise RegisterError("no_requests", "pip install requests")
        self.key = council
        self.c = COUNCILS[council]
        self.base = self.c["base"]
        self.s = session or requests.Session()
        self.s.headers.update({"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*",
                               "Accept-Language": "en-GB,en;q=0.9"})
        self.pause = pause
        self._last = 0.0
        self._ca = {}                                # host -> CA bundle with its checked intermediate

    def _req(self, method, url, **kw):
        wait = self.pause - (time.time() - self._last)
        if wait > 0: time.sleep(wait)
        last_err, ssl_fixed = None, False
        host = urlparse(url).hostname or ""
        for attempt in range(4):
            try:
                ca = {"verify": self._ca[host]} if host in self._ca else {}   # still verified, never switched off
                r = self.s.request(method, url, timeout=TIMEOUT, **ca, **kw)
                self._last = time.time()
            except requests.RequestException as e:   # connection reset, timeout, DNS
                last_err = e
                if _is_ssl_error(e):
                    bundle = None if ssl_fixed else aia_bundle(host, self.s)
                    if bundle:                       # retry once with the missing intermediate certificate
                        ssl_fixed = True
                        self._ca[host] = bundle
                        continue
                    raise RegisterError("ssl_error", _ssl_detail(host), url) from None
                if attempt >= 1:
                    break
                time.sleep(1.5)
                continue
            if r.status_code == 429 and attempt < 3:  # rate limited: wait as told (or 5, 10, 20 s) and retry
                self.pause = min(self.pause * 2, 8.0)  # and slow down for the rest of this session
                ra = r.headers.get("Retry-After", "")
                time.sleep(min(int(ra), 60) if ra.isdigit() else 5 * 2 ** attempt)
                continue
            return r
        if last_err is None:
            raise RegisterError("rate_limited", "HTTP 429 after 4 tries; wait and run again", url)
        raise RegisterError("unreachable", f"{type(last_err).__name__}: {str(last_err)[:160]}", url)

    def _page(self, method, url, **kw):
        r = self._req(method, url, **kw)
        ctype = r.headers.get("content-type", "")
        if "html" in ctype or not ctype:
            prob = page_problem(r.text, r.status_code)
            if prob:
                raise RegisterError(prob, f"HTTP {r.status_code}", r.url)
        return r

    def search_page(self, query: str):
        """Runs the simple search. Returns (response, all result cards across pages, total)."""
        form_url = self.base + "search.do?action=simple&searchType=Application"
        r = self._page("GET", form_url)
        form = re.search(r'(?is)<form[^>]*id="simpleSearchForm"[^>]*>.*?</form>', r.text)
        if not form:
            raise RegisterError("no_search_form", "simple search form not found", r.url)
        action = re.search(r'action="([^"]+)"', form.group(0)).group(1)
        data = {n: v for n, v in re.findall(r'<input[^>]*type="hidden"[^>]*name="([^"]+)"[^>]*value="([^"]*)"',
                                            form.group(0))}
        data.update({"searchCriteria.simpleSearchString": query, "searchCriteria.caseStatus": "",
                     "searchType": "Application"})
        data.setdefault("searchCriteria.simpleSearch", "true")
        r = self._page("POST", urljoin(r.url, htmllib.unescape(action)), data=data)
        return r

    def search(self, query: str, max_results=200):
        r = self.search_page(query)
        if "applicationDetails.do" in r.url or "simpleDetailsTable" in r.text:   # single hit -> details page
            s = parse_summary(r.text)
            kv = keyval_from_url(r.url) or keyval_from_html(r.text)
            s.update({"keyval": kv, "url": self.tab_url(kv, "summary") if kv else r.url})
            return [s], 1, r.url, None
        msg = search_message(r.text)
        if msg and "searchresult" not in r.text:
            return [], 0, r.url, msg
        results = parse_search_results(r.text, r.url)
        total = parse_total(r.text) or len(results)
        list_url = r.url
        if total > len(results):
            # ask for 100 per page, then page on
            f = re.search(r'(?is)<form[^>]*id="searchResults"[^>]*>.*?</form>', r.text)
            if f:
                data = {n: v for n, v in re.findall(r'<input[^>]*name="([^"]+)"[^>]*value="([^"]*)"', f.group(0))
                        if n not in ("searchCriteria.resultsPerPage",)}
                data.update({"searchCriteria.page": "1", "action": "page", "orderBy": "DateReceived",
                             "orderByDirection": "Descending", "searchCriteria.resultsPerPage": "100"})
                r = self._page("POST", self.base + "pagedSearchResults.do", data=data)
                results = parse_search_results(r.text, r.url)
            page = 2
            while len(results) < min(total, max_results):
                r = self._page("GET", self.base + f"pagedSearchResults.do?action=page&searchCriteria.page={page}")
                more = parse_search_results(r.text, r.url)
                if not more or more[0]["url"] in {x["url"] for x in results}:
                    break
                results += more
                page += 1
        return results[:max_results], total, list_url, None

    def tab_url(self, keyval, tab):
        return self.base + f"applicationDetails.do?activeTab={tab}&keyVal={keyval}"

    def summary(self, keyval):
        url = self.tab_url(keyval, "summary")
        r = self._page("GET", url)
        return parse_summary(r.text), url

    def details(self, keyval):
        url = self.tab_url(keyval, "details")
        r = self._page("GET", url)
        return parse_summary(r.text), url

    def documents(self, keyval):
        url = self.tab_url(keyval, "documents")
        r = self._page("GET", url)
        return parse_documents(r.text, r.url), url

    def download(self, url):
        r = self._req("GET", url)
        if r.status_code >= 400:
            raise RegisterError(f"http_{r.status_code}", "document download failed", url)
        if not r.content.startswith(b"%PDF"):
            prob = page_problem(r.text, r.status_code) or "not_pdf"
            raise RegisterError(prob, r.headers.get("content-type", ""), url)
        return r.content


OCR_PS = r"""
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics,ContentType=WindowsRuntime]
$asT = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
Function Await($t, $rt) { $n = $asT.MakeGenericMethod($rt).Invoke($null, @($t)); $n.Wait(-1) | Out-Null; $n.Result }
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
foreach ($p in $args) {
 $fs = [System.IO.File]::OpenRead($p)
 $st = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($fs)
 $dec = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($st)) ([Windows.Graphics.Imaging.BitmapDecoder])
 $bmp = Await ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
 $res = Await ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
 foreach ($l in $res.Lines) { $w = $l.Words | Select-Object -First 1; $r = $w.BoundingRect; ([string][int]$r.Y) + "`t" + ([string][int]$r.X) + "`t" + $l.Text }
 "<<<PAGE>>>"
 $fs.Dispose()
}
"""


def merge_ocr_lines(raw: str, tol: int = 12) -> str:
    """'y<TAB>x<TAB>text' lines per page -> text in reading order; lines on the same row (|dy| <= tol) are joined
    left to right, so a condition number in its own column lands in front of its text."""
    pages, cur = [], []
    for ln in (raw or "").splitlines():
        if ln.strip() == "<<<PAGE>>>":
            pages.append(cur); cur = []
            continue
        parts = ln.split("\t", 2)
        if len(parts) == 3 and parts[0].lstrip("-").isdigit() and parts[1].lstrip("-").isdigit():
            cur.append((int(parts[0]), int(parts[1]), parts[2]))
    if cur: pages.append(cur)
    out = []
    for items in pages:
        rows = []
        for y, x, t in sorted(items):
            if rows and abs(rows[-1][0] - y) <= tol:
                rows[-1][1].append((x, t))
            else:
                rows.append([y, [(x, t)]])
        out += [" ".join(t for _, t in sorted(r[1])) for r in rows]
        out.append("")
    return "\n".join(out)


def ocr_pdf(data: bytes, dpi: int = 200, max_pages: int = 8) -> str | None:
    """Free local OCR with the Windows built-in engine (Windows.Media.Ocr). None if not available."""
    if sys.platform != "win32":
        return None
    import subprocess, tempfile
    try:
        import pymupdf as fz
    except ImportError:
        import fitz as fz
    with tempfile.TemporaryDirectory() as td:
        doc = fz.open(stream=data, filetype="pdf")
        imgs = []
        for i, page in enumerate(doc):
            if i >= max_pages: break
            pth = Path(td) / f"p{i}.png"
            page.get_pixmap(dpi=dpi).save(str(pth)); imgs.append(str(pth))
        ps = Path(td) / "ocr.ps1"
        ps.write_text(OCR_PS, encoding="utf-8-sig")
        try:
            r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps), *imgs],
                               capture_output=True, timeout=180)
        except (OSError, subprocess.TimeoutExpired):
            return None
        raw = r.stdout.decode("utf-8", "replace")
        if "<<<PAGE>>>" not in raw:
            return None
        return merge_ocr_lines(raw)


def pdf_text(data: bytes) -> str:
    try:
        import pymupdf as fz
    except ImportError:
        try:
            import fitz as fz
        except ImportError:
            fz = None
    if fz is not None:
        doc = fz.open(stream=data, filetype="pdf")
        return "\n".join(p.get_text() for p in doc)
    from io import BytesIO
    from pypdf import PdfReader
    return "\n".join((p.extract_text() or "") for p in PdfReader(BytesIO(data)).pages)


# ---------------------------------------------------------------------------------------------------------------------
# Non-Idox councils: published weekly lists (Preston HTML pages, Ribble Valley PDFs). Read-only GETs, no CAPTCHA.
# ---------------------------------------------------------------------------------------------------------------------
LIST_CACHE = Path(__file__).resolve().parent.parent.parent / "output" / "cache" / "council_lists"
PC_RE = re.compile(r"\b([A-Z]{1,2}\d[A-Z\d]?)\s*(\d[A-Z]{2})\b", re.I)
MONTHS = "january february march april may june july august september october november december".split()


def html_lines(html: str) -> list[str]:
    """HTML -> non-empty text lines (tags become line breaks). Pure."""
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", html or "")
    t = re.sub(r"<[^>]+>", "\n", t)
    t = htmllib.unescape(t).replace("\xa0", " ")
    return [re.sub(r"\s+", " ", x).strip() for x in t.splitlines() if x.strip()]


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def looks_postcode(q: str) -> str | None:
    m = PC_RE.fullmatch((q or "").strip())
    return f"{m.group(1).upper()} {m.group(2).upper()}" if m else None


def text_match(app: dict, query: str) -> bool:
    """Postcode: same postcode in the address. Reference: same ref. Else every word of the query appears in the
    address or proposal. Pure."""
    q = (query or "").strip()
    if not q: return False
    if re.sub(r"\s+", "", q).upper() == re.sub(r"\s+", "", app.get("ref") or "").upper():
        return True
    pc = looks_postcode(q)
    hay = norm(" ".join(str(app.get(k) or "") for k in ("address", "proposal")))
    if pc:
        return norm(pc) in hay
    words = [w for w in norm(q).split() if len(w) > 1]
    return bool(words) and all(re.search(rf"\b{re.escape(w)}\b", hay) for w in words)


def parse_preston_index(html: str, page_url: str) -> list[dict]:
    """Preston weekly-lists page -> [{'title','url','to','from'}] newest first. 'Week 36 - 04.12.26'. Pure."""
    out, seen = [], set()
    for href, inner in re.findall(r'<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html or "", re.S | re.I):
        title = _text(inner)
        m = re.match(r"Week\s+\d+\s*-\s*(\d{1,2})\.(\d{1,2})\.(\d{2,4})$", title)
        if not m: continue
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        y = y + 2000 if y < 100 else y
        try:
            to = dt.date(y, mo, d)
        except ValueError:
            continue
        url = urljoin(page_url, htmllib.unescape(href))
        if url in seen: continue
        seen.add(url)
        out.append({"title": title, "url": url, "to": to.isoformat(),
                    "from": (to - dt.timedelta(days=7)).isoformat()})
    return sorted(out, key=lambda x: x["to"], reverse=True)


PRESTON_LABELS = {"Ward:": "ward", "Location:": "address", "Proposal:": "proposal", "Case Officer:": "case_officer",
                  "Valid Date:": "validated"}


def parse_preston_weekly(html: str, page_url: str) -> list[dict]:
    """One Preston weekly list page -> applications (ref, ward, address, proposal, case officer, valid date). Pure."""
    lines = html_lines(html)
    starts = [i for i, x in enumerate(lines) if re.fullmatch(r"Application\s+\d{2}/\d{4}/\d{4}", x)]
    apps = []
    for n, i in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else len(lines)
        seg = lines[i + 1:end]
        a = {"ref": lines[i].split()[-1], "url": page_url}
        cur, vals = None, {}
        for x in seg:
            if x.startswith("View application details for"): continue
            if x in PRESTON_LABELS:
                cur = PRESTON_LABELS[x]; vals[cur] = []
                continue
            if cur:
                vals[cur].append(x)
                if cur == "validated": cur = None      # one line only; anything after is page furniture
        for k, v in vals.items():
            a[k] = " ".join(v).strip() or None
        a["validated"] = parse_idox_date(a.get("validated"))
        a["received"] = None
        a["status"] = "registered (weekly list)"
        apps.append(a)
    return apps


def parse_rv_index(html: str, page_url: str) -> list[dict]:
    """Ribble Valley downloads page -> [{'title','url','date'}] newest first. Pure."""
    out, seen = [], set()
    for href in re.findall(r'href="(/downloads/file/\d+/[^"]+)"', html or ""):
        m = re.search(r"-(\d{1,2})-([a-z]+)-(\d{4})$", href)
        if not m or m.group(2) not in MONTHS: continue
        url = urljoin(page_url, href)
        if url in seen: continue
        seen.add(url)
        d = dt.date(int(m.group(3)), MONTHS.index(m.group(2)) + 1, int(m.group(1)))
        out.append({"title": href.rsplit("/", 1)[-1], "url": url, "date": d.isoformat()})
    return sorted(out, key=lambda x: x["date"], reverse=True)


RV_REF = re.compile(r"(?m)^\s*(3/\d{4}/\d{4})\s*$")
RV_FURNITURE = re.compile(r"(?i)^(ribble valley borough council|council offices|church walk|clitheroe bb7 2ra|"
                          r"planning applications (decided|received) week ending.*|comments by:.*|please note.*|"
                          r"non-material amendments.*|email:.*|\d{1,2} \w+ \d{4}|page \d+( of \d+)?)$")


def _between(lines, start_label, stop_labels):
    if start_label not in lines: return []
    out = []
    for x in lines[lines.index(start_label) + 1:]:
        if x in stop_labels: break
        out.append(x)
    return out


RV_TYPE_EXACT = re.compile(r"^(Applications for full consent|Advertisements|Agricultural determination|Outline|"
                           r"Alter or Extend a Listed Building|Application in principle|Discharge of Conditions|"
                           r"Non-Material amendment|Removal of Condition|Reserved Matters \(following outline\)|"
                           r"S\.106 Variation|Screening Opinion|Variation of Condition|"
                           r"Certificate of Lawfulness - +(Proposed|Existing|proposed|existing))$")
RV_TYPE_PREFIX = re.compile(r"^(Application for tree works|Application for Planning Permission|Prior [Nn]otification|"
                            r"PRIOR APPROVAL|Observations to Another|Telecommunication prior|Storage of Hazardous|"
                            r"S257 Stop up|Overhead lines|Hedgerow|Listed Building)")
RV_LABELS = {"Decision Date:", "DATE VALID:", "Development Description:", "Development Address:", "Grid Reference",
             "Officer:", "Decision Type:"}


def _rv_is_type(x: str) -> bool:
    return bool(RV_TYPE_EXACT.match(x) or (len(x) <= 42 and RV_TYPE_PREFIX.match(x)))


def _rv_chunks(text: str, label: str) -> list[tuple[str, list[str]]]:
    """Split on refs at line start. A reference inside a wrapped description also starts a line, so a chunk with no
    record label is joined to the next chunk (the cut record continues there). Pure."""
    parts = RV_REF.split(text or "")
    chunks, i = [], 1
    while i < len(parts):
        ref, body = parts[i], parts[i + 1]
        while label not in body and i + 2 < len(parts):
            body = body + "\n" + parts[i + 2] + "\n" + parts[i + 3]
            i += 2
        lines = [x.strip() for x in body.splitlines() if x.strip()]
        chunks.append((ref, [x for x in lines if not RV_FURNITURE.match(x)]))
        i += 2
    return chunks


def parse_rv_list(text: str, kind: str, source_url: str, list_date: str | None = None) -> list[dict]:
    """Ribble Valley weekly PDF text -> applications. kind 'registered' or 'decided'. Pure.
    The PDF text order varies, so fields are found by their labels and the known application types; every line
    not used for a field becomes the proposal, in order. A grid reference that is not a plausible 6-digit
    easting/northing is left out (with a note), never repaired."""
    label = "Decision Date:" if kind == "decided" else "DATE VALID:"
    apps = []
    for ref, lines in _rv_chunks(text, label):
        a = {"ref": ref, "url": source_url, "list": kind, "list_date": list_date, "received": None}
        if label not in lines:
            a["parse_error"] = f"no '{label}'"; a["raw"] = lines[:30]; apps.append(a); continue
        used = set()
        # address
        if "Development Address:" in lines:
            k = lines.index("Development Address:") + 1
            addr = []
            while k < len(lines) and lines[k] not in RV_LABELS:
                addr.append(k); k += 1
            a["address"] = " ".join(lines[x] for x in addr) or None
            used.update(addr)
        # officer
        if "Officer:" in lines and lines.index("Officer:") > 0 and lines[lines.index("Officer:") - 1] not in RV_LABELS:
            a["case_officer"] = lines[lines.index("Officer:") - 1]; used.add(lines.index("Officer:") - 1)
        # decision + date (decided) / valid date (registered)
        dates = [k for k, x in enumerate(lines) if parse_idox_date(x)]
        if kind == "decided" and "Decision Type:" in lines:
            k, words = lines.index("Decision Type:") + 1, []
            while k < len(lines) and not parse_idox_date(lines[k]) and lines[k] not in RV_LABELS \
                    and not re.fullmatch(r"\d+", lines[k]):
                words.append(k); k += 1
            a["decision"] = " ".join(lines[x] for x in words) or None
            used.update(words)
            if k < len(lines) and parse_idox_date(lines[k]):
                a["decision_date"] = parse_idox_date(lines[k]); used.add(k)
        elif kind == "registered" and dates:
            a["validated"] = parse_idox_date(lines[dates[0]]); used.add(dates[0])
        # grid reference: integer-only lines
        nums = [k for k, x in enumerate(lines) if re.fullmatch(r"\d{3,7}", x)]
        used.update(nums)
        used.update(k for k, x in enumerate(lines) if re.fullmatch(r"01200\s+\d{6}", x))     # council phone
        if len(nums) >= 2:
            e, n = int(lines[nums[-2]]), int(lines[nums[-1]])
            if 300000 <= e <= 420000 and 400000 <= n <= 480000:
                a["easting"], a["northing"] = e, n
            else:
                a["grid_note"] = f"grid reference in the list looks wrong ({e} {n}); not used"
        # type (+ parish on the decided list: the line after the type, before a label)
        t = next((k for k, x in enumerate(lines) if k not in used and x not in RV_LABELS and _rv_is_type(x)), None)
        if t is not None:
            a["application_type"] = lines[t]; used.add(t)
            if kind == "decided" and t + 1 < len(lines) and lines[t + 1] not in RV_LABELS and t + 1 not in used \
                    and len(lines[t + 1]) <= 60 and not lines[t + 1].endswith("."):
                a["parish"] = lines[t + 1]; used.add(t + 1)
        else:
            a["parse_note"] = "application type not recognised; proposal may include it"
        rest = [x for k, x in enumerate(lines) if k not in used and x not in RV_LABELS]
        a["proposal"] = re.sub(r"\s+", " ", " ".join(rest)).strip() or None
        apps.append(a)
    return apps


def merge_list_apps(apps: list[dict]) -> list[dict]:
    """Merge registered + decided rows for the same ref (decided wins for decision fields). Pure."""
    by = {}
    for a in apps:
        b = by.setdefault(a["ref"], {"ref": a["ref"], "sources": []})
        b["sources"].append(a.get("url"))
        for k, v in a.items():
            if k in ("url", "list", "list_date", "sources") or v in (None, ""): continue
            if k not in b or a.get("list") == "decided" and k in ("decision", "decision_date", "parish"):
                b[k] = v
        if a.get("list") == "decided": b["decided_list"] = a.get("url")
        else: b["registered_list"] = a.get("url")
    for b in by.values():
        b["url"] = b.get("decided_list") or b.get("registered_list") or (b["sources"] or [None])[0]
        b["sources"] = sorted({s for s in b["sources"] if s})
        b["status"] = "decided" if b.get("decision") else "registered (no decision in the lists read)"
    return list(by.values())


class ListReader:
    """Polite GETs with a disk cache for the (unchanging) weekly PDFs."""

    def __init__(self, council, session=None, pause=None, cache=None):
        if requests is None:
            raise RegisterError("no_requests", "pip install requests")
        self.key, self.c = council, COUNCILS[council]
        self.pause = PAUSE if pause is None else pause
        self.s = session or requests.Session()
        self.cache = Path(cache or LIST_CACHE) / council
        self._last = 0.0
        self._ca = {}                                # host -> CA bundle with its checked intermediate

    def get(self, url, binary=False):
        wait = self.pause - (time.time() - self._last)
        if wait > 0: time.sleep(wait)
        host = urlparse(url).hostname or ""
        try:
            try:
                ca = {"verify": self._ca[host]} if host in self._ca else {}
                r = self.s.get(url, timeout=TIMEOUT, headers={"User-Agent": UA}, **ca)
            except requests.RequestException as e:
                bundle = aia_bundle(host, self.s) if _is_ssl_error(e) and host not in self._ca else None
                if not bundle:
                    raise
                self._ca[host] = bundle              # retry once with the checked intermediate, for this host only
                r = self.s.get(url, timeout=TIMEOUT, headers={"User-Agent": UA}, verify=bundle)
        except requests.RequestException as e:
            if _is_ssl_error(e):
                raise RegisterError("ssl_error", _ssl_detail(host), url) from None
            raise RegisterError("unreachable", f"{type(e).__name__}: {str(e)[:140]}", url)
        finally:
            self._last = time.time()
        if r.status_code != 200:
            raise RegisterError(f"http_{r.status_code}", "", url)
        if binary:
            return r.content
        prob = page_problem(r.text, r.status_code)
        if prob:
            raise RegisterError(prob, "", url)
        return r.text

    def pdf(self, url):
        name = re.sub(r"[^A-Za-z0-9_.-]+", "_", url.split("/downloads/file/")[-1]) + ".pdf"
        p = self.cache / name
        if p.exists():
            return p.read_bytes(), True
        data = self.get(url, binary=True)
        if not data.startswith(b"%PDF"):
            raise RegisterError("not_pdf", "", url)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        return data, False


def _bng_for_postcode(pc, session=None):
    url = "https://api.postcodes.io/postcodes/" + re.sub(r"\s+", "", pc)
    try:
        r = (session or requests).get(url, timeout=TIMEOUT, headers={"User-Agent": UA})
        res = r.json().get("result") if r.status_code == 200 else None
    except (requests.RequestException, ValueError):
        res = None
    return ((res["eastings"], res["northings"]), url) if res and res.get("eastings") else (None, url)


def list_search(key, query, cutoff=None, weeks=26, radius=150.0, en=None, conditions=False, session=None,
                ref_only=False) -> dict:
    """Preston / Ribble Valley: read published weekly lists and keep matching applications."""
    c = COUNCILS[key]
    retrieved = now_iso()
    cut = _cut(cutoff)
    rd = ListReader(key, session=session)
    base = {"council": key, "council_name": c["name"], "query": query, "cutoff": cut, "retrieved": retrieved,
            "system": c["system"]}
    warnings = []
    point, point_src = (tuple(en), "given easting/northing") if en else (None, None)
    pc = looks_postcode(query)
    if c["system"] == "rv_lists" and pc and not point and not ref_only:
        point, point_src = _bng_for_postcode(pc, session)
        if not point: warnings.append("postcode not found on postcodes.io: matched by text only")
    rows, lists_read, list_errors = [], [], []
    try:
        if c["system"] == "preston_weekly":
            idx = parse_preston_index(rd.get(c["weekly_url"]), c["weekly_url"])
            if cut: idx = [w for w in idx if w["from"] < cut]
            if weeks: idx = idx[:weeks]
            for w in idx:
                try:
                    rows += parse_preston_weekly(rd.get(w["url"]), w["url"])
                    lists_read.append(w)
                except RegisterError as e:
                    list_errors.append({"url": w["url"], "reason": e.reason})
        else:
            idx = []
            for kind, url in c["lists"].items():
                for x in parse_rv_index(rd.get(url), url):
                    x["kind"] = kind; idx.append(x)
            if cut:   # a list dated D covers the week before D; skip lists wholly after the cutoff
                idx = [x for x in idx if (dt.date.fromisoformat(x["date"]) - dt.timedelta(days=7)).isoformat() < cut]
            idx.sort(key=lambda x: x["date"], reverse=True)
            ym = re.match(r"\d+/(\d{4})/", query or "") if ref_only else None
            if ym:    # a reference carries its year: no list before that year can hold it
                idx = [x for x in idx if x["date"] >= f"{ym.group(1)}-01-01"]
            if weeks: idx = idx[:2 * weeks]
            for x in idx:
                try:
                    data, _cached = rd.pdf(x["url"])
                    rows += parse_rv_list(pdf_text(data), x["kind"], x["url"], x["date"])
                    lists_read.append({k: x[k] for k in ("title", "url", "date", "kind")})
                except RegisterError as e:
                    list_errors.append({"url": x["url"], "reason": e.reason})
                except Exception as e:  # noqa: BLE001  (bad PDF)
                    list_errors.append({"url": x["url"], "reason": f"pdf_error: {type(e).__name__}"})
    except RegisterError as e:
        return unavailable(e.reason, e.detail, council=key, source=e.url)
    if not lists_read:
        return unavailable("no_lists_read", "no weekly list could be read", council=key,
                           extra={"list_errors": list_errors})
    apps = merge_list_apps(rows) if c["system"] == "rv_lists" else rows
    hits = []
    for a in apps:
        d = None
        if point and a.get("easting") and a.get("northing"):
            d = round(((a["easting"] - point[0]) ** 2 + (a["northing"] - point[1]) ** 2) ** 0.5)
        if text_match(a, query) or (not ref_only and d is not None and d <= radius):
            if d is not None: a["distance_m"] = d
            hits.append(a)
    hits.sort(key=lambda a: (a.get("distance_m", 0), a.get("validated") or a.get("decision_date") or ""))
    dates = sorted(x.get("date") or x.get("to") for x in lists_read)
    coverage = {"lists_read": len(lists_read), "earliest_list": dates[0], "latest_list": dates[-1],
                "note": ("weekly lists only: applications before the earliest list are NOT covered; "
                         "not_found is not proof of no history")}
    if c["system"] == "preston_weekly":
        coverage["note"] += "; Preston lists show received applications only (no decisions)"
    out_apps, dropped = [], 0
    for a in hits:
        a2 = apply_cutoff(a, cut)
        if a2 is None:
            dropped += 1; continue
        if a2.get("cutoff_note", "").startswith("received date unknown") and a2.get("validated"):
            a2.pop("cutoff_note")
        src = {"*": a2.get("url")}
        for k in ("raw", "decided_list", "registered_list"):
            a2.pop(k, None)
        rec = as_facts({k: v for k, v in a2.items() if k != "sources"}, src, retrieved)
        if a.get("sources"): rec["list_sources"] = a["sources"]
        if conditions:
            why = ("Preston application pages sit behind a CAPTCHA" if c["system"] == "preston_weekly"
                   else "Ribble Valley web portal (decision notices) is unreachable from the tool")
            rec["decision_notice"] = unavailable("notice_not_reachable", why, council=key, source=c.get("search_url"))
        out_apps.append(rec)
    out = {**base, "status": "ok" if out_apps else "not_found", "coverage": coverage,
           "match": {"text": query, "point_bng": point, "point_source": point_src,
                     "radius_m": radius if point else None},
           "table": [compact(a) | {"validated": (a.get("validated") or {}).get("value")}
                     | ({"distance_m": a["distance_m"]["value"]} if "distance_m" in a else {}) for a in out_apps],
           "listed": len(hits), "dropped_after_cutoff": dropped, "applications": out_apps,
           "source": c.get("weekly_url") or list(c.get("lists", {}).values())}
    if not out_apps:
        out["reason"] = ("no application in the weekly lists read matched" if not hits
                         else "all matches were received on or after the cutoff")
    if list_errors: out["list_errors"] = list_errors
    if warnings: out["warnings"] = warnings
    if weeks and len(lists_read) >= weeks:
        out["warning_weeks"] = f"only the latest {weeks} weeks were read; use --weeks 0 for every list on the site"
    return out


# ---------------------------------------------------------------------------------------------------------------------
# High-level functions (JSON-ready dicts)
# ---------------------------------------------------------------------------------------------------------------------
def _not_idox(key):
    c = COUNCILS[key]
    return unavailable("not_idox", f"{c['name']} does not use Idox Public Access; search by hand",
                       council=key, source=c.get("search_url"))


def _client(key, session=None):
    if key not in COUNCILS:
        raise RegisterError("unknown_council", f"known: {', '.join(COUNCILS)}")
    if COUNCILS[key]["system"] != "idox":
        return None
    return Idox(key, session=session)


LIST_SYSTEMS = ("preston_weekly", "rv_lists")


def search(council: str, query: str, cutoff=None, details: int = 25, conditions: bool = False,
           save_dir=None, session=None, max_results=200, weeks: int = 26, radius: float = 150.0, en=None) -> dict:
    """Search one council. details = how many applications to open for decision/date/type (0 = list only).
    Preston and Ribble Valley (not Idox) read the published weekly lists: weeks = how many weeks (0 = all),
    radius/en = match Ribble Valley grid references within radius metres of a postcode or easting/northing."""
    key = council_key(council)
    if not key:
        return unavailable("unknown_council", f"'{council}' not in {', '.join(COUNCILS)}")
    if COUNCILS[key]["system"] in LIST_SYSTEMS:
        return list_search(key, query, cutoff=cutoff, weeks=weeks, radius=radius, en=en, conditions=conditions,
                           session=session)
    if COUNCILS[key]["system"] != "idox":
        return _not_idox(key)
    retrieved = now_iso()
    try:
        cli = _client(key, session)
        results, total, list_url, msg = cli.search(query, max_results=max_results)
    except RegisterError as e:
        return unavailable(e.reason, e.detail, council=key, source=e.url or COUNCILS[key]["base"])
    base = {"council": key, "council_name": COUNCILS[key]["name"], "query": query, "cutoff": _cut(cutoff),
            "source": list_url, "retrieved": retrieved}
    if msg == "too_many_results":
        return {**unavailable("too_many_results", "refine the query (add house name/number or use the reference)",
                              council=key, source=list_url), **{"query": query}}
    if not results:
        return {**base, "status": "not_found", "reason": "no applications matched this query",
                "applications": []}
    apps, dropped, opened = [], 0, 0
    for a in results:
        src = {"*": a.get("url") or list_url}
        if details and opened < details and a.get("keyval"):
            try:
                s, surl = cli.summary(a["keyval"])
                d, durl = cli.details(a["keyval"])
                opened += 1
                for k, v in s.items():
                    if v is not None: a[k] = v; src[k] = surl
                for k in ("application_type", "case_officer", "parish", "ward"):
                    if d.get(k): a[k] = d[k]; src[k] = durl
            except RegisterError as e:
                a["detail_error"] = e.reason
        a2 = apply_cutoff(a, cutoff)
        if a2 is None:
            dropped += 1
            continue
        rec = as_facts(a2, src, retrieved)
        fl = flags(a2)
        if conditions and a2.get("keyval") and (fl["approved"] or fl["refused"] or a2.get("decision_date")) \
                and not fl["withdrawn"]:
            rec["decision_notice"] = _notice(cli, a2["keyval"], cutoff, save_dir, a2.get("ref"))
        apps.append(rec)
    out = {**base, "status": "ok" if apps else "not_found", "total_on_register": total,
           "table": [compact(a) for a in apps],
           "listed": len(results), "opened_for_details": opened, "dropped_after_cutoff": dropped,
           "applications": apps}
    if not apps:
        out["reason"] = "all matches were received on or after the cutoff"
    if total and total > len(results):
        out["warning"] = f"only the first {len(results)} of {total} were listed"
    if details and opened < len([r for r in results if r.get("keyval")]):
        out["warning_details"] = f"decision/date opened for {opened} applications only; raise --details for more"
    return out


def _notice(cli: Idox, keyval, cutoff, save_dir, ref=None, ocr_enabled=True) -> dict:
    retrieved = now_iso()
    try:
        d, durl = cli.documents(keyval)
    except RegisterError as e:
        return unavailable(e.reason, e.detail, source=e.url)
    if d["external"] and not d["documents"]:
        return unavailable("external_documents", "documents are held on a separate system", source=d["external"])
    docs = d["documents"]
    c = _cut(cutoff)
    if c:
        docs = [x for x in docs if not x.get("date") or x["date"] < c]
    picks = pick_decision_notices(docs)
    if not picks:
        return {"status": "not_found", "reason": "no decision notice in the documents list (before cutoff)",
                "source": durl, "retrieved": retrieved, "documents_listed": len(docs)}
    dn = picks[0]
    try:
        data = cli.download(dn["url"])
    except RegisterError as e:
        return unavailable(e.reason, e.detail, source=dn["url"])
    saved = None
    if save_dir:
        p = Path(save_dir); p.mkdir(parents=True, exist_ok=True)
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", (ref or keyval)) + "_decision_notice.pdf"
        (p / name).write_bytes(data); saved = str(p / name)
    text = pdf_text(data)
    ocr = False
    if len((text or "").strip()) < 40 and ocr_enabled:
        t2 = ocr_pdf(data)
        if t2 and len(t2.strip()) >= 40:
            text, ocr = t2, True
    cond = extract_conditions(text, ref)
    if ocr:
        cond["ocr"] = "scanned notice read by Windows OCR; check wording and numbers against the PDF"
    return {"status": cond["status"], "source": dn["url"], "documents_page": durl, "retrieved": retrieved,
            "ocr": ocr,
            "document": fact({"date": dn.get("date"), "type": dn.get("type"), "description": dn.get("description")},
                             durl, retrieved),
            "conditions": fact(cond, dn["url"], retrieved), "saved_to": saved,
            "text_chars": len(text or "")}


def application(council: str, ref: str | None = None, keyval: str | None = None, cutoff=None,
                conditions: bool = True, save_dir=None, session=None) -> dict:
    """One application by reference (via simple search) or by Idox keyVal."""
    key = council_key(council)
    if not key:
        return unavailable("unknown_council", f"'{council}' not in {', '.join(COUNCILS)}")
    if COUNCILS[key]["system"] in LIST_SYSTEMS:
        if not ref:
            return unavailable("ref_needed", "this council has no keyVal; use --ref", council=key)
        res = list_search(key, ref, cutoff=cutoff, weeks=0, conditions=conditions, session=session, ref_only=True)
        if res.get("status") == "ok":
            res["application"] = res["applications"][0]
        return res
    if COUNCILS[key]["system"] != "idox":
        return _not_idox(key)
    retrieved = now_iso()
    try:
        cli = _client(key, session)
        if not keyval:
            results, total, list_url, msg = cli.search(ref, max_results=20)
            want = re.sub(r"\s+", "", ref or "").upper()
            exact = [r for r in results if re.sub(r"\s+", "", r.get("ref") or "").upper() == want]
            if not exact:
                return {"status": "not_found", "council": key, "query": ref, "source": list_url,
                        "retrieved": retrieved, "reason": msg or "no application with that exact reference",
                        "near_matches": [r.get("ref") for r in results[:10]]}
            keyval = exact[0]["keyval"]
        s, surl = cli.summary(keyval)
        d, durl = cli.details(keyval)
        docs, docurl = cli.documents(keyval)
    except RegisterError as e:
        return unavailable(e.reason, e.detail, council=key, source=e.url)
    app = dict(s)
    src = {k: surl for k in s}
    for k in ("application_type", "case_officer", "parish", "ward"):
        if d.get(k): app[k] = d[k]; src[k] = durl
    app["keyval"] = keyval
    app["url"] = surl
    a2 = apply_cutoff(app, cutoff)
    if a2 is None:
        return {"status": "not_found", "council": key, "query": ref or keyval, "retrieved": retrieved,
                "source": surl, "reason": "application received on or after the cutoff"}
    rec = as_facts(a2, src, retrieved)
    c = _cut(cutoff)
    dl = [x for x in docs["documents"] if not c or not x.get("date") or x["date"] < c]
    rec["documents"] = fact([{k: x[k] for k in ("date", "type", "description", "url")} for x in dl], docurl, retrieved)
    if docs["external"]:
        rec["documents_external"] = docs["external"]
    if conditions:
        rec["decision_notice"] = _notice(cli, keyval, cutoff, save_dir, a2.get("ref"))
    return {"status": "ok", "council": key, "council_name": COUNCILS[key]["name"], "cutoff": c,
            "retrieved": retrieved, "application": rec}


def which_council(postcode: str, session=None) -> dict:
    """Free postcodes.io lookup -> council key (no sign-up)."""
    retrieved = now_iso()
    pc = re.sub(r"\s+", "", postcode or "").upper()
    url = f"https://api.postcodes.io/postcodes/{pc}"
    if requests is None:
        return unavailable("no_requests", "pip install requests")
    try:
        r = (session or requests).get(url, timeout=TIMEOUT, headers={"User-Agent": UA})
    except requests.RequestException as e:
        return unavailable("unreachable", str(e)[:160], source=url)
    if r.status_code == 404:
        return {"status": "not_found", "reason": "postcode not recognised", "source": url, "retrieved": retrieved}
    if r.status_code != 200:
        return unavailable(f"http_{r.status_code}", "", source=url)
    res = r.json().get("result") or {}
    district = res.get("admin_district")
    key = DISTRICTS.get(district)
    out = {"status": "ok" if key else "not_found", "postcode": fact(res.get("postcode"), url, retrieved),
           "admin_district": fact(district, url, retrieved), "council": key, "source": url, "retrieved": retrieved}
    if not key:
        out["reason"] = f"district '{district}' is not in the councils list"
    return out


PDATA = "https://www.planning.data.gov.uk/"
PDATA_SETS = ("planning-application", "article-4-direction-area")


def parse_pdata_entities(js: dict, url: str, retrieved: str) -> list[dict]:
    """planning.data.gov.uk entity.json -> list of facts (name, reference, dates, dataset). Pure."""
    out = []
    for e in (js or {}).get("entities", []) or []:
        out.append({k: fact(e.get(k), url, retrieved) for k in
                    ("dataset", "reference", "name", "start-date", "end-date", "entry-date") if e.get(k)}
                   | {"entity": e.get("entity")})
    return out


def planning_data_fallback(lat: float, lon: float, cutoff=None, session=None) -> dict:
    """Free national fallback when a council register is down: planning.data.gov.uk 'planning-application'
    (application points; empty for Lancashire when last checked) and 'article-4-direction-area' (Article 4
    directions remove permitted development rights, e.g. Class Q). Never a substitute for the council register."""
    retrieved = now_iso()
    if requests is None:
        return unavailable("no_requests", "pip install requests")
    sess = session or requests
    out = {"status": "ok", "source": PDATA, "retrieved": retrieved, "point": {"lat": lat, "lon": lon},
           "datasets": {}}
    for ds in PDATA_SETS:
        meta_url = f"{PDATA}dataset/{ds}.json"
        url = f"{PDATA}entity.json?dataset={ds}&latitude={lat}&longitude={lon}&limit=100"
        try:
            meta = sess.get(meta_url, timeout=60, headers={"User-Agent": UA}).json()
            count = meta.get("entity-count")
            if count == 0:
                out["datasets"][ds] = {"status": "unavailable", "reason": "dataset_empty",
                                       "detail": "dataset holds 0 records nationally", "source": meta_url,
                                       "retrieved": retrieved}
                continue
            r = sess.get(url, timeout=60, headers={"User-Agent": UA})
            if r.status_code != 200:
                out["datasets"][ds] = unavailable(f"http_{r.status_code}", r.text[:160], source=url)
                continue
            ents = parse_pdata_entities(r.json(), url, retrieved)
            c = _cut(cutoff)
            if c:
                ents = [e for e in ents if not (e.get("start-date") and e["start-date"]["value"] >= c)]
            out["datasets"][ds] = {"status": "ok" if ents else "not_found", "entities": ents, "source": url,
                                   "retrieved": retrieved,
                                   "note": "national coverage is partial; not_found is not proof of absence"}
        except (requests.RequestException, ValueError) as e:
            out["datasets"][ds] = unavailable("unreachable", f"{type(e).__name__}: {str(e)[:120]}", source=url)
    if all(v.get("status") == "unavailable" for v in out["datasets"].values()):
        out["status"] = "unavailable"
        out["reason"] = "planning.data.gov.uk gave nothing usable"
    return out


def point_for_postcode(postcode: str, session=None) -> dict:
    """postcodes.io centroid (free). Low precision for rural sites: use agents.facts.locate_site when it matters."""
    pc = re.sub(r"\s+", "", postcode or "").upper()
    url = f"https://api.postcodes.io/postcodes/{pc}"
    try:
        r = (session or requests).get(url, timeout=TIMEOUT, headers={"User-Agent": UA})
    except requests.RequestException as e:
        return unavailable("unreachable", str(e)[:160], source=url)
    if r.status_code != 200:
        return {"status": "not_found", "reason": f"postcode lookup HTTP {r.status_code}", "source": url,
                "retrieved": now_iso()}
    res = r.json().get("result") or {}
    return {"status": "ok", "lat": res.get("latitude"), "lon": res.get("longitude"), "source": url,
            "retrieved": now_iso(), "precision": "postcode centroid"}


def probe(session=None) -> dict:
    """Tries each council's simple search form. For council_register.md."""
    out = {}
    for key, c in COUNCILS.items():
        if c["system"] in LIST_SYSTEMS:
            try:
                rd = ListReader(key, session=session)
                if c["system"] == "preston_weekly":
                    n = len(parse_preston_index(rd.get(c["weekly_url"]), c["weekly_url"]))
                else:
                    n = sum(len(parse_rv_index(rd.get(u), u)) for u in c["lists"].values())
                out[key] = {"status": "ok" if n else "not_found", "system": c["system"], "weekly_lists": n}
            except RegisterError as e:
                out[key] = {"status": "unavailable", "reason": e.reason, "system": c["system"]}
            continue
        if c["system"] != "idox":
            out[key] = {"status": "not_idox", "search_url": c.get("search_url")}
            continue
        try:
            Idox(key, session=session).search_page("planning")
            out[key] = {"status": "ok", "base": c["base"]}
        except RegisterError as e:
            out[key] = {"status": "unavailable", "reason": e.reason, "detail": e.detail, "base": c["base"]}
    return {"retrieved": now_iso(), "councils": out}


# ---------------------------------------------------------------------------------------------------------------------
def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m agents.facts.council_register",
                                description="Planning history from Idox Public Access registers. JSON out.")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("councils", help="list councils; --probe tests each search form live")
    c.add_argument("--probe", action="store_true")
    w = sub.add_parser("which", help="postcode -> council (postcodes.io)")
    w.add_argument("postcode")
    s = sub.add_parser("search", help="search by address, postcode, keyword or reference")
    s.add_argument("council"); s.add_argument("query")
    s.add_argument("--cutoff", help="YYYY-MM-DD: drop applications received on/after, hide later decisions")
    s.add_argument("--details", type=int, default=25, help="open this many applications for decision/type (0=list)")
    s.add_argument("--conditions", action="store_true", help="download decision notices and extract conditions")
    s.add_argument("--max", type=int, default=200)
    s.add_argument("--weeks", type=int, default=26, help="Preston/Ribble Valley: weekly lists to read (0 = all)")
    s.add_argument("--radius", type=float, default=150.0, help="Ribble Valley: grid-ref match radius (m)")
    s.add_argument("--en", nargs=2, type=float, help="Ribble Valley: site easting northing for the radius match")
    f = sub.add_parser("fallback", help="planning.data.gov.uk at a point (when the council register is down)")
    f.add_argument("--postcode"); f.add_argument("--lat", type=float); f.add_argument("--lon", type=float)
    f.add_argument("--cutoff")
    a = sub.add_parser("app", help="one application by --ref or --keyval")
    a.add_argument("council"); a.add_argument("--ref"); a.add_argument("--keyval")
    a.add_argument("--cutoff"); a.add_argument("--no-conditions", action="store_true")
    for x in (s, a):
        x.add_argument("--save-dir", help="save decision notice PDFs here (client material: output/blindtests only)")
    for x in (c, w, s, a, f):
        x.add_argument("--out", help="write JSON here as well as stdout")
    args = p.parse_args(argv)

    if args.cmd == "councils":
        res = probe() if args.probe else {"councils": COUNCILS}
    elif args.cmd == "which":
        res = which_council(args.postcode)
    elif args.cmd == "fallback":
        if args.lat is not None and args.lon is not None:
            res = planning_data_fallback(args.lat, args.lon, cutoff=args.cutoff)
        elif args.postcode:
            pt = point_for_postcode(args.postcode)
            res = planning_data_fallback(pt["lat"], pt["lon"], cutoff=args.cutoff) if pt["status"] == "ok" else pt
            if pt["status"] == "ok":
                res["point_source"] = pt
        else:
            p.error("fallback needs --postcode or --lat and --lon")
    elif args.cmd == "search":
        res = search(args.council, args.query, cutoff=args.cutoff, details=args.details,
                     conditions=args.conditions, save_dir=args.save_dir, max_results=args.max,
                     weeks=args.weeks, radius=args.radius, en=args.en)
    else:
        if not (args.ref or args.keyval):
            p.error("app needs --ref or --keyval")
        res = application(args.council, ref=args.ref, keyval=args.keyval, cutoff=args.cutoff,
                          conditions=not args.no_conditions, save_dir=args.save_dir)
    txt = json.dumps(res, indent=2, ensure_ascii=False)
    if getattr(args, "out", None):
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(txt, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(txt)
    return 0 if res.get("status", "ok") in ("ok",) or args.cmd == "councils" else 2


if __name__ == "__main__":
    sys.exit(main())

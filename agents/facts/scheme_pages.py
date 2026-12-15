"""scheme_pages: GOV.UK scheme guidance and Companies House details for the report-pack agent.

    from agents.facts.scheme_pages import scheme_text, companies
    pages = scheme_text("sfi_advice_letter")     # {"pages": [{"title", "url", "updated", "text"}], "failed": [...]}
    co = companies("Smith Farms Ltd")            # {"facts": [{"topic", "text", "source", "confidence"}], "failed": [...]}

scheme_text reads the GOV.UK pages listed for a kit in config/scheme_pages.json through the free content API
(https://www.gov.uk/api/content/<path>), turns the HTML into plain text, keeps only the listed sections if any, and
caps each page and the total. Pages are cached for a day per path; a stale cache is used if GOV.UK is down.

companies looks a name up on the free Companies House API. It needs COMPANIES_HOUSE_KEY (a free key). Only a name
that is the same after tidying Ltd/Limited/LLP/& gives facts; anything else goes to a person.

Neither function raises: problems go in "failed" as {"topic", "reason"}.

CLI (from the emailsync folder):
    python -m agents.facts.scheme_pages --kit sfi_advice_letter
    python -m agents.facts.scheme_pages --company "Smith Farms Ltd"
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
CONFIG = ROOT / "config" / "scheme_pages.json"
SCHEME_CACHE = ROOT / "output" / "cache" / "scheme_pages"
COMPANY_CACHE = ROOT / "output" / "cache" / "companies_house"
GOVUK_API = "https://www.gov.uk/api/content"
CH_API = "https://api.company-information.service.gov.uk"
UA = {"User-Agent": "banks-facts/1.0 (python-requests)"}
PAGE_CAP = 12000      # characters of text per page
TOTAL_CAP = 40000     # characters of text per kit
CACHE_DAYS = 1
DIRECTOR_ROLES = {"director": "director", "corporate-director": "director", "llp-member": "member",
                  "llp-designated-member": "designated member", "corporate-llp-member": "member",
                  "corporate-llp-designated-member": "designated member"}


def _http():
    import requests
    return requests


def _today():
    return dt.date.today().isoformat()


def _src(name, url=None, retrieved=None):
    return ", ".join(x for x in (name, url, f"retrieved {(retrieved or _today())[:10]}") if x)


def _fact(topic, text, source, confidence):
    return {"topic": topic, "text": text, "source": source, "confidence": confidence}


# ------------------------------------------------------------------------------------------------ cache
def _cache_file(cache_dir, key):
    slug = re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-")[:80]
    return Path(cache_dir) / f"{slug}-{hashlib.sha1(key.encode()).hexdigest()[:8]}.json"


def _cache_read(path, max_days=CACHE_DAYS):
    """(data, fresh) from a cache file, or (None, False)."""
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        return d["data"], (time.time() - d["saved"]) < max_days * 86400
    except Exception:
        return None, False


def _cache_write(path, data):
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps({"saved": time.time(), "data": data}), encoding="utf-8")
    except Exception as e:
        print(f"scheme_pages: cache not written: {e}", file=sys.stderr)


# ------------------------------------------------------------------------------------------------ HTML to text
class _Text(HTMLParser):
    """Collects (heading level or 0, line) pairs from GOV.UK HTML."""
    BLOCK = {"p", "div", "br", "ul", "ol", "table", "tr", "section", "blockquote", "dl", "dt", "dd", "pre", "hr"}
    SKIP = {"script", "style", "noscript", "svg"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines, self.buf, self.level, self.skip = [], [], 0, 0

    def _flush(self):
        text = re.sub(r"\s+", " ", "".join(self.buf)).strip(" |")
        if text:
            self.lines.append((self.level, text))
        self.buf = []

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif re.fullmatch(r"h[1-6]", tag):
            self._flush()
            self.level = int(tag[1])
        elif tag == "li":
            self._flush()
            self.buf.append("- ")
        elif tag in ("td", "th"):
            self.buf.append(" | ")
        elif tag in self.BLOCK:
            self._flush()

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif re.fullmatch(r"h[1-6]", tag):
            self._flush()
            self.level = 0
        elif tag in self.BLOCK or tag == "li":
            self._flush()

    def handle_data(self, data):
        if not self.skip:
            self.buf.append(data)


def html_lines(html):
    """GOV.UK HTML -> [(heading level or 0, text line), ...]."""
    p = _Text()
    p.feed(html or "")
    p.close()
    p._flush()
    return p.lines


def html_text(html):
    """GOV.UK HTML -> plain text, headings on their own lines."""
    return "\n".join(t for _, t in html_lines(html))


def _starts(heading, want):
    """True if heading starts with want and the next character is not a letter, digit or dot ('1.' is not '1.1')."""
    h, w = heading.strip().lower(), want.strip().lower()
    return h.startswith(w) and (len(h) == len(w) or not (h[len(w)].isalnum() or h[len(w)] == "."))


def pick_sections(lines, sections):
    """Keep only the lines under headings that start with one of sections (each up to the next heading as big)."""
    if not sections:
        return lines
    out, keep_to = [], None
    for lvl, text in lines:
        if lvl and keep_to is not None and lvl <= keep_to:
            keep_to = None
        if lvl and keep_to is None and any(_starts(text, s) for s in sections):
            keep_to = lvl
        if keep_to is not None:
            out.append((lvl, text))
    return out


def _cap_text(text, cap):
    if len(text) <= cap:
        return text
    cut = text.rfind("\n", 0, cap)
    return text[:cut if cut > cap * 0.8 else cap].rstrip() + "\n[... cut to fit]"


# ------------------------------------------------------------------------------------------------ GOV.UK
def _html_of(body):
    """details.body is a string or a list of {content_type, content}; return the HTML."""
    if isinstance(body, str):
        return body
    if isinstance(body, list):
        for b in body:
            if isinstance(b, dict) and b.get("content_type") == "text/html":
                return b.get("content") or ""
    return ""


def page_from_api(d, path):
    """Content API JSON -> {"title", "url", "updated", "html"} (body, parts and attachment titles)."""
    det = d.get("details") or {}
    html = [_html_of(det.get("body"))]
    for part in det.get("parts") or []:
        html.append(f"<h2>{part.get('title') or ''}</h2>" + _html_of(part.get("body")))
    att = [a.get("title") for a in det.get("attachments") or [] if isinstance(a, dict) and a.get("title")]
    if att:
        html.append("<h2>Documents on this page</h2><ul>" + "".join(f"<li>{t}</li>" for t in att) + "</ul>")
    return {"title": (d.get("title") or "").strip(), "url": "https://www.gov.uk" + path,
            "updated": (d.get("public_updated_at") or d.get("updated_at") or "")[:10], "html": "".join(html)}


def _fetch_page(path, cache_dir, timeout):
    """(page or None, reason). Fresh cache first, then GOV.UK, then a stale cache."""
    cf = _cache_file(cache_dir, path)
    cached, fresh = _cache_read(cf)
    if cached and fresh:
        return cached, None
    try:
        r = _http().get(GOVUK_API + path, headers=UA, timeout=timeout)
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
        d = r.json()
        if d.get("schema_name") == "redirect" or d.get("document_type") == "redirect":
            raise RuntimeError("page is a redirect")
        page = page_from_api(d, path)
        _cache_write(cf, page)
        return page, None
    except Exception as e:
        if cached:
            return cached, None
        return None, f"{path}: {e}"


def kit_pages(kit, config=None):
    """The configured page list for a kit, or [] if none."""
    try:
        cfg = config if config is not None else json.loads(CONFIG.read_text(encoding="utf-8"))
    except Exception:
        return []
    pages = cfg.get(kit)
    return pages if isinstance(pages, list) else []


def scheme_text(kit, cache_dir=SCHEME_CACHE, timeout=20, config=None, page_cap=PAGE_CAP, total_cap=TOTAL_CAP):
    """GOV.UK guidance text for a kit: {"pages": [{"title", "url", "updated", "text"}], "failed": [...]}.
    Never raises. config: optional dict in place of config/scheme_pages.json (tests)."""
    out = {"pages": [], "failed": []}
    try:
        listed = kit_pages(kit, config)
        if not listed:
            out["failed"].append({"topic": "schemes", "reason": f"no GOV.UK pages listed for {kit}"})
            return out
        used = 0
        for entry in listed:
            path = entry.get("path") or ""
            if used >= total_cap:
                out["failed"].append({"topic": "schemes", "reason": f"{path}: left out, text limit reached"})
                continue
            page, why = _fetch_page(path, cache_dir, timeout)
            if page is None:
                out["failed"].append({"topic": "schemes", "reason": why})
                continue
            lines = pick_sections(html_lines(page.get("html")), entry.get("sections"))
            text = "\n".join(t for _, t in lines)
            if not text.strip():
                out["failed"].append({"topic": "schemes", "reason": f"{path}: no text found"
                                      + (" in the listed sections" if entry.get("sections") else "")})
                continue
            text = _cap_text(text, min(page_cap, total_cap - used))
            used += len(text)
            out["pages"].append({"title": page.get("title"), "url": page.get("url"),
                                 "updated": page.get("updated"), "text": text})
    except Exception as e:
        out["failed"].append({"topic": "schemes", "reason": f"error: {e}"})
    return out


# ------------------------------------------------------------------------------------------------ Companies House
SUFFIXES = [(r"\blimited liability partnership\b", "llp"), (r"\bpublic limited company\b", "plc"),
            (r"\blimited\b", "ltd"), (r"\bl\s?t\s?d\b", "ltd"), (r"\bl\s?l\s?p\b", "llp")]


def norm_name(name):
    """Company name -> comparable form: lower case, & as and, Limited as ltd, no punctuation."""
    s = (name or "").lower().replace("&", " and ")
    s = re.sub(r"[.,'\"()\-]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    for pat, rep in SUFFIXES:
        s = re.sub(pat, rep, s)
    return s


def _base(n):
    """Normalised name without its ltd/llp/plc ending."""
    return re.sub(r"\s(ltd|llp|plc)$", "", n).strip()


def match_company(name, items):
    """(item or None, reason). Only a name that is equal after tidying counts; two equal names count as no match."""
    want = norm_name(name)
    if not want:
        return None, "no company name given"
    same = [i for i in items if norm_name(i.get("title")) == want]
    if not same and want == _base(want):        # name given without Ltd/LLP: allow any one ending
        same = [i for i in items if _base(norm_name(i.get("title"))) == want]
    if len(same) == 1:
        return same[0], None
    if len(same) > 1:
        return None, f"no exact match: {len(same)} companies are called {name}"
    near = ", ".join(i.get("title") or "?" for i in items[:3])
    return None, "no exact match" + (f" (nearest: {near})" if near else "")


def _ch_get(path, key, timeout, params=None):
    r = _http().get(CH_API + path, params=params, auth=(key, ""), headers=UA, timeout=timeout)
    if r.status_code == 401:
        raise RuntimeError("Companies House key refused (HTTP 401)")
    if r.status_code == 429:
        raise RuntimeError("Companies House rate limit hit (HTTP 429)")
    if r.status_code != 200:
        raise RuntimeError(f"Companies House HTTP {r.status_code} for {path}")
    return r.json()


def _address(a):
    keys = ("care_of", "po_box", "premises", "address_line_1", "address_line_2", "locality", "region",
            "postal_code", "country")
    return ", ".join(str(a[k]).strip() for k in keys if a.get(k))


def company_facts(profile, officers, retrieved=None):
    """Companies House profile + officers JSON -> facts."""
    no = profile.get("company_number")
    url = f"https://find-and-update.company-information.service.gov.uk/company/{no}"
    src = _src("Companies House", url, retrieved)
    name = profile.get("company_name") or ""
    facts = [_fact("Company number", f"{name} is company number {no} at Companies House.", src, "high")]
    addr = _address(profile.get("registered_office_address") or {})
    if addr:
        facts.append(_fact("Registered office", f"Registered office of {name}: {addr}.", src, "high"))
    if profile.get("company_status"):
        facts.append(_fact("Company status", f"{name} status at Companies House: "
                           f"{profile['company_status'].replace('-', ' ')}.", src, "high"))
    if profile.get("date_of_creation"):
        facts.append(_fact("Incorporated", f"{name} was incorporated on {profile['date_of_creation']}.", src, "high"))
    people = [f"{o.get('name')} ({DIRECTOR_ROLES[o.get('officer_role')]})"
              for o in (officers or {}).get("items") or []
              if o.get("officer_role") in DIRECTOR_ROLES and not o.get("resigned_on") and o.get("name")]
    if people:
        facts.append(_fact("Directors", f"Current directors or members of {name}: {'; '.join(people)}.", src, "high"))
    return facts


def companies(name, cache_dir=COMPANY_CACHE, timeout=15):
    """Companies House facts for a client name: {"facts": [...], "failed": [...]}. Never raises.
    Needs COMPANIES_HOUSE_KEY. Only an exact match (after tidying Ltd/Limited/LLP/&) gives facts."""
    out = {"facts": [], "failed": []}
    key = (os.environ.get("COMPANIES_HOUSE_KEY") or "").strip()
    if not key:
        out["failed"].append({"topic": "companies", "reason": "no Companies House key set"})
        return out
    if not norm_name(name):
        out["failed"].append({"topic": "companies", "reason": "no company name given"})
        return out
    cf = _cache_file(cache_dir, "company-" + norm_name(name))
    cached, fresh = _cache_read(cf)
    if cached and fresh:
        return cached
    try:
        found = _ch_get("/search/companies", key, timeout, {"q": name, "items_per_page": 20})
        item, why = match_company(name, found.get("items") or [])
        if item is None:
            out["failed"].append({"topic": "companies", "reason": why})
        else:
            no = item.get("company_number")
            profile = _ch_get(f"/company/{no}", key, timeout)
            try:
                officers = _ch_get(f"/company/{no}/officers", key, timeout, {"items_per_page": 50})
            except Exception as e:
                officers = {}
                out["failed"].append({"topic": "companies", "reason": f"directors not read: {e}"})
            out["facts"] = company_facts(profile, officers)
        _cache_write(cf, out)
    except Exception as e:
        if cached:
            return cached
        out["failed"].append({"topic": "companies", "reason": str(e)})
    return out


# ------------------------------------------------------------------------------------------------ CLI
def main(argv=None):
    ap = argparse.ArgumentParser(description="GOV.UK scheme pages and Companies House facts")
    ap.add_argument("--kit", help="kit name in config/scheme_pages.json")
    ap.add_argument("--company", help="company name to look up")
    a = ap.parse_args(argv)
    if a.kit:
        res = scheme_text(a.kit)
        for p in res["pages"]:
            print(f"== {p['title']} ({p['updated']}) {p['url']} [{len(p['text'])} chars]")
        print(json.dumps(res["failed"], indent=2))
    if a.company:
        print(json.dumps(companies(a.company), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

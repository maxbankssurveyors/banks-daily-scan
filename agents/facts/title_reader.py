"""Read HM Land Registry official copies (register and title plan PDFs) already in a job folder.

Free and local only: it parses PDFs on disk and never orders or downloads a title.
Every value carries its source (file URL, dataset, register "as at" date, date read) and the
register entry text it came from, quoted. Nothing is invented: a value that is not in the
register comes back as status 'not_found' with a reason; a file that cannot be read comes back
as status 'unavailable' with a reason.

Fixes it targets: missed easements, missed joint ownership, missed pre-emption/option rights,
and an applicant who is not the registered proprietor.

CLI (run from the emailsync folder):
    python -m agents.facts.title_reader <folder-or-pdf> [more...] [--applicant "Name"]
        [--cutoff YYYY-MM-DD] [--out result.json] [--render-plans DIR] [--summary]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

TOOL = "agents.facts.title_reader"
VERSION = "1.0"
DATASET_REGISTER = "HM Land Registry official copy of the register of title (local PDF in job folder)"
DATASET_PLAN = "HM Land Registry official copy of the title plan (local PDF in job folder)"
DATASET_DEED = "HM Land Registry official copy of a filed deed (local PDF in job folder)"

TITLE_NO = r"[A-Z]{1,3}\d{4,7}"
TITLE_NO_RE = re.compile(rf"\b({TITLE_NO})\b")
MONTHS = {m: i for i, m in enumerate(
    ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], 1)}

# ---------------------------------------------------------------- PDF text (the only impure part)

LONG_PREFIX = "\\\\?\\"


def long_path(path) -> Path:
    r"""On Windows, prefix \\?\ so paths over 260 characters (deep OneDrive job folders) still open."""
    p = Path(path)
    if os.name != "nt" or str(p).startswith(LONG_PREFIX):
        return p
    return Path(LONG_PREFIX + str(p.resolve()))


def plain_path(path) -> Path:
    s = str(path)
    return Path(s[len(LONG_PREFIX):]) if s.startswith(LONG_PREFIX) else Path(s)


def read_pdf_text(path) -> tuple[list[str], str | None]:
    """Return (page texts, error). Tries PyMuPDF, then pypdf. Error is a reason string or None."""
    path = long_path(path)
    if not path.exists():
        return [], f"file not found: {path.name}"
    err = None
    try:
        try:
            import pymupdf as fitz  # newer name
        except ImportError:
            import fitz  # type: ignore
        with fitz.open(str(path)) as doc:
            return [p.get_text() for p in doc], None
    except Exception as e:  # noqa: BLE001 - fall back to pypdf
        err = f"PyMuPDF failed: {e}"
    try:
        from pypdf import PdfReader
        r = PdfReader(str(path))
        return [(p.extract_text() or "") for p in r.pages], None
    except Exception as e:  # noqa: BLE001
        return [], f"{err}; pypdf failed: {e}" if err else f"pypdf failed: {e}"


# ---------------------------------------------------------------- pure helpers

def make_source(path, dataset: str, retrieved: str, as_at: str | None = None, issued: str | None = None) -> dict:
    p = plain_path(path)
    try:
        url = (p if p.is_absolute() else Path(os.path.abspath(p))).as_uri()
    except ValueError:
        url = str(p)
    s = {"dataset": dataset, "url": url, "file": p.name, "retrieved": retrieved}
    if as_at:
        s["register_as_at"] = as_at
    if issued:
        s["issued"] = issued
    return s


def fact(value, source: dict, quote: str | None = None, entry: str | None = None) -> dict:
    d = {"status": "found", "value": value, "source": source}
    if entry:
        d["entry"] = entry
    if quote is not None:
        d["quote"] = quote
    return d


def missing(reason: str, source: dict | None = None, status: str = "not_found") -> dict:
    d = {"status": status, "value": None, "reason": reason}
    if source:
        d["source"] = source
    return d


def _squash(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def parse_hmlr_date(s: str | None) -> dt.date | None:
    """'24 NOV 2023', '24 Nov 2023', '24 November 2023', '24.11.2023' -> date."""
    if not s:
        return None
    s = s.strip()
    m = re.match(r"^(\d{1,2})\.(\d{1,2})\.(\d{4})$", s)
    if m:
        try:
            return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
    m = re.match(r"^(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3})[A-Za-z]*\s+(\d{4})$", s)
    if m and m.group(2).upper() in MONTHS:
        try:
            return dt.date(int(m.group(3)), MONTHS[m.group(2).upper()], int(m.group(1)))
        except ValueError:
            return None
    return None


def classify(text: str, name: str = "") -> str:
    """'register' | 'title_plan' | 'deed' | 'other' from the text and the file name."""
    low = text.lower()
    n = name.lower()
    m = re.search(r"official copy \(([^)]+)\)", n)
    if m and m.group(1).strip() not in ("register", "title plan"):
        return "deed"
    if ("proprietorship register" in low or "caution register" in low) and "title number" in low:
        return "register"
    if "official copy (register)" in n and "title number" in low:
        return "register"
    if "title plan" in n or ("title plan" in low and ("official copy" in low or "title number" in low)):
        return "title_plan"
    if re.search(r"\b(tp|plan)\b", n) and TITLE_NO_RE.search(name.upper()):
        return "title_plan"
    if "official copy (register)" in n:
        return "register"   # register file whose text layer is missing
    return "other"


def title_from_name(name: str) -> str | None:
    hits = TITLE_NO_RE.findall(Path(name).stem.upper())
    return hits[-1] if hits else None


# ---------------------------------------------------------------- register parsing

SECTION_RE = re.compile(r"^([ABC]):\s*(Caution Property|Property|Proprietorship|Cautioner'?s|Charges)\s+Register(\s+continued)?\s*$", re.I)
SCHEDULE_RE = re.compile(r"^Schedule of .+$", re.I)
NOISE_RE = [
    re.compile(r"^\d+\s+of\s+\d+$"),
    re.compile(rf"^Title number\s+{TITLE_NO}$"),
    re.compile(r"^End of (?:caution )?register$", re.I),
    re.compile(r"^This register (describes|specifies|contains)", re.I),
    re.compile(r"^any entries that affect the right of disposal\.?$", re.I),
    re.compile(r"^Containing a description of the legal estate", re.I),
]
ENTRY_START_RE = re.compile(r"^(\d{1,3})(?:\s+(\(\d\d\.\s?\d\d\.\s?\d{4}\).*))?$")
ENTRY_DATE_RE = re.compile(r"^\((\d\d)\.\s?(\d\d)\.\s?(\d{4})\)\s*")

KIND_RULES = [
    # (kind, regex on squashed lower text, sections it applies to or None for all)
    ("registered_charge", re.compile(r"\bregistered charge\b"), "C"),
    ("restriction", re.compile(r"^restriction\b|\brestriction\s*[:\-]"), None),
    ("notice", re.compile(r"\b(unilateral notice|agreed notice|notice of (?:an? )?(?:option|lease|agreement|deed|home rights|pending|estate contract)|home rights|caution against dealings)|^beneficiary\s*:"), None),
    ("restrictive_covenant", re.compile(r"\brestrictive covenants?\b|\bcovenants?\b|\bstipulations\b"), None),
    ("easement_benefit", re.compile(r"\bhas the benefit of\b|\bbenefit of the (?:following )?rights?\b|\btogether with\b|\brights? granted (?:by|for the benefit|in clause)"), None),
    ("easement_burden", re.compile(r"\b(?:is|are) subject to\b.*\brights?\b|\bsubject to the (?:following )?rights?\b|\brights? reserved\b|\bexcept(?:ing)? and reserving\b|\bgrants? (?:a |the )?rights?\b|\bgrant of (?:a |an )?(?:easement|right|wayleave)|\brights? of way\b|\bexceptions? and reservations?\b"), None),
    ("pre_emption_option", re.compile(r"pre-?\s?emption|right of first refusal|\boption\b|\boption to (?:purchase|acquire|buy)|right to buy"), None),
    ("overage", re.compile(r"\boverage\b|\bclawback\b|\buplift\b"), None),
    ("wayleave_utility", re.compile(
        r"wayleave|pipe-?\s?line|overhead (?:electric|power|line|cable)|electric(?:ity)? (?:line|cable|board|company|supply)"
        r"|electricity board|national grid|united utilities|north west water|norweb|electricity north west|cadent|transco"
        r"|british gas|gas (?:main|pipe)|water main|telecom|imperial chemical|substation|pylon|electric(?:ity)? cable"), None),
    ("mines_minerals", re.compile(r"\bmines? and minerals\b|\bminerals\b|\bcopyhold\b|\bmanorial\b|lord of the manor|rights saved to the lord"), None),
    ("lease", re.compile(r"\blease\b|\bleases\b"), None),
    ("other_provision", re.compile(r"light (?:or|and) air|boundary structures|party (?:wall|fence)|section 62\b|agreed? and declared?"
                                   r"|dedicated for highway|highway purposes|slopes or embankments|ownership of a ditch|provisions? as to"
                                   r"|creation (?:and/or passing )?of easements|rentcharge"), None),
    ("plan_change", re.compile(r"removed from this title|title plan has been (?:amended|revised|prepared)|new title plan"
                               r"|filed plan .*(?:amended|revised)|formerly registered under"), "A"),
    ("price_paid", re.compile(r"\bprice\b.*\bpaid\b|\bvalue\b.*\bwas\b.*£"), "B"),
    ("proprietor", re.compile(r"^(?:proprietor\(s\)|proprietors?|cautioners?)\s*(?::|\s(?=[A-Z]))", re.I), "B"),
    ("chargee", re.compile(r"^(?:proprietor\(s\)|proprietors?)\s*:"), "C"),
]


def _clean_lines(text: str) -> tuple[str, list[str]]:
    """Split register text into header text and body lines with page noise removed."""
    lines = [ln.strip() for ln in text.replace("\r", "").split("\n")]
    header, body, in_body = [], [], False
    for ln in lines:
        if not ln:
            continue
        if SECTION_RE.match(ln):
            in_body = True
        if not in_body:
            header.append(ln)
            continue
        if any(r.match(ln) for r in NOISE_RE):
            continue
        body.append(ln)
    return "\n".join(header), body


def _split_sections(body: list[str]) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    cur = None
    for ln in body:
        m = SECTION_RE.match(ln)
        if m:
            cur = m.group(1).upper()
            sections.setdefault(cur, [])
            continue
        if SCHEDULE_RE.match(ln) and cur:
            cur = f"{cur}:{_squash(ln)}"
            sections.setdefault(cur, [])
            continue
        if cur:
            sections[cur].append(ln)
    return sections


def _split_entries(lines: list[str]) -> tuple[list[str], list[dict]]:
    """Return (preamble lines, entries). Entries start with a line holding only the next number."""
    pre, entries, expected = [], [], 1
    cur = None
    for ln in lines:
        m = ENTRY_START_RE.match(ln)
        if m and int(m.group(1)) == expected:
            cur = {"number": expected, "lines": [m.group(2)] if m.group(2) else []}
            entries.append(cur)
            expected += 1
            continue
        (cur["lines"] if cur else pre).append(ln)
    out = []
    for e in entries:
        txt = _squash(" ".join(e["lines"]))
        dm = ENTRY_DATE_RE.match(txt)
        out.append({"number": e["number"], "date_entered": ".".join(dm.groups()) if dm else None,
                    "text": txt[dm.end():] if dm else txt})
    return pre, out


def entry_kinds(section: str, text: str) -> list[str]:
    low = text.lower()
    base = section.split(":")[0]
    kinds = []
    for kind, rx, only in KIND_RULES:
        if only and only != base:
            continue
        if rx.search(low):
            kinds.append(kind)
    if base == "A" and "easement_benefit" not in kinds and re.search(r"\brights?\b", low) and "benefit" in low:
        kinds.append("easement_benefit")
    if "lease" not in kinds and "lease" in section.lower():
        kinds.append("lease")   # row of a 'Schedule of notices of leases'
    if "restrictive_covenant" in kinds and "restrictive" not in low:
        kinds[kinds.index("restrictive_covenant")] = "covenant"
    if "pre_emption_option" in kinds and re.search(r"\boption\b", low) and not re.search(
            r"pre-?\s?emption|first refusal|option to|option (?:agreement|deed)|an option|the option|notice of (?:an? )?option", low):
        kinds.remove("pre_emption_option")   # 'option' in a non-option sense
    return kinds


def proprietor_names(text: str) -> list[str]:
    """Pull UPPER CASE proprietor names out of a 'PROPRIETOR: A and B of addr' entry."""
    body = re.sub(r"^\s*(?:proprietor\(s\)|proprietors?|cautioners?)\s*:?\s*", "", text, flags=re.I)
    body = re.sub(r"\s*%\s*AND\s*%\s*", " and ", body).replace("%", " ")
    tokens = re.findall(r"\(?[^\s]+", body)
    spans, cur = [], []

    def is_name_token(tok: str) -> bool:
        t = tok.strip("(),.;:")
        if t == "&":
            return True
        letters = [c for c in t if c.isalpha()]
        if not letters:
            return False
        up = sum(c.isupper() for c in letters)
        if len(letters) >= 3:
            return up >= len(letters) - 1
        return up == len(letters)

    # A name starts the entry or follows 'and' or a comma; upper-case words inside an
    # address ('of Example ABCFC', 'of Smith & Co LLP') follow other words and are skipped.
    prev, allowed = None, False
    for tok in tokens:
        if is_name_token(tok):
            if not cur:
                allowed = prev is None or prev.lower() == "and" or prev.endswith((",", ";"))
            cur.append(tok.strip(",;:"))
            if tok.endswith((",", ";")):
                if allowed:
                    spans.append(cur)
                cur = []
        else:
            if cur and allowed:
                spans.append(cur)
            cur = []
        prev = tok
    if cur and allowed:
        spans.append(cur)
    names = []
    for sp in spans:
        name = " ".join(sp).strip(" .")
        if not name or name in ("&",):
            continue
        if len(sp) == 1 and not re.search(r"(LIMITED|LTD|PLC|LLP|COUNCIL|TRUST)$", name):
            continue   # PO, UK, a club initialism inside an address
        if re.fullmatch(r"[A-Z]{1,2}\d[A-Z\d]?(?: \d[A-Z]{2})?", name):
            continue   # postcode
        names.append(name)
    return names


def _section_title(key: str) -> str:
    base = key.split(":")[0]
    name = {"A": "Property Register", "B": "Proprietorship Register", "C": "Charges Register"}[base]
    return name + (f" ({key.split(':', 1)[1]})" if ":" in key else "")


def parse_register_text(text: str, source: dict, applicant: str | None = None) -> dict:
    """Parse the text of one official copy of the register. Pure: text in, dict out."""
    header, body = _clean_lines(text)
    out: dict = {"kind": "register", "source": source}
    if not body:
        out["status"] = "unavailable"
        alpha = sum(ch.isalpha() for ch in text)
        ctrl = sum(ord(ch) < 32 and ord(ch) not in (9, 10, 13) for ch in text)
        if alpha < 50:
            why = "no text layer (scanned image)"
        elif ctrl > alpha:
            why = "text layer garbled (embedded font encoding)"
        else:
            why = "no register sections (A/B/C) found in the text"
        out["reason"] = why + ". Fallback: render the pages and read by eye, or ask for a fresh official copy from the client/solicitor."
        return out
    hdr = _squash(header + " " + " ".join(body[:3]))
    m = re.search(rf"Title number\s+({TITLE_NO})", text)
    out["title_number"] = fact(m.group(1), source, m.group(0)) if m else missing("no 'Title number' line", source)
    m = re.search(r"Edition date\s+(\d\d\.\d\d\.\d{4})", hdr)
    out["edition_date"] = fact(m.group(1), source, m.group(0)) if m else missing("no edition date", source)
    m = re.search(r"register of title on\s+(\d{1,2} [A-Za-z]{3} \d{4})(?: at (\d\d:\d\d:\d\d))?", hdr)
    out["register_as_at"] = fact(m.group(1) + (f" {m.group(2)}" if m.group(2) else ""), source, m.group(0)) if m \
        else missing("no 'entries on the register of title on' date", source)
    m = re.search(r"dealt with by (?:the )?HM Land Registry,?\s+(.+?Office)", hdr)
    out["land_registry_office"] = fact(m.group(1), source, m.group(0)) if m else missing("office not stated", source)

    caution = bool(re.search(r"caution register|cautioner's register", text, re.I))
    out["register_type"] = "caution_against_first_registration" if caution else "registered_title"
    sections = _split_sections(body)
    entries = []
    preambles = {}
    for key, lines in sections.items():
        pre, ents = _split_entries(lines)
        preambles[key] = pre
        for e in ents:
            ref = f"{key.split(':')[0]}{e['number']}" if ":" not in key else f"{key}#{e['number']}"
            e.update({"section": _section_title(key), "ref": ref, "kinds": entry_kinds(key, e["text"])})
            entries.append(e)
    out["entries"] = entries

    def cite(e):
        return {"entry": e["ref"], "date_entered": e["date_entered"], "quote": e["text"], "source": source}

    a = [e for e in entries if e["ref"].startswith("A") and "#" not in e["ref"]]
    b = [e for e in entries if e["ref"].startswith("B") and "#" not in e["ref"]]
    c = [e for e in entries if e["ref"].startswith("C") and "#" not in e["ref"]]

    # Property register
    pre_a = [ln for ln in preambles.get("A", []) if re.fullmatch(r"[A-Z][A-Z ,:&'.\-]+", ln)]
    out["administrative_area"] = fact(pre_a[0], source, pre_a[0]) if pre_a else missing("no area line above entry A1", source)
    if a:
        e = a[0]
        tm = re.search(r"\b(Freehold|Leasehold)\b", e["text"])
        out["tenure"] = fact(tm.group(1), source, e["text"], e["ref"]) if tm else missing("tenure word not in A1", source)
        out["property_description"] = fact(e["text"], source, e["text"], e["ref"])
    else:
        out["tenure"] = missing("no Property Register entries", source)
        out["property_description"] = missing("no Property Register entries", source)

    # Proprietorship register
    pre_b = _squash(" ".join(preambles.get("B", [])))
    cm = re.search(r"\b(Title (?:absolute|possessory|good leasehold|qualified)|(?:Absolute|Possessory|Good leasehold|Qualified) title)\b", pre_b, re.I)
    out["class_of_title"] = fact(cm.group(1), source, cm.group(0)) if cm else missing("class of title line not found in B", source)

    props = [e for e in b if "proprietor" in e["kinds"]]
    names, people = [], []
    for e in props:
        ns = proprietor_names(e["text"])
        names.extend(ns)
        regs = re.findall(r"Co\.?\s*Regn\.?\s*No\.?\s*([A-Z0-9]+)", e["text"])
        people.append({"names": ns, "company_numbers": regs, **cite(e)})
    if props:
        out["proprietors"] = {"status": "found", "value": names, "entries": people, "source": source}
        tic = [e for e in b if re.search(r"no disposition by a sole proprietor", e["text"], re.I)]
        joint_q = "; ".join(p["quote"] for p in people)
        out["joint_proprietors"] = fact(len(names) > 1, source, joint_q, ",".join(p["entry"] for p in people))
        out["joint_proprietors"]["count"] = len(names)
        out["tenants_in_common_restriction"] = (
            fact(True, source, tic[0]["text"], tic[0]["ref"]) if tic
            else missing("no 'sole proprietor' (Form A) restriction: joint tenancy or sole owner", source))
        if not names:
            out["proprietors"]["status"] = "partial"
            out["proprietors"]["reason"] = "proprietor entry found but names not in UPPER CASE; read the quote"
    else:
        out["proprietors"] = missing("no PROPRIETOR entry in B", source)
        out["joint_proprietors"] = missing("no PROPRIETOR entry in B", source)
        out["tenants_in_common_restriction"] = missing("no PROPRIETOR entry in B", source)

    prices = []
    for e in b:
        if "price_paid" not in e["kinds"]:
            continue
        pm = re.search(r"paid on (\d{1,2}(?:st|nd|rd|th)? \w+ \d{4})\s.*?(£[\d,]+(?:\.\d\d)?)", e["text"])
        vm = re.search(r"value as at (\d{1,2} \w+ \d{4}).*?(£[\d,]+(?:\.\d\d)?(?: and £[\d,]+(?:\.\d\d)?)?)", e["text"])
        if pm:
            prices.append({"type": "price_paid", "amount": pm.group(2), "date": pm.group(1), **cite(e)})
        elif vm:
            prices.append({"type": "value_stated", "amount": vm.group(2), "date": vm.group(1), **cite(e)})
        else:
            prices.append({"type": "unparsed", "amount": None, "date": None, **cite(e)})
    out["price_paid"] = ({"status": "found", "value": prices, "source": source} if prices
                         else missing("no price paid entry in B (common for older or inherited titles)", source))

    def group(kind, label, pool=None, section_filter=None):
        pool = entries if pool is None else pool
        items = [cite(e) for e in pool if kind in e["kinds"] and (section_filter is None or e["ref"][0] in section_filter)]
        return ({"status": "found", "count": len(items), "items": items}
                if items else {"status": "not_found", "count": 0, "items": [], "reason": f"no {label} entries in register"})

    # Charges: pair REGISTERED CHARGE with next 'Proprietor:' entry
    charges = []
    for i, e in enumerate(c):
        if "registered_charge" in e["kinds"]:
            lender = None
            for f in c[i + 1:i + 3]:
                if "chargee" in f["kinds"]:
                    lender = {"names": proprietor_names(f["text"]), **cite(f)}
                    break
            charges.append({**cite(e), "lender": lender})
    out["charges"] = ({"status": "found", "count": len(charges), "items": charges} if charges
                      else {"status": "not_found", "count": 0, "items": [], "reason": "no registered charge in C"})
    out["restrictions"] = group("restriction", "restriction")
    out["notices"] = group("notice", "notice")
    out["restrictive_covenants"] = group("restrictive_covenant", "restrictive covenant")
    out["other_covenants"] = group("covenant", "non-restrictive covenant")
    out["easements_granted"] = group("easement_benefit", "rights-granted (benefit)")
    out["easements_reserved"] = group("easement_burden", "rights-reserved/subject-to (burden)")
    out["pre_emption_option"] = group("pre_emption_option", "pre-emption/option")
    out["overage"] = group("overage", "overage/clawback")
    out["wayleaves_utilities"] = group("wayleave_utility", "wayleave/utility")
    out["mines_minerals"] = group("mines_minerals", "mines/minerals/manorial")
    out["leases"] = group("lease", "lease")
    out["other_provisions"] = group("other_provision", "light/air, boundary, party wall, s.62 or highway provision")
    out["title_plan_changes"] = group("plan_change", "title plan change")
    out["unclassified_entries"] = [cite(e) for e in entries if not e["kinds"] and e["ref"] != "A1"]

    own = out["title_number"].get("value")
    refs = sorted({t for e in entries for t in re.findall(rf"title (?:number|no\.?)\s*({TITLE_NO})", e["text"], re.I)} - {own})
    out["referenced_titles"] = refs

    warnings = []
    if out["joint_proprietors"].get("value") and not caution:
        warnings.append(f"Joint proprietors ({len(names)}): all must sign/consent.")
    if out["pre_emption_option"]["count"]:
        warnings.append("Pre-emption/option entry on the register: check terms before any sale or grant.")
    if out["easements_reserved"]["count"]:
        warnings.append("Land is subject to third-party rights: see easements_reserved.")
    if out["wayleaves_utilities"]["count"]:
        warnings.append("Utility/wayleave entries: see wayleaves_utilities.")
    if out["class_of_title"].get("value") and "absolute" not in out["class_of_title"]["value"].lower():
        warnings.append(f"Class of title is {out['class_of_title']['value']}, not absolute.")
    if applicant:
        chk = check_applicant(names, applicant)
        out["applicant_check"] = chk
        if chk["status"] != "match":
            warnings.append(chk["message"])
    if caution:
        warnings.insert(0, "Caution against first registration: the land is UNREGISTERED. Names in 'proprietors' are "
                           "cautioners, not owners. Get the deeds (conveyances) from the client or solicitor.")
        out["class_of_title"] = missing("caution register has no class of title (land unregistered)", source)
    if len(body) > 40 and sum(len(ln.split()) for ln in body) / len(body) < 2.5:
        warnings.insert(0, "Register text comes from an OCR'd scan (broken lines/spelling): check every quote and name against the PDF.")
        out["ocr_text"] = True
    out["warnings"] = warnings
    out["status"] = "ok"
    return out


def _name_tokens(name: str) -> list[str]:
    stop = {"mr", "mrs", "ms", "miss", "dr", "and", "the", "of", "ltd", "limited", "plc", "llp", "&", "sons", "son"}
    return [t for t in re.findall(r"[a-z']+", name.lower()) if t not in stop and len(t) > 1]


def check_applicant(proprietors: list[str], applicant: str) -> dict:
    """Compare the applicant/client name with the registered proprietors. Pure."""
    if not proprietors:
        return {"status": "unavailable", "applicant": applicant, "message": "No proprietor names read: compare by eye."}
    a = set(_name_tokens(applicant))
    best, how = None, "mismatch"
    for p in proprietors:
        pt = set(_name_tokens(p))
        if a and a <= pt or (pt and pt <= a):
            best, how = p, "match"
            break
        if a & pt and how != "match":
            best, how = p, "partial"
    if how == "match":
        msg = f"Applicant matches registered proprietor {best}."
        if len(proprietors) > 1:
            msg += f" Note {len(proprietors)} proprietors: the others must also consent."
            how = "match"
    elif how == "partial":
        msg = (f"Applicant '{applicant}' only partly matches proprietor {best}: check it is the same person "
               "or a relative/company, and who must sign.")
    else:
        msg = (f"Applicant '{applicant}' is not a registered proprietor ({'; '.join(proprietors)}). "
               "Check authority: tenant, agent, buyer not yet registered, or wrong title.")
    return {"status": how, "applicant": applicant, "proprietors": proprietors, "matched": best, "message": msg}


def parse_title_plan_text(text: str, source: dict, name: str = "") -> dict:
    """Parse the notes page of an official copy of a title plan. The map itself is an image."""
    t = _squash(text)
    out: dict = {"kind": "title_plan", "source": source}
    m = re.search(rf"Title number:?\s*({TITLE_NO})", t)
    tn = m.group(1) if m else title_from_name(name)
    out["title_number"] = (fact(tn, source, m.group(0) if m else f"file name: {name}") if tn
                           else missing("no title number in text or file name", source))
    m = re.search(r"issued on (\d{1,2} \w+ \d{4}) shows the state of this title plan on (\d{1,2} \w+ \d{4})(?: at (\d\d:\d\d:\d\d))?", t)
    out["plan_as_at"] = fact(m.group(2) + (f" {m.group(3)}" if m.group(3) else ""), source, m.group(0)) if m \
        else missing("no 'state of this title plan on' date", source)
    m = re.search(r"dealt with by (?:the )?HM Land Registry,?\s+(.+?Office)", t)
    out["land_registry_office"] = fact(m.group(1).strip(), source, m.group(0)) if m else missing("office not stated", source)
    m = re.search(r"(?:Ordnance Survey map reference|OS map reference)\s*:?\s*([A-Z]{2}\s?\d{2,5}\s?\d{2,5}\w*)", t)
    out["os_map_reference"] = fact(m.group(1), source, m.group(0)) if m else missing("map reference is on the image, not in the text layer", source)
    m = re.search(r"Scale:?\s*(1:\s?\d[\d,]*)", t)
    out["scale"] = fact(m.group(1), source, m.group(0)) if m else missing("scale is on the image, not in the text layer", source)
    m = re.search(r"Administrative area:?\s*(.+?)(?:\s{2,}|Ordnance|Scale|$)", t)
    out["administrative_area"] = fact(m.group(1).strip(), source, m.group(0)) if m else missing("area is on the image", source)
    out["boundary"] = missing("title plan boundary is drawn as an image: render the page and read by eye "
                              "(general boundaries only, s.60 LRA 2002)", source, status="unavailable")
    out["status"] = "ok" if tn else "unavailable"
    return out


# ---------------------------------------------------------------- files and folders

def _today() -> str:
    return dt.date.today().isoformat()


def read_file(path, retrieved: str | None = None, applicant: str | None = None, pages=None) -> dict:
    """Read one PDF and parse it according to what it is. `pages` lets tests pass text in."""
    path = Path(path)
    retrieved = retrieved or _today()
    err = None
    if pages is None:
        pages, err = read_pdf_text(path)
    text = "\n".join(pages)
    kind = classify(text, path.name)
    if err:
        src = make_source(path, DATASET_REGISTER, retrieved)
        return {"kind": kind, "status": "unavailable", "reason": err, "source": src,
                "title_number": title_from_name(path.name)}
    if kind == "register":
        as_at = re.search(r"register of title on\s+(\d{1,2} [A-Za-z]{3} \d{4})(?: at (\d\d:\d\d:\d\d))?", _squash(text))
        issued = re.search(r"Issued on (\d{1,2} \w{3} \d{4})", text)
        src = make_source(path, DATASET_REGISTER, retrieved,
                          as_at=(as_at.group(1) + (f" {as_at.group(2)}" if as_at.group(2) else "")) if as_at else None,
                          issued=issued.group(1) if issued else None)
        r = parse_register_text(text, src, applicant)
        if r["status"] != "ok" and "title_number" not in r:
            tn = title_from_name(path.name)
            r["title_number"] = fact(tn, src, f"file name: {path.name}") if tn else missing("no title number", src)
        return r
    if kind == "title_plan":
        return parse_title_plan_text(text, make_source(path, DATASET_PLAN, retrieved), path.name)
    if kind == "deed":
        m = re.search(r"official copy \(([^)]+)\)\s*([\d.]+)?", path.name, re.I)
        src = make_source(path, DATASET_DEED, retrieved)
        tn = title_from_name(path.name)
        return {"kind": "deed", "status": "ok", "source": src,
                "deed_type": fact(m.group(1), src, path.name) if m else missing("deed type not in name", src),
                "deed_date": fact(m.group(2).strip("."), src, path.name) if m and m.group(2) else missing("date not in name", src),
                "title_number": fact(tn, src, f"file name: {path.name}") if tn else missing("no title number", src),
                "note": "Filed deed listed, not parsed: read it for the full wording of rights and covenants."}
    return {"kind": "other", "status": "not_found", "reason": "not an HMLR register, title plan or filed deed",
            "source": make_source(path, "local file", retrieved)}


CANDIDATE_NAME_RE = re.compile(rf"official copy|register|title|\b{TITLE_NO}\b|\btp\b", re.I)


def find_candidates(folder, recurse: bool = True) -> list[Path]:
    folder = long_path(folder)
    it = folder.rglob("*.pdf") if recurse else folder.glob("*.pdf")
    return sorted(p for p in it if p.is_file() and CANDIDATE_NAME_RE.search(p.stem))


def _tn(doc: dict) -> str | None:
    v = doc.get("title_number")
    if isinstance(v, dict):
        return v.get("value")
    return v


def _as_at_date(doc: dict) -> dt.date | None:
    v = (doc.get("register_as_at") or doc.get("plan_as_at") or {}).get("value") if isinstance(
        doc.get("register_as_at") or doc.get("plan_as_at"), dict) else None
    if not v:
        return None
    return parse_hmlr_date(" ".join(v.split()[:3]))


def combine(docs: list[dict], cutoff: dt.date | None = None, applicant: str | None = None,
            retrieved: str | None = None, inputs: list[str] | None = None) -> dict:
    """Group parsed documents by title number. Pure: parsed docs in, report out."""
    retrieved = retrieved or _today()
    titles: dict[str, dict] = {}
    unread, excluded = [], []
    for d in docs:
        if d.get("kind") == "other":
            continue
        tn = _tn(d) or "UNKNOWN"
        when = _as_at_date(d)
        if cutoff and when and when > cutoff:
            excluded.append({"file": d["source"]["file"], "title_number": tn, "as_at": str(when),
                             "reason": f"copy dated after cutoff {cutoff}"})
            continue
        t = titles.setdefault(tn, {"title_number": tn, "registers": [], "title_plans": [], "deeds": []})
        if d["status"] != "ok":
            unread.append({"file": d["source"]["file"], "title_number": tn, "reason": d.get("reason")})
            t.setdefault("unreadable", []).append({"file": d["source"]["file"], "reason": d.get("reason")})
            continue
        t[{"register": "registers", "title_plan": "title_plans", "deed": "deeds"}[d["kind"]]].append(d)

    out_titles = []
    referenced = set()
    for tn, t in sorted(titles.items()):
        regs = sorted(t["registers"], key=lambda r: _as_at_date(r) or dt.date.min, reverse=True)
        entry = {"title_number": tn}
        if regs:
            entry["register"] = regs[0]
            entry["status"] = "ok"
            entry["other_register_copies"] = [{"file": r["source"]["file"],
                                               "register_as_at": r["register_as_at"].get("value")} for r in regs[1:]]
            referenced.update(regs[0].get("referenced_titles", []))
        else:
            entry["register"] = None
            entry["status"] = "not_found" if not t.get("unreadable") else "unavailable"
            entry["reason"] = ("no readable register for this title in the folder (only plan/deed): "
                               "ask the client or solicitor for the official copy; do not buy it")
        entry["title_plans"] = t["title_plans"]
        entry["deeds"] = t["deeds"]
        if t.get("unreadable"):
            entry["unreadable"] = t["unreadable"]
        out_titles.append(entry)

    nums = [t["title_number"] for t in out_titles if t["title_number"] != "UNKNOWN"]
    all_props = []
    for t in out_titles:
        if t.get("register") and t["register"]["proprietors"].get("value"):
            all_props.extend(t["register"]["proprietors"]["value"])
    report = {
        "tool": TOOL, "version": VERSION, "retrieved": retrieved,
        "inputs": inputs or [],
        "cutoff": str(cutoff) if cutoff else None,
        "status": "ok" if any(t["status"] == "ok" for t in out_titles) else ("unavailable" if unread else "not_found"),
        "title_numbers": nums,
        "multiple_titles": len(nums) > 1,
        "titles": out_titles,
        "referenced_titles_not_in_folder": sorted(referenced - set(nums)),
        "unreadable_files": unread,
        "excluded_after_cutoff": excluded,
    }
    if report["status"] == "not_found":
        report["reason"] = ("no HMLR register or title plan PDF found. Fallback: ask client/solicitor for official copies; "
                            "locate parcel on free INSPIRE polygons (see SOURCES.md); never buy titles.")
    owners = {}
    for t in out_titles:
        r = t.get("register")
        if r and r["proprietors"].get("value"):
            owners[t["title_number"]] = r["proprietors"]["value"]
    report["proprietors_by_title"] = owners
    report["different_owners_across_titles"] = len({tuple(sorted(v)) for v in owners.values()}) > 1
    if applicant:
        report["applicant_check"] = check_applicant(sorted(set(all_props)), applicant)
    return report


def read_paths(paths, cutoff=None, applicant=None, retrieved=None, recurse=True) -> dict:
    retrieved = retrieved or _today()
    files = []
    for p in paths:
        p = long_path(p)
        if p.is_dir():
            files.extend(find_candidates(p, recurse))
        elif p.exists():
            files.append(p)
    docs = [read_file(f, retrieved, applicant) for f in files]
    rep = combine(docs, cutoff, applicant, retrieved, [str(p) for p in paths])
    missing_inputs = [str(p) for p in paths if not long_path(p).exists()]
    if missing_inputs:
        rep["missing_inputs"] = missing_inputs
        if not files:
            rep["status"] = "unavailable"
            rep["reason"] = "input path not found"
    return rep


def render_plans(report: dict, out_dir, zoom: float = 2.0) -> list[str]:
    """Render title plan pages to PNG so a person or vision model can read the boundary."""
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz  # type: ignore
    from urllib.parse import unquote, urlparse
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    made = []
    for t in report["titles"]:
        for k, plan in enumerate(t["title_plans"], 1):
            u = urlparse(plan["source"]["url"])
            src = Path(unquote(u.path.lstrip("/"))) if u.scheme == "file" else Path(plan["source"]["url"])
            try:
                with fitz.open(str(src)) as doc:
                    for i, page in enumerate(doc):
                        if i == 0 and "notes referred to" in page.get_text().lower():
                            continue
                        f = out_dir / f"{t['title_number']}_plan{k}_p{i + 1}.png"
                        page.get_pixmap(matrix=fitz.Matrix(zoom, zoom)).save(str(f))
                        made.append(str(f))
                        plan.setdefault("rendered", []).append(str(f))
            except Exception as e:  # noqa: BLE001
                plan["render_error"] = str(e)
    return made


def summary_lines(report: dict) -> list[str]:
    out = [f"status {report['status']}; titles {', '.join(report['title_numbers']) or 'none'}"
           f"{' (several titles)' if report['multiple_titles'] else ''}"]
    for t in report["titles"]:
        r = t.get("register")
        if not r:
            out.append(f"{t['title_number']}: {t['status']} - {t.get('reason', '')}")
            continue
        g = lambda k: r[k]["count"]  # noqa: E731
        out.append(
            f"{t['title_number']}: {r['tenure'].get('value')} {r['class_of_title'].get('value')}; "
            f"owners {len(r['proprietors'].get('value') or [])} (joint {r['joint_proprietors'].get('value')}); "
            f"price {'yes' if r['price_paid']['status'] == 'found' else 'no'}; charges {g('charges')}; "
            f"restrictions {g('restrictions')}; notices {g('notices')}; RCs {g('restrictive_covenants')}; "
            f"rights granted {g('easements_granted')}; rights burden {g('easements_reserved')}; "
            f"pre-emption/option {g('pre_emption_option')}; wayleaves {g('wayleaves_utilities')}; plans {len(t['title_plans'])}")
    if report.get("applicant_check"):
        out.append("applicant: " + report["applicant_check"]["message"])
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m agents.facts.title_reader", description=__doc__.split("\n\n")[0])
    ap.add_argument("paths", nargs="+", help="job folder(s) or PDF file(s)")
    ap.add_argument("--applicant", help="client/applicant name to compare with the registered proprietors")
    ap.add_argument("--cutoff", help="YYYY-MM-DD: ignore official copies dated after this (blind tests)")
    ap.add_argument("--out", help="write JSON here instead of stdout")
    ap.add_argument("--no-recurse", action="store_true", help="do not search sub-folders")
    ap.add_argument("--render-plans", metavar="DIR", help="render title plan pages to PNG in DIR")
    ap.add_argument("--summary", action="store_true", help="print a short text summary to stderr as well")
    a = ap.parse_args(argv)
    cutoff = None
    if a.cutoff:
        try:
            cutoff = dt.date.fromisoformat(a.cutoff)
        except ValueError:
            print(f"error: --cutoff must be YYYY-MM-DD, got {a.cutoff}", file=sys.stderr)
            return 2
    rep = read_paths(a.paths, cutoff, a.applicant, recurse=not a.no_recurse)
    if a.render_plans:
        rep["rendered_plans"] = render_plans(rep, a.render_plans)
    data = json.dumps(rep, indent=2, ensure_ascii=False, default=str)
    if a.out:
        Path(a.out).write_text(data, encoding="utf-8")
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(data)
    if a.summary:
        sys.stderr.reconfigure(encoding="utf-8")
        print("\n".join(summary_lines(rep)), file=sys.stderr)
    return 0 if rep["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())

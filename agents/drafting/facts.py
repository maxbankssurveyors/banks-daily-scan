"""
facts.py - the facts a draft is written from, each with its source, and the [check] guard.

  Fact(value, source)          one fact; source is a short label (master:Jobs, master:Clients, job card, site check, questionnaire)
  gather(src, ref, today)      -> {name: Fact} from cards.digest.build (job and client facts from the master and the scan)
  guard(text, facts)           puts [check] after any number, date, £ amount, job ref or policy code in Claude's text that
                               is not in the facts (the same idea as register/briefs.py, and it reuses its patterns)

No network here.
"""
import datetime as dt
import json
import re
import sys
from collections import namedtuple
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))
from register.briefs import (CHECK, ISO, LONG_DATE, MONEY, MONTHS, REF_IN_TEXT, SLASH_DATE,  # noqa: E402
                             _num)

Fact = namedtuple("Fact", "value source")

# digest fact -> source label. Anything not listed comes from the Jobs tab or the scan's job progress.
CLIENT_KEYS = {"client_address", "client_phone", "client_email", "client_contacts", "client_other_names", "client_type",
               "client_enterprise", "client_land", "client_tenure", "client_total_invoiced", "client_last_invoice"}
SCAN_KEYS = {"last_email_in", "last_email_out", "ball_in_court_thread", "external_deadline", "script_flags", "job_folders",
             "references", "related_jobs", "duplicate_folders"}
SKIP_KEYS = {"monday_link"}

def _cards():
    p = str(ROOT / "cards")
    if p not in sys.path: sys.path.insert(0, p)
    import digest, run_cards      # noqa: E401  (cards/ modules import each other by bare name)
    return digest, run_cards

def _blank(v):
    return v is None or v == "" or v == [] or v == {}

def gather(src, ref, today):
    """-> {name: Fact} for one job. Missing values stay missing (never guessed). src is a cards.digest.Sources."""
    digest, run_cards = _cards()
    dg = digest.build(src, ref, today)
    out = {}
    for k, v in dg["facts"].items():
        if k in SKIP_KEYS or _blank(v): continue
        source = "master:Clients" if k in CLIENT_KEYS else "scan" if k in SCAN_KEYS else "master:Jobs"
        out[k] = Fact(v, source)
    folder, why = run_cards.card_folder(dg)
    if folder: out["job_folder"] = Fact(folder, "scan")
    people = [p for p in dg.get("people") or [] if p.get("name")]
    if people:
        out["people"] = Fact(["; ".join(x for x in (p.get("name"), p.get("role"), p.get("organisation")) if x) for p in people], "job card")
    human = {k: v for k, v in (dg.get("human") or {}).items() if v}
    for k, v in human.items():
        if k != "jobs_tab_notes": out[k] = Fact(v, "job card")
    out["today"] = Fact(today.isoformat(), "run date")
    return out

def value(facts, key, default=None):
    """The fact's value as text, or `default` (CHECK when not given) if it is missing or has no source."""
    f = facts.get(key)
    if f is None or _blank(getattr(f, "value", None)) or not getattr(f, "source", ""):
        return CHECK if default is None else default
    v = f.value
    return "; ".join(map(str, v)) if isinstance(v, (list, tuple)) else str(v)

def plain(facts):
    """{name: value} without sources, for prompts and JSON."""
    return {k: (f.value if isinstance(f, Fact) else f) for k, f in facts.items()}


# ---------------------------------------------------------------- the [check] guard
POLICY = re.compile(r"\b(?:Policy\s+)?([A-Z]{1,5}\d{1,3}[A-Za-z]?)\b")          # HO11, Policy DMG1, EN2a
PARA = re.compile(r"\b(?:paras?|paragraphs?|section|article|regulation|reg)\.?\s+(\d{1,4}[A-Za-z]?)\b", re.I)   # para 84
NUMBER = re.compile(r"(?<![\w.£/-])\d[\d,]*(?:\.\d+)?(?![\w/-]|\.\d)")
PARA_NO = re.compile(r"\s*\d+(?:\.\d+)+\s")
MARKER = re.compile(r"\[(?:check|surveyor to decide)\]")

def _long(m):
    mon = next((i for name, i in MONTHS.items() if name.startswith(m.group(2).lower()[:3])), 0)
    try: return dt.date(int(m.group(3)), mon, int(m.group(1))).isoformat()
    except ValueError: return m.group(0)

class Known:
    """What the facts contain: numbers, dates, job refs, policy codes and paragraph numbers."""

    def __init__(self, facts):
        blob = json.dumps(plain(facts), ensure_ascii=False, default=str)
        self.blob = blob
        self.nums = {_num(n) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", blob)}
        self.dates = set(ISO.findall(blob))
        for m in LONG_DATE.finditer(blob): self.dates.add(_long(m))
        for m in SLASH_DATE.finditer(blob):
            try: self.dates.add(dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat())
            except ValueError: pass
        self.refs = {r.upper() for r in REF_IN_TEXT.findall(blob)}
        self.codes = {m.group(1).upper() for m in POLICY.finditer(blob)}
        self.paras = {m.group(1).lower() for m in PARA.finditer(blob)}

def guard(text, facts, known=None):
    """Put [check] after any £ amount, date, job ref, policy code, paragraph number or other number in `text` that is
    not in the facts. Text already followed by [check] is left alone."""
    if not text: return text
    k = known or Known(facts)
    taken, flags = [], []          # spans already judged (a number inside a date is not judged again), and [check] points

    def judge(m, ok, span=None):
        s, e = span or m.span()
        if any(a < e and s < b for a, b in taken): return
        taken.append((s, e))
        if not ok: flags.append(e)

    for m in MARKER.finditer(text): taken.append(m.span())
    m = PARA_NO.match(text)                   # the module's own paragraph number, e.g. "7.2.1 "
    if m: taken.append(m.span())
    for m in MONEY.finditer(text): judge(m, _num(m.group(1)) in k.nums)
    for m in REF_IN_TEXT.finditer(text): judge(m, m.group(0).upper() in k.refs)
    for m in ISO.finditer(text): judge(m, m.group(1) in k.dates)
    for m in LONG_DATE.finditer(text): judge(m, _long(m) in k.dates)
    for m in SLASH_DATE.finditer(text):
        try: d = dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
        except ValueError: d = ""
        judge(m, d in k.dates)
    for m in PARA.finditer(text): judge(m, m.group(1).lower() in k.paras)
    for m in POLICY.finditer(text): judge(m, m.group(1).upper() in k.codes)
    for m in NUMBER.finditer(text): judge(m, _num(m.group(0)) in k.nums)
    for end in sorted(set(flags), reverse=True):
        if not text[end:].lstrip().startswith(CHECK): text = text[:end] + " " + CHECK + text[end:]
    return text

"""
validate.py - checks an AI card against its digest before it goes on the register.
Problems never drop a card: they are listed in the Checks column and shown as a small CHECK note on the PDF.

Two kinds of check:
- accuracy: every "done so far" item and history row cites real evidence, dates match it, and amounts, reference numbers
  and people named exist in the evidence;
- readability (the reader is a newcomer on their first day): no abbreviation left unexplained, no very long sentences,
  and the sections a newcomer needs are filled in.
"""
import re, sys, csv, json, datetime as dt
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # shared/ lives at the repo root
from common import d, CFG
from shared.next_step import is_draft_task

PARTIES = {"US", "CLIENT", "COUNCIL", "THIRD PARTY", "UNCLEAR"}
MONEY = re.compile(r"£\s?([\d,]+(?:\.\d{1,2})?)")
# council / portal / invoice / job references, e.g. 3/2026/0999, 22/01042/FUL, 07/2026/00794/FUL, P/25/2005/2, INV-0328, PP-14535927, C18-7
REFLIKE = re.compile(r"\b(?:(?:[A-Z]/)?\d{1,5}/\d{2,5}(?:/\d{1,5})?(?:/[A-Z]{2,5})?|INV-?\d{3,5}|PP-\d{6,9}|C\d{1,3}-\d{1,3})\b", re.I)
SLASHDATE = re.compile(r"^\d{1,2}/\d{1,2}/\d{2,4}$")   # 29/12/2026 is a date, not a reference
ABBR = re.compile(r"\b([A-Z][A-Z&]{1,5})s?\b")          # RPA, SSAFO, BNG, CS ...
EVERYDAY = {"UK", "OK", "AM", "PM", "I", "A", "PDF", "VAT", "MR", "MRS", "MS", "DR"}
# capitals that are not abbreviations a newcomer needs explained: initials just before a name ("R J Smith"), and
# company endings ("LTD"). The prompt asks for full names and "Ltd"; the check only stops these being flagged twice.
INITIALS = re.compile(r"\b(?:[A-Z]\.?\s?){1,3}(?=[A-Z][a-z])")
MAX_WORDS = 30
REFUSED = "next step refused:"   # a problem with this start blanks the card's next step and has the card re-asked
STAFF = re.compile(r"\b(Luke|Jessica|Jess|Josh|Maxwell)\b")
NO_RECORD = re.compile(r"(check|review|confirm|decide|consider|look into|look at|think about|monitor|keep an eye|wait)\b", re.I)

def staff_names(cfg_dir=CFG):
    """Lower-case first names from config/staff.csv (the same read as register/tasks.py staff_names)."""
    try:
        with open(Path(cfg_dir) / "staff.csv", encoding="utf-8") as f:
            return {str(r.get("name") or "").strip().lower() for r in csv.DictReader(f)} - {""}
    except OSError:
        return set()

def _num(s):
    try: return f"{float(s.replace(',', '')):.2f}"
    except ValueError: return s

def reader_text(card):
    """The sections a newcomer reads first (summary to watch-out), as one string."""
    wf = card.get("waiting_for") or {}
    kd = card.get("key_date") or {}
    parts = [card.get("job_title"), card.get("summary"), card.get("client_story"), card.get("status_now"), wf.get("who"), wf.get("what"), kd.get("what")]
    parts += [s.get("step") for s in card.get("steps") or []]
    parts += [i.get("text") for i in card.get("done_so_far") or []]
    parts += [f"{s.get('action')} {s.get('context') or ''} {' '.join(str(h) for h in s.get('how') or [])} {s.get('done_when') or ''}" for s in card.get("next_steps") or []]
    parts += list(card.get("watch_out") or [])
    return "\n".join(str(p) for p in parts if p)

def _cited(items, ids, label, problems, drop=True):
    keep = []
    for r in items or []:
        cites = [c for c in (r.get("cites") or []) if c in ids]
        bad = [c for c in (r.get("cites") or []) if c not in ids]
        txt = str(r.get("text") or r.get("action") or "")
        if bad: problems.append(f"{label} '{txt[:40]}' cites unknown evidence {bad}")
        if drop and not cites:
            problems.append(f"{label} dropped (no evidence): '{txt[:60]}'"); continue
        r["cites"] = cites; keep.append(r)
    return keep

def glossary_names(glossary):
    """Every Glossary term and alternative name ("also", ';'-separated), and the abbreviations inside them.
    to_register.glossary_lookup adds their meanings to the card, so they count as explained."""
    out = set()
    for g in glossary or []:
        also = g.get("also") or ""
        names = [g.get("term") or ""] + (also.split(";") if isinstance(also, str) else list(also))
        for n in names:
            n = str(n).strip()
            if n: out |= set(ABBR.findall(n)) | {n.upper()}
    return out

def check(card, dg, glossary=None, staff=None):
    problems = []
    staff = staff_names() if staff is None else {str(n).lower() for n in staff}
    # the previous card's own words are not evidence: an amount or name it got wrong must not pass the checks
    blob = json.dumps({k: v for k, v in dg.items() if k != "previous_card"}, ensure_ascii=False)
    nums_in_digest = {_num(m) for m in MONEY.findall(blob)} | {_num(m) for m in re.findall(r"(?<![\d/])(\d{2,3}(?:,\d{3})*(?:\.\d{2})?|\d{3,7}(?:\.\d{2})?)(?![\d/])", blob)}
    ids = {e["id"]: e for e in dg.get("events", [])}
    today = d(dg.get("today")) or dt.date.today()
    # the sections a newcomer needs
    wf = card.get("waiting_for") or {}
    if str(wf.get("party", "")).upper() not in PARTIES: problems.append(f"waiting-for party '{wf.get('party')}' not recognised")
    for k, label in (("summary", "what this job is"), ("status_now", "where it's up to")):
        if not str(card.get(k) or "").strip(): problems.append(f"'{label}' missing")
    if not str(wf.get("what") or "").strip(): problems.append("'what we're waiting for' missing")
    steps = card.get("steps") or []
    if steps and sum(1 for s in steps if s.get("status") == "now") != 1: problems.append("the step strip should have exactly one 'now' step")
    # accuracy: cited items
    card["done_so_far"] = _cited(card.get("done_so_far"), ids, "'done so far' item", problems)   # format 2 only
    if not str(card.get("client_story") or "").strip(): problems.append("'in plain English' (the client story) is missing")
    card["next_steps"] = _cited(card.get("next_steps"), ids, "next step", problems, drop=False)
    if not card["next_steps"]: problems.append("'what happens next' is empty")
    elif len(card["next_steps"]) > 1: card["next_steps"] = card["next_steps"][:1]   # one step: after it we wait for someone
    rows = []
    for r in _cited(card.get("history") or card.get("timeline"), ids, "history row", problems):
        sd = d(r.get("sort"))
        ev_dates = [d(ids[c]["date"]) for c in r["cites"] if d(ids[c]["date"])]
        quoted = " ".join(ids[c]["text"] for c in r["cites"]).lower()   # an event can quote an earlier date ("registered 15/05/2026")
        said = sd and any(f in quoted for f in (sd.strftime("%d/%m/%Y"), f"{sd.day}/{sd.month}/{sd.year}", sd.isoformat(),
                                                   f"{sd.day} {sd:%b}".lower(), f"{sd.day} {sd:%B}".lower()))
        if sd and ev_dates and sd < today and not said and min(abs((sd - x).days) for x in ev_dates) > 31:
            problems.append(f"history date {r.get('date')} does not match its evidence ({', '.join(str(x) for x in ev_dates[:3])})")
        rows.append(r)
    card["history"] = sorted(rows, key=lambda r: str(r.get("sort") or ""))
    if not rows: problems.append("the timeline is empty")
    # next steps are for whoever picks them up: no member of staff named in them
    for s_ in card["next_steps"]:
        said = " ".join([str(s_.get("action") or ""), str(s_.get("context") or ""), " ".join(str(h) for h in s_.get("how") or []), str(s_.get("done_when") or "")])
        m_ = STAFF.search(said)
        if m_: problems.append(f"wording: the next step names a member of staff ({m_.group(1)}): {said[max(0, m_.start() - 30):m_.end() + 30]}")
        # a step that names a member of staff (config/staff.csv first name, whole word, capitalised) or is about an unsent
        # draft is refused: its next step is blanked, the card re-asked next run (see to_register.ai_cells, run_cards)
        action = str(s_.get("action") or "")
        hit = next((n for n in sorted(staff) if re.search(r"\b" + re.escape(n.capitalize()) + r"\b", action)), None)
        if hit: problems.append(f"{REFUSED} it names a member of staff ({hit.capitalize()}): {action[:80]!r}")
        # an unsent-draft step is never a next step: it is "Send {who} an email about {what} because {why}"
        if is_draft_task(action): problems.append(f"{REFUSED} it is about an unsent draft: {action[:80]!r}")
        # a step names a role and leaves a record the daily scan can see (Maxwell, 18 Dec 2026)
        if str(s_.get("who") or "").strip().lower() not in ("surveyor", "admin", "client"):
            problems.append(f"wording: the next step's who is not a role (surveyor, admin or client): {s_.get('who')!r}")
        if NO_RECORD.match(str(s_.get("action") or "").strip()):
            problems.append(f"the next step leaves no record the scan can see: {str(s_.get('action'))[:80]!r}")
    rc = card.get("register_correction")
    if rc and not [c for c in (rc.get("cites") or []) if c in ids]: problems.append("register correction has no evidence cited")
    # accuracy: amounts, reference numbers, people
    reader = reader_text(card)
    text = reader + " " + " ".join(str(r.get("text") or "") for r in rows) + " " + (str(rc.get("text")) if rc else "")
    for m in set(MONEY.findall(text)):
        if _num(m) not in nums_in_digest: problems.append(f"amount £{m} not found in the evidence")
    refs_text = text + " " + " ".join(str(r.get("ref") or "") for r in card.get("references") or [])
    for m in set(REFLIKE.findall(refs_text)):
        if SLASHDATE.match(m): continue
        if m.lower() not in blob.lower(): problems.append(f"reference {m} not found in the evidence")
    for p in card.get("people") or []:
        nm = str(p.get("name") or "").strip()
        last = nm.split()[-1] if nm else ""
        if last and last.lower() not in blob.lower(): problems.append(f"person '{nm}' not found in the evidence")
    # readability: abbreviations must be spelled out "(RPA)" or explained in the terms list; no very long sentences
    # These are "wording:" notes: run_cards logs them for us to tune the prompt; they are not shown to staff on the card.
    explained = glossary_names(glossary)
    for t in card.get("terms") or []:
        if isinstance(t, dict):   # "SSAFO letter" or "Rural Payments Agency (RPA)" explain SSAFO and RPA
            explained |= {a for a in ABBR.findall(str(t.get("term") or ""))} | {str(t.get("term") or "").split(":")[0].strip().upper()}
    unexplained = sorted({a for a in ABBR.findall(reader) if a not in EVERYDAY and a not in explained and f"({a})" not in reader})
    initials = {x.replace(".", "").replace(" ", "") for x in INITIALS.findall(reader)}
    unexplained = [a for a in unexplained if a not in initials or len(a) > 3]
    if unexplained: problems.append("wording: abbreviations not explained for a newcomer: " + ", ".join(unexplained))
    long = [s for s in re.split(r"(?<=[.!?])\s+|\n", reader) if len(s.split()) > MAX_WORDS]
    if long: problems.append(f"wording: {len(long)} sentence(s) over {MAX_WORDS} words, e.g. '{long[0][:60]}…'")
    if str(card.get("confidence") or "").lower() == "low": problems.append("AI confidence low")
    return card, problems

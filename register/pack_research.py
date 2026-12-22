"""
pack_research.py - fills in each report pack's questions from every source we can reach, before staff see it.

For each pack (register/report_packs.py) whose job's evidence has changed since it was last researched:
  1. a whole text copy of the client's job folder, emails and records (register/job_copy.py), plus the job's digest
     (cards/digest.py) for locating the site,
  2. public records about the site (agents/facts/site_facts.py: flood, rights of way, coal, roads, MOD, planning
     history), for report types that are about a site,
  3. Claude Code in headless mode (Sonnet), on the firm's Claude plan, answers the questions in batches of 12. It may
     use Read, Glob and Grep, confined to the job copy (no MCP, no network). Then one Opus call per pack checks the
     answers and digs into the blanks (Read, Glob, Grep and WebFetch on official domains only).
  4. the site photos staff added to the pack's photo slots, for questions with a photos source: a second, small
     headless Claude Code call that may use only the Read tool, confined to a temp folder holding just those photos
     (at most 12, each under 1.5 MB). Photo answers are always [check] unless a serial plate or label is plainly
     legible, and their source is "Site photo: <slot>".
Answers go into the pack as suggestions with their source; anything not sure is marked [check]. Staff still tick
every one. Fees, prices, values and opinions are never filled in (the prompt forbids it and the code drops any answer
to a "Surveyor to decide" question).

Only questions the agent can try are sent: those with a source other than the master in their get
(register/pack_needs.py), and on older packs the "agent" group. Each research also records what it tried
(pack["research"]["tried"]): whether the job had evidence, which documents were read, whether the site was found in
public records and which of them failed and why, and how many photos were read (or why none were). register/pack_plan.py turns that into the "tried" note on every
question a person must answer.

The firm's master spreadsheet is the main source: the client's row and the job's row go into the copy as
notes/master.json, listed first. Nothing from monday.com is a source.

Each pack keeps its research in the List (pack["research"] = {fp, at, answers, tried, reasons}; reasons is why the
reviewer found nothing, by question id), so a pack is only researched again when its job's evidence, its questions or
this step's version change. Only the report types in the setting RESEARCH_TYPES are researched anew; the others keep
their earlier research. At most `cap` packs a run, soonest due first. Nothing here touches email or SharePoint files:
it only reads what the run already has.
"""
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROMPT = Path(__file__).resolve().parent / "pack_research_prompt.md"
PHOTO_PROMPT = Path(__file__).resolve().parent / "pack_photos_prompt.md"
REVIEW_PROMPT = Path(__file__).resolve().parent / "pack_review_prompt.md"
REASONS_PROMPT = Path(__file__).resolve().parent / "pack_reasons_prompt.md"
VERSION = 4             # raise to research every pack again
CLAUDE_SOURCES = {"evidence", "documents", "public", "past_jobs", "visit_notes", "photos"}   # what Claude reads for a question
BATCH = 12                  # questions a Sonnet call answers
RESEARCH_TYPES = "all"      # report types researched anew: every type, or a comma list (setting RESEARCH_TYPES)
WEB_DOMAINS = ("gov.uk", "www.gov.uk", "planning.data.gov.uk", "find-and-update.company-information.service.gov.uk",
               "find-energy-certificate.service.gov.uk", "magic.defra.gov.uk", "environment.data.gov.uk",
               "naturalengland.org.uk", "www.naturalengland.org.uk", "historicengland.org.uk", "www.historicengland.org.uk",
               "ons.gov.uk", "www.ons.gov.uk", "postcodes.io", "api.postcodes.io")   # the only sites the Opus call may open
FILE_TOOLS = ("Read", "Glob", "Grep")
PHOTO_MAX = 12              # photos read a pack
PHOTO_BYTES = 1_500_000     # each photo sent is smaller than this
PHOTO_EDGE = 1600           # a full-size photo from the job folder is shrunk to this many pixels on its long side
IMG_EXT = re.compile(r"\.(jpe?g|png)$", re.I)
NOT_SCHEME = {"schemes", "companies"}   # public topics that are not about the site
FIRM = "Firm standard"
PHOTOS_RETRY = "photos could not be read this run"   # the only photo failure worth trying again tomorrow
SITE_TYPES = {"planning_statement", "class_q", "part6_prior_approval", "sales_particulars", "valuation_redbook",
              "expert_witness", "rle1_answers"}
NEVER = re.compile(r"^\s*surveyor to decide", re.I)


def _hash(*parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


def fingerprint(pack, digest, notes="", photos=()):
    """Changes when the questions, the job's evidence, its stage, the surveyor's site visit notes or (for a pack with
    photo questions) the photos in its slots change."""
    qs = [(q["id"], q["q"]) + ((q["get"],) if q.get("get") else ()) + ((q["options"],) if q.get("reason") else ()) for q in pack.get("questions", [])]
    parts = (qs, (digest or {}).get("hash"), pack.get("stage"), notes or "") + ((list(photos),) if photos else ())
    return f"r{VERSION}-" + _hash(*parts)


def _topics(pack):
    return {s.get("topic") for q in pack.get("questions", []) for s in q.get("get") or []
            if isinstance(s, dict) and s.get("from") == "public"}


def staff_state(existing, pid):
    """What staff saved on the pack (the Worker keeps it in Notes) -> dict."""
    try: return json.loads((existing.get("_report|" + pid) or {}).get("Notes") or "{}") or {}
    except (ValueError, TypeError): return {}


def apply_firm(pack, firm):
    """Fill questions whose answer is the firm's standard (config/firm_answers.json) -> how many were filled."""
    n = 0
    for q in pack.get("questions", []):
        if q.get("answer") or q.get("judgement") or NEVER.match(q.get("q", "")): continue
        if not any(isinstance(s, dict) and s.get("from") == "firm" for s in q.get("get") or []): continue
        a = firm.get(q["id"]) or {}
        if str(a.get("answer") or "").strip():
            q["answer"] = str(a["answer"]).strip()[:2000]
            q["source"] = str(a.get("source") or FIRM)[:300]
            if not q["source"].startswith(FIRM): q["source"] = f"{FIRM}: {q['source']}"
            n += 1
    return n


def today_forms(today):
    """Every way today's date is likely to be written (ISO, long, short month, numeric)."""
    d, m = today.day, today.strftime("%B")
    return {today.isoformat(), f"{d} {m} {today.year}", f"{d:02d} {m} {today.year}", f"{d} {today.strftime('%b')} {today.year}",
            f"{m} {d}, {today.year}", f"{d}/{today.month}/{today.year}", f"{d:02d}/{today.month:02d}/{today.year}"}


def is_today(a, today):
    """True if the answer is just today's date and its quote does not show that date (the date the file was saved or
    the run happened, not a date in a document)."""
    plain = lambda s: re.sub(r"(\d)(?:st|nd|rd|th)\b", r"\1", str(s or "").lower())
    forms = {f.lower() for f in today_forms(today)}
    text = plain(a.get("answer")).strip().rstrip(".").strip()
    return text in forms and not any(f in plain(a.get("quote")) for f in forms)


def _researched_on(research):
    """The day the research was done, or None."""
    try: return dt.date.fromisoformat(str((research or {}).get("at") or "")[:10])
    except ValueError: return None


def apply(pack, research, today=None):
    """Put researched answers into the pack's questions (only where the master gave none). -> the pack."""
    today = today or _researched_on(research) or dt.date.today()   # reused research is judged by its own day
    found = {a["id"]: a for a in (research or {}).get("answers", []) if isinstance(a, dict) and isinstance(a.get("id"), str)
             and not is_today(a, today)}
    for q in pack.get("questions", []):
        a = found.get(q["id"])
        if not a or NEVER.match(q.get("q", "")) or not str(a.get("answer") or "").strip(): continue
        if not may_fill(q): continue                                # only a person (or the master) answers it
        if q.get("answer") and not str(q["answer"]).startswith("[check]") and not a.get("note"):
            continue                                                # the master's answer stands unless shown wrong
        text = str(a["answer"]).strip()[:2000]
        q["answer"] = text if a.get("sure") else f"[check] {text}"
        q["source"] = str(a.get("source") or "the job's emails and files")[:300]
        if a.get("note"): q["note"] = str(a["note"])[:300]          # for staff only: never shown to the client
    put_evidence(pack, research)
    pack["research"] = research
    return pack


def put_evidence(pack, research):
    """Put the facts found for the surveyor's reasons on their questions, one per option it still offers."""
    ev = (research or {}).get("evidence")
    for q in pack.get("questions", []):
        if not q.get("reason"): continue
        q.pop("evidence", None)
        rows = [e for e in (ev.get(q["id"]) if isinstance(ev, dict) else None) or [] if e.get("o") in q["options"]]
        if rows: q["evidence"] = rows


def to_research(q):
    """True if the agent should try to answer this question from the job's evidence, documents or public records."""
    if NEVER.match(q.get("q", "")) or q.get("judgement"): return False
    if "who" in q or "get" in q:
        return any(isinstance(s, dict) and s.get("from") in CLAUDE_SOURCES for s in q.get("get") or [])
    return q.get("group") == "agent"                 # a pack made before who/get existed


def _kinds(q):
    return {s.get("from") for s in q.get("get") or [] if isinstance(s, dict)}


def from_photos(q):
    """True if the agent should look for this question's answer in the pack's site photos."""
    return to_research(q) and "photos" in _kinds(q)


def to_main(q):
    """True if the main research call (the job's evidence, documents, public records) should try this question:
    every question research tries except one whose only source Claude reads is the photos."""
    return to_research(q) and (not ("who" in q or "get" in q) or bool(_kinds(q) & (CLAUDE_SOURCES - {"photos"})))


def may_fill(q):
    """True if research may put an answer in this question: any question on an older pack, else only one the agent
    can try (never one only a person answers, never a judgement)."""
    return to_research(q) if ("who" in q or "get" in q or q.get("judgement")) else True


def needs_site(pack):
    """True if the pack's report is about a site or any of its questions looks in public records about the site."""
    return pack.get("type") in SITE_TYPES or bool(_topics(pack) - NOT_SCHEME - {None})


def doc_words(pack):
    """-> the file name words of every documents source in the pack's questions (deduped, in order)."""
    out = []
    for q in pack.get("questions", []):
        for s in q.get("get") or []:
            w = str((s or {}).get("words") or "").strip() if isinstance(s, dict) and s.get("from") == "documents" else ""
            if w and w not in out: out.append(w)
    return out


NO_SITE = "no site postcode or address on the master"


def _reader_of():
    """public record titles (site_facts "topic") -> reader names (pack_needs.PUBLIC_TOPICS)."""
    out = {"Local authority": "admin"}
    try:
        from agents.facts.site_facts import READERS
        for name, (_fn, titles, _fine) in READERS.items():
            for t in titles: out[t] = name
    except Exception:                       # noqa: BLE001 - public records cannot be read here either
        pass
    return out


def public_tried(site, has_site):
    """What looking in public records gave -> {"located": bool, "failed": {reader name: reason}}."""
    from register.pack_needs import PUBLIC_TOPICS
    if not has_site:
        return {"located": False, "failed": {t: NO_SITE for t in sorted(PUBLIC_TOPICS)}}
    if not site:
        return {"located": False, "failed": {t: "public records could not be read this run" for t in sorted(PUBLIC_TOPICS)}}
    failed, names = {}, _reader_of()
    for f in site.get("failed") or []:
        title, why = str(f.get("topic") or ""), str(f.get("reason") or "no answer")[:200]
        if title == "Site location":                 # nothing else could be looked up
            return {"located": False, "failed": {t: f"site not found in public records ({why})" for t in sorted(PUBLIC_TOPICS)}}
        name = names.get(title)
        if name and why not in failed.get(name, ""):
            failed[name] = (failed[name] + "; " + why) if name in failed else why
    out = {"located": bool(site.get("located")), "failed": failed}
    look = site.get("looked_up") or {}
    if look.get("point"): out.update(point=look["point"], point_from=look.get("point_from"), point_source=look.get("point_source"))
    return out


# ---------------------------------------------------------------- inputs
SOURCES = {}                # "src": the digest Sources object digests_for last built, for the job copy


def digests_for(refs, wb, today, log):
    """-> {ref: digest} built from the run's scan outputs (empty if they are not on this machine)."""
    cards_dir = str(ROOT / "cards")
    if cards_dir not in sys.path: sys.path.insert(0, cards_dir)
    try:
        import digest as D
        src = D.Sources(wb); src.full_attachments = True; SOURCES["src"] = src
    except Exception as e:                  # noqa: BLE001 - no scan outputs here (a board-only run): no evidence
        log(f"Report packs: research has no job evidence this run ({type(e).__name__}: {str(e)[:120]})")
        return {}
    out = {}
    for r in refs:
        try: out[r] = D.build(src, r, today)
        except Exception as e:              # noqa: BLE001
            log(f"Report packs: no evidence for {r} ({type(e).__name__})")
    return out


# ---------------------------------------------------------------- what the scan already read out of documents
OUT = ROOT / "output"
DOC_EXT = re.compile(r"\.(pdf|docx|xlsx|xlsm)$", re.I)
SKIP_DOC = re.compile(r"(?i)job card|context file|- draft\b|invoice|receipt|timesheet")
DOC_WORDS = {   # which of a job's documents to read for each report, best first (file name words)
    "fetf_claim_pack": "agreement|offer|claim|invoice|quote|catalogue|serial|gfa",
    "csf_support_request": "csf|catchment|application|capital|plan",
    "grant_award_letter": "agreement|offer|award|application|summary",
    "cs_annual_revenue_letter": "agreement|claim|revenue|payment|statement",
    "cs_advice_letter": "advice|options|application|calculator|plan",
    "sfi_advice_letter": "advice|options|application|calculator|sfi",
    "planning_statement": "advice|brief|title|drawing|plan|pre-app|decision|report|survey",
    "class_q": "structural|title|advice|plan|drawing|survey|report",
    "part6_prior_approval": "advice|title|plan|drawing|notification",
    "sales_particulars": "title|epc|agency|appraisal|plan|search|terms",
    "valuation_redbook": "engagement|title|epc|lease|tenancy|plan|search",
    "expert_witness": "instruction|letter|order|statement|report|claim|schedule",
}


def _csv(name):
    import csv
    p = OUT / name
    if not p.exists(): return []
    with open(p, encoding="utf-8", newline="", errors="replace") as f: return list(csv.DictReader(f))


class Scan:
    """The scan's own readings for each job (grant agreements, facts found in documents, letter openings, the
    job's file list), loaded once a run. Empty on a machine without the scan's outputs."""
    def __init__(self):
        from collections import defaultdict
        self.grant, self.facts, self.background, self.files = (defaultdict(list) for _ in range(4))
        self._file_rows = _csv("files_index.csv")
        for name, store in (("grant_docs.csv", self.grant), ("facts.csv", self.facts),
                            ("job_background.csv", self.background), ("files_index.csv", self.files)):
            for r in _csv(name):
                jr = (r.get("job_ref") or "").strip().upper()
                if jr: store[jr].append(r)

    def client_files(self, client_ref):
        """Every files_index row in the client's folder (ref is the client ref or one of its job refs), one per file id."""
        c = (client_ref or "").strip().upper(); seen, out = set(), []
        for r in self._file_rows:
            ref = (r.get("ref") or "").strip().upper()
            if not c or not (ref == c or ref.startswith(c + "-")): continue
            if r.get("id") in seen: continue
            seen.add(r.get("id")); out.append(r)
        return out

    def found(self, jr):
        keep = lambda r, ks: {k: (r.get(k) or "")[:600] for k in ks if r.get(k)}
        return {"grant_documents": [keep(r, ("file", "doc_date", "agreement_no", "application_no", "agreement_name", "agreement_type",
                                            "sbi", "start", "end", "agreement_total", "items", "completion_by", "claim_by")) for r in self.grant[jr]][:6],
                "facts_in_documents": [keep(r, ("kind", "value", "evidence", "file")) for r in self.facts[jr]][:60],
                "letters_and_documents": [keep(r, ("date", "source", "opening", "file")) for r in self.background[jr]][:12]}

    def key_docs(self, jr, ty, n=6, extra=()):
        """The job's key documents for a report: file names matching the report's DOC_WORDS or any `words` the
        pack's questions name in a documents source (extra); up to 8 when the pack names its own."""
        parts = [w for w in DOC_WORDS.get(ty, "advice|letter|report|plan").split("|") if w]
        for e in extra:
            for w in str(e or "").split("|"):
                w = w.strip()
                if w and w.lower() not in (x.lower() for x in parts): parts.append(w)
        if extra: n = max(n, 8)
        words = re.compile("|".join(parts), re.I)
        docs = [f for f in self.files[jr] if DOC_EXT.search(f.get("name") or "") and not SKIP_DOC.search(f.get("name") or "") and f.get("id")]
        best = [f for f in docs if words.search(f.get("name") or "")]
        best.sort(key=lambda f: (str(f.get("modified") or "")[:10], (f.get("name") or "").lower().endswith(".docx")), reverse=True)
        seen, out = set(), []
        for f in best:                      # one copy of each document: the newest, Word before PDF
            stem = re.sub(r"(?i)\.(pdf|docx|xlsx|xlsm)$|[-_ ]*(updated|final|v\d+|copy|\(\d\))\b", "", f["name"]).strip(" -").lower()
            key = re.sub(r"\W+", " ", stem)
            if key in seen: continue
            seen.add(key); out.append(f)
        return out[:n]


def read_docs(files, token_fn, drive, log):
    """Download the job's key documents (read only) and return their whole text, every page. -> [{name, modified, text}]."""
    if not files or not token_fn or not drive: return []
    import requests
    from readers import text_from_bytes
    out = []
    for f in files:
        try:
            r = requests.get(f"https://graph.microsoft.com/v1.0/drives/{drive}/items/{f['id']}/content",
                             headers={"Authorization": "Bearer " + token_fn()}, timeout=120)
            if r.status_code != 200 or len(r.content) > 25_000_000: continue
            t = re.sub(r"[ \t]+", " ", text_from_bytes(f["name"], r.content) or "").strip()
        except Exception as e:              # noqa: BLE001
            log(f"Report packs: a document was not read ({type(e).__name__})"); continue
        if not t: continue
        out.append({"name": f["name"], "modified": (f.get("modified") or "")[:10], "text": t})
    return out


def site_key(client):
    return str(client.get("Postcode") or "").strip().upper() or str(client.get("Address") or "").strip()


POSTCODE = re.compile(r"\b([A-Z]{1,2}\d[A-Z\d]?) ?(\d[A-Z]{2})\b")
SITE_WORDS = re.compile(r"(?i)\b(site|property|land at|land known as|known as|premises|location plan|subject property|"
                        r"the farm|holding|barn|building|application site|address of (?:the )?(?:site|property))\b")


BUSINESS = re.compile(r"(?i)\b(ltd|limited|llp|plc|consult\w*|surveyors|solicitors|agents?|accountants|architects|"
                      r"partnership|associates|tel|telephone|e-?mail|www\.|registered office|po box)\b|@")
SITE_DOC = re.compile(r"(?i)site plan|location plan|block plan|site location|particulars|title plan")


def _pc(m):
    return f"{m.group(1)} {m.group(2)}"


def _not_site():
    """Postcodes that are never a site: letterheads and agencies (config/not_site_postcodes.json)."""
    try: return {str(x).upper().strip() for x in json.loads((ROOT / "config" / "not_site_postcodes.json").read_text(encoding="utf-8")).get("postcodes", [])}
    except (OSError, ValueError): return set()


def site_postcode(pack, client, ev):
    """The postcode of the site the report is about -> (postcode, where it came from). The client's own postcode is
    only a fallback: a report is often about land or a property away from the client's home. A postcode in the job's
    name wins; otherwise a postcode counts only where words like "site", "property" or "land at" come just before it
    in the job's documents or evidence (so letterheads do not count), and it must beat the client's own postcode."""
    home = str(client.get("Postcode") or "").strip().upper()
    home = _pc(POSTCODE.search(home)) if POSTCODE.search(home) else home
    m = POSTCODE.search(str(pack.get("job") or "").upper())
    if m: return _pc(m), "the job's name"
    never, score, sited = _not_site(), {}, set()
    texts = [(str(d.get("text") or ""), 3, bool(SITE_DOC.search(str(d.get("name") or "")))) for d in ev.get("documents") or []]
    texts.append((json.dumps(ev.get("found_in_documents") or {}, ensure_ascii=False, default=str), 2, False))
    texts.append((json.dumps(ev.get("events") or [], ensure_ascii=False, default=str), 1, False))
    for text, weight, site_doc in texts:
        last = 0                             # the site word must come after the previous postcode
        for m in POSTCODE.finditer(text.upper()):
            before, last = text[max(last, m.start() - 160): m.start()], m.end()
            if _pc(m) in never: continue
            words = list(SITE_WORDS.finditer(before))
            tail = before[words[-1].end():] if words else before
            near = (site_doc or bool(words)) and not BUSINESS.search(tail)   # not a firm's or agent's letterhead
            if near: sited.add(_pc(m))
            if near or _pc(m) != home:       # the client's postcode counts only where it is named as the site
                score[_pc(m)] = score.get(_pc(m), 0) + weight
    score = {k: v for k, v in score.items() if k in sited or k == home}   # only postcodes once named as the site
    away = {k: v for k, v in score.items() if k != home}
    if away:
        best = max(away, key=away.get)
        if away[best] >= 3 and away[best] > score.get(home, 0):
            return best, "the job's documents and emails"
    return home, "the client's address on the master"


def located_point(pc, texts):
    """Grid references, RPA parcel IDs and map coordinates in the job's text beat the postcode centroid.
    -> {"lat", "lon", "method", "source"} or None. The postcode centroid is fetched so locate can pick the grid ref nearest it."""
    if not texts: return None
    from agents.facts import locate_site as LS
    res = LS.locate(postcode=pc or None, texts=list(texts), polygon=False)
    pt = res.get("point")
    if res.get("status") != "found" or not pt or res.get("method") == "postcode_centroid": return None
    return {"lat": pt["lat"], "lon": pt["lon"], "method": res["method"], "source": (pt.get("source") or {}).get("dataset")
            or "the job's documents and emails"}


def site_for(pack, client, cache, log, ev=None, texts=()):
    """Public records about the site -> site_facts bundle, with looked_up = {postcode or address, from}.
    texts: the job copy's text. A point found in it (grid reference, RPA parcel) is used before the postcode."""
    if not needs_site(pack): return {}
    pc, where = site_postcode(pack, client, ev or {})
    addr = str(client.get("Address") or "").strip()
    if not pc and addr: where = "the client's address on the master"
    pt = None
    try: pt = located_point(pc, texts)
    except Exception as e:                  # noqa: BLE001
        log(f"Report packs: site not located from the documents ({type(e).__name__}: {str(e)[:120]})")
    key = f"point:{pt['lat']:.5f},{pt['lon']:.5f}" if pt else (pc or addr)
    if not key: return {}
    if key not in cache:
        try:
            from agents.facts import site_facts as SF
            if pt: cache[key] = SF.site_facts(lat=pt["lat"], lon=pt["lon"], timeout_s=150)
            else: cache[key] = SF.site_facts(postcode=pc or None, address=None if pc else addr, timeout_s=150)
        except Exception as e:              # noqa: BLE001
            log(f"Report packs: public records not read ({type(e).__name__}: {str(e)[:120]})")
            cache[key] = {}
    if not cache[key]: return {}
    look = {"postcode": pc, "address": None if pc else addr, "from": where}
    if pt: look.update(point={"lat": pt["lat"], "lon": pt["lon"]}, point_from=pt["method"], point_source=pt["source"])
    return dict(cache[key], looked_up=look)


def extra_sources(p, pid, client, ev, tried, existing, jobs_rows, PS, log):
    """Add the surveyor's site visit notes, the client's earlier jobs, GOV.UK scheme pages and Companies House to the
    evidence for one pack, and record in tried what each gave."""
    notes = str(staff_state(existing, pid).get("visit_notes") or "").strip()
    if notes: ev["visit_notes"] = notes
    tried["visit_notes"] = bool(notes)
    earlier = []
    if PS:
        try: earlier = PS.past_jobs(str(client.get("Client ref") or "").strip(), p["job_ref"], jobs_rows, existing, this_type=p["type"])
        except Exception as e:              # noqa: BLE001
            log(f"Report packs: earlier jobs not read for {pid} ({type(e).__name__})")
    if earlier: ev["earlier_jobs"] = PS.past_jobs_text(earlier)
    tried["past_jobs"] = len(earlier)
    topics, pub = _topics(p), tried["public"]
    pub.setdefault("read", [])
    if "schemes" in topics:
        try:
            from agents.facts import scheme_pages as SP
            got = SP.scheme_text(p["type"])
        except Exception as e:              # noqa: BLE001
            got = {"pages": [], "failed": [{"topic": "schemes", "reason": f"GOV.UK pages not read ({type(e).__name__})"}]}
        if got.get("pages"):
            ev["scheme_pages"] = got["pages"]; pub["read"].append("schemes")
        else:
            pub["failed"]["schemes"] = "; ".join(f.get("reason", "") for f in got.get("failed") or []) or "no GOV.UK pages for this report"
    if "companies" in topics:
        name = str(client.get("Company") or "").strip()
        try:
            from agents.facts import scheme_pages as SP
            got = SP.companies(name) if name else {"facts": [], "failed": [{"topic": "companies", "reason": "no client name on the master"}]}
        except Exception as e:              # noqa: BLE001
            got = {"facts": [], "failed": [{"topic": "companies", "reason": f"Companies House not read ({type(e).__name__})"}]}
        facts = got.get("facts") if isinstance(got, dict) else got
        if facts:
            ev["companies_house"] = facts; pub["read"].append("companies")
        else:
            fails = got.get("failed") if isinstance(got, dict) else []
            pub["failed"]["companies"] = "; ".join(f.get("reason", "") for f in fails or []) or "no Companies House record found"


# ---------------------------------------------------------------- site photos on the pack
# Staff drop photos into the pack's slots on the Reports page (desk/public/pack.js). The page saves a reading copy of
# each (JPEG, 2000 pixels on its long side, under 1.5 MB) on the board (the desk Worker's KV) and keeps, per slot,
# {key, name, ref, taken, lat, lng, dir, warn} in pack_state.photos, saved in the pack's List item (Notes, as JSON).
# Research reads each photo, best first: the reading copy, from GET {BOARD_ORIGIN}/internal/photos/{pack id}/{ref}
# with X-Internal-Key = PHOTO_KEY (settings; read only, short timeout); else the job folder's copy of the same name
# (files_index.csv), read only through Graph and shrunk; else an older photo's thumb (a JPEG data URL in the List).
BOARD_ORIGIN = "https://board.banks-surveyors.co.uk"
PHOTO_REF = re.compile(r"^[a-f0-9]{32}$")
def photo_slots(pack, state):
    """The photos in the pack's slots, in slot order -> [{slot, name, thumb, taken, warn}] (none marked can't get)."""
    got = (state or {}).get("photos") or {}
    out = []
    for sl in pack.get("photos") or []:
        ph = got.get(sl.get("id")) if isinstance(sl, dict) else None
        if not isinstance(ph, dict) or ph.get("na"): continue
        label = str(sl.get("shot") or sl.get("area") or sl.get("id") or "photo").strip()[:120]
        out.append({"slot": label, "key": str(ph.get("key") or ph.get("name") or ""), "name": str(ph.get("name") or ""),
                    "ref": str(ph.get("ref") or "") if PHOTO_REF.match(str(ph.get("ref") or "")) else "",
                    "thumb": ph.get("thumb") if isinstance(ph.get("thumb"), str) else "",
                    "taken": str(ph.get("taken") or ""), "warn": [str(w)[:200] for w in ph.get("warn") or []][:4]})
    return out


def photo_keys(pack, state):
    """What the fingerprint keeps of the slotted photos: (slot id, photo key) pairs."""
    got = (state or {}).get("photos") or {}
    return sorted((str(k), str((v or {}).get("key") or "")) for k, v in got.items()
                  if isinstance(v, dict) and not v.get("na"))


def _data_url(text):
    """A data URL -> (bytes, extension) or (None, None)."""
    import base64
    m = re.match(r"data:image/(jpeg|jpg|png);base64,(.+)$", str(text or ""), re.S)
    if not m: return None, None
    try: return base64.b64decode(m.group(2), validate=False), ("png" if m.group(1) == "png" else "jpg")
    except ValueError: return None, None


def _shrink(data):
    """A photo's bytes -> JPEG bytes under PHOTO_BYTES, or None if it cannot be made small enough."""
    try:
        import io
        from PIL import Image, ImageOps
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
        for edge, quality in ((PHOTO_EDGE, 82), (1200, 72), (900, 65)):
            c = im.copy(); c.thumbnail((edge, edge))
            buf = io.BytesIO(); c.save(buf, "JPEG", quality=quality)
            if buf.tell() < PHOTO_BYTES: return buf.getvalue()
    except Exception:                       # noqa: BLE001 - no Pillow, or not an image it reads (HEIC): not used
        pass
    return data if len(data) < PHOTO_BYTES and data[:3] == b"\xff\xd8\xff" else None


def _full_size(name, files, token_fn, drive, log):
    """The job folder's copy of a photo with this file name, read only and shrunk -> bytes or None."""
    if not name or not token_fn or not drive or not IMG_EXT.search(name): return None
    f = next((x for x in files or [] if str(x.get("name") or "").lower() == name.lower() and x.get("id")), None)
    if not f: return None
    try:
        import requests
        r = requests.get(f"https://graph.microsoft.com/v1.0/drives/{drive}/items/{f['id']}/content",
                         headers={"Authorization": "Bearer " + token_fn()}, timeout=120)
        if r.status_code != 200 or len(r.content) > 25_000_000: return None
        return _shrink(r.content)
    except Exception as e:                  # noqa: BLE001
        log(f"Report packs: a full-size photo was not read ({type(e).__name__})"); return None


def _board_copy(pid, ref, cfg, log):
    """The reading copy the board saved for this photo, read only (GET, X-Internal-Key = PHOTO_KEY) -> bytes or None.
    Only when the photo has a ref and settings have PHOTO_KEY. The key is never logged."""
    key = str((cfg or {}).get("PHOTO_KEY") or "").strip()
    if not pid or not ref or not PHOTO_REF.match(ref) or len(key) < 32: return None
    origin = str((cfg or {}).get("BOARD_ORIGIN") or BOARD_ORIGIN).strip().rstrip("/")
    if not origin.startswith("https://"): return None
    try:
        import requests
        from urllib.parse import quote
        r = requests.get(f"{origin}/internal/photos/{quote(pid, safe='')}/{ref}", headers={"X-Internal-Key": key},
                         timeout=20, allow_redirects=False)
        if r.status_code != 200 or len(r.content) > 3_000_000 or r.content[:3] != b"\xff\xd8\xff": return None
        return r.content if len(r.content) < PHOTO_BYTES else _shrink(r.content)
    except Exception as e:                  # noqa: BLE001
        log(f"Report packs: a saved photo was not read ({type(e).__name__})"); return None


def save_photos(slots, folder, files=(), token_fn=None, drive=None, log=print, pid="", cfg=None):
    """Write up to PHOTO_MAX of the pack's photos into folder (photo_01.jpg, ...), each under PHOTO_BYTES.
    -> [{file, slot, name, taken, warn, full_size, same_as?}] for the photos written."""
    out, seen = [], {}
    for ph in slots:
        if len(out) >= PHOTO_MAX: break
        data, ext, full = _board_copy(pid, ph.get("ref"), cfg, log), "jpg", True
        if not data: data = _full_size(ph["name"], files, token_fn, drive, log)
        if not data:
            data, ext = _data_url(ph["thumb"]); full = False
        if not data or len(data) >= PHOTO_BYTES: continue
        fname = f"photo_{len(out) + 1:02d}.{ext}"
        (Path(folder) / fname).write_bytes(data)
        row = {"file": fname, "slot": ph["slot"], "name": ph["name"], "taken": ph["taken"], "warn": ph["warn"],
               "full_size": full}
        h = hashlib.sha256(data).hexdigest()
        if h in seen: row["same_as"] = seen[h]          # the very same image in two slots
        else: seen[h] = fname
        out.append(row)
    return out


def photo_answers(res, qids):
    """Claude's photo answers -> answers safe to apply: only the photo questions asked, source "Site photo: ...",
    sure only for a serial plate or label it read plainly, never a money figure."""
    out = []
    for a in (res or {}).get("answers") or []:
        if not isinstance(a, dict) or a.get("id") not in qids: continue
        text = str(a.get("answer") or "").strip()
        if not text or "£" in text: continue
        src = str(a.get("source") or "").strip()
        if not src.lower().startswith("site photo"): src = f"Site photo: {src}" if src else "Site photos"
        out.append({"id": a["id"], "answer": text[:1000], "source": src[:300], "sure": bool(a.get("sure") and a.get("plate"))})
    return out


def read_photos(p, state, files, token_fn, drive, cfg, log, ask_photos, pid=""):
    """Have Claude look at the pack's photos for its photo questions. -> (tried value, answers): tried is the number
    of photos read, 0 when none are in the slots, or why they could not be read."""
    import shutil
    import tempfile
    qs = [{k: q[k] for k in ("id", "q", "hint") if q.get(k)} for q in p.get("questions", []) if from_photos(q)]
    slots = photo_slots(p, state)
    if not qs or not slots: return 0, []
    folder = tempfile.mkdtemp(prefix="pack_photos_")
    try:
        sent = save_photos(slots, folder, files, token_fn, drive, log, pid=pid or p.get("id") or "", cfg=cfg)
        if not sent: return "the photos added could not be read (no preview saved)", []
        res = ask_photos({"pack": {"report": p.get("report"), "job": p.get("job"), "questions": qs}, "photos": sent},
                         folder, cfg, log)
        if res is None: return PHOTOS_RETRY, []
        return len(sent), photo_answers(res, {q["id"] for q in qs})
    finally:
        shutil.rmtree(folder, ignore_errors=True)


# ---------------------------------------------------------------- Claude
def ask_claude(payload, cfg, log, timeout=1800, prompt=PROMPT, read_dir=None, model="sonnet", tools=None, web=False):
    """One headless Claude Code call. -> the reply's JSON ({"answers": [...]}; the review prompt's reply may hold
    "review", "dug", "unanswerable" lists instead) or None. No read_dir: no tools. With read_dir (its working folder):
    Read, Glob and Grep (or `tools`) confined to it, and with web also WebFetch on WEB_DOMAINS only; no MCP, no other tool."""
    sys.path.insert(0, str(ROOT / "cards"))
    from ai_step import find_claude
    exe = find_claude(cfg)
    if not exe:
        log("Report packs: research skipped (Claude Code not found)"); return None
    cwd = Path(read_dir) if read_dir else ROOT / "output" / "cards" / "ai_cwd"; cwd.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"): env.pop(k, None)
    if cfg.get("CLAUDE_CODE_OAUTH_TOKEN"): env["CLAUDE_CODE_OAUTH_TOKEN"] = cfg["CLAUDE_CODE_OAUTH_TOKEN"]
    if read_dir:
        names = list(tools or FILE_TOOLS); allowed = list(names)
        if web: names.append("WebFetch"); allowed += [f"WebFetch(domain:{d})" for d in WEB_DOMAINS]
        tool_args = ["--restricted", "--tools", ",".join(names), "--allowedTools", ",".join(allowed), "--permission-prompts", "none"]
    else:
        tool_args = ["--tools", ""]
    keys = ("answers", "review", "dug", "unanswerable") if str(prompt) == str(REVIEW_PROMPT) else ("answers",)
    args = [exe, "-p", "--model", model, "--effort", "medium", *tool_args, "--strict-mcp-config", "--setting-sources", "",
            "--system-prompt-file", str(prompt), "--no-session-persistence", "--output-format", "json"]
    for attempt in range(2):
        try:
            r = subprocess.run(args, input=json.dumps(payload, ensure_ascii=False, default=str), capture_output=True, text=True,
                               encoding="utf-8", cwd=cwd, env=env, timeout=timeout)
            res = json.loads((r.stdout or "").strip())
            if res.get("is_error"): raise ValueError(str(res.get("result"))[:200])
            text = re.sub(r"^```(?:json)?\s*|\s*```$", "", (res.get("result") or "").strip())
            i, j = text.find("{"), text.rfind("}")
            out = json.loads(text[i:j + 1])
            if isinstance(out, dict) and any(isinstance(out.get(k), list) for k in keys): return out
            raise ValueError("no answers list")
        except Exception as e:              # noqa: BLE001
            msg = str(e).replace("\n", " ")[:200]
            log(f"Report packs: research reply problem (attempt {attempt + 1}): {msg}")
            if re.search(r"login|logged in|auth", msg, re.I): return None
            time.sleep(3)
    return None


def ask_claude_photos(payload, folder, cfg, log, timeout=600):
    """The photo call: Claude reads only the photos in folder (Read tool only, nothing else)."""
    return ask_claude(payload, cfg, log, timeout=timeout, prompt=PHOTO_PROMPT, read_dir=folder, tools=("Read",))


# ---------------------------------------------------------------- the Opus review and dig
JOB_REF = re.compile(r"\b(C\d+)-\d+[A-Za-z]?\b")   # group 1 is the client ref
UNANSWERABLE = {"client_only", "site_visit", "not_yet", "judgement", "not_found", "not_applicable"}


def review(pack, answers, copy_dir, site, cfg, log, ask=None):
    """One Opus call per pack: check the answers against their files and dig into the blanks.
    -> {"review": [...], "dug": [...], "unanswerable": [...]} or None (switched off, or Claude gave nothing)."""
    if str(cfg.get("RESEARCH_REVIEW", "on")).strip().lower() == "off": return None
    if ask is None:
        ask = lambda payload: ask_claude(payload, cfg, log, model="opus", read_dir=copy_dir, web=True, prompt=REVIEW_PROMPT)  # noqa: E731
    qs = [{"id": q["id"], "q": q.get("q"), "hint": q.get("hint")} for q in pack.get("questions", [])
          if to_research(q) and may_fill(q)]
    res = ask({"job": {"ref": pack.get("job_ref"), "name": pack.get("job")}, "site": site, "questions": qs, "answers": answers})
    if not isinstance(res, dict): return None
    return {k: [x for x in res.get(k) or [] if isinstance(x, dict) and isinstance(x.get("id"), str)]
            for k in ("review", "dug", "unanswerable")}


NO_ANSWER = re.compile(r"\s*(?:\[check\]\s*)?(?:(?:[\w' ]{0,40}\b)?not (?:yet )?(?:confirmed|known|stated|recorded|established|available)\b|unknown\b|unclear\b|"
                       r"still to be\b|to be (?:confirmed|checked)\b|tbc\b)", re.I)


def is_answer(a):
    """False for a reply that only says the answer is missing ("Flood zone not confirmed"): the question is still open."""
    text = str(a.get("answer") or "").strip()
    return bool(text) and not NO_ANSWER.match(text)


def _plain(s):
    return re.sub(r"[^a-z0-9]+", "", str(s or "").lower())


def quotes_hold(answers, copy_dir, site):
    """An answer stays sure only when every part of its quote is really in the job copy or the public records read.
    A web page's quote cannot be checked here, so it is for staff to check. Changes the answers; -> how many it doubted."""
    sure = [a for a in answers if a.get("sure")]
    if not sure: return 0
    text = "\n".join([_plain(json.dumps(site or {}, ensure_ascii=False, default=str))]
                     + [_plain(p.read_text(encoding="utf-8", errors="replace")) for p in sorted(Path(copy_dir).rglob("*"))
                        if p.suffix in (".txt", ".md", ".json", ".jsonl") and p.name != "questions.json"])
    n = 0
    for a in sure:
        parts = [x for x in (_plain(x) for x in re.split(r"\.{3,}|\u2026", str(a.get("quote") or ""))) if x]
        if not parts or not all(x in text for x in parts): a["sure"] = False; n += 1
    return n


def _other_job(source, job_ref):
    """True if the source path names a job of a different client (another client's file in a mixed folder).
    The client ref is the part of the job ref before the dash: an earlier job of the same client is a valid source.
    A path naming no job ref (general files, a web page) is fine; with no job_ref nothing is dropped."""
    m = JOB_REF.search(str(job_ref or ""))
    if not m: return False
    return any(c != m.group(1) for c in JOB_REF.findall(str(source or "")))


def apply_review(pack_questions, answers, result, job_ref):
    """Fold the Opus result into the researcher's answers. answers: list of {id, answer, source, quote, sure};
    -> the new list. right: kept (not sure if wrongly_sure). partly: corrected, not sure. wrong/unsupported: corrected
    (not sure) or dropped. dug: added, sure only if Opus was sure and quoted. Any answer whose source is another client's
    job file is dropped. unanswerable: reason goes to the question's "tried"."""
    out = {a["id"]: dict(a) for a in answers or [] if isinstance(a, dict) and isinstance(a.get("id"), str)}
    qs = {q["id"]: q for q in pack_questions}
    result = result or {}
    for r in result.get("review") or []:
        a = out.get(r.get("id"))
        if not a: continue
        verdict, fixed = r.get("verdict"), str(r.get("corrected") or "").strip()
        if verdict == "right":
            if r.get("wrongly_sure"): a["sure"] = False
        elif verdict in ("partly", "wrong", "unsupported"):
            if fixed:
                a.pop("note", None)
                if r.get("note"): a["note"] = r["note"]
                a.update(answer=fixed, sure=False, source=r.get("source") or a.get("source"), quote=r.get("quote") or "")
            elif verdict == "partly": a["sure"] = False
            else: del out[a["id"]]
    for d in result.get("dug") or []:
        q = qs.get(d.get("id"))
        if not q or d["id"] in out or not str(d.get("answer") or "").strip(): continue
        if NEVER.match(q.get("q", "")) or not may_fill(q) or q.get("answer"): continue
        out[d["id"]] = {"id": d["id"], "answer": str(d["answer"]).strip(), "source": d.get("source"), "quote": d.get("quote"),
                        "sure": bool(d.get("sure")) and bool(str(d.get("quote") or "").strip()),
                        **({"note": d["note"]} if d.get("note") else {})}
    for i in [i for i, a in out.items() if _other_job(a.get("source"), job_ref)]: del out[i]
    for u in result.get("unanswerable") or []:
        q = qs.get(u.get("id"))
        if q and u["id"] not in out:
            q["tried"] = u.get("reason") if u.get("reason") in UNANSWERABLE else "not_found"
    return list(out.values())


def plain_source(path):
    """A file's path in the job copy, as a person would say it: "email, 14 Sep 2026", "your visit notes"."""
    s = str(path or "").strip()
    m = re.match(r"emails/(\d{4}-\d\d-\d\d)", s)
    if m:
        try: d = dt.date.fromisoformat(m.group(1)); return f"email, {d.day} {d:%b %Y}"
        except ValueError: return "email"
    for start, name in (("notes/master.json", "the master spreadsheet"), ("notes/visit_notes", "your visit notes"),
                        ("notes/earlier_jobs", "an earlier job"), ("records/", "the job's records")):
        if s.startswith(start): return name
    if s.startswith("files/"): return re.sub(r"(\.(txt|pdf|docx?|xlsx?|odt))+$", "", s.split("/")[-1], flags=re.I)[:80]
    return s[:80]


FACT_CHARS = 160            # a fact sits under a button, so it is short


def evidence_for(pack, copy_dir, site, cfg, log, ask=None):
    """One Sonnet call per pack: facts in the job's files that support the reasons the surveyor can press.
    -> {question id: [{"o": option, "fact", "source"}]} or None when Claude gave nothing. A fact is kept only if its
    quote is really in the job copy or the public records, and it is not from another client's file."""
    qs = [{k: q[k] for k in ("id", "q", "options")} for q in pack.get("questions", []) if q.get("reason")]
    if not qs: return {}
    ask = ask or (lambda payload: ask_claude(payload, cfg, log, read_dir=copy_dir, prompt=REASONS_PROMPT))
    res = ask({"pack": {"report": pack["report"], "job": pack.get("job"), "job_ref": pack["job_ref"], "questions": qs}, "site": site})
    if not isinstance(res, dict): return None
    offered = {q["id"]: q["options"] for q in qs}
    rows = [dict(a, sure=True) for a in res.get("answers") or [] if isinstance(a, dict)
            and a.get("option") in offered.get(str(a.get("id")), ()) and str(a.get("fact") or "").strip()
            and not _other_job(a.get("source"), pack["job_ref"])]
    dropped = quotes_hold(rows, copy_dir, site)
    if dropped: log(f"Report packs: {dropped} supporting facts left out: their quote is not in the files")
    out = {}
    for a in rows:
        mine = out.setdefault(a["id"], [])
        if a["sure"] and all(e["o"] != a["option"] for e in mine):
            mine.append({"o": a["option"], "fact": str(a["fact"]).strip()[:FACT_CHARS], "source": plain_source(a.get("source")),
                         "path": str(a.get("source") or "")[:200]})
    return {k: v for k, v in out.items() if v}


# ---------------------------------------------------------------- the step
def kept(q):
    """True if q's answer is from the master, the job card or the firm's standard answers: it stays when a pack is
    researched again. Any other answer is research and is redone."""
    src = str(q.get("source") or "")
    return bool(q.get("answer")) and (not src or "master spreadsheet" in src or "job card" in src or src.startswith(FIRM))


def research_cap(cfg):
    """Most packs researched in one run: settings RESEARCH_CAP, default 12."""
    return int((cfg or {}).get("RESEARCH_CAP") or 12)


def batches(qs, size=BATCH):
    """Split questions into lists of at most `size`, keeping each group together where it fits."""
    groups = {}
    for q in qs: groups.setdefault(q.get("group"), []).append(q)
    units = []
    for g in groups.values():
        units += [g[i:i + size] for i in range(0, len(g), size)] if len(g) > size else [g]
    out, cur = [], []
    for u in units:
        if cur and len(cur) + len(u) > size: out.append(cur); cur = []
        cur = cur + u
    return out + ([cur] if cur else [])


EXTRA_FILES = (("master", "master.json", "the firm's master spreadsheet, the client's row and the job's row: check this first"),
               ("visit_notes", "visit_notes.txt", "site visit notes typed by the surveyor"),
               ("earlier_jobs", "earlier_jobs.txt", "the client's earlier jobs and the answers staff ticked"),
               ("scheme_pages", "scheme_pages.json", "GOV.UK scheme guidance pages"),
               ("companies_house", "companies_house.json", "the client's Companies House record"))


def write_extras(copy, index_text, ev, questions):
    """Put what is not in the folder copy (the master spreadsheet's rows, visit notes, earlier jobs, scheme pages,
    Companies House) and the pack's questions into the copy as files, and list them at the top of index.md.
    index_text: the copy's index as job_copy wrote it."""
    import shutil
    notes = copy / "notes"
    shutil.rmtree(notes, ignore_errors=True)
    lines = []
    for key, name, what in EXTRA_FILES:
        if not ev.get(key): continue
        notes.mkdir(exist_ok=True)
        v = ev[key]
        (notes / name).write_text(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str, indent=1), encoding="utf-8")
        lines.append(f"- notes/{name}: {what}")
    (copy / "questions.json").write_text(json.dumps(questions, ensure_ascii=False, indent=1), encoding="utf-8")
    if lines:
        title, _, rest = index_text.partition("\n")
        index_text = "\n".join([title, "", "# Notes (read these first)", *lines, "", "# Job folder", rest.lstrip("\n")])
    (copy / "index.md").write_text(index_text, encoding="utf-8")


def research_types(cfg):
    """The report types researched anew (setting RESEARCH_TYPES, a comma list) -> a set, or None for every type."""
    text = str((cfg or {}).get("RESEARCH_TYPES") or "").strip() or RESEARCH_TYPES
    names = {x.strip().lower() for x in text.split(",") if x.strip()}
    return None if "all" in names else names


def stored_pack(existing, pid):
    """The pack as the last run wrote it to the List -> dict."""
    try: return json.loads((existing.get("_report|" + pid) or {}).get("Task") or "{}") or {}
    except ValueError: return {}


def reuse(pack, stored):
    """Put the earlier research back into the pack."""
    old = stored.get("research") or {}
    if old.get("answers") or not old.get("at"):
        apply(pack, old); return
    for q in stored.get("questions") or []:       # a trimmed copy: the answers are only in the stored questions
        mine = next((x for x in pack["questions"] if x["id"] == q.get("id")), None)
        if mine is not None and q.get("source") and not kept(q) and not mine.get("answer") and may_fill(mine):
            mine["answer"], mine["source"] = q.get("answer"), q["source"]
    put_evidence(pack, old)
    pack["research"] = old


def research(packs, existing, wb, rows, ref, cfg, log=print, cap=40, today=None, workers=4, ask=ask_claude, token_fn=None,
             ask_photos=ask_claude_photos, ask_review=None, ask_reasons=None):
    """Fill packs (in place) from earlier research kept in the List, and research up to `cap` packs whose evidence
    changed, of the types in RESEARCH_TYPES. existing = the List as read; rows/ref as in register/tasks.
    -> the ids of the packs whose research is current: reused unchanged, or done this run. A pack with nothing for
    the agent to try is not researched (register/pack_plan.py plans it without)."""
    today = today or dt.date.today()
    clients = {str(c.get("Client ref") or "").strip(): c for c in rows(wb, "Clients")}
    jobs = {ref(j.get("Job ref")): j for j in rows(wb, "Jobs")}
    SOURCES.pop("src", None)
    types = research_types(cfg)
    enabled = lambda p: types is None or str(p.get("type") or "").lower() in types
    digests = digests_for(sorted({p["job_ref"] for p in packs.values() if enabled(p)}), wb, today, log)
    src = SOURCES.get("src")
    if src is not None and getattr(src, "all_msgs", None) is None: src.all_msgs = _csv("messages_index.csv")
    todo, current = [], set()
    if not digests and any(enabled(p) for p in packs.values()):
        log("Report packs: earlier research reused only (no job evidence on this machine)")
    try:
        from register import pack_sources as PS
    except Exception as e:                  # noqa: BLE001 - research still runs without them
        PS = None; log(f"Report packs: firm answers and earlier jobs not read ({type(e).__name__})")
    firm_n = sum(apply_firm(p, PS.firm_answers(p["type"])) for p in packs.values()) if PS else 0
    if firm_n: log(f"Report packs: {firm_n} answers from the firm's standard answers")
    from register import record_answers as RA      # what a record settles is never asked of Claude or staff
    recorded = {}
    for pid, p in packs.items():
        j = jobs.get(p["job_ref"]) or {}
        cref = str(j.get("Client ref") or "").strip() or p["job_ref"].split("-")[0]
        try:
            recorded[pid] = RA.answer(p, RA.load_sources(p["job_ref"], cref, OUT, j, clients.get(cref, {})), today)
        except Exception as e:              # noqa: BLE001 - records never stop research
            recorded[pid] = []; log(f"Report packs: records not read for {pid} ({type(e).__name__})")
    known = {pid: {a["id"] for a in found if a["sure"]} for pid, found in recorded.items()}
    for pid, p in packs.items():
        if not any(to_research(q) for q in p.get("questions", [])): continue   # nothing the agent can try
        stored = stored_pack(existing, pid)
        old = stored.get("research") or {}
        if not enabled(p):                          # not researched anew: it keeps and shows what it had
            if old: reuse(p, stored); current.add(pid)
            continue
        st = staff_state(existing, pid)
        if st.get("dismissed"):                     # staff said "not needed": it is off the page, so not worth a place
            if old: reuse(p, stored)
            continue
        fp = fingerprint(p, digests.get(p["job_ref"]), st.get("visit_notes"),
                         photo_keys(p, st) if any(from_photos(q) for q in p.get("questions", [])) else ())
        if old: reuse(p, stored)                    # the last answers, until any new ones come
        if old.get("fp") == fp:                     # unchanged: the earlier research is current
            current.add(pid); continue
        if old and p["job_ref"] not in digests:     # no evidence here to redo it: the earlier answers, not current
            continue
        if digests: todo.append((pid, fp))
    on_page = lambda pid: (existing.get("_report|" + pid) or {}).get("BoardDate") == "_reports"
    todo.sort(key=lambda x: (not on_page(x[0]), str(packs[x[0]].get("due") or "9999")))   # what staff can see first, then by due date
    if len(todo) > cap: log(f"Report packs: {len(todo) - cap} packs wait for tomorrow's research (cap {cap} a run)")
    todo = todo[:cap]
    site_cache = {}
    from register import job_copy as JC
    jobs_rows = [JC.master_row(j) for j in jobs.values()]    # no monday.com columns
    scan = Scan()
    drive = cfg.get("DRIVE_ID") or "b!RIw07MbkoECGamabF3Vo-LDGBpcESVFFjEDNApbmj3wt_aQn7XsCQbjt0QBC3hoV"
    if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))

    def one(item):
        try:
            return one_pack(item)
        except Exception as e:              # noqa: BLE001 - one pack never stops the rest
            log(f"Report packs: research failed for {item[0]} ({type(e).__name__}: {str(e)[:160]})")
            return item[0], None

    built, locks, guard = {}, {}, threading.Lock()

    def one_pack(item):
        pid, fp = item
        p = packs[pid]
        with guard: lock = locks.setdefault(p["job_ref"], threading.Lock())
        with lock:                          # packs of one job share one copy folder: one at a time
            return pack_research(pid, fp, p)

    def pack_research(pid, fp, p):
        job_ref = p["job_ref"]
        old = stored_pack(existing, pid).get("research") or {}
        job = jobs.get(job_ref) or {}
        cref = str(job.get("Client ref") or "").strip()
        client = clients.get(cref, {})
        cref = cref or job_ref.split("-")[0]
        ev = digests.get(job_ref) or {}
        ev = {k: v for k, v in ev.items() if k not in ("hash", "previous_card", "trimmed")}
        ev["events"] = [e for e in ev.get("events") or [] if not (isinstance(e, dict) and e.get("kind") == "M")]   # monday.com
        ev["found_in_documents"] = scan.found(job_ref)
        # only answers from the master, the job card or the firm go with a question: one left from earlier research
        # would be skipped as "already answered", then cleared below, so each new research lost answers
        qs = [{k: q[k] for k in ("id", "group", "q", "hint", "answer") if q.get(k) and (k != "answer" or kept(q))}
              for q in p["questions"] if to_main(q) and q["id"] not in known[pid]]
        site, copy, names, answers, failed, reasons = {}, None, [], {}, [], {}
        tried = {"evidence": bool(digests.get(job_ref)), "documents": []}
        if qs:
            if job_ref not in built:
                made = Path(JC.build(job_ref, cref, scan.client_files(cref), src, token_fn, drive, log=log, scan=scan))
                built[job_ref] = made, (made / "index.md").read_text(encoding="utf-8")
            copy, index_text = built[job_ref]
            docs = sorted((copy / "files").glob("*.txt"))
            texts = [d.read_text(encoding="utf-8", errors="replace") for d in docs]
            names = [d.name[:-4] for d in docs]
            ev["documents"] = [{"name": n, "text": t} for n, t in zip(names, texts)]
            site = site_for(p, client, site_cache, log, ev, texts)
        tried.update(documents=names, public=public_tried(site, bool(site_key(client))) if needs_site(p) else
                     {"located": False, "failed": {}})
        extra_sources(p, pid, client, ev, tried, existing, jobs_rows, PS, log)
        if qs:
            master = {k: v for k, v in (("client", JC.master_row(client)), ("job", JC.master_row(job))) if v}
            if master: ev["master"] = master
            write_extras(copy, index_text, ev, qs)
            bs = batches(qs)

            def run(b):
                try:
                    return ask({"pack": {"report": p["report"], "job": p.get("job"), "job_ref": job_ref, "questions": b},
                                "site": site, "job_dir_index": "index.md"}, cfg, log, read_dir=copy)
                except Exception as e:      # noqa: BLE001 - one batch never stops the others
                    log(f"Report packs: a batch failed for {pid} ({type(e).__name__}: {str(e)[:120]})"); return None
            with ThreadPoolExecutor(3) as pool: results = list(pool.map(run, bs))
            if all(r is None for r in results): return pid, None
            for b, r in zip(bs, results):
                if r is None: failed += [q["id"] for q in b]; continue
                for a in r.get("answers") or []:
                    if isinstance(a, dict) and isinstance(a.get("id"), str) and a["id"] not in answers:
                        answers[a["id"]] = dict(a, sure=bool(a.get("sure") and str(a.get("quote") or "").strip()))
            # the reviewer sees only the master's, job card's and firm's answers: an earlier research answer left on a
            # question would stop it being dug again, and then be cleared
            rq = [{k: v for k, v in q.items() if k != "tried" and (kept(q) or k not in ("answer", "source", "note"))}
                  for q in p["questions"] if to_main(q) and q["id"] not in known[pid]]
            result = review({"job_ref": job_ref, "job": p.get("job"), "questions": rq}, list(answers.values()), copy, site, cfg, log,
                            ask=ask_review)
            merged = apply_review(rq, list(answers.values()), result, job_ref) if result is not None else list(answers.values())
            if result is None and str(cfg.get("RESEARCH_REVIEW", "on")).strip().lower() != "off":
                for a in merged: a["sure"] = False          # the reviewer gave nothing: staff check every one
            merged = [a for a in merged if is_answer(a)]
            doubted = quotes_hold(merged, copy, site)
            if doubted: log(f"Report packs: {doubted} answers marked to check: their quote is not in the files")
            reasons = {q["id"]: q["tried"] for q in rq if q.get("tried") in UNANSWERABLE and not kept(q)}
            have = {a["id"] for a in merged if str(a.get("answer") or "").strip()}
            before = {a["id"]: a for a in old.get("answers") or [] if isinstance(a, dict) and isinstance(a.get("id"), str)}
            for q in p["questions"]:        # a failed batch keeps its questions' earlier answers (and reasons)
                if q["id"] not in failed or q["id"] in have or kept(q): continue
                a = before.get(q["id"])
                if not a and q.get("answer") and q.get("source"):       # a trimmed copy holds them in the questions only
                    text = str(q["answer"])
                    a = {"id": q["id"], "answer": re.sub(r"^\[check\]\s*", "", text), "source": q["source"],
                         "sure": not text.startswith("[check]")}
                if a: merged = [x for x in merged if x["id"] != q["id"]] + [a]
                elif q["id"] in (old.get("reasons") or {}): reasons.setdefault(q["id"], old["reasons"][q["id"]])
        else:
            merged = []
        res = {"answers": merged}
        if any(from_photos(q) for q in p["questions"]):
            tried["photos"], seen = read_photos(p, staff_state(existing, pid), scan.files[job_ref], token_fn, drive,
                                                cfg, log, ask_photos, pid=pid)
            have = {a.get("id") for a in res["answers"] if str(a.get("answer") or "").strip()}
            res["answers"] = list(res["answers"]) + [a for a in seen if isinstance(a, dict) and a.get("id") not in have]
            if tried["photos"] == PHOTOS_RETRY: fp = fp + "-photos-retry"   # a passing failure: read them again next run
        if failed: fp = fp + "-retry"       # a batch failed: research the pack again next run
        found = [dict(a, answer=str(a.get("answer") or "")[:1000]) for a in res["answers"]
                 if isinstance(a, dict) and not is_today(a, today)]
        answered = {a.get("id") for a in found if a.get("answer", "").strip()}
        support = None
        if qs and any(q.get("reason") for q in p["questions"]):
            try: support = evidence_for(p, copy, site, cfg, log, ask=ask_reasons)
            except Exception as e:          # noqa: BLE001 - the reasons can still be pressed without facts
                log(f"Report packs: supporting facts failed for {pid} ({type(e).__name__}: {str(e)[:120]})")
            if support is None: support = old.get("evidence") or {}; fp = fp if fp.endswith("-retry") else fp + "-retry"
        res = {"fp": fp, "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "tried": tried,
               "answers": found, "reasons": {k: v for k, v in reasons.items() if k not in answered}}
        if support is not None: res["evidence"] = support
        return pid, res

    got = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for pid, res in pool.map(one, todo):
            if res is None: continue
            for q in packs[pid]["questions"]:         # start again from the master's answers, then add the new research
                if q.get("source") and not kept(q):
                    q.pop("answer", None); q.pop("source", None)
            apply(packs[pid], res, today); got += 1; current.add(pid)
    for pid, p in packs.items(): RA.fill(p, recorded[pid])
    log(f"Report packs: researched {got} of {len(todo)} packs this run")
    return current

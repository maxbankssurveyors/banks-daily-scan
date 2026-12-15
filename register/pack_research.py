"""
pack_research.py - fills in each report pack's questions from every source we can reach, before staff see it.

For each pack (register/report_packs.py) whose job's evidence has changed since it was last researched:
  1. the job's digest (cards/digest.py: its emails, files, attachments, Monday notes, calls and master facts),
  2. public records about the site (agents/facts/site_facts.py: flood, rights of way, coal, roads, MOD, planning
     history), for report types that are about a site,
  3. Claude Code in headless mode, on the firm's Claude plan (no tools, no MCP, an empty folder: it can only read
     what it is given), answers each question it can, with the source and whether it is sure.
Answers go into the pack as suggestions with their source; anything not sure is marked [check]. Staff still tick
every one. Fees, prices, values and opinions are never filled in (the prompt forbids it and the code drops any answer
to a "Surveyor to decide" question).

Only questions the agent can try are sent: those with a source other than the master in their get
(register/pack_needs.py), and on older packs the "agent" group. Each research also records what it tried
(pack["research"]["tried"]): whether the job had evidence, which documents were read, whether the site was found in
public records and which of them failed and why. register/pack_plan.py turns that into the "tried" note on every
question a person must answer.

Each pack keeps its research in the List (pack["research"] = {fp, at, answers, tried}), so a pack is only researched
again when its job's evidence, its questions or this step's version change. At most `cap` packs a run, soonest due
first. Nothing here touches email, SharePoint files or Monday: it only reads what the run already has.
"""
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROMPT = Path(__file__).resolve().parent / "pack_research_prompt.md"
VERSION = 1             # raise to research every pack again
SITE_TYPES = {"planning_statement", "class_q", "part6_prior_approval", "sales_particulars", "valuation_redbook",
              "expert_witness", "rle1_answers"}
NEVER = re.compile(r"^\s*surveyor to decide", re.I)
MAX_EVIDENCE = 60000    # characters of digest sent per pack


def _hash(*parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


def fingerprint(pack, digest):
    qs = [(q["id"], q["q"]) + ((q["get"],) if q.get("get") else ()) for q in pack.get("questions", [])]
    return f"r{VERSION}-" + _hash(qs, (digest or {}).get("hash"), pack.get("stage"))


def apply(pack, research):
    """Put researched answers into the pack's questions (only where the master gave none). -> the pack."""
    found = {a["id"]: a for a in (research or {}).get("answers", []) if isinstance(a, dict) and a.get("id")}
    for q in pack.get("questions", []):
        a = found.get(q["id"])
        if not a or NEVER.match(q.get("q", "")) or not str(a.get("answer") or "").strip(): continue
        if not may_fill(q): continue                                # only a person (or the master) answers it
        if q.get("answer") and not a.get("note"): continue          # the master's answer stands unless shown wrong
        text = str(a["answer"]).strip()[:2000]
        q["answer"] = text if a.get("sure") else f"[check] {text}"
        q["source"] = str(a.get("source") or "the job's emails and files")[:300]
        if a.get("note"): q["hint"] = (q.get("hint", "") + " " + str(a["note"])[:300]).strip()
    pack["research"] = research
    return pack


def to_research(q):
    """True if the agent should try to answer this question from the job's evidence, documents or public records."""
    if NEVER.match(q.get("q", "")) or q.get("judgement"): return False
    if "who" in q or "get" in q:
        return any(isinstance(s, dict) and s.get("from") not in (None, "master") for s in q.get("get") or [])
    return q.get("group") == "agent"                 # a pack made before who/get existed


def may_fill(q):
    """True if research may put an answer in this question: any question on an older pack, else only one the agent
    can try (never one only a person answers, never a judgement)."""
    return to_research(q) if ("who" in q or "get" in q or q.get("judgement")) else True


def needs_site(pack):
    """True if the pack's report is about a site or any of its questions looks in public records."""
    return pack.get("type") in SITE_TYPES or any(
        isinstance(s, dict) and s.get("from") == "public" for q in pack.get("questions", []) for s in q.get("get") or [])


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
    return {"located": bool(site.get("located")), "failed": failed}


# ---------------------------------------------------------------- inputs
def digests_for(refs, wb, today, log):
    """-> {ref: digest} built from the run's scan outputs (empty if they are not on this machine)."""
    cards_dir = str(ROOT / "cards")
    if cards_dir not in sys.path: sys.path.insert(0, cards_dir)
    try:
        import digest as D
        src = D.Sources(wb)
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
        for name, store in (("grant_docs.csv", self.grant), ("facts.csv", self.facts),
                            ("job_background.csv", self.background), ("files_index.csv", self.files)):
            for r in _csv(name):
                jr = (r.get("job_ref") or "").strip().upper()
                if jr: store[jr].append(r)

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


def read_docs(files, token_fn, drive, log, chars=7000, total=40000):
    """Download the job's key documents (read only) and return their text, clipped. -> [{name, modified, text}]."""
    if not files or not token_fn or not drive: return []
    import requests
    from readers import text_from_bytes
    out, used = [], 0
    for f in files:
        if used >= total: break
        try:
            r = requests.get(f"https://graph.microsoft.com/v1.0/drives/{drive}/items/{f['id']}/content",
                             headers={"Authorization": "Bearer " + token_fn()}, timeout=120)
            if r.status_code != 200 or len(r.content) > 25_000_000: continue
            t = re.sub(r"[ \t]+", " ", text_from_bytes(f["name"], r.content) or "").strip()
        except Exception as e:              # noqa: BLE001
            log(f"Report packs: a document was not read ({type(e).__name__})"); continue
        if not t: continue
        t = t[: min(chars, total - used)]
        used += len(t)
        out.append({"name": f["name"], "modified": (f.get("modified") or "")[:10], "text": t})
    return out


def site_key(client):
    return str(client.get("Postcode") or "").strip().upper() or str(client.get("Address") or "").strip()


def site_for(pack, client, cache, log):
    if not needs_site(pack): return {}
    pc = str(client.get("Postcode") or "").strip().upper()
    addr = str(client.get("Address") or "").strip()
    key = pc or addr
    if not key: return {}
    if key in cache: return cache[key]
    try:
        from agents.facts import site_facts as SF
        cache[key] = SF.site_facts(postcode=pc or None, address=None if pc else addr, timeout_s=150)
    except Exception as e:                  # noqa: BLE001
        log(f"Report packs: public records not read ({type(e).__name__}: {str(e)[:120]})")
        cache[key] = {}
    return cache[key]


# ---------------------------------------------------------------- Claude
def ask_claude(payload, cfg, log, timeout=600):
    """One headless Claude Code call (no tools). -> {"answers": [...]} or None."""
    sys.path.insert(0, str(ROOT / "cards"))
    from ai_step import find_claude
    exe = find_claude(cfg)
    if not exe:
        log("Report packs: research skipped (Claude Code not found)"); return None
    cwd = ROOT / "output" / "cards" / "ai_cwd"; cwd.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"): env.pop(k, None)
    if cfg.get("CLAUDE_CODE_OAUTH_TOKEN"): env["CLAUDE_CODE_OAUTH_TOKEN"] = cfg["CLAUDE_CODE_OAUTH_TOKEN"]
    args = [exe, "-p", "--model", "sonnet", "--effort", "medium", "--tools", "", "--strict-mcp-config", "--setting-sources", "",
            "--system-prompt-file", str(PROMPT), "--no-session-persistence", "--output-format", "json"]
    for attempt in range(2):
        try:
            r = subprocess.run(args, input=json.dumps(payload, ensure_ascii=False, default=str), capture_output=True, text=True,
                               encoding="utf-8", cwd=cwd, env=env, timeout=timeout)
            res = json.loads((r.stdout or "").strip())
            if res.get("is_error"): raise ValueError(str(res.get("result"))[:200])
            text = re.sub(r"^```(?:json)?\s*|\s*```$", "", (res.get("result") or "").strip())
            i, j = text.find("{"), text.rfind("}")
            out = json.loads(text[i:j + 1])
            if isinstance(out, dict) and isinstance(out.get("answers"), list): return out
            raise ValueError("no answers list")
        except Exception as e:              # noqa: BLE001
            msg = str(e).replace("\n", " ")[:200]
            log(f"Report packs: research reply problem (attempt {attempt + 1}): {msg}")
            if re.search(r"login|logged in|auth", msg, re.I): return None
            time.sleep(3)
    return None


# ---------------------------------------------------------------- the step
def research(packs, existing, wb, rows, ref, cfg, log=print, cap=40, today=None, workers=4, ask=ask_claude, token_fn=None):
    """Fill packs (in place) from earlier research kept in the List, and research up to `cap` packs whose evidence
    changed. existing = the List as read; rows/ref as in register/tasks.
    -> the ids of the packs whose research is current: reused unchanged, or done this run. A pack with nothing for
    the agent to try is not researched (register/pack_plan.py plans it without)."""
    today = today or dt.date.today()
    clients = {str(c.get("Client ref") or "").strip(): c for c in rows(wb, "Clients")}
    jobs = {ref(j.get("Job ref")): j for j in rows(wb, "Jobs")}
    digests = digests_for(sorted({p["job_ref"] for p in packs.values()}), wb, today, log)
    todo, current = [], set()
    if not digests: log("Report packs: earlier research reused only (no job evidence on this machine)")
    for pid, p in packs.items():
        if not any(to_research(q) for q in p.get("questions", [])): continue   # nothing the agent can try
        old = {}
        try: old = (json.loads((existing.get("_report|" + pid) or {}).get("Task") or "{}") or {}).get("research") or {}
        except ValueError: pass
        fp = fingerprint(p, digests.get(p["job_ref"]))
        if old.get("fp") == fp and not old.get("answers") and old.get("at"):   # trimmed copy: answers are in the questions
            for q in (json.loads((existing.get("_report|" + pid) or {}).get("Task") or "{}").get("questions") or []):
                mine = next((x for x in p["questions"] if x["id"] == q["id"]), None)
                if mine is not None and q.get("source") and not mine.get("answer") and may_fill(mine):
                    mine["answer"], mine["source"] = q.get("answer"), q["source"]
            p["research"] = old; current.add(pid); continue
        if old.get("fp") == fp:                     # unchanged: the earlier research is current
            apply(p, old); current.add(pid); continue
        if old and p["job_ref"] not in digests:     # no evidence here to redo it: the earlier answers, not current
            apply(p, old); continue
        if old: apply(p, old)                       # keep the last answers until the new ones come
        if digests: todo.append((pid, fp))
    todo.sort(key=lambda x: str(packs[x[0]].get("due") or "9999"))
    if len(todo) > cap: log(f"Report packs: {len(todo) - cap} packs wait for tomorrow's research (cap {cap} a run)")
    todo = todo[:cap]
    site_cache = {}
    scan = Scan()
    drive = cfg.get("DRIVE_ID") or "b!RIw07MbkoECGamabF3Vo-LDGBpcESVFFjEDNApbmj3wt_aQn7XsCQbjt0QBC3hoV"
    if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))

    def one(item):
        pid, fp = item
        p = packs[pid]
        client = clients.get(str((jobs.get(p["job_ref"]) or {}).get("Client ref") or "").strip(), {})
        ev = digests.get(p["job_ref"]) or {}
        ev = {k: v for k, v in ev.items() if k not in ("hash", "previous_card")}
        evj = json.dumps(ev, ensure_ascii=False, default=str)
        if len(evj) > MAX_EVIDENCE: ev["events"] = ev.get("events", [])[: max(5, len(ev.get("events", [])) * MAX_EVIDENCE // len(evj))]
        site = site_for(p, client, site_cache, log)
        ev["found_in_documents"] = scan.found(p["job_ref"])
        ev["documents"] = read_docs(scan.key_docs(p["job_ref"], p["type"], extra=doc_words(p)), token_fn, drive, log)
        tried = {"evidence": bool(digests.get(p["job_ref"])), "documents": [d["name"] for d in ev["documents"]],
                 "public": public_tried(site, bool(site_key(client))) if needs_site(p) else {"located": False, "failed": {}}}
        qs = [{k: q[k] for k in ("id", "group", "q", "hint", "answer") if q.get(k)} for q in p["questions"] if to_research(q)]
        res = ask({"pack": {"report": p["report"], "job": p.get("job"), "questions": qs}, "evidence": ev, "site": site}, cfg, log)
        if res is None: return pid, None
        res = {"fp": fp, "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "tried": tried,
               "answers": [dict(a, answer=str(a.get("answer") or "")[:1000]) for a in res["answers"][:80] if isinstance(a, dict)]}
        return pid, res

    got = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for pid, res in pool.map(one, todo):
            if res is None: continue
            for q in packs[pid]["questions"]:         # start again from the master's answers, then add the new research
                if q.get("source") and "master spreadsheet" not in q["source"] and "job card" not in q["source"]:
                    q.pop("answer", None); q.pop("source", None)
            apply(packs[pid], res); got += 1; current.add(pid)
    log(f"Report packs: researched {got} of {len(todo)} packs this run")
    return current

"""
pack_plan.py - the needs plan for one report pack: what the agent found, and what a person must answer.

Runs after the master's prefill and research (register/report_packs.py, register/pack_research.py), before publish.
For each question:
  found  an answer from the master, or one research was sure of
  check  an answer research was not sure of (it starts "[check]")
  ask    no answer: who must give it (office, surveyor or client), and "tried" says, for every source the agent
         tried, why it gave nothing
A judgement question (fees, values, opinions) is always ask, for the surveyor, and never keeps an agent's answer.

pack["plan"] = {at, fp, found, check, ask: {office, surveyor, client}, done}. done is true once research is current
for the pack, or the pack has nothing to research (no source but the master). Publish shows only done packs (or ones
staff have started). Nothing here touches email, SharePoint files or Monday.
"""
import re

from register.pack_needs import start_status

MASTER = "not on the master spreadsheet"
EVIDENCE = "not in the job's emails, files or notes"
NO_DOCS = "no matching documents in the job folder"
NO_SITE = "no site postcode or address on the master"
PERSON = "only a person can answer this"
NO_PHOTOS = "no photos added yet"
NOT_IN_PHOTOS = "not visible in the photos added"
DOCS_NAMED = 8          # more documents than this are counted, not listed: the note is repeated on every question
REVIEWED = {            # why the reviewer found nothing (research["reasons"]), in plain English
    "client_only": "only the client knows this",
    "site_visit": "needs a visit to the site",
    "not_yet": "does not exist yet",
    "judgement": "needs the surveyor's opinion",
    "not_found": "searched for in the job's files and public records, not found",
    "not_applicable": "does not seem to fit this job",
}
SURVEYOR_ONLY = re.compile(r"^\s*surveyor to decide", re.I)     # an older pack's way of saying judgement
JUDGEMENT = "for the surveyor to decide"


def _sources(q):
    """The question's sources; an older pack's are worked out from its prefill and group."""
    if "get" in q or "who" in q:
        return [s for s in q.get("get") or [] if isinstance(s, dict)]
    out = [{"from": "master", "key": q["prefill"]}] if q.get("prefill") else []
    if q.get("group") == "agent": out.append({"from": "evidence"})
    return out


def _reason(s, tried):
    kind = s.get("from")
    if kind == "master": return MASTER
    if kind == "evidence": return EVIDENCE
    if kind == "documents":
        docs = tried.get("documents") or []
        if len(docs) > DOCS_NAMED: return f"not in the {len(docs)} documents read from the job folder"
        return f"not in the documents read: {', '.join(docs)}" if docs else NO_DOCS
    if kind == "public":
        pub = tried.get("public") or {}
        why = (pub.get("failed") or {}).get(s.get("topic"))
        if why: return why
        if pub.get("located") or s.get("topic") in (pub.get("read") or []): return "the public records read did not say"
        return NO_SITE if pub else "public records not read yet"
    if kind == "firm": return "no firm standard answer for this"
    if kind == "past_jobs":
        if "past_jobs" not in tried: return "earlier jobs not read yet"
        return "not in the client's earlier jobs" if tried["past_jobs"] else "no earlier jobs for this client"
    if kind == "visit_notes":
        if "visit_notes" not in tried: return "site visit notes not read yet"
        return "not in the site visit notes" if tried["visit_notes"] else "no site visit notes on the pack yet"
    if kind == "client_form": return "not answered on the client form yet"
    if kind == "photos":
        n = tried.get("photos")
        if isinstance(n, str) and n: return n                  # why the photos could not be read
        if "photos" not in tried: return "photos not read yet"
        return NOT_IN_PHOTOS if n else NO_PHOTOS
    return PERSON


def _who(q):
    w = q.get("who")
    if w in ("office", "surveyor", "client"): return w
    return "client" if q.get("group") == "client" else "office"


def plan(pack, researched):
    """Set each question's status (and tried, for ask) and pack["plan"]. researched: the pack's research is current.
    -> the pack."""
    tried = (pack.get("research") or {}).get("tried") or {}
    reviewed = (pack.get("research") or {}).get("reasons") or {}
    counts = {"found": 0, "check": 0, "ask": {"office": 0, "surveyor": 0, "client": 0}}
    to_try = False
    for q in pack.get("questions", []):
        q.pop("tried", None); q.pop("later", None)
        srcs = _sources(q)
        if any(s.get("from") != "master" for s in srcs): to_try = True
        judgement = start_status(q) == "judgement" or bool(SURVEYOR_ONLY.match(q.get("q") or ""))
        if judgement:
            q.pop("answer", None); q.pop("source", None)   # fees, values and opinions are never found by the agent
        answer = str(q.get("answer") or "").strip()
        if answer and not judgement:
            q["status"] = "check" if answer.startswith("[check]") else "found"
            counts[q["status"]] += 1
            continue
        q["status"] = "ask"
        who = "surveyor" if judgement else _who(q)
        if judgement:
            q["who"] = "surveyor"; reasons = [JUDGEMENT]
        elif not srcs: reasons = [PERSON]
        elif reviewed.get(q.get("id")) in REVIEWED:          # the reviewer looked: its reason says more than the sources
            why = reviewed[q["id"]]
            if why == "not_yet": q["later"] = True
            reasons = [REVIEWED[why]] + [_reason(s, tried) for s in srcs if s.get("from") == "photos"]
        else:
            reasons = []
            for s in srcs:
                r = _reason(s, tried)
                if r not in reasons: reasons.append(r)
        q["tried"] = reasons
        counts["ask"][who] += 1
    research = pack.get("research") or {}
    pack["plan"] = {"at": research.get("at") or "", "fp": research.get("fp") or "", **counts,
                    "done": bool(researched) or not to_try}
    return pack

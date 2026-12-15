"""
pack_needs.py - what each report pack question needs, and whether the agent can get it itself.

Each question in config/report_packs/<type>.json says:
  who        office | surveyor | client: who answers when the agent cannot
  get        the sources the agent tries, each one of
               {"from": "master", "key": <a report_packs.PREFILL key>}   the master spreadsheet
               {"from": "evidence"}                                       the job's emails, files, notes and calls
               {"from": "documents", "words": "<file name words>"}        the job's key documents
               {"from": "public", "topic": <a PUBLIC_TOPICS name>}        public records (agents/facts/site_facts.py,
                                                                          scheme_pages.py for schemes and companies)
               {"from": "firm"}                                           config/firm_answers.json (same on every job)
               {"from": "past_jobs"}                                      the client's earlier jobs and their packs
               {"from": "visit_notes"}                                    the surveyor's site visit notes on the pack
               {"from": "client_form"}                                    the client's answers on the client form
               {"from": "photos"}                                         the site photos staff added to the pack's
                                                                          photo slots (read by Claude, always [check]
                                                                          unless a serial plate or label is legible)
             an empty list means only a person can answer it
  judgement  true for what only the surveyor decides (fees, values, opinions); never has sources

Only sources some code actually reads are allowed, so a pack never claims the agent can find what it cannot.
"""
import re

PUBLIC_TOPICS = {"admin", "flood", "coal", "prow", "road_class", "road_distance", "mod", "register", "article4",
                 "designations", "land", "surface_water", "parcels", "amenities", "epc", "schemes", "companies",
                 "population", "neighbours", "aerodromes", "radon", "moorland", "council", "cs_targeting"}
WHO = ("office", "surveyor", "client")
KINDS = {"master", "evidence", "documents", "public", "firm", "past_jobs", "visit_notes", "client_form", "photos"}
MONEY = re.compile(r"\b(fees?|prices?|(?<!rateable )values?|valuation figure|rents?|compensation|opinions?)\b", re.I)   # a rateable value is on the public VOA list
# wording that asks for a judgement or a person's decision, not a fact the agent can look up
DECIDE = re.compile(r"\b(recommend\w*|likely|should we (?:say|use|include|advise)|whether to|will the client|would the client|condition wording)\b|\bor not\?", re.I)


def _master_keys():
    from register.report_packs import PREFILL
    return set(PREFILL)


def validate(tpl):
    """-> problems with a pack template, in plain words (empty if it is fine)."""
    out, seen, keys = [], set(), _master_keys()
    for i, q in enumerate(tpl.get("questions") or []):
        qid = q.get("id") or f"question {i + 1}"
        if not q.get("id"): out.append(f"question {i + 1} has no id")
        elif qid in seen: out.append(f"{qid}: the id is used twice")
        seen.add(qid)
        if not str(q.get("q") or "").strip(): out.append(f"{qid}: the question is empty")
        if q.get("who") not in WHO: out.append(f"{qid}: who must be one of {', '.join(WHO)}")
        get = q.get("get")
        if q.get("judgement"):
            if get: out.append(f"{qid}: a judgement question cannot have sources for the agent")
            continue
        if not isinstance(get, list):
            out.append(f"{qid}: get must be a list (empty if only a person can answer)"); continue
        for s in get:
            kind = (s or {}).get("from")
            if kind not in KINDS: out.append(f"{qid}: unknown source {kind!r}")
            elif kind == "master" and s.get("key") not in keys: out.append(f"{qid}: unknown master key {s.get('key')!r}")
            elif kind == "public" and s.get("topic") not in PUBLIC_TOPICS: out.append(f"{qid}: unknown public topic {s.get('topic')!r}")
            elif kind == "documents" and not str(s.get("words") or "").strip(): out.append(f"{qid}: documents source needs words")
        m = MONEY.search(str(q.get("q") or ""))
        if get and m:
            out.append(f"{qid}: mentions {m.group(1).lower()}, so it must be judgement or have no agent sources")
        d = DECIDE.search(str(q.get("q") or ""))
        if get and d:
            out.append(f"{qid}: asks for a decision ({d.group(0).lower()}), so it must be judgement or have no agent sources")
    return out


def start_status(q):
    """-> 'judgement' | 'agent' | 'office' | 'surveyor' | 'client' before any research is done."""
    if q.get("judgement"): return "judgement"
    if "who" in q:
        return "agent" if q.get("get") else q["who"]
    g = q.get("group", "office")                 # a pack made before who/get existed
    return g if g in ("agent", "client") else "office"


def derived_group(q):
    """-> the old page group for a question: agent, office or client."""
    s = start_status(q)
    return s if s in ("agent", "client") else "office"

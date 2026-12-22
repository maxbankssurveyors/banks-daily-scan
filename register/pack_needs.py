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
  options    optional: 2 to 9 answers the surveyor can press, each at most 40 characters, all different. Only for
             a question with a few real choices (yes/no, include/leave out, sole/joint/sub-agent). Never a fee,
             price, percentage, rate or value.
  pick       "one" (the default when absent) or "many"; only with options
  reason     true for a question that collects the surveyor's key reasoning, which the drafter writes up: a judgement
             with options and pick "many". The agent never answers it; it only finds facts that support an option
  only       {"<an earlier question's id>": [<its options>]}: asked only when that question's answer has one of them

Only sources some code actually reads are allowed, so a pack never claims the agent can find what it cannot.
"""
import re

PUBLIC_TOPICS = {"admin", "flood", "coal", "prow", "road_class", "road_distance", "mod", "register", "article4",
                 "designations", "land", "surface_water", "parcels", "amenities", "epc", "schemes", "companies",
                 "population", "neighbours", "aerodromes", "radon", "moorland", "council", "cs_targeting"}
WHO = ("office", "surveyor", "client")
KINDS = {"master", "evidence", "documents", "public", "firm", "past_jobs", "visit_notes", "client_form", "photos"}
OPTIONS_MIN, OPTIONS_MAX, OPTION_CHARS = 2, 9, 40
PICKS = ("one", "many")
MONEY = re.compile(r"\b(fees?|prices?|(?<!rateable )values?|valuation figure|rents?|compensation|opinions?)\b", re.I)   # a rateable value is on the public VOA list
# wording that asks for a judgement or a person's decision, not a fact the agent can look up
DECIDE = re.compile(r"\b(recommend\w*|likely|should we (?:say|use|include|advise)|whether to|will the client|would the client|condition wording)\b|\bor not\?", re.I)


def _master_keys():
    from register.report_packs import PREFILL
    return set(PREFILL)


def validate(tpl):
    """-> problems with a pack template, in plain words (empty if it is fine)."""
    out, seen, keys, choices = [], set(), _master_keys(), {}
    for i, q in enumerate(tpl.get("questions") or []):
        qid = q.get("id") or f"question {i + 1}"
        if not q.get("id"): out.append(f"question {i + 1} has no id")
        elif qid in seen: out.append(f"{qid}: the id is used twice")
        seen.add(qid)
        if not str(q.get("q") or "").strip(): out.append(f"{qid}: the question is empty")
        if q.get("who") not in WHO: out.append(f"{qid}: who must be one of {', '.join(WHO)}")
        out += _choice_problems(qid, q)
        if q.get("reason") and not (q.get("judgement") and q.get("options") and q.get("pick") == "many"):
            out.append(f"{qid}: a reason question must be a judgement with options and pick many")
        if "only" in q: out += _only_problems(qid, q["only"], choices)
        choices[qid] = q.get("options") if isinstance(q.get("options"), list) else []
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


def _choice_problems(qid, q):
    """Checks the optional options and pick of one question (the buttons the surveyor presses)."""
    out = []
    if "pick" in q and "options" not in q: out.append(f"{qid}: pick needs options")
    if "pick" in q and q["pick"] not in PICKS: out.append(f"{qid}: pick must be one or many")
    if "options" not in q: return out
    opts = q["options"]
    if not isinstance(opts, list) or not OPTIONS_MIN <= len(opts) <= OPTIONS_MAX:
        out.append(f"{qid}: options must be a list of {OPTIONS_MIN} to {OPTIONS_MAX} answers"); return out
    seen = set()
    for o in opts:
        s = o.strip() if isinstance(o, str) else ""
        if not s: out.append(f"{qid}: every option must be a non-empty text")
        elif ";" in s: out.append(f"{qid}: option {s!r} has a semicolon, which separates saved answers")
        elif len(s) > OPTION_CHARS: out.append(f"{qid}: option {s!r} is {len(s)} characters, the limit is {OPTION_CHARS}")
        elif s.casefold() in seen: out.append(f"{qid}: option {s!r} is given twice")
        seen.add(s.casefold())
    return out


def _only_problems(qid, only, choices):
    """Checks "only": one earlier question, and options it really has."""
    if not isinstance(only, dict) or len(only) != 1: return [f"{qid}: only must name one earlier question"]
    (other, opts), = only.items()
    if not choices.get(other): return [f"{qid}: only names {other!r}, which is not an earlier question with options"]
    if not isinstance(opts, list) or not opts: return [f"{qid}: only needs a list of {other}'s options"]
    return [f"{qid}: {o!r} is not an option of {other}" for o in opts if o not in choices[other]]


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

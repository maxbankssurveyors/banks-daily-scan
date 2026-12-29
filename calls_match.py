"""calls_match.py - works out which client and job each phone call belongs to, and learns which numbers are whose.

Order of evidence, strongest first (mail_layer.link_message applies it):
  0 staff     - an answer typed on the register's "Calls to check" tab (output/call_answers.csv). Always wins.
  1 / 2       - the call quotes a job ref or a reference only one job has (planning, claim, SBI...).
  6 AI        - Claude reads the call (summary, key details, start of the transcript, card details removed) and a
                short list of candidate jobs, and picks one only when what was said clearly fits it, quoting why.
  3 - 5       - the number is a known client's number, a property name, a postcode (the email rules).
Every call the system cannot place for certain goes on the "Calls to check" tab with its best guess. One answer
there settles the call and teaches the number for good.

The phone book (output/phone_book.csv, kept in the run's state, never in git) grows from:
  - the register's Clients tab Phone column and client contacts' signatures (calls.phone_book)
  - staff answers: "Correct client ref" for a call teaches its number; "none" marks a number as not a client
  - calls placed for certain (staff, job ref, unique reference, or the AI sure the caller is the client): that
    number is the client's. A number placed on two different clients is dropped (shared line), unless staff said.
Council, agency and other third-party numbers never enter the book: one switchboard serves many jobs.

The AI is asked once per call (cached by the call's text and its candidates) and runs headless with no tools, like
the card step (cards/ai_step.py). Read only: nothing here sends or writes outside output/.
"""
import csv, json, re, os, hashlib, subprocess, collections, datetime as dt
from pathlib import Path

import calls as CA

HERE = Path(__file__).resolve().parent
PROMPT = """You decide which client and which job a recorded phone call at Banks Chartered Surveyors (a rural surveying
practice in Lancashire: planning, grants, valuations, sales, landlord and tenant, utilities) belongs to.

INPUT: a JSON list of calls. Each call has: id, date, staff (our side), number, direction, text (summary and key
details, or the start of an automatic transcript where names may be misheard), and candidates: jobs it might be
about, each {job_ref, client_ref, client, title, service, status, stage}. `known_client` is set when the number is
already known to be that client's.

RULES
- Pick a job only from that call's candidates. Never invent a ref.
- job_ref: only when the call clearly fits one job (it names the property, the work, a reference, or the person
  and topic match one job and no other). Otherwise "" and give client_ref if the client is clear.
- party: "client" (the client or their family/staff), "third_party" (council, agency, solicitor, contractor,
  supplier, other professional), "internal" (our own staff), "enquiry" (a new person asking about work),
  "wrong_number", or "unclear".
- confidence: "high" only when you would bet on it; "medium" for a good fit with some doubt; "low" for a guess.
- caller: who our side spoke to, as "Name, what they are" ("Ann Example, the client"; "planning officer at Wyre
  Council"); "" if not known.
- why: one short sentence, quoting the words in the call that decide it.

OUTPUT: a JSON array only, one object per call:
[{"id": "...", "party": "client", "client_ref": "C12", "job_ref": "C12-3", "confidence": "high", "caller": "...", "why": "..."}]"""

WORD = re.compile(r"[a-z][a-z'\-]{2,}")
STOP = set("""the and for with from that this have has had are was were you your our not but they them their there
what when where which who will would could should about into over just like also than then very more some much
been being call calling called phone hello yeah okay right thanks thank good morning afternoon banks chartered
surveyors surveyor luke jessica josh maxwell office number speak speaking please sorry know think going want
boulton lloyd stafford speaker caller people organisations money property land dates action items key details summary
check agency internal""".split())


def words(s):
    return {w for w in WORD.findall((s or "").lower()) if w not in STOP}


def client_index(client_rows, jobs):
    """{client_ref: {"name": str, "words": set}} from the register's Clients tab and the job folder names."""
    out = {}
    for r in client_rows:
        c = str(r.get("Client ref") or "").strip()
        if not re.fullmatch(r"C\d+", c): continue
        txt = " ".join(str(r.get(k) or "") for k in ("Folder name (SharePoint)", "Monday name", "Company",
                                                     "Other names (business, property, trading name, nickname)", "Postcode"))
        out[c] = dict(name=str(r.get("Folder name (SharePoint)") or r.get("Monday name") or c), words=words(txt),
                      postcode=str(r.get("Postcode") or "").upper().replace(" ", ""))
    for j, d in jobs.items():
        c = d.get("client") or ""
        if c: out.setdefault(c, dict(name=c, words=set(), postcode=""))["words"] |= words(" ".join(d.get("names") or []))
    return out


def job_line(j, d):
    names = " | ".join(d.get("names") or [])
    title = re.sub(r"^C\d+-\d+\s*-\s*", "", names.split(" | ")[0]) if names else ""
    return dict(job_ref=j, client_ref=d.get("client", ""), title=title[:80], service=d.get("service") or "",
                status=d.get("status") or "", stage=d.get("stage") or "")


def candidates(msg, known_client, jobs, cindex, max_clients=6, max_jobs=8, extra=()):
    """Jobs a call might be about: the known client's jobs, else the clients whose names, property names or
    postcode appear in what was said (best few); plus `extra`, clients with any signal (signals()), so the AI can
    name a client the word count missed."""
    by_client = collections.defaultdict(list)
    for j, d in jobs.items(): by_client[d.get("client", "")].append(j)
    def jobs_of(c):
        js = sorted(by_client.get(c, []), key=lambda j: (d_rank(jobs[j]), -int(j.split("-")[1])))
        return [job_line(j, jobs[j]) | {"client": cindex.get(c, {}).get("name", c)} for j in js[:max_jobs]]
    if known_client:
        out = jobs_of(known_client)
        for c in [c for c in extra if c != known_client][:3]: out += jobs_of(c)[:4]   # a shared number: other clients said
        return out
    text = (msg.get("subject") or "") + " " + (msg.get("body") or "")
    tw = words(text); up = text.upper().replace(" ", "")
    scored = []
    for c, ci in cindex.items():
        hit = len(tw & ci["words"]) + (3 if ci["postcode"] and ci["postcode"] in up else 0)
        if hit >= 2 or (hit and ci["postcode"] and ci["postcode"] in up): scored.append((hit, c))
    out, seen = [], set()
    for c in [c for _, c in sorted(scored, reverse=True)[:max_clients]] + list(extra):
        if c in seen or len(seen) >= max_clients + 3: continue
        seen.add(c); out += jobs_of(c)[:4]
    return out


def d_rank(d):
    s = d.get("status") or ""
    return 0 if s == "Active" else 1 if s.startswith("Quiet") else 2


def key_of(msg, cands):
    return hashlib.sha1((msg.get("body", "") + "|" + ",".join(c["job_ref"] for c in cands)).encode("utf-8")).hexdigest()[:16]


def headless_runner(cfg, prompt, file_name, timeout=600):
    """runner(prompt, payload_text) -> reply text, running Claude Code headless with no tools and `prompt` (written to
    `file_name`) as its system prompt; None when Claude Code is not found. Shared with register/enquiries.py."""
    import sys
    sys.path.insert(0, str(HERE / "cards"))
    from ai_step import find_claude
    exe = find_claude(cfg)
    if not exe: return None
    cwd = HERE / "output" / "register" / "ai_cwd"; cwd.mkdir(parents=True, exist_ok=True)
    pf = cwd / file_name; pf.write_text(prompt, encoding="utf-8")
    env = dict(os.environ)
    for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"): env.pop(k, None)
    if cfg.get("CLAUDE_CODE_OAUTH_TOKEN"): env["CLAUDE_CODE_OAUTH_TOKEN"] = cfg["CLAUDE_CODE_OAUTH_TOKEN"]
    def runner(prompt, text):
        args = [exe, "-p", "--model", "sonnet", "--effort", "medium", "--tools", "", "--strict-mcp-config", "--setting-sources", "",
                "--system-prompt-file", str(pf), "--no-session-persistence", "--output-format", "json"]
        r = subprocess.run(args, input=text, capture_output=True, text=True, encoding="utf-8", cwd=cwd, env=env, timeout=timeout)
        res = json.loads((r.stdout or "").strip())
        if res.get("is_error"): raise ValueError(str(res.get("result"))[:200])
        return res.get("result") or ""
    return runner


def ask(batch, cfg, log, runner=None):
    """batch: [payload dict per call] -> {id: result}. runner(prompt, payload_text) -> reply text (tests pass one)."""
    if runner is None:
        runner = headless_runner(cfg, PROMPT, "calls_prompt.md")
        if not runner:
            log("  calls: AI matching skipped (Claude Code not found)"); return None
    try:
        reply = runner(PROMPT, "CALLS:\n" + json.dumps(batch, ensure_ascii=False))
    except Exception as e:   # not signed in, no reply: None tells the caller not to send the other batches
        log(f"  calls: AI not reached, tried again next run: {str(e)[:150]}"); return None
    try:   # the first JSON array in the reply; any words or a second block after it are ignored
        reply = re.sub(r"```(?:json)?", "", reply)
        arr, _ = json.JSONDecoder().raw_decode(reply[reply.index("["):])
        if not isinstance(arr, list): raise ValueError("not a list")
    except Exception as e:
        log(f"  calls: AI reply problem, tried again next run: {str(e)[:150]}"); return {}
    ok = {b["id"]: {c["job_ref"] for c in b["candidates"]} for b in batch}
    out = {}
    for a in arr:
        if not isinstance(a, dict) or a.get("id") not in ok: continue
        jr = str(a.get("job_ref") or "")
        if jr and jr not in ok[a["id"]]: jr = ""   # never a job it was not offered
        cr = str(a.get("client_ref") or "") or (jr.split("-")[0] if jr else "")
        conf = a.get("confidence") if a.get("confidence") in ("high", "medium", "low") else "low"
        out[a["id"]] = dict(party=str(a.get("party") or "unclear"), client_ref=cr if re.fullmatch(r"C\d+", cr) else "", job_ref=jr,
                            confidence=conf, caller=str(a.get("caller") or "")[:120], why=str(a.get("why") or "")[:300])
    return out


def load_answers(path):
    """output/call_answers.csv -> ({call_id: answer row}, {number: client_ref or "NONE"})."""
    by_call, by_num = {}, {}
    if Path(path).exists():
        for r in csv.DictReader(open(path, encoding="utf-8")):
            by_call[r["call_id"]] = r
            n = CA.norm_phone(r.get("number"))
            if n and r.get("client_ref"): by_num[n] = r["client_ref"]
    return by_call, by_num


def load_book(path):
    """output/phone_book.csv -> [rows] (number, client_ref, source, call_id, date)."""
    return list(csv.DictReader(open(path, encoding="utf-8"))) if Path(path).exists() else []


def tel_map(base, learned_rows, answer_nums, own):
    """-> {"tel:<digits>": client} : staff answers win; learned and register numbers otherwise; a number learned on
    two clients, marked "none" by staff, or one of ours, belongs to nobody."""
    m = collections.defaultdict(set)
    for t, c in base.items(): m[t].add(c)
    for r in learned_rows:
        n = CA.norm_phone(r.get("number"))
        if n and re.fullmatch(r"C\d+", r.get("client_ref") or ""): m[CA.TEL + n].add(r["client_ref"])
    out = {t: next(iter(cs)) for t, cs in m.items() if len(cs) == 1}
    for n, c in answer_nums.items():
        t = CA.TEL + n
        if c == "NONE": out.pop(t, None)
        elif re.fullmatch(r"C\d+", c): out[t] = c
    for n in own: out.pop(CA.TEL + n, None)
    return out


# ---------------- signals: every way a call can point at a client; two that agree place it ----------------
# Each signal is separate evidence for one client. When two or more point at the same client (and no other client has
# as many), the call is placed on that client without asking anyone (rule "6 signals"); with three or more it counts
# as sure. A job is then picked from that client's jobs by the reference, the AI's pick, the property or the kind of
# work said on the call, or the client having only one live job; otherwise the call stays client-level.
#   number    - the other party's number is in the phone book as this client's
#   name      - a name only this client has (or one other) is said, spelt right or nearly (transcripts mishear)
#   property  - a property, farm or business word only this client's jobs have is said
#   postcode  - the client's postcode is said
#   email     - one of the client's email addresses is said
#   mail      - the same member of staff emailed this client within 3 days of the call
#   ai        - Claude read the call and named this client (medium or high)
SIGNAL_NAMES = ("number", "name", "property", "postcode", "email", "mail", "ai")
MAIL_DAYS = 3
TIMELINE_DAYS = 45   # a call is about what was happening on the job around then
SERVICE_WORDS = {   # words said on a call -> the kind of work, matched against a job's service and title
    "planning": ("planning", "application", "permission", "council", "prior", "approval", "barn", "conversion", "appeal"),
    "grant": ("grant", "claim", "capital", "fetf", "sfi", "countryside", "stewardship", "hedgerow", "hedge", "fencing", "rpa", "agreement"),
    "valuation": ("valuation", "value", "valuer", "probate", "mortgage", "inheritance"),
    "sale": ("sale", "sell", "selling", "buyer", "offer", "auction", "marketing", "viewing"),
    "tenancy": ("tenancy", "tenant", "rent", "lease", "licence", "landlord", "review"),
    "utility": ("wayleave", "easement", "pipeline", "cable", "electricity", "enwl", "gas", "water", "compensation", "wind", "solar", "turbine", "option"),
}


def _near(w, cands):
    """A transcript word -> the name words it is (nearly) the same as: equal, or one letter wrong/missing for words of 5+."""
    import difflib
    if w in cands: return {w}
    if len(w) < 5: return set()
    return {c for c in cands.get_close(w) if difflib.SequenceMatcher(None, w, c).ratio() >= 0.86}


class _NameWords(dict):
    """word -> set of clients, with a first-two-letters bucket for near matches (cheap enough for every call)."""
    def __init__(self):
        super().__init__(); self.bucket = collections.defaultdict(set)
    def add(self, w, c):
        self.setdefault(w, set()).add(c); self.bucket[w[:2]].add(w)
    def get_close(self, w):
        return {c for c in self.bucket.get(w[:2], ()) if abs(len(c) - len(w)) <= 2}


def signal_index(client_rows, clients_ml, jobs, store, own_domain, timeline=()):
    """Everything signals() needs, built once a run: distinctive name and property words, postcodes, emails, and
    which clients each member of staff emailed on which days."""
    names, props = _NameWords(), _NameWords()
    firsts = set()   # every word used as someone's first name: never a client's name on its own (Paul, Sean, Stuart)
    BUSINESS = re.compile(r"\b(ltd|limited|llp|plc|farms?|estates?|trust|partners|partnership|council|club|church|school|hall|&|and)\b", re.I)
    def name_words(n):   # "Geraldine Smith" -> {smith}: a first name is shared by too many people to point at one client
        n = re.sub(r"^C\d+(-\d+)?\s*-\s*|\(.*?\)|\S+@\S+|\b(alt )?email:\s*", " ", str(n or "")).strip()   # not an email's domain
        ws = [w.lower() for w in WORD.findall(n.lower())]
        if 2 <= len(ws) <= 3 and not BUSINESS.search(n): firsts.add(ws[0]); ws = ws[1:]
        return {w for w in ws if w not in STOP}
    for r in client_rows:
        c = str(r.get("Client ref") or "").strip()
        if not re.fullmatch(r"C\d+", c): continue
        for k in ("Folder name (SharePoint)", "Monday name", "Company", "Other names (business, property, trading name, nickname)"):
            for part in re.split(r"[;|,/]", str(r.get(k) or "")):
                for w in name_words(part): names.add(w, c)
    for c, d in clients_ml.items():
        for n in re.split(r"[;|,]", (d.get("row") or {}).get("names", "")):   # one person or business at a time
            for w in name_words(n): names.add(w, c)
    for w in firsts:
        names.pop(w, None)
    for b in list(names.bucket):
        names.bucket[b] -= firsts
    for j, d in jobs.items():
        c = d.get("client") or ""
        for n in d.get("names") or []:
            for w in words(re.sub(r"^C\d+-\d+\s*-\s*", "", n)) - firsts: props.add(w, c)
    postcodes = {}
    for c, d in clients_ml.items():
        pc = (d.get("postcode") or "").upper().replace(" ", "")
        if len(pc) >= 5: postcodes.setdefault(pc, set()).add(c)
    for r in client_rows:
        c, pc = str(r.get("Client ref") or "").strip(), str(r.get("Postcode") or "").upper().replace(" ", "")
        if re.fullmatch(r"C\d+", c) and len(pc) >= 5: postcodes.setdefault(pc, set()).add(c)
    email_client = {}
    for c, d in clients_ml.items():
        for e in d.get("emails") or ():
            if "@" in e and not e.endswith("@" + own_domain): email_client.setdefault(e.lower(), set()).add(c)
    email_client = {e: next(iter(cs)) for e, cs in email_client.items() if len(cs) == 1}
    mailed = collections.defaultdict(set)   # (staff, client) -> days they exchanged email
    for mid, m in store.items():
        if mid.startswith(CA.CALL_PREFIX): continue
        addrs = [m.get("frm") or ""] + list(m.get("to") or []) + list(m.get("cc") or [])
        staff = {a.lower().split("@")[0] for a in addrs if a.lower().endswith("@" + own_domain)}
        cl = {email_client[a.lower()] for a in addrs if a.lower() in email_client}
        day = (m.get("sent") or "")[:10]
        if day:
            for s in staff:
                for c in cl: mailed[(s, c)].add(day)
    by_client = collections.defaultdict(list)
    for j, d in jobs.items(): by_client[d.get("client", "")].append(j)
    tl = collections.defaultdict(list)   # job -> [(date, words)] from the master's timeline (output/job_timeline.csv)
    for r in timeline:
        if r.get("job_ref") in jobs and r.get("date"):
            ws = words((r.get("detail") or "") + " " + (r.get("stage_marked") or ""))
            if ws: tl[r["job_ref"]].append((r["date"][:10], ws))
    return dict(names=names, props=props, postcodes=postcodes, email_client=email_client, mailed=mailed, by_client=by_client, timeline=tl)


def signals(msg, num_client, idx, ai=None):
    """One call -> {client: {signal: evidence}}. num_client: the client the number belongs to, or ''."""
    out = collections.defaultdict(dict)
    if num_client: out[num_client]["number"] = "number in the phone book"
    text = (msg.get("subject") or "") + " " + (msg.get("body") or "")
    low = text.lower()
    # names only from words written with a capital in the middle of a sentence: the transcripts and summaries capitalise
    # names and places, so "back" or "fair" in ordinary speech never counts as the Back or Fair family
    clean = re.sub(r"\*\*[^*]{0,60}\*\*|\[\d\d:\d\d\]|^\s*[-*]\s*", "\n", text, flags=re.M)   # "**[01:32] Speaker A:**", "- **People:**"
    spoken = {w.lower() for w in re.findall(r"(?<![.!?:\n]\s)(?<![.!?:\n])(?<!^)\b([A-Z][a-z'\-]{2,})", clean, flags=re.M)} - STOP
    used = set()   # a word counts once: as a name or as a property, not both
    for kind, ix in (("name", idx["names"]), ("property", idx["props"])):
        for w in sorted(spoken - used):
            for nw in _near(w, ix):
                cs = ix[nw]
                if len(cs) > 2 or len(nw) < 4: continue   # a common word (Smith, Farm) points at nobody
                for c in cs:
                    if kind not in out[c]: out[c][kind] = w if w == nw else f"{w} (heard; {nw})"
                used.add(w)
    up = text.upper().replace(" ", "")
    for pc, cs in idx["postcodes"].items():
        if pc in up and len(cs) == 1: out[next(iter(cs))]["postcode"] = pc
    for e, c in idx["email_client"].items():
        if e in low: out[c]["email"] = e
    staff = [a.split("@")[0].lower() for a in [msg.get("frm") or ""] + list(msg.get("to") or []) if "@" in a and not a.startswith(CA.TEL)]
    day = (msg.get("sent") or "")[:10]
    if day and staff:
        d0 = dt.date.fromisoformat(day)
        near_days = {(d0 + dt.timedelta(days=k)).isoformat() for k in range(-MAIL_DAYS, MAIL_DAYS + 1)}
        for (s, c), days in idx["mailed"].items():
            if s in staff and days & near_days: out[c]["mail"] = f"{s} emailed them within {MAIL_DAYS} days"
    # calls between our own staff count too: they talk about clients' jobs (only the number signal cannot apply)
    if ai and ai.get("client_ref") and ai.get("confidence") in ("high", "medium") and ai.get("party") != "wrong_number":
        out[ai["client_ref"]]["ai"] = (ai.get("why") or "")[:120]
    # the "mail" signal alone with nothing about the call itself would place every call made on a busy day: it only
    # counts beside a signal from the call (number, words said, AI)
    return {c: s for c, s in out.items() if s and set(s) - {"mail"}}


def pick_job(c, text, day, jobs, idx, ai=None):
    """A client's job a call (or a passage of one) is about -> (job_ref, how) or ('', 'job not clear')."""
    js = [j for j in idx["by_client"].get(c, []) if j in jobs]
    if ai and ai.get("job_ref") in js and ai.get("confidence") in ("high", "medium"): return ai["job_ref"], "the AI's pick"
    said = words(text)
    score = {}
    for j in js:
        d = jobs[j]
        title = words(" ".join(re.sub(r"^C\d+-\d+\s*-\s*", "", n) for n in (d.get("names") or [])))
        svc = (d.get("service") or "").lower() + " " + " ".join(title)
        kinds = {k for k, ws in SERVICE_WORDS.items() if any(w in svc for w in ws) and said & set(ws)}
        score[j] = 2 * len(said & title) + len(kinds)
    best = sorted(score.items(), key=lambda kv: (-kv[1], d_rank(jobs[kv[0]])))
    if best and best[0][1] > 0 and (len(best) == 1 or best[1][1] < best[0][1]): return best[0][0], "what was said fits it"
    live = [j for j in js if (jobs[j].get("status") or "") == "Active"]
    # the client is known but not the job: what was said against each live job's timeline around the call's date
    if day and len(live) > 1:
        d0 = dt.date.fromisoformat(day)
        lo, hi = (d0 - dt.timedelta(days=TIMELINE_DAYS)).isoformat(), (d0 + dt.timedelta(days=TIMELINE_DAYS)).isoformat()
        tl_score = {j: len(said & set().union(*[ws for d_, ws in idx.get("timeline", {}).get(j, []) if lo <= d_ <= hi] or [set()])) for j in live}
        tb = sorted(tl_score.items(), key=lambda kv: -kv[1])
        if tb and tb[0][1] >= 2 and (len(tb) == 1 or tb[1][1] * 1.5 < tb[0][1]):
            return tb[0][0], f"matches its timeline around {day} ({tb[0][1]} words)"
    if len(live) == 1: return live[0], "their only live job"
    return "", "job not clear"


def decide(sig, jobs, idx, msg, ai=None):
    """signals -> (job_ref or '', client_ref, confidence, why) when two or more agree on one client; else None."""
    ranked = sorted(sig.items(), key=lambda kv: -len(kv[1]))
    if not ranked or len(ranked[0][1]) < 2: return None
    if len(ranked) > 1 and len(ranked[1][1]) >= len(ranked[0][1]): return None   # two clients as likely: a person decides
    c, s = ranked[0]
    conf = "high" if len(s) >= 3 else "medium"
    why = "; ".join(f"{k}: {v}" for k, v in s.items())
    j, how = pick_job(c, (msg.get("subject") or "") + " " + (msg.get("body") or ""), (msg.get("sent") or "")[:10], jobs, idx, ai)
    return j, c, conf, why + ("; job: " + how if j else "; job not clear")


def is_internal(msg):
    """A call between two of our own staff (calls.to_message writes our own numbers as staff addresses)."""
    return not any(a.startswith(CA.TEL) for a in [msg.get("frm") or ""] + list(msg.get("to") or []))


SENT = re.compile(r"(?<=[.!?])\s+|\n+")


def split_internal(msg, idx, jobs):
    """A call between staff often covers several clients ("Quillfeather wants the barn chased; Back Lane need the
    probate valuation"). Each client named in it is placed separately when the passage that names them also points at
    one of their jobs (two signals: the name and the job's topic or timeline) -> copies of the call, one per client:
    {id: "<call id>#<client>", match_by: "signals", match_job, match_client, match_conf, match_why, passage}."""
    body = msg.get("body") or ""
    sents = [x for x in SENT.split(body) if x.strip()]
    out, seen = [], set()
    for i, sent in enumerate(sents):
        sig = signals(dict(msg, subject="", body=sent), "", idx)
        for c, s in sig.items():
            if c in seen or not ({"name", "property", "postcode", "email"} & set(s)): continue
            passage = " ".join(sents[i:i + 2])   # the sentence naming them and the next
            if any(c2 != c and set(s2.values()) & set(s.values()) for c2, s2 in sig.items()): continue   # a word two clients share
            j, how = pick_job(c, passage, (msg.get("sent") or "")[:10], jobs, idx)
            if how == "their only live job": j, how = "", "job not clear"   # not a second sign on its own
            if not j and len(s) < 2: continue
            seen.add(c)
            out.append(dict(msg, id=f"{msg['id']}#{c}", match_by="signals", match_job=j, match_client=c, match_conf="medium",
                            match_why=("; ".join(f"{k}: {v}" for k, v in s.items()) + "; job: " + how)[:300], passage=passage[:600],
                            body=f"(Staff call, the part about this client) {passage}\n\n{body}"[:4000]))
    return out


SURE_RULES = ("0 staff", "1 job ref", "2 external ref")


def learn(store, links, ai, old_rows, today):
    """Numbers placed for certain this run -> phone book rows (kept from earlier runs too)."""
    rows = {(r["number"], r["client_ref"]): r for r in old_rows}
    for mid, (j, c, rule, conf) in links.items():
        if not mid.startswith(CA.CALL_PREFIX) or not c: continue
        m = store.get(mid) or {}
        num = next((a[len(CA.TEL):] for a in [m.get("frm", "")] + list(m.get("to") or []) if a.startswith(CA.TEL)), "")
        if not num: continue
        a = ai.get(mid) or {}
        # only when the AI heard the client themself on the line: a council officer quoting the job ref is not the client
        # (staff answers teach numbers directly, through call_answers.csv)
        sure = a.get("party") == "client" and (rule.startswith(SURE_RULES) or (rule.startswith(("6 AI", "6 signals")) and conf == "high"))
        if sure and (num, c) not in rows:
            rows[(num, c)] = dict(number=num, client_ref=c, source=rule.split(" (")[0], call_id=mid, date=today)
    return list(rows.values())


def to_check(store, links, ai, answers):
    """Calls not placed for certain -> rows for the register's "Calls to check" tab."""
    out = []
    for mid, m in store.items():
        if not mid.startswith(CA.CALL_PREFIX) or mid in answers: continue
        j, c, rule, conf = links.get(mid, ("", "", "unmatched", "none"))
        a = ai.get(mid) or {}
        if a.get("party") == "wrong_number" or (a.get("party") == "internal" and not j and not c): continue   # staff chat about no client
        if j and (rule.startswith(SURE_RULES) or rule.startswith("6 signals") or (rule.startswith("6 AI") and conf == "high")): continue
        if not j and a.get("party") == "third_party" and not a.get("client_ref") and a.get("confidence") == "high": continue
        num = next((x[len(CA.TEL):] for x in [m.get("frm", "")] + list(m.get("to") or []) if x.startswith(CA.TEL)), "")
        body = m.get("body") or ""
        first = re.sub(r"^Phone call,[^\n]*\n", "", body).replace("\n", " ")
        out.append(dict(call_id=mid, date=(m.get("sent") or "")[:10], staff=(m.get("to")[0] if (m.get("frm") or "").startswith(CA.TEL) and m.get("to") else m.get("frm", "")).split("@")[0].title(),
                        number=num, direction="out" if not (m.get("frm") or "").startswith(CA.TEL) else "in", summary=first[:300],
                        suggested_job=j or a.get("job_ref", ""), suggested_client=c or a.get("client_ref", ""),
                        why=(m.get("match_why") or a.get("why") or rule)[:300] + (f" (caller: {a['caller']})" if a.get("caller") else ""),
                        confidence=(a.get("confidence") or conf)))
    return sorted(out, key=lambda r: r["date"], reverse=True)


def save_csv(path, rows, cols):
    tmp = Path(str(path) + ".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    tmp.replace(path)

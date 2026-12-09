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
surveyors surveyor luke jessica josh maxwell office number speak speaking please sorry know think going want""".split())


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


def candidates(msg, known_client, jobs, cindex, max_clients=6, max_jobs=8):
    """Jobs a call might be about: the known client's jobs, else the clients whose names, property names or
    postcode appear in what was said (best few)."""
    by_client = collections.defaultdict(list)
    for j, d in jobs.items(): by_client[d.get("client", "")].append(j)
    def jobs_of(c):
        js = sorted(by_client.get(c, []), key=lambda j: (d_rank(jobs[j]), -int(j.split("-")[1])))
        return [job_line(j, jobs[j]) | {"client": cindex.get(c, {}).get("name", c)} for j in js[:max_jobs]]
    if known_client: return jobs_of(known_client)
    text = (msg.get("subject") or "") + " " + (msg.get("body") or "")
    tw = words(text); up = text.upper().replace(" ", "")
    scored = []
    for c, ci in cindex.items():
        hit = len(tw & ci["words"]) + (3 if ci["postcode"] and ci["postcode"] in up else 0)
        if hit >= 2 or (hit and ci["postcode"] and ci["postcode"] in up): scored.append((hit, c))
    out = []
    for _, c in sorted(scored, reverse=True)[:max_clients]: out += jobs_of(c)[:4]
    return out


def d_rank(d):
    s = d.get("status") or ""
    return 0 if s == "Active" else 1 if s.startswith("Quiet") else 2


def key_of(msg, cands):
    return hashlib.sha1((msg.get("body", "") + "|" + ",".join(c["job_ref"] for c in cands)).encode("utf-8")).hexdigest()[:16]


def ask(batch, cfg, log, runner=None):
    """batch: [payload dict per call] -> {id: result}. runner(prompt, payload_text) -> reply text (tests pass one)."""
    if runner is None:
        import sys
        sys.path.insert(0, str(HERE / "cards"))
        from ai_step import find_claude
        exe = find_claude(cfg)
        if not exe:
            log("  calls: AI matching skipped (Claude Code not found)"); return {}
        cwd = HERE / "output" / "register" / "ai_cwd"; cwd.mkdir(parents=True, exist_ok=True)
        pf = cwd / "calls_prompt.md"; pf.write_text(PROMPT, encoding="utf-8")
        env = dict(os.environ)
        for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"): env.pop(k, None)
        if cfg.get("CLAUDE_CODE_OAUTH_TOKEN"): env["CLAUDE_CODE_OAUTH_TOKEN"] = cfg["CLAUDE_CODE_OAUTH_TOKEN"]
        def runner(prompt, text):
            args = [exe, "-p", "--model", "sonnet", "--effort", "medium", "--tools", "", "--strict-mcp-config", "--setting-sources", "",
                    "--system-prompt-file", str(pf), "--no-session-persistence", "--output-format", "json"]
            r = subprocess.run(args, input=text, capture_output=True, text=True, encoding="utf-8", cwd=cwd, env=env, timeout=600)
            res = json.loads((r.stdout or "").strip())
            if res.get("is_error"): raise ValueError(str(res.get("result"))[:200])
            return res.get("result") or ""
    try:
        reply = runner(PROMPT, "CALLS:\n" + json.dumps(batch, ensure_ascii=False))
        reply = re.sub(r"^```(?:json)?\s*|\s*```$", "", reply.strip())
        arr = json.loads(reply[reply.find("["): reply.rfind("]") + 1])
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
        sure = a.get("party") == "client" and (rule.startswith(SURE_RULES) or (rule.startswith("6 AI") and conf == "high"))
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
        if a.get("party") in ("internal", "wrong_number"): continue
        if j and (rule.startswith(SURE_RULES) or (rule.startswith("6 AI") and conf == "high")): continue
        if not j and a.get("party") == "third_party" and not a.get("client_ref") and a.get("confidence") == "high": continue
        num = next((x[len(CA.TEL):] for x in [m.get("frm", "")] + list(m.get("to") or []) if x.startswith(CA.TEL)), "")
        body = m.get("body") or ""
        first = re.sub(r"^Phone call,[^\n]*\n", "", body).replace("\n", " ")
        out.append(dict(call_id=mid, date=(m.get("sent") or "")[:10], staff=(m.get("to")[0] if (m.get("frm") or "").startswith(CA.TEL) and m.get("to") else m.get("frm", "")).split("@")[0].title(),
                        number=num, direction="out" if not (m.get("frm") or "").startswith(CA.TEL) else "in", summary=first[:300],
                        suggested_job=j or a.get("job_ref", ""), suggested_client=c or a.get("client_ref", ""),
                        why=(a.get("why") or rule)[:300] + (f" (caller: {a['caller']})" if a.get("caller") else ""),
                        confidence=(a.get("confidence") or conf)))
    return sorted(out, key=lambda r: r["date"], reverse=True)


def save_csv(path, rows, cols):
    tmp = Path(str(path) + ".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    tmp.replace(path)

"""
measure_packs.py - read-only measurement: how many report-pack questions the agent fills on real jobs.

Builds the report packs the daily run would build from a local copy of the master, picks up to N of them spread
across report types (types with the most questions first), runs the same research (register/pack_research.py) and
needs plan (register/pack_plan.py) on them with existing={} (no List: no staff answers, visit notes or photos), and
writes:
  output/measure_packs.md    per pack found / check / ask (office, surveyor, client) / judgement, which questions each
                             source answered, totals, and the top reasons in "tried" for questions still asked
  output/measure_packs.json  every question's id, status, source and tried, plus what research read per pack

Never publishes, never writes to SharePoint, the List, Monday or any email. Documents are downloaded read only
through Graph with the app token settings.env gives the daily run (skip with --no-docs). Public records and headless
Claude Code are called as the run calls them.

Standing in for Claude (when the local CLI cannot log in):
    --dump DIR     run as usual but, instead of calling Claude, write each pack's research payload (the exact JSON
                   pack_research would send, and the prompt file) to DIR/<pack id, | as _>.json; stop before the plan.
                   Public records, GOV.UK/Companies House and documents read are saved to DIR/_replay.json.
    --answers DIR  run again with the same packs, the same day and the replayed public records and documents, taking
                   DIR/<same name>.answers.json ({"answers": [...]}, the prompt's reply format) as Claude's reply;
                   then plan and write the report as usual.

Run from the repo folder:
    python tools/measure_packs.py [--master output/register/live.xlsx] [--n 8] [--no-docs] [--dump DIR | --answers DIR]
"""
import argparse
import collections
import datetime as dt
import json
import re
import sys
import threading
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "output"

SOURCE_ORDER = ("master", "firm standard", "photos", "visit notes", "earlier job", "documents", "public",
                "emails/files", "other")
PUBLIC = re.compile(r"(?i)public record|gov\.uk|companies house|environment agency|flood map|planning\.data|"
                    r"historic england|natural england|\bmagic\b|epc register|energy performance|postcodes\.io|"
                    r"rights? of way|coal authority|\bmod\b|ordnance survey|land registry|defra|ons\b|"
                    r"agricultural land classification|planning portal|council planning")
EVIDENCE = re.compile(r"\b[EFDMNIPXA]\d+\b|(?i:email|file|folder|monday|call|attachment|note|invoice|letter|digest|"
                      r"timeline|card)")


def load_cfg(settings):
    """settings.env + config/board_list.env -> dict (as register/tasks.publish_board reads them)."""
    cfg = {}
    for p in (Path(settings), ROOT / "config" / "board_list.env"):
        if not p.exists(): continue
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1); cfg.setdefault(k.strip(), v.strip())
    return cfg


def graph_token_fn(cfg, log):
    """The daily run's app-only Graph token (read-only use here: document downloads). None if not set up."""
    if not all(cfg.get(k) for k in ("TENANT_ID", "CLIENT_ID", "CLIENT_SECRET")):
        log("measure: no Graph app settings; documents skipped"); return None
    import msal
    app = msal.ConfidentialClientApplication(cfg["CLIENT_ID"], authority=f"https://login.microsoftonline.com/{cfg['TENANT_ID']}",
                                             client_credential=cfg["CLIENT_SECRET"])
    def tok():
        r = app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])
        if "access_token" not in r: raise RuntimeError(f"no Graph token: {r.get('error')}")
        return r["access_token"]
    try:
        tok(); return tok
    except Exception as e:                  # noqa: BLE001
        log(f"measure: Graph token failed ({type(e).__name__}: {str(e)[:150]}); documents skipped"); return None


class Replay:
    """Record (dump) or replay (answers) what research reads from the network, so both runs see the same evidence."""
    def __init__(self, path, mode, log):
        self.path, self.mode, self.log, self.lock = Path(path), mode, log, threading.Lock()
        self.data = {}
        if mode == "replay" and self.path.exists():
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        self.misses = 0

    def wrap(self, module, attr, keyfn):
        real = getattr(module, attr)
        def fn(*args, **kw):
            key = f"{module.__name__}.{attr}|" + keyfn(*args, **kw)
            with self.lock:
                if self.mode == "replay" and key in self.data: return self.data[key]
            out = real(*args, **kw)
            with self.lock:
                if self.mode == "replay": self.misses += 1; self.log(f"measure: replay miss {key[:120]}")
                self.data[key] = json.loads(json.dumps(out, ensure_ascii=False, default=str))
            return self.data[key]
        setattr(module, attr, fn)

    def save(self):
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def fname(pid):
    return re.sub(r"[^\w.-]", "_", pid.replace("|", "_"))


def claude_ready(cfg, log):
    """True if headless Claude Code can answer: a token in settings.env, or the local CLI is logged in."""
    if cfg.get("CLAUDE_CODE_OAUTH_TOKEN"): return True
    import os
    import subprocess
    sys.path.insert(0, str(ROOT / "cards"))
    from ai_step import find_claude
    exe = find_claude(cfg)
    if not exe:
        log("measure: Claude Code not found"); return False
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")}
    try:
        r = subprocess.run([exe, "auth", "status"], capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
        ok = bool(json.loads(r.stdout or "{}").get("loggedIn"))
    except Exception as e:                  # noqa: BLE001
        log(f"measure: could not check Claude Code login ({type(e).__name__})"); return False
    if not ok: log(f"measure: Claude Code at {exe} is not logged in (run `claude /login` or set CLAUDE_CODE_OAUTH_TOKEN)")
    return ok


def classify(source, docs_read=()):
    """An answer's source text -> the source categories it names (best first)."""
    s = str(source or "")
    low = s.lower()
    out = []
    if "master spreadsheet" in low or "job card" in low: out.append("master")
    if low.startswith("firm standard"): out.append("firm standard")
    if "site photo" in low: out.append("photos")
    if "visit note" in low: out.append("visit notes")
    if "earlier job" in low: out.append("earlier job")
    if out and out[0] in ("master", "firm standard"): return out       # its own wording may name GOV.UK etc.
    stems = [re.sub(r"(?i)\.(pdf|docx|xlsx|xlsm)$", "", d).lower() for d in docs_read]
    if "(file:" in low or "file:" in low or any(st and st in low for st in stems): out.append("documents")
    if PUBLIC.search(s): out.append("public")
    if not out and EVIDENCE.search(s): out.append("emails/files")
    return out or ["other"]


def pick(packs, n, has_evidence):
    """Up to n pack ids, spread across report types: types with most questions first; within a type, jobs with
    scan evidence first, then soonest due."""
    by_type = collections.defaultdict(list)
    for pid, p in packs.items(): by_type[p["type"]].append(pid)
    types = sorted(by_type, key=lambda t: (-max(len(packs[i]["questions"]) for i in by_type[t]), t))
    for t in types:
        by_type[t].sort(key=lambda i: (not has_evidence(packs[i]["job_ref"]), str(packs[i].get("due") or "9999"), i))
    out, rnd = [], 0
    while len(out) < n and any(len(by_type[t]) > rnd for t in types):
        for t in types:
            if len(out) < n and len(by_type[t]) > rnd: out.append(by_type[t][rnd])
        rnd += 1
    return out


def norm_reason(r):
    r = str(r)
    if r.startswith("not in the documents read:"): return "not in the documents read (some were read)"
    return r


def main(argv=None):
    ap = argparse.ArgumentParser(description="Measure how many report-pack questions research fills (read only).")
    ap.add_argument("--master", default=str(OUT / "register" / "live.xlsx"))
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--packs", help="measure exactly these pack ids (C1-2|type), comma separated")
    ap.add_argument("--settings", default=str(ROOT / "settings.env"))
    ap.add_argument("--no-docs", action="store_true", help="do not download documents (token_fn=None)")
    ap.add_argument("--workers", type=int, default=4)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dump", metavar="DIR", help="write each pack's research payload to DIR instead of calling Claude; stop before the plan")
    mode.add_argument("--answers", metavar="DIR", help="use DIR/<pack>.answers.json as Claude's reply (after --dump DIR)")
    ap.add_argument("--no-claude", action="store_true",
                    help="baseline: gather every source but ask Claude nothing (also used when Claude Code is not logged in)")
    a = ap.parse_args(argv)

    lines_log, lock = [], threading.Lock()
    def log(msg):
        with lock:
            lines_log.append(str(msg)); print(msg, flush=True)

    import openpyxl
    from register import tasks as T, report_packs as RP, pack_research as PR, pack_plan as PP
    t0 = time.time()
    wb = openpyxl.load_workbook(a.master, read_only=True)
    all_packs = RP.packs(wb, T.rows, T.ref)
    ev_dir = OUT / "evidence"
    want = [x.strip() for x in (a.packs or "").split(",") if x.strip()]
    chosen = [pid for pid in all_packs if pid in want] if want else pick(all_packs, a.n, lambda jr: (ev_dir / f"{jr}.json").exists())
    packs = {pid: all_packs[pid] for pid in chosen}
    log(f"measure: {len(all_packs)} packs on {Path(a.master).name}; measuring {len(packs)}: {', '.join(chosen)}")

    cfg = load_cfg(a.settings)
    cfg["RESEARCH_TYPES"] = "all"           # measure every type picked, not only the ones switched on
    stand_in = Path(a.dump or a.answers) if (a.dump or a.answers) else None
    today = dt.date.today()
    replay = None
    if stand_in:
        stand_in.mkdir(parents=True, exist_ok=True)
        replay = Replay(stand_in / "_replay.json", "record" if a.dump else "replay", log)
        if a.answers and replay.data.get("_today"): today = dt.date.fromisoformat(replay.data["_today"])
        if a.answers and replay.data.get("_packs") and replay.data["_packs"] != chosen:
            log(f"measure: WARNING packs picked differ from the dump: {replay.data['_packs']}")
        replay.data["_today"], replay.data["_packs"] = today.isoformat(), chosen
        from agents.facts import site_facts as SF, scheme_pages as SP
        replay.wrap(SF, "site_facts", lambda *x, **k: json.dumps([x, k], sort_keys=True, default=str))
        replay.wrap(SP, "scheme_text", lambda *x, **k: json.dumps([x, k], sort_keys=True, default=str))
        replay.wrap(SP, "companies", lambda *x, **k: json.dumps([x, k], sort_keys=True, default=str))
        replay.wrap(PR, "read_docs", lambda files, *x, **k: json.dumps([f.get("id") for f in files or []]))
    by_name = {(p["report"], p.get("job")): pid for pid, p in packs.items()}
    use_claude = not (a.no_claude or stand_in) and claude_ready(cfg, log)
    if stand_in: log(f"measure: {'DUMP' if a.dump else 'ANSWERS'} mode, folder {stand_in}, day {today}")
    elif not use_claude: log("measure: BASELINE - Claude is asked nothing; answers come only from the master and firm standard")
    token_fn = None if a.no_docs else graph_token_fn(cfg, log)
    if token_fn is None: log("measure: documents not read this run (token_fn=None)")
    reads = collections.Counter()
    if token_fn:
        base = token_fn
        def token_fn():                     # noqa: F811 - counts document downloads
            reads["graph"] += 1; return base()

    # what research sent and got back, per pack (keyed by the report name; one pack per type is the usual pick)
    seen = {}
    def ask(payload, cfg_, log_, **kw):
        key = (payload.get("pack") or {}).get("report")
        ev = payload.get("evidence") or {}
        info = {"questions_sent": len((payload.get("pack") or {}).get("questions") or []),
                "events": len(ev.get("events") or []), "documents": [d.get("name") for d in ev.get("documents") or []],
                "site_facts": len(json.dumps(payload.get("site") or {})) > 2,
                "site_keys": sorted((payload.get("site") or {}).keys())[:20],
                "payload_chars": len(json.dumps(payload, ensure_ascii=False, default=str))}
        t = time.time()
        pid = by_name.get((key, (payload.get("pack") or {}).get("job")))
        try:
            if a.dump:
                body = {"pack_id": pid, "prompt": str(PR.PROMPT), "payload": payload}
                (stand_in / f"{fname(pid or key)}.json").write_text(
                    json.dumps(body, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
                res = {"answers": []}
            elif a.answers:
                f = stand_in / f"{fname(pid or key)}.answers.json"
                dumped = stand_in / f"{fname(pid or key)}.json"
                if dumped.exists():
                    old = json.loads(dumped.read_text(encoding="utf-8")).get("payload")
                    now = json.loads(json.dumps(payload, ensure_ascii=False, default=str))
                    if old != now: log(f"measure: WARNING payload for {pid} differs from the dump")
                if f.exists():
                    res = json.loads(f.read_text(encoding="utf-8"))
                    if not isinstance(res, dict) or not isinstance(res.get("answers"), list):
                        log(f"measure: {f.name} has no answers list"); res = {"answers": []}
                else:
                    log(f"measure: no answers file {f.name}; treated as no answers"); res = {"answers": []}
            else:
                res = PR.ask_claude(payload, cfg_, log_, **kw) if use_claude else {"answers": []}
        except Exception as e:              # noqa: BLE001
            info["error"] = f"{type(e).__name__}: {str(e)[:200]}"; res = None
        info["seconds"] = round(time.time() - t)
        info["answers_returned"] = None if res is None else len(res.get("answers") or [])
        with lock: seen.setdefault(key, []).append(info)
        return res

    current, err = set(), ""
    try:
        current = PR.research(packs, {}, wb, T.rows, T.ref, cfg, log=log, cap=len(packs), workers=a.workers,
                              ask=ask, token_fn=token_fn, today=today)
    except Exception as e:                  # noqa: BLE001
        err = f"{type(e).__name__}: {e}"; log("measure: research raised\n" + traceback.format_exc())
    if replay:
        replay.save()
        if a.answers and replay.misses: log(f"measure: {replay.misses} network reads were not in the dump (evidence may differ)")
    if a.dump:
        files = sorted(stand_in.glob("*.json"))
        log(f"measure: dumped {len([f for f in files if f.name != '_replay.json'])} payloads to {stand_in}; plan not run")
        for f in files: log(f"  {f}  {f.stat().st_size:,} bytes")
        return
    for pid, p in packs.items(): PP.plan(p, pid in current)
    # never RP.publish: this is a measurement

    scan = PR.Scan()
    rows_json, per_pack = [], []
    tot = collections.Counter()
    by_source = collections.defaultdict(list)
    reasons = collections.Counter()
    for pid, p in packs.items():
        tried = (p.get("research") or {}).get("tried") or {}
        docs_read = tried.get("documents") or []
        c = collections.Counter()
        for q in p["questions"]:
            judgement = q.get("status") == "ask" and q.get("tried") == [PP.JUDGEMENT]
            st = "judgement" if judgement else q["status"] if q["status"] != "ask" else f"ask {q.get('who') or 'office'}"
            c[st] += 1
            srcs = classify(q.get("source"), docs_read) if q["status"] in ("found", "check") else []
            for s in srcs: by_source[s].append(f"{p['job_ref']} {q['id']}")
            if q["status"] == "ask" and not judgement:
                for r in q.get("tried") or []: reasons[norm_reason(r)] += 1
            rows_json.append({"pack": pid, "type": p["type"], "job_ref": p["job_ref"], "id": q["id"], "q": q["q"],
                              "status": st, "answer": q.get("answer"), "source": q.get("source"),
                              "source_kinds": srcs, "tried": q.get("tried"), "get": q.get("get")})
        tot.update(c)
        cand = scan.key_docs(p["job_ref"], p["type"], extra=PR.doc_words(p))
        per_pack.append({"pack": pid, "type": p["type"], "job_ref": p["job_ref"], "counts": dict(c),
                         "researched": pid in current, "tried": tried, "doc_candidates": [f.get("name") for f in cand],
                         "calls": seen.get(p["report"], [])})

    def nonj(c): return sum(v for k, v in c.items() if k != "judgement")
    md = [f"# Report pack measurement ({dt.date.today().isoformat()})", "",
          f"Master: `{a.master}`. {len(all_packs)} packs would be built; {len(packs)} measured. existing={{}} "
          f"(no List: no staff answers, visit notes, photos or earlier pack answers). "
          f"Documents: {'read through Graph (read only)' if token_fn else 'skipped (token_fn=None)'}. "
          + (f"**Claude's replies stood in from {stand_in} (*.answers.json).** " if a.answers else "")
          + ("" if use_claude or a.answers else "**BASELINE: Claude was asked nothing (not logged in or --no-claude), so found/check "
             "come only from the master and firm standard; the reasons show what research gathered.** ")
          + f""
          f"Run took {round((time.time() - t0) / 60, 1)} min." + (f" Research raised: {err}" if err else ""), "",
          "## Per pack", "",
          "| Type | Job | Questions | Found | Check | Ask office | Ask surveyor | Ask client | Judgement | Filled % (non-judgement) | Researched |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in per_pack:
        c = collections.Counter(r["counts"]); n = nonj(c)
        pct = f"{100 * (c['found'] + c['check']) / n:.0f}%" if n else "-"
        md.append(f"| {r['type']} | {r['job_ref']} | {sum(c.values())} | {c['found']} | {c['check']} | {c['ask office']} | "
                  f"{c['ask surveyor']} | {c['ask client']} | {c['judgement']} | {pct} | {'yes' if r['researched'] else 'NO'} |")
    n = nonj(tot)
    md += ["", "## Totals", "",
           f"- Questions: {sum(tot.values())}; judgement {tot['judgement']}; non-judgement {n}",
           f"- Found {tot['found']}, check {tot['check']}: **{tot['found'] + tot['check']} of {n} non-judgement "
           f"({100 * (tot['found'] + tot['check']) / max(n, 1):.0f}%)**",
           f"- Still asked: office {tot['ask office']}, surveyor {tot['ask surveyor']}, client {tot['ask client']}", "",
           "## Answers by source", "", "| Source | Answers | Questions |", "|---|---|---|"]
    for s in SOURCE_ORDER:
        if by_source.get(s): md.append(f"| {s} | {len(by_source[s])} | {', '.join(by_source[s])} |")
    md += ["", "## Top 15 reasons questions were still asked (from tried; a question can give several)", "",
           "| Reason | Questions |", "|---|---|"]
    for r, k in reasons.most_common(15): md.append(f"| {r} | {k} |")
    md += ["", "## What research read, per pack", ""]
    for r in per_pack:
        tr, calls = r["tried"], r["calls"]
        pub = tr.get("public") or {}
        call = "; ".join(f"sent {c['questions_sent']} q, {c['events']} events, site facts {'yes' if c['site_facts'] else 'EMPTY'}, "
                         f"{c['answers_returned']} answers back in {c['seconds']}s" + (f", error {c['error']}" if c.get("error") else "")
                         for c in calls) or "no Claude call"
        md.append(f"- **{r['type']} {r['job_ref']}**: evidence {tr.get('evidence')}; documents read {len(tr.get('documents') or [])} "
                  f"of {len(r['doc_candidates'])} candidates; public located {pub.get('located')}, failed "
                  f"{json.dumps(pub.get('failed') or {}, ensure_ascii=False)[:400]}; past jobs {tr.get('past_jobs')}; {call}")
    problems = [l for l in lines_log if re.search(r"(?i)problem|not read|raised|error|skipped|no evidence|failed|traceback", l)]
    md += ["", "## Log lines worth a look", ""] + ([f"- {l[:300]}" for l in problems] or ["- none"])
    (OUT / "measure_packs.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (OUT / "measure_packs.json").write_text(json.dumps({"master": a.master, "claude": use_claude, "answers_dir": a.answers, "documents": bool(token_fn), "packs": per_pack, "questions": rows_json,
                                                        "totals": dict(tot), "graph_token_calls": reads["graph"],
                                                        "log": lines_log}, ensure_ascii=False, indent=1, default=str),
                                            encoding="utf-8")
    log(f"measure: found {tot['found']} + check {tot['check']} of {n} non-judgement; wrote output/measure_packs.md and .json")


if __name__ == "__main__":
    main()

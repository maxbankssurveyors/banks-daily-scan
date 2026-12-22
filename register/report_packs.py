"""
report_packs.py - the report packs on the Job board's Reports page.

Each morning, for every Active job on the master whose stage means a report or letter will be drafted
(config/report_triggers.csv), and which has no such report in its files yet, the run builds a pack: the questions
the drafter needs answered and the photos it needs (config/report_packs/<type>.json, made from each kit), with the
answers the master already holds filled in and their source shown. Staff tick and fill the rest on the board, then
press Draft report.

In the "Job board" List each pack is one item: TaskId "_report|<job ref>|<type>", BoardDate "_reports" while it is
wanted and its needs plan is worked out (register/pack_plan.py), "_planning" while that plan is still being worked out
(off the page; the board only shows how many), Task = the pack (JSON, written by the run only). What staff do (answers, ticks, photos marked in, the draft
request) is saved by the desk Worker in the Notes column as JSON, and the run never writes it. A pack that is no longer
wanted (the report is in the files, or the job moved on and nothing was filled in) gets BoardDate "" and leaves the
page; what staff filled in stays in the List.

Nothing here touches email. Fees, values and opinions are never filled in: the packs ask the surveyor.
"""
import csv
import datetime as dt
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CFG = ROOT / "config"
PREFIX = "_report|"
LIVE = "_reports"
PLANNING = "_planning"

# prefill keys in config/report_packs/*.json -> (tab, column) on the master
PREFILL = {
    "client.name": ("client", "Company"), "client.address": ("client", "Address"), "client.postcode": ("client", "Postcode"),
    "client.phone": ("client", "Phone"), "client.email": ("client", "Email"), "client.sbi": ("client", "SBI number(s)"),
    "client.land_area": ("client", "Land area (from files)"), "client.livestock": ("client", "Livestock (from files)"),
    "client.enterprise": ("client", "Enterprise (from files)"), "client.tenure": ("client", "Tenure (from files)"),
    "job.name": ("job", "Instruction name"), "job.service": ("job", "Service (standard)"), "job.deadline": ("job", "Deadline"),
    "job.owner": ("job", "Owner"), "card.plain_english": ("card", "In plain English"), "card.whos_who": ("card", "Who's who"),
    "card.reference_numbers": ("card", "Reference numbers"),
}
SOURCE = {"client": "the master spreadsheet (Clients tab)", "job": "the master spreadsheet (Jobs tab)",
          "card": "the job card"}


def _txt(v):
    if v is None: return ""
    if isinstance(v, (dt.date, dt.datetime)): return v.isoformat()[:10]
    return str(v).strip()


def load_templates(folder=CFG / "report_packs"):
    out = {}
    for p in sorted(Path(folder).glob("*.json")):
        t = json.loads(p.read_text(encoding="utf-8"))
        if t.get("type") and t.get("questions") is not None: out[t["type"]] = t
    return out


def load_triggers(path=CFG / "report_triggers.csv"):
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    rx = lambda s: re.compile(s, re.I) if (s or "").strip() else None
    return [{"type": r["report_type"].strip(), "service": rx(r["service"]), "stage": rx(r["stage"]), "job": rx(r["job"]),
             "not_job": rx(r["not_job"]), "done": rx(r["done_files"])} for r in rows if (r.get("report_type") or "").strip()]


JOB_REF = re.compile(r"\bC(\d{1,5})-(\d{1,4})(?!\d)", re.I)


def files_by_job(timeline, ref):
    """Timeline tab -> {job ref: [file names, file events and sent emails, lower case]}."""
    out = {}
    for r in timeline:
        ev = _txt(r.get("Event")).lower()
        if "file" not in ev and ev != "email out": continue     # a letter sent by email counts as written
        jr = ref(r.get("Job ref"))
        named = JOB_REF.findall(_txt(r.get("Detail")))
        if named and jr not in {f"C{a}-{b}" for a, b in named}: continue      # another job's report, kept here as an example
        if jr: out.setdefault(jr, []).append((_txt(r.get("Detail")) + " " + _txt(r.get("Stage it marks"))).lower())
    return out


def visit_date(timeline, ref, jr):
    """The latest site visit on the Timeline for the job (YYYY-MM-DD), or ""."""
    days = [_txt(r.get("Date"))[:10] for r in timeline if ref(r.get("Job ref")) == jr
            and re.search(r"visit|inspect", _txt(r.get("Stage it marks")) + " " + _txt(r.get("Event")), re.I)]
    return max((d for d in days if re.match(r"\d{4}-\d{2}-\d{2}", d)), default="")


def written(jr, ty, triggers, files):
    """True if the job's files already hold this type of report."""
    return any(t["type"] == ty and t["done"] and any(t["done"].search(f) for f in files) for t in triggers)


def wanted(job, triggers, files):
    """-> the report types this job needs now (stage matches, and no such report in its files yet)."""
    sv, st = _txt(job.get("Service (standard)")), _txt(job.get("Stage (auto)")) or _txt(job.get("Stage (monday)"))
    name = _txt(job.get("Instruction name"))
    out = []
    for t in triggers:
        if t["type"] in out: continue
        if not (t["service"] and t["service"].search(sv) and t["stage"] and t["stage"].search(st)): continue
        if t["job"] and not t["job"].search(name): continue
        if t["not_job"] and t["not_job"].search(name): continue
        if t["done"] and any(t["done"].search(f) for f in files): continue
        out.append(t["type"])
    return out


def _prefill_key(q):
    """The master key a question is pre-filled from: its prefill, else the first master source in its get."""
    if q.get("prefill"): return q["prefill"]
    return next((s.get("key") for s in q.get("get") or [] if isinstance(s, dict) and s.get("from") == "master"), "")


def build_pack(tpl, jr, job, client, card, visit=""):
    """One pack (the page's report shape) from a template and the master's rows for the job. A template question
    with who/get/judgement (register/pack_needs.py) carries them, and its page group is worked out from them;
    an older template keeps its group. kit_ref stays in the template (the List item has a size limit)."""
    from register.pack_needs import derived_group
    rows = {"client": client, "job": job, "card": card}
    fit = f"{_txt(job.get('Instruction name'))} {_txt(card.get(PREFILL['card.plain_english'][1]))}"
    qs = []
    for q in tpl.get("questions", []):
        if q.get("applies") and not re.search(q["applies"], fit): continue     # a question that doesn't fit this job
        item ={"id": q["id"], "group": derived_group(q) if "who" in q else q.get("group", "office"), "q": q["q"]}
        for k in ("who", "get", "judgement", "options", "pick", "reason", "only"):
            if k in q: item[k] = q[k]
        if q.get("when"): item["hint"] = q["when"]
        key = PREFILL.get(_prefill_key(q) or "")
        if key:
            v = _txt(rows[key[0]].get(key[1]))
            if v:
                item["answer"] = v[:2000]
                item["source"] = SOURCE[key[0]]
                if q.get("site"):            # the report is often about land or a property away from the client's home
                    item["answer"] = f"[check] {v[:2000]}"
                    item["source"] += (": the job's name, so check the full address" if key[0] == "job"
                                       else ": the client's address, so check the site is not elsewhere")
        qs.append(item)
    pack = {
        "id": f"{jr}|{tpl['type']}", "job_ref": jr, "type": tpl["type"], "report": tpl.get("report", tpl["type"]),
        "client": _txt(card.get("Client")) or _txt(job.get("Client (folder)")),
        "job": _txt(card.get("Job in short")) or _txt(job.get("Instruction name")),
        "surveyor": _txt(job.get("Owner")).split(" ")[0], "due": _txt(job.get("Deadline"))[:10] or None,
        "stage": _txt(job.get("Stage (auto)")), "questions": qs, "photos": list(tpl.get("photos", [])),
    }
    if visit: pack["visit"] = {"date": visit}
    return pack


def packs(wb, rows, ref, templates=None, triggers=None):
    """The master -> {pack id: pack} for every Active job that needs a report drafted and has none yet."""
    templates = load_templates() if templates is None else templates
    triggers = [t for t in (load_triggers() if triggers is None else triggers) if t["type"] in templates]
    timeline = rows(wb, "Timeline")
    files = files_by_job(timeline, ref)
    clients = {_txt(c.get("Client ref")): c for c in rows(wb, "Clients")}
    cards = {ref(c.get("Job ref")): c for c in rows(wb, "Job cards")}
    out = {}
    for j in rows(wb, "Jobs"):
        jr = ref(j.get("Job ref"))
        if not jr or _txt(j.get("Job status")) != "Active": continue
        types = wanted(j, triggers, files.get(jr, []))
        if not types: continue
        visit = visit_date(timeline, ref, jr)
        for ty in types:
            p = build_pack(templates[ty], jr, j, clients.get(_txt(j.get("Client ref")), {}), cards.get(jr, {}), visit)
            out[p["id"]] = p
    return out


def started(f):
    """True if staff have filled in anything on this pack (the Worker keeps it in Notes)."""
    try: s = json.loads(f.get("Notes") or "{}")
    except ValueError: return True
    if not isinstance(s, dict): return bool(s)
    return bool(s.get("answers") or s.get("photos") or s.get("draft"))


def dismissed(f):
    """True if staff marked the pack "not needed" on the board."""
    try: s = json.loads(f.get("Notes") or "{}")
    except ValueError: return False
    return isinstance(s, dict) and bool(s.get("dismissed"))


def publish(lst, wanted_packs, existing=None, log=print, finished=lambda pid: False):
    """Write the packs to the List; take off the ones no longer wanted. -> number of items written.
    A pack goes on the page (BoardDate "_reports") once its needs plan is done (pack["plan"]["done"], set by
    register/pack_plan.py); until then it waits under "_planning". A pack someone has started, or asked to draft, is
    always on the page, and stays there until its report is in the job's files, even if the job's stage moves on.
    finished(pack id) -> True when it is. Answers are never touched."""
    from shared.board_list import TASK_JSON_MAX
    existing = lst.read() if existing is None else existing
    n = live = planning = 0
    for pid, p in wanted_packs.items():
        tid, text = PREFIX + pid, json.dumps(p, ensure_ascii=False, separators=(",", ":"))
        if dismissed(existing.get(tid, {})): continue          # staff said "not needed": never brought back
        if len(text) > TASK_JSON_MAX and p.get("research"):   # keep the answers and what was tried, drop the raw research copy
            r = p["research"]
            p = dict(p, research={k: r[k] for k in ("fp", "at", "tried", "reasons", "evidence") if r.get(k) is not None} | {"answers": []})
            text = json.dumps(p, ensure_ascii=False, separators=(",", ":"))
        if len(text) > TASK_JSON_MAX:
            log(f"Report packs: {pid} is too long for the List; left off"); continue
        cur = existing.get(tid, {})
        where = LIVE if (p.get("plan") or {}).get("done") or started(cur) or cur.get("BoardDate") == LIVE else PLANNING   # once shown or started: never back to planning
        if where == LIVE: live += 1
        else: planning += 1
        if cur.get("Task") == text and cur.get("BoardDate") == where: continue
        lst.write(existing, tid, {"Title": f"{p['report']} for {p['job_ref']}"[:255], "BoardDate": where, "Task": text}); n += 1
    for tid, f in list(existing.items()):
        pid = tid[len(PREFIX):]
        if not tid.startswith(PREFIX) or f.get("BoardDate") not in (LIVE, PLANNING) or pid in wanted_packs: continue
        if f.get("BoardDate") == LIVE and started(f) and not dismissed(f) and not finished(pid): continue  # someone is filling it in: it stays until the report is written
        lst.write(existing, tid, {"BoardDate": ""}); n += 1
    log(f"Report packs: {live} on the Reports page, {planning} being planned; {n} items written")
    return n


def finished_fn(wb, rows, ref, triggers=None):
    """-> finished(pack id): True if that job's files hold that report."""
    triggers = load_triggers() if triggers is None else triggers
    files = files_by_job(rows(wb, "Timeline"), ref)
    def finished(pid):
        jr, _, ty = pid.partition("|")
        return written(jr, ty, triggers, files.get(jr, []))
    return finished

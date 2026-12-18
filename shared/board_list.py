"""
board_list.py - the Job board's SharePoint List ("Job board").

Each morning the run writes today's board into the List. During the day the desk Worker (desk/worker in the
job-board branch) reads it for the page and saves what people do there: claim, note, done, snooze, pin.
The next morning's run reads those back before it picks the new board.

One List item per task id, kept from day to day, so claims, notes, pins and snoozes carry over.
  Title         the task, in one line
  TaskId        job ref | task kind | source (indexed)
  BoardDate     the last day the task was on the board, YYYY-MM-DD (indexed)
  Rank          its place on that day's board
  Task          JSON: everything the page shows (why, value, brief...), written by the run only
  ClaimedBy     a name, or blank
  Notes         JSON list of {by, at, text}
  Pinned        yes / no
  SnoozedUntil  YYYY-MM-DD, or blank
  Done          JSON {by, at, what}, or blank
One more item, TaskId "_board", holds the day's header: BoardDate, and Task = {"built_at", "team"}.
It is written last, so the page only moves to the new day once every task is in.

Rules when the board is picked (the plan, section F1):
- A task marked done stays off the board for 7 days. If it is still open after that, it comes back with the
  note "Marked done on <date> by <name>, but the master still shows it open: check."
- A snoozed task stays off the board until its date.
- Pinned tasks go on first, in score order, while they fit in the team's hours (at least one always goes on).
- Then tasks someone has claimed and not finished, in score order, while they fit in the hours left, so a claimed
  task stays on the page.
- Then the usual two-lane pick (shared/priority.pick_board) fills the rest of the hours.
- One board a day: if today's board is already in the List, nothing is written (the 07:30 run keeps the
  claims made after 06:00).
- No one in today (a weekend): nothing is written, so the last working day's board stays up.
- Microsoft Graph is asked again, up to 5 times in all, when it answers 429 (too many requests) or 502/503/504,
  waiting as long as its Retry-After says.

Nothing here touches email. The List is created by setup/create_board_list.py.
"""
import csv
import datetime as dt
import json
import re
import time
from pathlib import Path

from shared import priority as P

G = "https://graph.microsoft.com/v1.0"
META = "_board"
DONE_DAYS = 7
MAX_CARDS = 60   # 40 could not fill Jessica's 7.5 h of 6-15 minute admin tasks (Maxwell, 7 Dec 2026: split the hours fairly)
TASK_JSON_MAX = 60000           # a SharePoint multi-line text column holds up to 63,999 characters
STATE = ("ClaimedBy", "Notes", "Pinned", "SnoozedUntil", "Done")
RETRY = (429, 502, 503, 504)     # Graph is busy or a gateway timed out: wait and ask again
TRIES = 5

COLUMNS = [
    {"name": "TaskId", "text": {}, "indexed": True, "enforceUniqueValues": True},
    {"name": "BoardDate", "text": {}, "indexed": True},
    {"name": "Rank", "number": {"decimalPlaces": "none"}},
    {"name": "Task", "text": {"allowMultipleLines": True, "linesForEditing": 6}},
    {"name": "ClaimedBy", "text": {}},
    {"name": "Notes", "text": {"allowMultipleLines": True, "linesForEditing": 6}},
    {"name": "Pinned", "boolean": {}},
    {"name": "SnoozedUntil", "text": {}},
    {"name": "Done", "text": {"allowMultipleLines": True}},
]

# task kinds in register/tasks.py -> the tags the page shows
PAGE_KIND = {"respond": "reply", "prospect": "reply", "chase": "chase", "bill": "bill", "check": "check",
             "review": "review", "build": "draft", "admin": "admin"}


def now_iso():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _json(s, default):
    if isinstance(s, (dict, list)): return s
    try: return json.loads(s) if s else default
    except (TypeError, ValueError): return default


def _wait_for(r, attempt):
    """Seconds to wait before asking again: Retry-After when Graph gives it, else 2, 4, 8... (at most 60)."""
    try: return min(max(float((getattr(r, "headers", None) or {}).get("Retry-After")), 0.0), 120.0)
    except (TypeError, ValueError): return float(min(2 ** attempt, 60))


class JobBoardList:
    """The "Job board" List through Microsoft Graph. token_fn returns an app token (the daily run's sign-in)."""

    def __init__(self, token_fn, site_id, list_id, session=None, sleep=time.sleep):
        self.token_fn, self.site, self.list = token_fn, site_id, list_id
        if session is None:
            import requests
            session = requests.Session()
        self.http, self.sleep, self.last_read = session, sleep, None

    def _send(self, method, url, **kw):
        """One Graph request, asked again (up to TRIES in all) when Graph is busy or a gateway timed out."""
        for attempt in range(1, TRIES + 1):
            r = getattr(self.http, method)(url, headers=self._h(), timeout=60, **kw)
            if r.status_code not in RETRY or attempt == TRIES: return r
            self.sleep(_wait_for(r, attempt))
        return r

    def _h(self, extra=None):
        h = {"Authorization": "Bearer " + self.token_fn(), "Content-Type": "application/json",
             "Prefer": "HonorNonIndexedQueriesWarningMayFailRandomly"}
        h.update(extra or {}); return h

    def _items(self):
        return f"{G}/sites/{self.site}/lists/{self.list}/items"

    def read(self):
        """-> {TaskId: {"item": id, "etag": ..., field: value}} for every item in the List."""
        url, params, out = self._items(), {"expand": "fields", "$top": "500"}, {}
        while url:
            r = self._send("get", url, params=params); r.raise_for_status()
            body = r.json()
            for it in body.get("value", []):
                f = it.get("fields", {})
                if f.get("TaskId"): out[f["TaskId"]] = {**f, "item": str(it["id"]), "etag": it.get("eTag", "")}
            url, params = body.get("@odata.nextLink"), None
        self.last_read = out
        return out

    def job_notes(self):
        """-> {job ref: [{by, at, text}]}, oldest first: what staff wrote about each job on the board.
        - notes added on the job's own page (the Worker keeps them in the "_job|<ref>" item's Notes as {notes: [...]})
        - notes on the job's tasks (a task's Notes is a list of {by, at, text}), with the task named
        - a task ticked done ({by, at} in Done), as a note "Marked done: <task>"
        Notes the board wrote itself (by "Board") are left out. Reads only TaskId, Title, Notes and Done."""
        url = self._items()
        params = {"expand": "fields(select=TaskId,Title,Notes,Done)", "$top": "500"}
        out = {}
        while url:
            r = self._send("get", url, params=params); r.raise_for_status()
            body = r.json()
            for it in body.get("value", []):
                for ref, n in _notes_of(it.get("fields", {})): out.setdefault(ref, []).append(n)
            url, params = body.get("@odata.nextLink"), None
        for ref in out: out[ref].sort(key=lambda n: str(n.get("at") or ""))
        return out

    def write(self, existing, task_id, fields):
        """Create the item, or update the fields given (others, such as claims, are left as they are).
        `existing` is kept up to date, so a second write for the same task id updates instead of creating."""
        if task_id not in existing:
            r = self._send("post", self._items(), json={"fields": {"TaskId": task_id, **fields}})
            if r.status_code == 409:      # already there (a retried create that had gone through): find it and update
                found = self.read().get(task_id)
                if not found: r.raise_for_status()
                existing[task_id] = found
            else:
                r.raise_for_status()
                body = r.json()
                existing[task_id] = {**fields, "TaskId": task_id, "item": str(body.get("id", "")), "etag": body.get("eTag", "")}
                return body
        r = self._send("patch", f"{self._items()}/{existing[task_id]['item']}/fields", json=fields)
        r.raise_for_status()
        existing[task_id].update(fields)
        return r.json()


# ---------------------------------------------------------------- what people did on the page
_TASK_JOB = re.compile(r"^(C\d{1,5}-\d{1,4})\|")


def _notes_of(f):
    """One List item's fields -> [(job ref, note)] written by people (see JobBoardList.job_notes)."""
    tid, raw = str(f.get("TaskId") or ""), f.get("Notes")
    real = lambda n: isinstance(n, dict) and str(n.get("text") or "").strip() and n.get("by") != "Board"
    if tid.startswith("_job|"):
        notes = (_json(raw, {}) or {}).get("notes") if isinstance(_json(raw, {}), dict) else []
        return [(tid[len("_job|"):], n) for n in notes or [] if real(n)]
    m = _TASK_JOB.match(tid)
    if not m: return []
    task = str(f.get("Title") or "").strip()
    notes = _json(raw, [])
    out = [(m.group(1), {**n, "text": f"On the task \"{task}\": {str(n['text']).strip()}" if task else n["text"]})
           for n in (notes if isinstance(notes, list) else []) if real(n)]
    done = _json(f.get("Done"), None)
    if isinstance(done, dict) and task:
        out.append((m.group(1), {"by": done.get("by") or "staff", "at": done.get("at") or "", "text": f"Marked done on the board: {task}"}))
    return out


def state_of(f):
    """List fields -> the page's state for one task."""
    notes = _json(f.get("Notes"), [])
    return {"claimed_by": f.get("ClaimedBy") or None, "notes": notes if isinstance(notes, list) else [],
            "pinned": bool(f.get("Pinned")), "snoozed_until": f.get("SnoozedUntil") or None,
            "done": _json(f.get("Done"), None)}


def _day(iso):
    try: return dt.date.fromisoformat(str(iso)[:10])
    except ValueError: return None


# Task ids were once `job|kind|source`, with these sources (what tasks.py used to emit) and are now `job|kind|subject`.
# No new subject may equal one of them (register/tasks.py guards that). A row saved under an old id still holds
# people's done, snooze, claim and pin.
_OLD_SOURCE = re.compile(r"^(court|chaser\d*|card|staff|next|deadline|service)$")


def legacy_id(task_id):
    """An old `job|kind|source` id -> its `job|kind` prefix; anything else (a new id, a staff item) -> None."""
    parts = str(task_id or "").split("|")
    return "|".join(parts[:2]) if len(parts) == 3 and _OLD_SOURCE.match(parts[2]) else None


def _has_state(f):
    st = state_of(f)
    return bool(st["done"] or st["snoozed_until"] or st["claimed_by"] or st["pinned"])


def carry_over(tasks, existing, today):
    """Split today's open tasks by what people did on the board.
    -> (candidates, pinned, claimed, changes): candidates, pinned and claimed (claimed, not pinned) are the tasks
       that may go on today's board; changes = {TaskId: fields} to write back (done more than 7 days ago but still
       open, or a done mark that cannot be read).
    A task with no row of its own takes the state of one old-format row for the same job and kind, once (the first
    such task). That state is moved: written to the new id, and the old row cleared with a note, so it carries nothing
    on the next run."""
    cands, pinned, claimed, changes = [], [], [], {}
    now_ids = {t["id"] for t in tasks}
    old = {}                                       # "job|kind" -> old-format rows with state, not yet moved
    for tid, f in existing.items():
        pre = legacy_id(tid)
        if pre and tid not in now_ids and _has_state(f): old.setdefault(pre, []).append(tid)
    for t in tasks:
        tid, src = t["id"], t["id"]
        if tid not in existing and old.get(f"{t['job']}|{t['kind']}"):
            src = old[f"{t['job']}|{t['kind']}"].pop(0)
            f = existing[src]
            changes[tid] = {k: f[k] for k in ("Done", "SnoozedUntil", "ClaimedBy", "Pinned", "Notes") if f.get(k) not in (None, "")}
            moved = {"by": "Board", "at": now_iso(), "text": f"State moved to {tid}"}
            changes[src] = {"Done": "", "SnoozedUntil": None, "ClaimedBy": None, "Pinned": False,
                            "Notes": json.dumps(state_of(f)["notes"] + [moved], ensure_ascii=False)}
        st = state_of(existing.get(src, {}))
        done = st["done"]
        if done:
            when = _day(done.get("at")) if isinstance(done, dict) else None
            if when and (today - when).days < DONE_DAYS: continue          # done recently: off the board
            if isinstance(done, dict):
                text = (f"Marked done on {when or done.get('at')} by {done.get('by', 'someone')}, but the master "
                        "still shows it open: check.")
            else:
                text = "Marked done, but the done mark could not be read and the master still shows it open: check."
            note = {"by": "Board", "at": now_iso(), "text": text}
            changes.setdefault(tid, {}).update({"Done": "", "Notes": json.dumps(st["notes"] + [note], ensure_ascii=False)})
        snooze = _day(st["snoozed_until"]) if st["snoozed_until"] else None
        if snooze and snooze > today: continue
        (pinned if st["pinned"] else claimed if st["claimed_by"] else cands).append(t)
    return cands, pinned, claimed, changes


def _fit(tasks, hours, max_cards, at_least_one=False):
    """Tasks in score order while they fit in the hours (and the card limit). -> (kept, hours used)."""
    kept, used = [], 0.0
    for t in sorted(tasks, key=lambda t: -t["score"]):
        e = float(t["effort"])
        if len(kept) >= max_cards: break
        if used + e > hours + 1e-6 and not (at_least_one and not kept): break
        kept.append(t); used += e
    return kept, used


def pick(tasks, existing, today, hours, max_cards=MAX_CARDS):
    """-> (board, changes): pinned tasks first (while they fit in the team's hours, at least one), then claimed
    tasks (while they fit in the hours left), then the two-lane pick fills the rest of the hours."""
    cands, pinned, claimed, changes = carry_over(tasks, existing, today)
    pinned, used = _fit(pinned, hours, max_cards, at_least_one=True)
    claimed, used2 = _fit(claimed, max(0.0, hours - used), max_cards - len(pinned))
    head = pinned + claimed
    left = max(0.0, hours - used - used2)
    rest = P.pick_board(cands, left, max_tasks=max_cards - len(head)) if left > 1e-6 and len(head) < max_cards else []
    return head + rest, changes


# ---------------------------------------------------------------- who does each card (Maxwell, 7 Dec 2026)
# "Luke or Josh can do the surveying work, Jessica is the admin work." "Split the hours fairly: Jessica only has
# 7.5 hours in a day, don't give anyone more than that; spilled-over admin work can go to Josh or Luke."
# A card names a role, never a person (Maxwell, 18 Dec 2026): the hours are shared out person by person, but the
# card's person is the role of whoever's hours it uses, "Admin" or "Surveyor".
ADMIN_KINDS = {"bill", "admin", "chase", "check"}
ROLE_LABEL = {"admin": "Admin", "surveying": "Surveyor"}

def assign(board, team, more=(), max_cards=MAX_CARDS):
    """Shares today's team's hours over the cards, in rank order, never past anyone's hours today.
    Admin work uses the admin staff's hours first, then whichever surveyor has the most hours left; surveying work
    uses the surveyor with the most hours left. A claimed card uses its claimer's hours. Each card's person is the
    role of whoever's hours it used ("Admin" or "Surveyor"), never a name. A card that fits no one comes off; then
    `more` (the next tasks by score) fill any hours still free. -> (board, hours left per person)."""
    left = {m["name"]: float(m["hours"]) for m in team}
    role = {m["name"]: str(m.get("role") or "").strip().lower() for m in team}
    admins = [n for n in left if role[n] == "admin"]
    surveyors = [n for n in left if role[n] == "surveying"]
    def give(t):
        e = float(t["effort"])
        claimer = str(t.get("claimed_by") or "").strip().split(" ")[0]
        if claimer in left:
            left[claimer] -= e; return claimer
        by_left = lambda names: sorted(names, key=lambda n: -left[n])
        if t["kind"] in ADMIN_KINDS: order = by_left(admins) + by_left(surveyors)
        else: order = by_left(surveyors)
        who = next((n for n in order if left[n] + 1e-6 >= e), None)
        if who: left[who] -= e
        return who
    out = []
    for t in list(board) + [m for m in more if m["id"] not in {b["id"] for b in board}]:
        if len(out) >= max_cards or max(left.values(), default=0) < 0.05: break
        who = give(t)
        if who: out.append(dict(t, person=ROLE_LABEL.get(role[who]) or ("Admin" if t["kind"] in ADMIN_KINDS else "Surveyor")))
    return out, left


# ---------------------------------------------------------------- what the page shows
def page_task(t, brief=None):
    """A task from register/tasks.py in the page's shape (desk/public/demo-board.json). The brief (from
    register/briefs.py, when built) adds about_task, you_need, steps, words and the rest."""
    v = t.get("value") or t.get("fee") or 0
    out = {
        "id": t["id"], "kind": PAGE_KIND.get(t["kind"], t["kind"]), "title": t["task"], "job_ref": t["job"],
        "score": round(t["score"]), "effort_h": float(t["effort"]),
        "due": t["due"].isoformat() if isinstance(t.get("due"), dt.date) else t.get("due"),
        "value": {"amount": round(v or 0), "estimated": bool(t.get("estimated")), "basis": t.get("fee_basis") or ""},
        "why": t["why"], "about_task": [], "you_need": [], "client": {"name": t.get("client") or ""},
        "job": t.get("service") or "", "words": [], "steps": [], "done_looks_like": "", "links": [],
        "email": None, "ask": "Surveyor", "person": t.get("person") or "", "detail": t.get("detail") or "",
    }
    if brief: out.update({k: v for k, v in brief.items() if k not in ("id", "kind", "job_ref", "score")})
    text = json.dumps(out, ensure_ascii=False, default=str)
    if len(text) > TASK_JSON_MAX:         # far longer than any brief should be: keep the card, drop the steps
        out["steps"] = ["[check] The written steps were too long to save. Ask the system admin."]
        text = json.dumps(out, ensure_ascii=False, default=str)
    return text


def team_today(today, cfg_dir):
    key = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"][today.weekday()]
    with open(Path(cfg_dir) / "staff.csv", encoding="utf-8") as f:
        rows = [(r["name"], float(r.get(key) or 0), (r.get("role") or "").strip()) for r in csv.DictReader(f)]
    return [{"name": n, "hours": h, "role": role} for n, h, role in rows if h > 0]


# ---------------------------------------------------------------- the morning run
def on_board(existing):
    """-> the task ids on the board the List shows now (the last one written), or None if none was ever written."""
    day = (existing or {}).get(META, {}).get("BoardDate")
    if not day: return None
    return {tid for tid, f in existing.items() if tid != META and f.get("BoardDate") == day}


def dedupe(tasks):
    """One task per id (the List has one item per id): the best-scored one is kept, in the original order."""
    best = {}
    for t in tasks:
        if t["id"] not in best or t["score"] > best[t["id"]]["score"]: best[t["id"]] = t
    keep = {id(t) for t in best.values()}
    return [t for t in tasks if id(t) in keep]


def publish(lst, tasks, today, team, briefs=None, force=False, log=print, brief_fn=None):
    """Write today's board to the List. -> the board (list of tasks), or None if nothing was written: today's
    board is already there, or no one is in today (the last board stays up).
    brief_fn(board) -> {task id: brief} (register/briefs.write_briefs) is called once the board is picked, so a run
    that writes nothing makes no Claude calls. If it fails, the board goes up without briefs."""
    tasks = dedupe(tasks)
    existing = lst.read()
    if not force and existing.get(META, {}).get("BoardDate") == today.isoformat():
        log(f"Job board: today's board is already up ({today}); left as it is"); return None
    hours = sum(p["hours"] for p in team)
    if today.weekday() >= 5:                     # never on Saturday or Sunday mornings (Maxwell, 7 Dec 2026), even with --force
        log(f"Job board: weekend ({today}); no board built, Friday's stays up"); return None
    if hours <= 0:
        log(f"Job board: no one in today ({today}); keeping the last board"); return None
    board, changes = pick(tasks, existing, today, hours)
    if any(m.get("role") for m in team):          # one person per card, no one past their hours
        states = {t["id"]: state_of(existing.get(t["id"], {})) for t in tasks}
        mark = lambda t: dict(t, claimed_by=states[t["id"]]["claimed_by"]) if states[t["id"]]["claimed_by"] else t
        cands = carry_over(tasks, existing, today)[0]
        more = sorted(cands, key=lambda t: -t.get("cod", 0))   # bigger tasks first, so the hours fill before the card cap
        board, spare = assign([mark(t) for t in board], team, more)
        log("Job board: hours given " + ", ".join(f"{m['name']} {m['hours'] - spare[m['name']]:.1f} of {m['hours']:g}" for m in team))
    if brief_fn:
        try:
            briefs = brief_fn(board) or {}
        except Exception as e:                # noqa: BLE001 - the board matters more than its briefs
            log(f"Job board: briefs not written ({str(e)[:200]}); the board goes up without them")
            briefs = {}
    briefs = briefs or {}
    for tid, fields in changes.items():
        lst.write(existing, tid, fields)
    for rank, t in enumerate(board, 1):
        lst.write(existing, t["id"], {"Title": t["task"][:255], "BoardDate": today.isoformat(), "Rank": rank,
                                      "Task": page_task(t, briefs.get(t["id"]))})
    picked = {t["id"] for t in board}               # a rebuild the same day (--force): take off today's cards not picked now
    for tid in [k for k, f in existing.items() if k != META and k not in picked and f.get("BoardDate") == today.isoformat()]:
        lst.write(existing, tid, {"BoardDate": ""})
    lst.write(existing, META, {"Title": f"Board for {today}", "BoardDate": today.isoformat(), "Rank": 0,
                               "Task": json.dumps({"built_at": now_iso(), "team": team})})
    log(f"Job board: {len(board)} tasks, {sum(float(t['effort']) for t in board):.1f} of {hours:g} team hours; "
        f"{len(changes)} done-but-still-open brought back")
    return board


def timeline_rows(existing, since):
    """Done ticks and notes made on the board since `since` (an ISO time), for the master's Timeline:
    -> [(job ref, date, event)]. The next morning's run hands these to the Registrar."""
    out = []
    for tid, f in existing.items():
        if tid == META: continue
        job, st = tid.split("|")[0], state_of(f)
        if st["done"] and str(st["done"].get("at", "")) > since:
            out.append((job, st["done"]["at"][:10], f"Board: done by {st['done'].get('by')}: {st['done'].get('what') or ''}".strip()))
        for n in st["notes"]:
            if str(n.get("at", "")) > since and n.get("by") != "Board":
                out.append((job, n["at"][:10], f"Note by {n.get('by')}: {n.get('text', '')}"))
    return sorted(out, key=lambda r: (r[1], r[0]))


# ---------------------------------------------------------------- every job, for the page's "All jobs"
# Each job gets one item: TaskId "_job|<ref>", BoardDate "_job", Task = the job's card as JSON (what the job's
# "00 Job card" PDF shows). The table needs every job at once, so short rows go in a few index items as well:
# TaskId "_jobs|<n>", BoardDate "_jobs", Task = a JSON list of short rows (each list under TASK_JSON_MAX).
# None of these items is a task: they never get a BoardDate that is a day, so the board never picks them.
JOB = "_job|"
JOBS = "_jobs|"


def _chunks(rows, limit=TASK_JSON_MAX):
    out, cur, size = [], [], 2
    for r in rows:
        s = json.dumps(r, ensure_ascii=False, separators=(",", ":"))
        if cur and size + len(s) + 1 > limit:
            out.append(cur); cur, size = [], 2
        cur.append(r); size += len(s) + 1
    if cur or not out: out.append(cur)
    return out


def _fit_card(card, limit=TASK_JSON_MAX):
    """-> the card as JSON under the column's limit: the longest text fields are cut first."""
    s = json.dumps(card, ensure_ascii=False, separators=(",", ":"))
    card = dict(card)
    while len(s) > limit:
        k = max((k for k, v in card.items() if isinstance(v, str)), key=lambda k: len(card[k]), default=None)
        if not k or len(card[k]) < 200: break
        card[k] = card[k][: len(card[k]) * 2 // 3].rsplit("\n", 1)[0] + "\n…"
        s = json.dumps(card, ensure_ascii=False, separators=(",", ":"))
    return s


def publish_jobs(lst, cards, rows, existing=None, log=print):
    """Write every job's card and the table's short rows. Only items whose text changed are written.
    cards = {ref: card dict}; rows = [short row dicts]. -> number of items written."""
    existing = lst.read() if existing is None else existing
    n = 0
    for ref, card in cards.items():
        tid, text = JOB + ref, _fit_card(card)
        if existing.get(tid, {}).get("Task") == text: continue
        lst.write(existing, tid, {"Title": f"Job {ref}"[:255], "BoardDate": "_job", "Task": text}); n += 1
    parts = _chunks(rows)
    for i, part in enumerate(parts):
        tid, text = f"{JOBS}{i}", json.dumps(part, ensure_ascii=False, separators=(",", ":"))
        if existing.get(tid, {}).get("Task") == text and existing[tid].get("BoardDate") == "_jobs": continue
        lst.write(existing, tid, {"Title": f"Jobs list part {i + 1}", "BoardDate": "_jobs", "Rank": i, "Task": text}); n += 1
    for tid in [k for k, f in existing.items() if k.startswith(JOBS) and f.get("BoardDate") == "_jobs"]:
        if int(tid[len(JOBS):] or 0) >= len(parts):          # fewer parts than last time: the spare ones leave the list
            lst.write(existing, tid, {"BoardDate": "", "Task": "[]"}); n += 1
    log(f"Job board: all jobs, {len(cards)} cards and {len(rows)} rows in {len(parts)} parts; {n} items written")
    return n

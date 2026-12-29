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
- Nobody is ever given work: people claim it (Maxwell, 29 Dec 2026). A claim made on a job ("claim" in its "_state|<ref>"
  item) lasts until the job is completed. At the step it was made on it beats the card's claim, and so does a released one
  (name ""); at a later step it goes on the job's first task, unless someone has claimed that card themselves.
  It is put on the card as well, on the new card when the step gets a new id.
- A card put off with Not today goes to the page with today's date, as it was and with no new brief: the page hides it
  and its job until the date.
- The order comes from shared/plan.py: fixed deadlines, promised dates, replies owed, then fee. The team's time only decides
  how many cards go up; no name goes on one. (A team with no roles in staff.csv falls back to shared/priority.pick_board.)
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

from shared import plan as PLAN
from shared import priority as P

G = "https://graph.microsoft.com/v1.0"
META = "_board"
STATE_ITEM = "_state|"            # one per job staff have changed: written by the desk Worker only
TODO_ITEM = "_todo|"              # a task someone added on the page (never a private one: those are not in the List)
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


class Changed(Exception):
    """Someone else saved the item since it was read (see JobBoardList.write's etag)."""


class JobBoardList:
    """The "Job board" List through Microsoft Graph. token_fn returns an app token (the daily run's sign-in)."""

    def __init__(self, token_fn, site_id, list_id, session=None, sleep=time.sleep):
        self.token_fn, self.site, self.list = token_fn, site_id, list_id
        if session is None:
            import requests
            session = requests.Session()
        self.http, self.sleep, self.last_read = session, sleep, None

    def _send(self, method, url, extra=None, **kw):
        """One Graph request, asked again (up to TRIES in all) when Graph is busy or a gateway timed out."""
        for attempt in range(1, TRIES + 1):
            r = getattr(self.http, method)(url, headers=self._h(extra), timeout=60, **kw)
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

    def job_states(self):
        """-> {job ref: what staff changed on the job's page}: stage, deadline, owner, hours, completed... (the Worker keeps
        it in the "_state|<ref>" item's Notes; desk/public/job-state.js says what each field is)."""
        out = {}
        for tid, f in self.read().items():
            if tid.startswith(STATE_ITEM):
                st = _json(f.get("Notes"), None)
                if isinstance(st, dict): out[tid[len(STATE_ITEM):]] = st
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

    def write(self, existing, task_id, fields, etag=None):
        """Create the item, or update the fields given (others, such as claims, are left as they are).
        `existing` is kept up to date, so a second write for the same task id updates instead of creating.
        `etag`: update only if the item is still that version, else raise Changed."""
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
        r = self._send("patch", f"{self._items()}/{existing[task_id]['item']}/fields", json=fields,
                       extra={"If-Match": etag} if etag else None)
        if etag and r.status_code == 412: raise Changed()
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
    if tid.startswith(STATE_ITEM):               # stage, deadline, owner... changes, in words
        st = _json(raw, {})
        return [(tid[len(STATE_ITEM):], n) for n in (st.get("log") or [] if isinstance(st, dict) else []) if real(n)]
    if tid.startswith(TODO_ITEM):
        td = _json(raw, {})
        done = td.get("done") if isinstance(td, dict) else None
        if not (isinstance(done, dict) and td.get("job")): return []
        return [(td["job"], {"by": done.get("by") or "staff", "at": done.get("at") or "", "text": f"Done: {td.get('title') or 'a task'}"})]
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


# ticks the page makes itself: the run gives these tasks again only when they are due back, or the job was reopened
_PAGE_DONE = ("Done from My day", "Job completed")


def _same_step(a, b):
    """The same step's title, whether or not it was cut ("…") or still began "surveyor: "."""
    a, b = (re.sub(r"^(surveyor|admin):\s+", "", str(x or "").strip().lower()).rstrip("…").strip() for x in (a, b))
    return bool(a and b) and (a.startswith(b) or b.startswith(a))


def job_claims(tasks, existing, today):
    """Claims made on jobs -> {task id: (name, or "" when released; True when the step has a new id since)}.
    First for the step it was made on: the same id, or the job's next step with the same title. When that step is behind it,
    the job is still theirs: the claim goes on the job's first task, the one job_plans makes its step (desk/public/day.js heldBy)."""
    out, later = {}, {}
    for t in tasks:
        c = (_json((existing or {}).get(f"{STATE_ITEM}{t['job']}", {}).get("Notes"), {}) or {}).get("claim")
        if not c: continue
        old = str(c.get("task") or "")
        moved = old != t["id"]
        if moved and not (old.endswith("|next-step") and t["id"].endswith("|next-step") and old not in {x["id"] for x in tasks}
                          and _same_step(c.get("step"), t["task"])):
            if c.get("name"): later.setdefault(t["job"], (str(c["name"]), []))[1].append(t)
            continue
        out[t["id"]] = (str(c.get("name") or ""), moved)
    matched = {t["job"] for t in tasks if t["id"] in out}
    for job, (name, ts) in later.items():
        first = min(ts, key=lambda t: PLAN.first_key(t, today))
        if job not in matched and not (existing.get(first["id"]) or {}).get("ClaimedBy"): out[first["id"]] = (name, False)
    return out


def claimed_ids(tasks, existing, today):
    """The steps someone has claimed on their job's page (register/tasks.job_plans keeps each as its job's step)."""
    return {tid for tid, (name, _) in job_claims(tasks, existing, today).items() if name}


def carry_over(tasks, existing, today):
    """Split today's open tasks by what people did on the board.
    -> (candidates, pinned, claimed, changes): candidates, pinned and claimed (claimed, not pinned) are the tasks
       that may go on today's board; changes = {TaskId: fields} to write back (done more than 7 days ago but still
       open, or a done mark that cannot be read).
    A task with no row of its own takes the state of one old-format row for the same job and kind, once (the first
    such task), or of the job's next step when only its kind changed. That state is moved: written to the new id, and the old row cleared with a note, so it carries nothing
    on the next run."""
    cands, pinned, claimed, changes = [], [], [], {}
    claims, up = job_claims(tasks, existing, today), existing.get(META, {}).get("BoardDate")
    now_ids = {t["id"] for t in tasks}
    old = {}                                       # "job|kind" -> old-format rows with state, not yet moved
    for tid, f in existing.items():
        pre = legacy_id(tid)
        if pre and tid not in now_ids and _has_state(f): old.setdefault(pre, []).append(tid)
    for t in tasks:
        tid, src = t["id"], t["id"]
        if tid not in existing and old.get(f"{t['job']}|{t['kind']}"):
            src = old[f"{t['job']}|{t['kind']}"].pop(0)
        elif tid not in existing and tid.endswith("|next-step"):
            src = next((k for k, f in existing.items() if k.startswith(f"{t['job']}|") and k.endswith("|next-step")
                        and k not in now_ids and k not in changes and _has_state(f) and _same_step(f.get("Title"), t["task"])), tid)
        if src != tid:
            f = existing[src]
            changes[tid] = {k: f[k] for k in ("Done", "SnoozedUntil", "ClaimedBy", "Pinned", "Notes") if f.get(k) not in (None, "")}
            moved = {"by": "Board", "at": now_iso(), "text": f"State moved to {tid}"}
            changes[src] = {"Done": "", "SnoozedUntil": None, "ClaimedBy": None, "Pinned": False,
                            "Notes": json.dumps(state_of(f)["notes"] + [moved], ensure_ascii=False)}
        st = state_of(existing.get(src, {}))
        claimer = st["claimed_by"]
        name, moved = claims.get(tid, (None, False))
        on_now = bool(up) and existing.get(tid, {}).get("BoardDate") == up
        if name is not None and not (moved and on_now):             # moved by an earlier run: the new card's claim is what counts
            # kept on the card too: the job holds one claim only, and this card may outlast its turn as the job's step
            if moved or ((tid in existing or tid in changes) and (claimer or "") != name): changes.setdefault(tid, {})["ClaimedBy"] = name
            claimer = name
        done = st["done"]
        if done and (t.get("due_back") or (isinstance(done, dict) and done.get("what") in _PAGE_DONE)):
            changes.setdefault(tid, {})["Done"] = ""
        elif done:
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
        if claimer: t = dict(t, claimer=claimer)
        (pinned if st["pinned"] else claimed if claimer else cands).append(t)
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


# ---------------------------------------------------------------- which cards go up, and in what order
def plan_team(tasks, existing, today, team, max_cards=MAX_CARDS):
    """The day's board by priority and time (shared/plan.py; Luke, 28 Dec 2026). Pinned tasks go first.
    The team's time decides how much goes up. It is never written who a card was counted against: people claim their own.
    -> (board, changes, hours used per person)."""
    cands, pinned, claimed, changes = carry_over(tasks, existing, today)
    pins, items = {t["id"] for t in pinned}, []
    for t in pinned + claimed + cands:
        by = str(t.get("claimer") or "").split(" ")[0]
        items.append(dict(t, hours=t["effort"], role=t.get("person") or "", replying=t["kind"] == "respond",
                          picked=t["id"] in pins, claimer=by or None))
    out, used = PLAN.share_out(items, team, today, max_cards)
    return [t for t, _ in out], changes, used


# ---------------------------------------------------------------- what the page shows
def page_task(t, brief=None):
    """A task from register/tasks.py in the page's shape (desk/public/demo-board.json). The brief (from
    register/briefs.py, when built) adds about_task, you_need, steps, words and the rest."""
    v = t.get("value") or t.get("fee") or 0
    out = {
        "id": t["id"], "kind": PAGE_KIND.get(t["kind"], t["kind"]), "title": t["task"], "job_ref": t["job"],
        "score": round(t["score"]), "effort_h": float(t["effort"]),
        "fixed": t.get("date_kind") == "fixed", "due": t["due"].isoformat() if isinstance(t.get("due"), dt.date) else t.get("due"),
        "value": {"amount": round(v or 0), "estimated": bool(t.get("estimated")), "basis": t.get("fee_basis") or ""},
        "why": t["why"], "about_task": [], "you_need": [], "client": {"name": t.get("client") or ""},
        "job": t.get("service") or "", "words": [], "steps": [], "done_looks_like": "", "links": [],
        "email": None, "ask": "Surveyor", "person": t.get("person") or "", "detail": t.get("detail") or "",
    }
    if brief: out.update({k: v for k, v in brief.items() if k not in ("id", "kind", "job_ref", "score")})
    text = json.dumps(out, ensure_ascii=False, default=str)
    if len(text) > TASK_JSON_MAX:         # far longer than any brief should be: keep the card, drop the steps
        out["steps"] = ["[check] The written steps were too long to save. Ask Maxwell."]
        text = json.dumps(out, ensure_ascii=False, default=str)
    return text


def team_today(today, cfg_dir):
    key = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"][today.weekday()]
    with open(Path(cfg_dir) / "staff.csv", encoding="utf-8") as f:
        rows = [(r["name"], float(r.get(key) or 0), (r.get("role") or "").strip()) for r in csv.DictReader(f)]
    return [{"name": n, "hours": h, "role": role} for n, h, role in rows if h > 0]


# ---------------------------------------------------------------- the morning run
def _put_off(f, day):
    """"Not today" was pressed on this card and its date is still to come."""
    st = state_of(f)
    until = _day(st["snoozed_until"]) if st["snoozed_until"] else None
    return bool(until and day and until > day and not st["done"])


def on_board(existing):
    """-> the task ids on the board the List shows now (the last one written, put-off cards left out), or None if none
    was ever written."""
    day = (existing or {}).get(META, {}).get("BoardDate")
    if not day: return None
    return {tid for tid, f in existing.items() if tid != META and f.get("BoardDate") == day and not _put_off(f, _day(day))}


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
    if any(m.get("role") for m in team):
        board, changes, used = plan_team(tasks, existing, today, team)
        log("Job board: hours given " + ", ".join(f"{m['name']} {used[m['name']]:.1f} of {m['hours']:g}" for m in team))
    else:                                        # a team with no roles: one pool of hours
        board, changes = pick(tasks, existing, today, hours)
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
    # put-off cards go to the page too, as they were: it hides them, and their job, until the date, and can bring them back
    off = [t for t in tasks if _put_off(existing.get(t["id"], {}), today)]
    for rank, t in enumerate(off, len(board) + 1):
        lst.write(existing, t["id"], {"Title": t["task"][:255], "BoardDate": today.isoformat(), "Rank": rank,
                                      "Task": existing[t["id"]].get("Task") or page_task(t)})
    picked = {t["id"] for t in board + off}         # a rebuild the same day (--force): take off today's cards not picked now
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

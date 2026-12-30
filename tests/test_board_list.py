"""Job board List checks against a fake SharePoint List: carry-over of claims, notes, pins and snoozes, the 7-day
done rule, one board a day, and the Timeline rows. No network, made-up tasks.
Run from the emailsync folder: python tests/test_board_list.py"""
import json, sys, json, datetime as dt
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from shared import board_list as BL

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

class Resp:
    def __init__(self, body, code=200, headers=None): self._b, self.status_code, self.headers = body, code, headers or {}
    def json(self): return self._b
    def raise_for_status(self):
        if self.status_code >= 400: raise RuntimeError(self.status_code)

class FakeList:
    """Just enough of Graph's list items API: paged read, create, update fields."""
    def __init__(self): self.items, self.next, self.calls = {}, 1, []
    def get(self, url, headers=None, params=None, timeout=None):
        self.calls.append(("GET", url))
        vals = [{"id": i, "eTag": f'"{i},1"', "fields": dict(f)} for i, f in self.items.items()]
        if url.endswith("/items"):           # first page: one item, then a nextLink to the rest
            return Resp({"value": vals[:1], "@odata.nextLink": "NEXT"} if len(vals) > 1 else {"value": vals})
        return Resp({"value": vals[1:]})
    def post(self, url, headers=None, json=None, timeout=None):
        self.calls.append(("POST", url))
        if any(f.get("TaskId") == json["fields"]["TaskId"] for f in self.items.values()):
            return Resp({"error": "unique"}, 409)       # TaskId is a unique column, as in the real List
        i = str(self.next); self.next += 1
        self.items[i] = dict(json["fields"]); return Resp({"id": i})
    def patch(self, url, headers=None, json=None, timeout=None):
        self.calls.append(("PATCH", url)); i = url.split("/items/")[1].split("/")[0]
        self.items[i].update(json); return Resp(json)
    def by_task(self): return {f["TaskId"]: f for f in self.items.values()}

def task(i, score, effort=0.25, kind="respond"):
    return {"id": f"C9{i:02d}-1|{kind}|court", "job": f"C9{i:02d}-1", "task": f"Reply to the client on C9{i:02d}-1", "kind": kind,
            "score": score, "effort": effort, "why": "waiting", "value": 1200, "estimated": True, "fee_basis": "median job",
            "client": "Test Farm", "service": "Valuation", "due": dt.date(2027, 1, 20) if i == 1 else None}

today = dt.date(2027, 1, 11)
team = [{"name": "Ann", "hours": 2.0}]
tasks = [task(i, 1000 - i) for i in range(1, 13)]           # 12 x 0.25 h = 3 h, more than the 2 h the team has
fake = FakeList(); lst = BL.JobBoardList(lambda: "tok", "S", "L", fake)
board = BL.publish(lst, tasks, today, team, log=lambda s: None)
items = fake.by_task()
check("board fills to the team's hours", len(board) == 8 and sum(t["effort"] for t in board) == 2.0)
check("header written last, with the team", list(fake.items.values())[-1]["TaskId"] == BL.META
      and json.loads(items[BL.META]["Task"])["team"] == team and items[BL.META]["BoardDate"] == "2027-01-11")
page = json.loads(items[tasks[0]["id"]]["Task"])
check("page shape: kind tag, value with its basis, due date", page["kind"] == "reply" and page["value"] == {"amount": 1200, "estimated": True, "basis": "median job"}
      and page["due"] == "2027-01-20" and page["steps"] == [] and items[tasks[0]["id"]]["Rank"] == 1)
pg = json.loads(BL.page_task(dict(tasks[0], person="Ann", detail="Open the portal and check it shows everything we sent")))
check("page carries the suggested person and the card's whole line; why unchanged", pg["person"] == "Ann"
      and pg["detail"].startswith("Open the portal") and pg["why"] == tasks[0]["why"] and page["person"] == "" and page["detail"] == "")
check("only the run's own columns are written", not any(k in f for f in fake.items.values() for k in BL.STATE))

n = len(fake.calls)
check("one board a day: a second run writes nothing", BL.publish(lst, tasks, today, team, log=lambda s: None) is None
      and all(c[0] == "GET" for c in fake.calls[n:]))

# people use the page during the day (the Worker writes these columns)
def set_state(tid, **f):
    fake.items[next(i for i, x in fake.items.items() if x["TaskId"] == tid)].update(f)
t = [x["id"] for x in tasks]
set_state(t[0], Done=json.dumps({"by": "Ann", "at": "2027-01-11T10:00:00Z", "what": "rang them"}))
set_state(t[1], SnoozedUntil="2027-01-13")
set_state(t[2], ClaimedBy="Ann", Notes=json.dumps([{"by": "Ann", "at": "2027-01-11T09:30:00Z", "text": "left a message"}]))
fake.items[str(fake.next)] = {"TaskId": tasks[11]["id"], "Pinned": True}; fake.next += 1   # a pinned task from an older board

tomorrow = dt.date(2027, 1, 12)
board2 = BL.publish(lst, tasks, tomorrow, team, log=lambda s: None)
ids2 = [x["id"] for x in board2]
items = fake.by_task()
check("done today: off tomorrow's board", t[0] not in ids2)
check("snoozed: off the board until its date", t[1] not in ids2)
check("pinned goes first, even with a low score", ids2[0] == tasks[11]["id"] and items[tasks[11]["id"]]["Rank"] == 1)
check("claims and notes carry over to the next day", t[2] in ids2 and items[t[2]]["ClaimedBy"] == "Ann" and "left a message" in items[t[2]]["Notes"])
check("tasks not picked keep their old board date", items[t[0]]["BoardDate"] == "2027-01-11" and items[t[2]]["BoardDate"] == "2027-01-12")
check("a put-off card goes with the new board, so the page can hide its job until the date", items[t[1]]["BoardDate"] == "2027-01-12")

later = dt.date(2027, 1, 19)
board3 = BL.publish(lst, tasks, later, team, log=lambda s: None)
items = fake.by_task()
notes = json.loads(items[t[0]]["Notes"])
check("done 8 days ago but still open: back, with a note to check", t[0] in [x["id"] for x in board3] and items[t[0]]["Done"] == ""
      and "Marked done on 2027-01-11 by Ann, but the master still shows it open: check." == notes[-1]["text"])
check("snooze over: back on the board", t[1] in [x["id"] for x in board3])

rows = BL.timeline_rows(fake.by_task(), "2027-01-11T00:00:00Z")
check("done ticks and notes go to the Timeline; the board's own notes do not",
      ("C901-1", "2027-01-11", "Board: done by Ann: rang them") not in rows      # cleared on the 19th, so no longer done
      and ("C903-1", "2027-01-11", "Note by Ann: left a message") in rows and not any("Marked done" in r[2] for r in rows))
check("team from the staff list: only people in that day", [p["name"] for p in BL.team_today(dt.date(2026, 12, 10), HERE / "config")] == ["Jessica", "Luke", "Josh"])
big = dict(tasks[0])
check("an over-long brief keeps the card", len(BL.page_task(big, {"steps": ["x" * 70000]})) < BL.TASK_JSON_MAX)

# --- Graph busy: asked again, waiting as Retry-After says
class Flaky(FakeList):
    '''Answers 429 to the first read and 503 to the first create. One create goes through but its answer is lost
    (504), so the retried create meets the unique TaskId (409) and must find the item and update it.'''
    def __init__(self, lose):
        super().__init__(); self.gets, self.posts, self.lose = 0, 0, lose
    def get(self, url, **kw):
        self.gets += 1
        if self.gets == 1: self.calls.append(("GET", url)); return Resp({}, 429, {"Retry-After": "3"})
        return super().get(url, **kw)
    def post(self, url, **kw):
        self.posts += 1
        if self.posts == 1: self.calls.append(("POST", url)); return Resp({}, 503)
        r = super().post(url, **kw)
        if r.status_code == 200 and kw["json"]["fields"]["TaskId"] == self.lose: self.lose = None; return Resp({}, 504)
        return r
waits = []
fl = Flaky(tasks[1]["id"]); lst2 = BL.JobBoardList(lambda: "tok", "S", "L", fl, sleep=waits.append)
b = BL.publish(lst2, tasks[:2], today, team, log=lambda s: None)
by = fl.by_task()
check("Graph 429: waits as Retry-After says, then reads", waits[0] == 3.0)
check("Graph 503 on a create: asked again after a short wait, item made once", 0 < waits[1] <= 60 and
      sum(1 for f in fl.items.values() if f["TaskId"] == tasks[0]["id"]) == 1 and by[tasks[0]["id"]]["Rank"] == 1)
check("a create that went through before a gateway timeout is found and updated, not doubled (409)",
      sum(1 for f in fl.items.values() if f["TaskId"] == tasks[1]["id"]) == 1 and by[tasks[1]["id"]]["Rank"] == 2
      and by[BL.META]["BoardDate"] == "2027-01-11")
class Down(FakeList):
    def get(self, url, **kw): self.calls.append(("GET", url)); return Resp({}, 503)
dn, w2 = Down(), []
try: BL.JobBoardList(lambda: "tok", "S", "L", dn, sleep=w2.append).read(); gave_up = False
except RuntimeError: gave_up = True
check("Graph down: 5 tries in all, then the step fails", gave_up and len(dn.calls) == BL.TRIES and len(w2) == BL.TRIES - 1)

# --- one item per task id
f3 = FakeList(); lst3 = BL.JobBoardList(lambda: "tok", "S", "L", f3)
dup = dict(tasks[0], score=5.0, task="the same task, lower score")
b = BL.publish(lst3, [dup] + tasks[:3], today, team, log=lambda s: None)
check("a task id twice: one card, the better score, no 409", [t["id"] for t in b].count(tasks[0]["id"]) == 1
      and sum(1 for f in f3.items.values() if f["TaskId"] == tasks[0]["id"]) == 1 and b[0]["score"] == tasks[0]["score"])
ex = {}
lst3.write(ex, "C999-1|admin|next", {"Rank": 1}); lst3.write(ex, "C999-1|admin|next", {"Rank": 2})
check("a second write for a new id updates the item made by the first", [c[0] for c in f3.calls[-2:]] == ["POST", "PATCH"]
      and f3.by_task()["C999-1|admin|next"]["Rank"] == 2)

# --- weekends, pins and claims
f4 = FakeList(); lst4 = BL.JobBoardList(lambda: "tok", "S", "L", f4)
fri, sat = dt.date(2027, 1, 15), dt.date(2027, 1, 16)
BL.publish(lst4, tasks, fri, team, log=lambda s: None)
n4, said = len(f4.calls), []
check("no one in today: nothing written, Friday's board stays up",
      BL.publish(lst4, tasks, dt.date(2027, 1, 18), [], log=said.append) is None   # a weekday with no one in and all(c[0] == "GET" for c in f4.calls[n4:])
      and f4.by_task()[BL.META]["BoardDate"] == "2027-01-15" and "no one in today" in said[-1])
check("the board the List shows now (for the All tasks copy)", BL.on_board(lst4.last_read) == {t["id"] for t in tasks[:8]}
      and BL.on_board({}) is None)
big_pins = [dict(task(20 + i, 10 + i, effort=1.0), id=f"C92{i}-1|build|next") for i in range(3)]   # 3 h of pins, 2 h in
ex5 = {t["id"]: {"Pinned": True} for t in big_pins}
b5, _ = BL.pick(big_pins + tasks, ex5, today, 2.0)
check("pins count their hours and stop at the team's hours, best first", [t["id"] for t in b5] == [big_pins[2]["id"], big_pins[1]["id"]])
huge = dict(task(30, 50, effort=4.0), id="C930-1|build|next")
b6, _ = BL.pick([huge, big_pins[0]] + tasks, {huge["id"]: {"Pinned": True}, big_pins[0]["id"]: {"Pinned": True}}, today, 2.0)
check("pins alone over the hours: at least the top pin goes on", [t["id"] for t in b6] == [huge["id"]])
ex7 = {tasks[11]["id"]: {"ClaimedBy": "Ann"}, tasks[10]["id"]: {"ClaimedBy": "Ben", "Done": json.dumps({"by": "Ben", "at": "2027-01-10T09:00:00Z"})},
       tasks[9]["id"]: {"ClaimedBy": "Ann", "SnoozedUntil": "2027-01-20"}, big_pins[0]["id"]: {"Pinned": True}}
b7, _ = BL.pick([big_pins[0]] + tasks, ex7, today, 2.0)
ids7 = [t["id"] for t in b7]
check("a claimed open task carries over after the pins, even with a low score", ids7[:2] == [big_pins[0]["id"], tasks[11]["id"]])
check("claimed but done or snoozed: off the board", tasks[10]["id"] not in ids7 and tasks[9]["id"] not in ids7)
check("pins and claims count in the hours", abs(sum(t["effort"] for t in b7) - 2.0) < 1e-6 and len(b7) == 5)

# --- a done mark that can't be read never stops the board
f8 = FakeList(); lst8 = BL.JobBoardList(lambda: "tok", "S", "L", f8)
for i, d in enumerate(['"yes"', "not json", json.dumps({"by": "Ann", "at": "someday"}), json.dumps([1, 2])]):
    f8.items[str(f8.next)] = {"TaskId": tasks[i]["id"], "Done": d, "Notes": json.dumps({"not": "a list"})}; f8.next += 1
b8 = BL.publish(lst8, tasks, today, team, log=lambda s: None)
by8 = f8.by_task()
check("a done mark that isn't a dict, or has a bad date: cleared with a check note, board still built",
      b8 is not None and all(by8[tasks[i]["id"]]["Done"] == "" and "check" in json.loads(by8[tasks[i]["id"]]["Notes"])[-1]["text"]
                             for i in (0, 2, 3)) and tasks[0]["id"] in [t["id"] for t in b8])
check("unreadable JSON in Done counts as not done",
      by8[tasks[1]["id"]]["Done"] == "not json" and tasks[1]["id"] in [t["id"] for t in b8])

# --- briefs: written once the board is picked, never on a run that writes nothing, never at the board's cost
f9 = FakeList(); lst9 = BL.JobBoardList(lambda: "tok", "S", "L", f9); seen9 = []
def briefs9(board):
    seen9.append([t["id"] for t in board]); return {board[0]["id"]: {"steps": ["Open the job folder"], "id": "ignored"}}
b9 = BL.publish(lst9, tasks, today, team, log=lambda s: None, brief_fn=briefs9)
check("brief_fn called once, with the picked board; its brief is on the card",
      seen9 == [[t["id"] for t in b9]] and json.loads(f9.by_task()[b9[0]["id"]]["Task"])["steps"] == ["Open the job folder"]
      and json.loads(f9.by_task()[b9[0]["id"]]["Task"])["id"] == b9[0]["id"])
check("second run the same day: no briefs written", BL.publish(lst9, tasks, today, team, log=lambda s: None, brief_fn=briefs9) is None
      and len(seen9) == 1)
check("no one in today: no briefs written", BL.publish(lst9, tasks, dt.date(2027, 1, 16), [], log=lambda s: None, brief_fn=briefs9) is None
      and len(seen9) == 1)
def broken(board): raise RuntimeError("Claude not signed in")
f10 = FakeList(); said10 = []
b10 = BL.publish(BL.JobBoardList(lambda: "tok", "S", "L", f10), tasks, today, team, log=said10.append, brief_fn=broken)
check("brief writer fails: the board still goes up, without briefs", b10 and f10.by_task()[BL.META]["BoardDate"] == "2027-01-11"
      and json.loads(f10.by_task()[b10[0]["id"]]["Task"])["steps"] == [] and any("briefs not written" in s for s in said10))

fake_r = FakeList(); lst_r = BL.JobBoardList(lambda: "tok", "S", "L", fake_r)
BL.publish(lst_r, tasks, today, [{"name": "Ann", "hours": 3.0}], log=lambda s: None)
smaller = BL.publish(lst_r, tasks, today, [{"name": "Ann", "hours": 1.0}], force=True, log=lambda s: None)
on_page = [k for k, f in fake_r.by_task().items() if k != BL.META and f.get("BoardDate") == today.isoformat()]
check("a same-day rebuild with fewer hours takes the extra cards off", sorted(on_page) == sorted(t["id"] for t in smaller) and len(on_page) == 4)

sat = dt.date(2027, 1, 16); n_sat = len(fake_r.calls)
check("no board on a Saturday, even forced and with hours", BL.publish(lst_r, tasks, sat, [{"name": "Ann", "hours": 7.5}], force=True, log=lambda s: None) is None
      and all(c[0] == "GET" for c in fake_r.calls[n_sat:]))

# who does each card, by priority and time (shared/plan.py; Luke, 28 Dec 2026)
_team = [{"name": "Jessica", "hours": 1.0, "role": "admin"}, {"name": "Luke", "hours": 3.0, "role": "surveying"},
         {"name": "Josh", "hours": 1.0, "role": "surveying"}]
_mk = lambda i, kind, eff, **kw: dict({"id": f"A{i}", "job": f"C{i}-1", "kind": kind, "effort": eff, "score": 100 - i, "value": 1000 - i,
                                       "person": "Admin" if kind in ("admin", "chase", "bill", "check") else "Surveyor"}, **kw)
_day = dt.date(2027, 1, 11)
_b, _, _used = BL.plan_team([_mk(1, "admin", 0.5), _mk(2, "chase", 0.25), _mk(3, "bill", 0.5), _mk(4, "respond", 0.25, owner="Josh", waited=4),
                             _mk(5, "review", 0.5, owner="Luke"), _mk(6, "review", 0.25, owner="Someone Away")], {}, _day, _team)
_ids = [t["id"] for t in _b]
check("plan: a reply comes before fee work", _b[0]["id"] == "A4")
check("plan: nobody is given a card: no name goes on one", not any(t.get("claimer") or "planned_for" in t or "planned_for" in BL.page_task(dict(t, task="x", why="x")) for t in _b))
check("plan: the team's time decides what goes up; surveying work whose owner is away waits", {"A1", "A2", "A3", "A4", "A5"} == set(_ids))
check("plan: the label stays the role, whoever's time it uses", {t["id"]: t["person"] for t in _b}["A3"] == "Admin")
_fx = _mk(7, "build", 2.0, owner="Someone Away", date=dt.date(2027, 1, 13), date_kind="fixed", value=1)
_b, _, _ = BL.plan_team([_mk(1, "review", 0.25), _fx], {}, _day, _team)
check("plan: a fixed deadline is first whatever its fee, and goes up when the owner is away", _b[0]["id"] == "A7" and not _b[0].get("claimer"))
_b, _, _ = BL.plan_team([_mk(9, "admin", 0.25), _mk(8, "admin", 0.25)], {"A9": {"ClaimedBy": "Josh"}}, _day, _team)
check("plan: a claimed card is its claimer's", {t["id"]: t["claimer"] for t in _b} == {"A9": "Josh", "A8": None})
_b, _, _used = BL.plan_team([_mk(20 + i, "chase", 0.25) for i in range(40)], {}, _day, _team)
check("plan: no more goes up than 85% of the team's time", all(_used[m["name"]] <= m["hours"] * 0.85 + 1e-6 for m in _team) and _used["Luke"] > 2)
fs = FakeList(); fs.items = {"1": {"TaskId": "_state|C901-1", "Notes": json.dumps({"stage": {"value": "Submitted"}, "log": [
    {"by": "Ann", "at": "2027-01-11T09:00:00Z", "text": "Stage set to Submitted"}]})}, "2": {"TaskId": "_state|C902-1", "Notes": "not json"},
    "3": {"TaskId": "_todo|x", "Notes": json.dumps({"title": "Order a sales board", "job": "C901-1", "done": {"by": "Bo", "at": "2027-01-12T09:00:00Z"}})}}
ls = BL.JobBoardList(lambda: "tok", "S", "L", fs)
check("states: what staff changed is read back; an unreadable one is left out", list(ls.job_states()) == ["C901-1"])
check("states: changes and finished tasks reach the job card as notes", [n["text"] for n in ls.job_notes()["C901-1"]] == ["Stage set to Submitted", "Done: Order a sales board"])

# notes staff added on a job's page: read from the job items only (the fake ignores the filter, so others are skipped here)
fn = FakeList(); ln = BL.JobBoardList(lambda: "tok", "S", "L", fn)
fn.items = {"1": {"TaskId": "_job|C901-1", "Notes": json.dumps({"notes": [{"by": "Ann", "at": "2027-01-11T09:00:00Z", "text": "Visit moved"}, {"text": "  "}]})},
            "2": {"TaskId": "_job|C902-1"}, "3": {"TaskId": "_job|C903-1", "Notes": "not json"},
            "4": {"TaskId": "C901-1|respond|court", "Title": "Reply to the client",
                  "Notes": json.dumps([{"by": "Bo", "at": "2027-01-10T09:00:00Z", "text": "Rang them, waiting on plans"},
                                       {"by": "Board", "at": "2027-01-10T10:00:00Z", "text": "Marked done but open: check"}]),
                  "Done": json.dumps({"by": "Bo", "at": "2027-01-12T09:00:00Z"})},
            "5": {"TaskId": "_report|C901-1|class_q", "Notes": json.dumps({"answers": {}})}, "6": {"TaskId": "_board", "Notes": "[]"}}
got = ln.job_notes()
check("job notes: the job's page, its tasks' notes and done ticks, oldest first; never the board's own",
      list(got) == ["C901-1"] and [n["text"] for n in got["C901-1"]] == [
          'On the task "Reply to the client": Rang them, waiting on plans', "Visit moved", "Marked done on the board: Reply to the client"])

# --- ids saved before the id change (job|kind|source) carry their state to the new id, once
TODAYD = dt.date(2027, 1, 11)
nt = lambda tid, kind="chase": {"id": tid, "job": "C900-1", "kind": kind, "score": 5, "effort": 0.25}
old_done = {"1": {"TaskId": "C900-1|chase|card", "Done": json.dumps({"by": "Bo", "at": "2027-01-11T09:00:00Z"})}}
c, p_, cl, ch = BL.carry_over([nt("C900-1|chase|the-council")], {f["TaskId"]: f for f in old_done.values()}, TODAYD)
check("carry over: an old-format done row keeps today's new-id task off the board", c == [])
two = [nt("C900-1|chase|the-council"), nt("C900-1|chase|the-client")]
c, p_, cl, ch = BL.carry_over(two, {"C900-1|chase|card": {"TaskId": "C900-1|chase|card", "Done": json.dumps({"by": "Bo", "at": "2027-01-11T09:00:00Z"})}}, TODAYD)
check("carry over: the old row's state goes to the first matching task only", [t["id"] for t in c] == ["C900-1|chase|the-client"])
c, p_, cl, ch = BL.carry_over([nt("C900-1|build|x", "build")], {"C900-1|chase|card": {"Done": json.dumps({"by": "Bo", "at": "2027-01-11T09:00:00Z"})}}, TODAYD)
check("carry over: a different kind does not take it", len(c) == 1)
c, p_, cl, ch = BL.carry_over([nt("C900-1|chase|court")], {"C900-1|chase|court": {"Done": json.dumps({"by": "Bo", "at": "2027-01-11T09:00:00Z"})}, "C900-1|chase|card": {}}, TODAYD)
check("carry over: a row with the task's own id is used directly", c == [])
check("legacy_id: old ids map to job|kind, new ids and other rows do not",
      BL.legacy_id("C900-1|chase|card") == "C900-1|chase" and BL.legacy_id("C900-1|chase|chaser2") == "C900-1|chase" and BL.legacy_id("C900-1|chase|the-council") is None
      and BL.legacy_id("_job|C900-1") is None)

# --- migrate once: the old row's state moves to the new id, the old row is cleared, nothing leaks on
oldrow = {"TaskId": "C900-1|chase|card", "Done": json.dumps({"by": "Bo", "at": "2027-01-11T09:00:00Z"}), "Pinned": False}
ex_m = {"C900-1|chase|card": oldrow}
c, p_, cl, ch = BL.carry_over([nt("C900-1|chase|the-council")], ex_m, TODAYD)
check("migrate: the new id gets the done mark", "Done" in ch.get("C900-1|chase|the-council", {}))
check("migrate: the old row is cleared with a note", ch["C900-1|chase|card"]["Done"] == "" and ch["C900-1|chase|card"]["SnoozedUntil"] is None
      and "moved to" in ch["C900-1|chase|card"]["Notes"].lower() and ch["C900-1|chase|card"]["Pinned"] is False)
after = {"C900-1|chase|card": dict(oldrow, **ch["C900-1|chase|card"]), "C900-1|chase|the-council": dict(oldrow, **ch["C900-1|chase|the-council"])}
c, p_, cl, ch2 = BL.carry_over([nt("C900-1|chase|the-council"), nt("C900-1|chase|the-client")], after, TODAYD)
check("migrate: next run the new id stays done and an unrelated task of the same kind is free", [t["id"] for t in c] == ["C900-1|chase|the-client"] and not ch2)
check("legacy_id: new-format ids with fixed subjects are not old", all(BL.legacy_id(f"C9-1|{k}|{s_}") is None for k in ("admin", "check")
      for s_ in ("deadline-date", "set-service", "next-step", "fee-account", "inv-9001", "chaser-council")))

# 29 Dec 2026: the role prefix came off the titles, which changed a step's kind and so its id
_t = lambda i, k, title: {"id": f"C1-1|{k}|next-step", "job": "C1-1", "kind": k, "task": title, "score": 1, "effort": 0.25}
_row = lambda title, **f: dict({"Title": title, "Done": json.dumps({"by": "Luke", "at": "2026-12-28T10:00:00Z", "what": "x"})}, **f)
_c = BL.carry_over([_t(1, "respond", "Email Pat about the roof")], {"C1-1|admin|next-step": _row("surveyor: Email Pat about the…")}, dt.date(2026, 12, 29))
check("a step whose kind changed keeps its done tick", not _c[0] and "C1-1|respond|next-step" in _c[3] and _c[3]["C1-1|admin|next-step"]["Done"] == "")
_c = BL.carry_over([_t(1, "respond", "Send the claim form")], {"C1-1|admin|next-step": _row("surveyor: Email Pat about the…")}, dt.date(2026, 12, 29))
check("a different step never takes another's tick", len(_c[0]) == 1 and not _c[3])
_c = BL.carry_over([_t(1, "respond", "Email Pat")], {"C1-1|respond|next-step": _row("Email Pat", Done=json.dumps({"by": "Luke", "at": "2026-12-28T10:00:00Z", "what": "Done from My day"}))}, dt.date(2026, 12, 29))
check("a step done from My day is back once its own date has come", len(_c[0]) == 1 and _c[3]["C1-1|respond|next-step"]["Done"] == "")

_c = BL.carry_over([dict(_t(1, "respond", "Email Pat"), due_back=True)], {"C1-1|respond|next-step": _row("Email Pat")}, dt.date(2026, 12, 29))
check("a step ticked on the card and due back today is shown again", len(_c[0]) == 1 and _c[3]["C1-1|respond|next-step"]["Done"] == "")

# --- jobs claimed on the page ("claim" in the job's state): whose day, which briefs, and carried with the step
_two = [{"name": "Luke", "hours": 0.3, "role": "surveying"}, {"name": "Josh", "hours": 7.5, "role": "surveying"}]
_st = lambda name, tid, step="Draw the plan": {"TaskId": "_state|C930-1", "Notes": json.dumps({"claim": {"name": name, "task": tid, "step": step, "by": name or "Luke", "at": "2027-01-10T09:00:00Z"}})}
_step = lambda kind="build", title="Draw the plan", **kw: dict({"id": f"C930-1|{kind}|next-step", "job": "C930-1", "kind": kind, "task": title, "why": "next", "effort": 1.0, "score": 1, "value": 1, "person": "Surveyor", "owner": "Josh"}, **kw)
_busy = _mk(40, "review", 0.25, owner="Luke", value=9000)
_id = "C930-1|build|next-step"
def _plan(rows, tasks, team=_two):
    b, ch, used = BL.plan_team(tasks, {r["TaskId"]: r for r in rows}, _day, team)
    return {t["id"]: t["claimer"] for t in b}, ch
w, ch = _plan([_st("Luke", _id)], [_busy, _step()])
check("job claim: the claimer's, even when their day is full", w.get(_id) == "Luke" and ch == {})
w, _ = _plan([_st("Luke", _id)], [_step(owner="Someone Away")], _two[1:])
check("job claim: claimer not in today: still theirs, still on the board for its brief", w == {_id: "Luke"})
w, _ = _plan([_st("", _id), {"TaskId": _id, "ClaimedBy": "Luke"}], [_step()])
check("job claim released: beats the older claim on the card, and it is nobody's", w == {_id: None})
w, _ = _plan([_st("Luke", "C930-1|bill|fee-account", "Raise the fee account")], [_step()])
check("job claim: only for the task it was made on, so the job's next task is nobody's", w == {_id: None} and BL.claimed_ids([_step()], {"_state|C930-1": _st("Luke", "C930-1|bill|fee-account", "x")}) == set())
w, ch = _plan([_st("Luke", "C930-1|old|gone", "x"), {"TaskId": _id, "ClaimedBy": "Josh"}], [_step()])
check("job claim: the next task's own card claim counts", w == {_id: "Josh"} and not ch)
_ticked = lambda at, what="sent": {"TaskId": _id, "Title": "Draw the plan", "ClaimedBy": "Luke", "Done": json.dumps({"by": "Luke", "at": at, "what": what})}
for _why, _row1, _kw in (("due back", _ticked("2027-01-10T09:00:00Z"), {"due_back": True}), ("ticked on My day", _ticked("2027-01-10T09:00:00Z", "Done from My day"), {}), ("still open a week later", _ticked("2027-01-01T09:00:00Z"), {})):
    w, ch = _plan([_row1], [_step(**_kw)])
    check(f"card claim: ends when the task is ticked off, so it comes back as nobody's ({_why})", w == {_id: None} and ch[_id]["ClaimedBy"] == "" and ch[_id]["Done"] == "")
w, _ = _plan([_st("", "C930-1|old|gone", "x")], [_step()])
check("job claim let go at an earlier step: nobody's", w == {_id: None})
w, ch = _plan([_st("Luke", _id)], [_step(title="Draw the site plan")])
check("job claim: the step reworded keeps it", w == {_id: "Luke"} and not ch)
w, ch = _plan([_st("Luke", "C930-1|admin|next-step")], [_step()])
check("job claim: same step, new id: kept, and put on the new card for the page", w == {_id: "Luke"} and ch[_id]["ClaimedBy"] == "Luke")
_up = {"TaskId": BL.META, "BoardDate": "2027-01-08"}
w, ch = _plan([_up, _st("Luke", "C930-1|admin|next-step"), {"TaskId": _id, "ClaimedBy": "", "BoardDate": "2027-01-08"}], [_step()])
check("job claim moved once: unclaiming the new card sticks", w == {_id: None} and not ch)
for _old in ("Bea", ""):
    w, ch = _plan([_up, _st("Luke", "C930-1|admin|next-step"), {"TaskId": _id, "ClaimedBy": _old, "BoardDate": "2026-12-01"}], [_step()])
    check(f"job claim: a new id with a row from long ago still gets the claim (row said {_old or 'nobody'})", w == {_id: "Luke"} and ch[_id]["ClaimedBy"] == "Luke")
w, ch = _plan([_st("", _id), {"TaskId": _id, "ClaimedBy": "Luke"}], [_step()])
check("job claim released: taken off the card too, so it stays let go once the job moves to another step", ch == {_id: {"ClaimedBy": ""}})
w, ch = _plan([_st("Luke", _id), {"TaskId": _id, "ClaimedBy": "Luke"}], [_step()])
check("job claim the card already shows: nothing to write", w == {_id: "Luke"} and not ch)
w, ch = _plan([_st("", "C930-1|admin|next-step"), {"TaskId": "C930-1|admin|next-step", "Title": "Draw the plan", "ClaimedBy": "Luke"}], [_step()])
check("job claim released, then a new id: the old card claim does not come back", w == {_id: None} and ch[_id]["ClaimedBy"] == "")
w, ch = _plan([_st("Luke", "C930-1|admin|next-step")], [_step(title="Send the claim form")])
check("job claim: a different task never takes it", w == {_id: None} and not ch)
w, ch = _plan([{"TaskId": "C930-1|admin|next-step", "Title": "Draw the plan", "ClaimedBy": "Luke"}], [_step()])
check("card claim: moved to a new id, it counts the same morning", w == {_id: "Luke"} and ch[_id]["ClaimedBy"] == "Luke")
w, _ = _plan([{"TaskId": "_state|C930-1", "Notes": "not json"}, {"TaskId": _id, "ClaimedBy": "Luke"}], [_step()])
check("job claim: an unreadable state leaves the card's claim", w == {_id: "Luke"})
b, _ = BL.pick([_step()] + tasks, {"_state|C930-1": _st("Luke", _id)}, today, 2.0)
check("job claim: carried on a team with no roles too", b[0]["id"] == _id)
fc = FakeList(); lc = BL.JobBoardList(lambda: "tok", "S", "L", fc); seen_c = []
fc.items = {"100": _st("Luke", "C930-1|admin|next-step")}
BL.publish(lc, [_step()], _day, _two, log=lambda s: None, brief_fn=lambda b: seen_c.extend(t["id"] for t in b) or {})
check("job claim: a brief is written and the new card carries the claim; the job's state is not rewritten",
      seen_c == [_id] and fc.by_task()[_id]["ClaimedBy"] == "Luke" and fc.by_task()["_state|C930-1"] == _st("Luke", "C930-1|admin|next-step"))
check("claimed steps, for the job's page", BL.claimed_ids([_step()], {"_state|C930-1": _st("Luke", "C930-1|admin|next-step")}) == {_id}
      and BL.claimed_ids([_step()], {"_state|C930-1": _st("", _id)}) == set() and BL.claimed_ids([_step()], None) == set())

# --- Not today: a put-off card stays with the page (off the board itself), so its job stays hidden until the date
def _off(until, extra=None, day=_day, tasks=None):
    f = FakeList(); f.items = {"100": dict({"TaskId": _id, "Title": "Draw the plan", "BoardDate": "2027-01-08", "Rank": 1, "Task": '{"title": "Draw the plan", "steps": ["old brief"]}', "SnoozedUntil": until}, **(extra or {}))}
    l = BL.JobBoardList(lambda: "tok", "S", "L", f); seen = []
    b = BL.publish(l, tasks or [_step()], day, _two, log=lambda s: None, brief_fn=lambda b: seen.extend(t["id"] for t in b) or {})
    return [t["id"] for t in b], seen, f.by_task(), l
_iso = _day.isoformat(); _later = (_day + dt.timedelta(days=3)).isoformat()
b, seen, rows_, l = _off(_later)
check("put off: not on the board and no brief written, but the page still gets its card, as it was", b == [] and seen == []
      and rows_[_id]["BoardDate"] == _iso and rows_[_id]["SnoozedUntil"] == _later and "old brief" in rows_[_id]["Task"])
check("put off: not counted as on the board", _id not in BL.on_board(l.last_read))
BL.publish(l, [_step()], _day, _two, force=True, log=lambda s: None)
check("put off: a rebuild the same day keeps it", l.http.by_task()[_id]["BoardDate"] == _iso)
b, _, rows_, _ = _off(_iso)
check("put off until today: back on the board", b == [_id])
b, _, rows_, _ = _off(_later, {"Done": json.dumps({"by": "Luke", "at": f"{_iso}T08:00:00Z", "what": "sent"})})
check("put off, then done: not sent again", b == [] and rows_[_id]["BoardDate"] == "2027-01-08")
b, _, rows_, _ = _off(_later, tasks=[_step("admin")])
check("put off, then the step has a new id: the new card is put off and can be read", b == [] and rows_["C930-1|admin|next-step"]["BoardDate"] == _iso
      and json.loads(rows_["C930-1|admin|next-step"]["Task"])["title"] == "Draw the plan" and rows_["C930-1|admin|next-step"]["Title"] == "Draw the plan")

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

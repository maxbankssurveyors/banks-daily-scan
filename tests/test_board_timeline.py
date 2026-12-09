"""Job board -> master Timeline checks: done ticks and notes saved to output/board_events.csv without repeats, the
last-read time moving on, the board's own notes left out, a done tick that is later cleared kept as history, and the
master build putting the rows on the Timeline tab. No network, made-up jobs and people.
Run from the emailsync folder: python tests/test_board_timeline.py"""
import sys, csv, json, shutil, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "register"))
from openpyxl import Workbook, load_workbook
from shared import board_list as BL
from register import board_timeline as BT
import finalise_register as FR

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

def item(done=None, notes=()):
    return {"Done": json.dumps(done) if done else "", "Notes": json.dumps(list(notes)) if notes else ""}

def lines(p):
    with open(p, encoding="utf-8", newline="") as f: return list(csv.DictReader(f))

d = Path(tempfile.mkdtemp()); out = d / "out"; out.mkdir(); ev = out / "board_events.csv"
A, B = "C901-1|chase|court", "C902-3|bill|next"

# day 1 (morning of 11 Jan): Ann ticked a chase done, Bob left a note, the board added its own note
day1 = {BL.META: {"BoardDate": "2027-01-10"},
        A: item({"by": "Ann", "at": "2027-01-10T15:20:00Z", "what": "rang them"},
                [{"by": "Bob", "at": "2027-01-10T09:05:00Z", "text": "client away till Friday"},
                 {"by": "Board", "at": "2027-01-10T06:00:00Z", "text": "Marked done on 2027-01-01 by Ann, but the master still shows it open: check."}]),
        B: item(None, [{"by": "Ann", "at": "2027-01-10T11:00:00Z", "text": "fee agreed at 1,800"}])}
new1 = BT.collect(day1, ev, "2027-01-11T06:00:00Z")
rows1 = lines(ev)
check("first read: two notes and one done tick saved", len(new1) == 3 and len(rows1) == 3)
check("the file has the agreed columns", list(rows1[0].keys()) == ["job_ref", "date", "event", "source", "key"])
check("same events, same words as board_list.timeline_rows",
      sorted((r["job_ref"], r["date"], r["event"]) for r in rows1) == sorted(BL.timeline_rows(day1, "")))
check("the board's own notes are left out", not any("Marked done" in r["event"] for r in rows1))
check("source is board, key is task id | kind | time",
      all(r["source"] == "board" for r in rows1) and f"{A}|done|2027-01-10T15:20:00Z" in {r["key"] for r in rows1})
check("last-read time saved beside the file", BT.since_file(ev).read_text(encoding="utf-8").strip() == "2027-01-11T06:00:00Z")

# the 07:30 safety-net run reads the same List again: nothing added
new1b = BT.collect(day1, ev, "2027-01-11T07:30:00Z")
check("a re-run adds nothing", new1b == [] and len(lines(ev)) == 3)

# day 2: Ann clears her done tick (the job was not finished), Bob notes again; one note arrives with an old time
day2 = {BL.META: {"BoardDate": "2027-01-11"},
        A: item(None, [{"by": "Bob", "at": "2027-01-10T09:05:00Z", "text": "client away till Friday"},
                       {"by": "Bob", "at": "2027-01-11T14:00:00Z", "text": "left a voicemail"}]),
        B: item({"by": "Ann", "at": "2027-01-11T16:45:00Z", "what": ""},
                [{"by": "Ann", "at": "2027-01-11T11:00:00Z", "text": "fee agreed at 1,800"},   # same text, new time: a new note
                 {"by": "Ann", "at": "2027-01-09T10:00:00Z", "text": "saved late from an old page"}])}
new2 = BT.collect(day2, ev, "2027-01-12T06:00:00Z")
rows2 = lines(ev)
check("since moves on: only the new day's events are read",
      sorted(r["event"] for r in new2) == ["Board: done by Ann:", "Note by Ann: fee agreed at 1,800", "Note by Bob: left a voicemail"])
check("a note older than the last read (less a day) is not read again", not any("saved late" in r["event"] for r in rows2))
check("a done tick later cleared on the board stays in the record", any(r["key"] == f"{A}|done|2027-01-10T15:20:00Z" for r in rows2))
check("last-read time moved on", BT.since_file(ev).read_text(encoding="utf-8").strip() == "2027-01-12T06:00:00Z")
check("no key twice", len({r["key"] for r in rows2}) == len(rows2) == 6)

# a note saved just before the read but with a time inside the last day (a slow clock): picked up, once
day2[A]["Notes"] = json.dumps(json.loads(day2[A]["Notes"]) + [{"by": "Cat", "at": "2027-01-11T20:00:00Z", "text": "posted the plan"}])
new3 = BT.collect(day2, ev, "2027-01-12T07:30:00Z")
check("a late-saved note within the overlap is picked up, and only once",
      [r["event"] for r in new3] == ["Note by Cat: posted the plan"] and len(lines(ev)) == 7)

# a run with nothing new still keeps the file and moves the time on
check("nothing new: nothing added", BT.collect(day2, ev, "2027-01-13T06:00:00Z") == [] and len(lines(ev)) == 7)

# the List read fails: the board step goes on, the last-read time stays, so tomorrow reads it again
class Broken:
    def read(self): raise RuntimeError("503 from Graph")
said = []
check("a failed read never stops the board", BT.record(Broken(), ev, log=said.append) == [] and "not saved" in said[0]
      and BT.since_file(ev).read_text(encoding="utf-8").strip() == "2027-01-13T06:00:00Z")
class Fake:
    def read(self): return day2
check("record() reads the List and saves", BT.record(Fake(), ev, log=said.append) == [] and "0 new" in said[-1])

# lost file: start again from the List's whole history (keys still stop repeats within it)
fresh = out / "fresh" / "board_events.csv"
BT.since_file(fresh).parent.mkdir(); BT.since_file(fresh).write_text("2027-01-12T06:00:00Z\n", encoding="utf-8")
check("without the events file, the whole List is read again", len(BT.collect(day2, fresh, "2027-01-12T06:00:00Z")) == 6)

# ---------------------------------------------------------------- the master build puts them on the Timeline
cfg = d / "config"; cfg.mkdir()
shutil.copy(HERE / "config" / "protected_columns.csv", cfg / "protected_columns.csv")
wb = Workbook(); c = wb.active; c.title = "Clients"
c.append(["Client ref", "Folder name (SharePoint)"]); c.append(["C901", "C901 - Hill Farm"]); c.append(["C902", "C902 - Brook Ltd"])
j = wb.create_sheet("Jobs"); j.append(["Job ref", "Client ref", "Instruction name", "Monday link"])
j.append(["C901-1", "C901", "Planning", None]); j.append(["C902-3", "C902", "Valuation", None])
wb.create_sheet("Timeline"); wb.save(d / "built.xlsx")
tl_cols = ["job_ref", "date", "event", "stage_marked", "detail", "who / party", "mailbox", "folder", "is_draft", "is_read", "message_id", "matched_keywords"]
with open(out / "job_timeline.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=tl_cols); w.writeheader()
    w.writerow({"job_ref": "C901-1", "date": "2027-01-05", "event": "email out", "detail": "Chasing the survey"})
    w.writerow({"job_ref": "C901-1", "date": "2027-01-12", "event": "file", "detail": "Plan.pdf"})
    w.writerow({"job_ref": "C902-3", "date": "2027-01-02", "event": "invoice", "detail": "INV-1"})

def timeline(path):
    ws = load_workbook(path)["Timeline"]; rs = list(ws.iter_rows(values_only=True))
    return [dict(zip(rs[0], r)) for r in rs[1:]]

FR.finalise(d / "built.xlsx", None, out, cfg, out / "register_generated.json", d / "new1.xlsx")
t1 = timeline(d / "new1.xlsx"); board = [r for r in t1 if r["Event"] == "board"]
check("every saved board event is on the Timeline", len(board) == 7 and len(t1) == 10)
done = [r for r in board if r["Detail"] == "Board: done by Ann: rang them"]
check("on the right job and date, with the client and who",
      len(done) == 1 and done[0]["Job ref"] == "C901-1" and done[0]["Date"] == "2027-01-10" and done[0]["Client ref"] == "C901"
      and done[0]["Client (folder)"] == "C901 - Hill Farm" and done[0]["Who / party"] == "Ann")
check("in Timeline order: job by number, then date",
      [(r["Job ref"], r["Date"]) for r in t1] == sorted((r["Job ref"], r["Date"]) for r in t1)
      and [r["Event"] for r in t1 if r["Job ref"] == "C901-1"][0] == "email out")
check("no protected column written: One-line summary left blank", all(not r.get("One-line summary") for r in board))
Path(str(out / "register_generated.json") + ".pending").replace(out / "register_generated.json")

# next day: the Timeline is rebuilt from scratch, the board rows are still there, once each
FR.finalise(d / "built.xlsx", d / "new1.xlsx", out, cfg, out / "register_generated.json", d / "new2.xlsx")
t2 = timeline(d / "new2.xlsx")
check("rebuilt next day: board rows still there, none twice", [r for r in t2 if r["Event"] == "board"] == board)

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

"""Register stability checks (no data, no network, made-up jobs): a run with no new evidence writes the same text the
next day (dates, not day counts), old internal deadlines retire to a check, the run report's overdue list holds only
Active jobs with a real deadline/target date and falls back to the scan's next action, the job cards' cells are not
counted as hand edits the day after, and the early "already done today?" check reads the saved state names.
Run from the emailsync folder: python tests/test_register_stable.py"""
import sys, csv, re, shutil, tempfile, datetime as dt, runpy, importlib.util
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
REG = HERE / "register"
if not (REG / "data" / "sla.tsv").exists():   # gitignored: only on a PC with the firm's data
    print("SKIP register/data/sla.tsv not here (gitignored)"); sys.exit(0)
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(REG))
from openpyxl import Workbook, load_workbook

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

T0 = dt.date(2026, 12, 8)
def iso(n, base=T0): return (base - dt.timedelta(days=n)).isoformat()

# ---------------------------------------------------------------- 1, 6: merge_progress writes dates, not day counts
def work_dir():
    d = Path(tempfile.mkdtemp())
    for f in ("services.py", "rules.py"): shutil.copy(REG / f, d / f)
    shutil.copy(REG / "data" / "sla.tsv", d / "sla.tsv")
    with open(d / "jobs_progress.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(["job_ref", "folder_name", "service", "found_in", "invoiced_gbp", "invoice_count", "confidence"])
    with open(d / "invoices_clean.tsv", "w", newline="", encoding="utf-8") as f:
        f.write("job_ref\tservice\n")
    files = [("C901", "C901-1 Planning application", "notes.txt", iso(5)),     # Active, hard deadline 9 days late
             ("C902", "C902-1 Planning application", "notes.txt", iso(60)),    # Active, deadline long gone, stage never seen
             ("C903", "C903-1 Planning application", "Planning Portal Receipt.pdf", iso(100)),  # submitted, no progress since: stall
             ("C904", "C904-1 SFI application", "Application Summary.pdf", iso(40))]    # submitted to the RPA: chase
    with open(d / "files_index.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["ref", "job_ref", "path", "name", "modified", "modified_by"])
        for ref, folder, name, when in files: w.writerow([ref, "", f"Clients/{folder}/{name}", name, when, "Ann"])
    with open(d / "job_timeline.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["job_ref", "date", "event", "stage_marked", "detail", "who / party"])
        w.writerow(["C901-1", iso(30), "email in", "", "Signed terms - new planning job", "client (A Farmer)"])
        w.writerow(["C902-1", iso(300), "email in", "", "Signed terms - planning enquiry", "client (B Farmer)"])
    return d

def run_merge(d, today):
    src = (REG / "merge_progress.py").read_text(encoding="utf-8")
    assert "TODAY = dt.date.today()" in src
    src = src.replace("TODAY = dt.date.today()", f"TODAY = dt.date({today.year}, {today.month}, {today.day})")
    import os
    cwd = os.getcwd(); os.chdir(d)
    try: exec(compile(src, "merge_progress.py", "exec"), {"__name__": "merge_progress_test"})
    finally: os.chdir(cwd)
    with open(d / "jobs_progress_fixed.csv", encoding="utf-8") as f: return {r["job_ref"]: r for r in csv.DictReader(f)}

d = work_dir()
day1 = run_merge(d, T0)
day2 = run_merge(d, T0 + dt.timedelta(days=3))   # three days later, no new evidence
COUNTER = re.compile(r"\d+ (day|days|week|weeks)\b|day\(s\)", re.I)
check("no day or week counts in the deadline text", all(not COUNTER.search(r["due_status"]) for r in day1.values()))
check("same evidence three days later: same deadline text", all(day1[j]["due_status"] == day2[j]["due_status"] for j in day1))
check("same evidence three days later: same next action", all(day1[j]["next_action"] == day2[j]["next_action"] for j in day1))
check("hard deadline names its date: " + day1["C901-1"]["due_status"],
      day1["C901-1"]["due_status"] == f"OVERDUE: submission late (deadline {(T0 - dt.timedelta(days=30) + dt.timedelta(days=21)).isoformat()})"
      and day1["C901-1"]["internal_due"])
check("deadline 90+ days past with no stage evidence: a check, no live date: " + day1["C902-1"]["due_status"],
      day1["C902-1"]["due_status"].startswith("check: ") and "not evidenced (due " in day1["C902-1"]["due_status"]
      and day1["C902-1"]["internal_due"] == "")
check("planning stall names the date: " + day1["C903-1"]["due_status"],
      day1["C903-1"]["due_status"] == f"PLANNING BACKLOG: no progress since {iso(100)} (submitted {iso(100)}) - chase council")
check("RPA chase names the date: " + day1["C904-1"]["due_status"],
      day1["C904-1"]["due_status"].startswith(f"Chase RPA (no reply since {iso(40)}) - external wait"))
check("status still follows the 90-day mark (legitimate)", day1["C904-1"]["status"] == "Active" and day1["C903-1"]["status"].startswith("Quiet"))

# jobcalc: the monday chase names the last update, not a day count
ns = {"jobs": [], "grant_by_ref": {}, "TODAY": T0, "_dt": dt}
exec(compile((REG / "jobcalc.py").read_text(encoding="utf-8"), "jobcalc.py", "exec"), ns)
act = ns["jobcalc"]({"ref": "C905-1", "updated": iso(20), "created": iso(200), "stage": "Quote", "deadline": None, "value": ""})[4]
check("monday chase names the date: " + act, act == f"Chase client (no update since {iso(20)})")

# tasks.py still reads the new wording the same way (board deadlines)
import tasks as TK
pol = {"loss_client_date": 1, "loss_internal": 2, "loss_grant_round": 3, "stale_deadline_days": 60}
due = lambda txt: TK.due_from({"Internal deadline": txt}, "Planning - Application / advice", T0, pol)
check("board: hard deadline still read", due(day1["C901-1"]["due_status"])[0].isoformat() == (T0 - dt.timedelta(days=9)).isoformat())
check("board: retired check and stall are not deadlines", due(day1["C902-1"]["due_status"]) is None and due(day1["C903-1"]["due_status"]) is None)

# ---------------------------------------------------------------- 3, 4, 5: run report overdue list
import run_report as RR
def jobs_book(path, rows):
    wb = Workbook(); wb.active.title = "Clients"; wb["Clients"].append(["Client ref"])
    j = wb.create_sheet("Jobs")
    j.append(["Job ref", "Client ref", "Job status", "Next action (specific)", "Next action", "Action owner", "Owner", "Internal deadline", "Deadline", "Last deep check", "Confidence"])
    for r in rows: j.append(r)
    wb.save(path)
p = Path(tempfile.mkdtemp()) / "new.xlsx"
jobs_book(p, [
    ["C1-1", "C1", "Active", None, "Pay fee and submit", None, "Luke", "OVERDUE: submission late (deadline 2026-11-01)", None],
    ["C2-1", "C2", "Quiet (3-12 months)", "x", None, None, None, None, dt.datetime(2024, 1, 1)],
    ["C3-1", "C3", "Active", "x", None, None, None, f"Submitted 2026-10-01; backlog if no progress by 2026-11-26", None],
    ["C4-1", "C4", "Active", "x", None, None, None, "Our action overdue: application - no movement since 2026-10-01", None],
    ["C5-1", "C5", "Active", "x", None, None, None, "check: Pay fee and submit via the Planning Portal not evidenced (due 2024-08-01)", None],
    ["C6-1", "C6", "Active", "Book the visit", "scan says", "Josh", "Luke", "Visit target passed (target 2026-12-01)", None, "2026-12-10", "high"],   # a fresh card: its step leads
    ["C7-1", "C7", "Dormant (no activity 12 months+)", "x", None, None, None, "OVERDUE: submission late (deadline 2023-05-01)", None],
    ["C8-1", "C8", "Active", "x", None, None, None, "Submission not evidenced - check (no activity since 2026-09-01; deadline was 2026-10-01)", None],
    ["C9-1", "C9", "Active", "x", None, None, None, "PLANNING BACKLOG: no progress since 2026-08-01 (submitted 2026-07-01) - chase council", None],
])
ch = RR.compare({}, RR.load(p), T0)
od = {o["ref"]: o for o in ch["overdue"]}
check("overdue: only Active jobs with a deadline or target date: " + ", ".join(sorted(od)), sorted(od) == ["C1-1", "C6-1", "C8-1"])
check("overdue: Quiet and Dormant jobs left out", "C2-1" not in od and "C7-1" not in od)
check("overdue: 'backlog if no progress by', 'no movement since', 'not evidenced (due)' are not due dates",
      not {"C3-1", "C4-1", "C5-1", "C9-1"} & set(od))
check("overdue: the deadline date is read, not the first date in the cell", od["C8-1"]["date"] == "2026-10-01")
check("overdue: blank card next action falls back to the scan's (and owner)", od["C1-1"]["next"] == "Pay fee and submit" and od["C1-1"]["owner"] == "Luke")
check("overdue: the card's next action and owner win when set", od["C6-1"]["next"] == "Book the visit" and od["C6-1"]["owner"] == "Josh")

# ---------------------------------------------------------------- 8: job-card cells are not hand edits next day
import finalise_register as FR
def built_book(path):
    wb = Workbook(); wb.active.title = "Clients"; wb["Clients"].append(["Client ref", "Folder"]); wb["Clients"].append(["C1", "C1 - Farmer"])
    j = wb.create_sheet("Jobs"); j.append(["Job ref", "Client ref", "Monday link", "Instruction name", "Notes"])
    j.append(["C1-1", "C1", None, "Barn", None]); j.append(["C1-2", "C1", None, "Shed", None])
    wb.save(path)
w = Path(tempfile.mkdtemp()); cfg = w / "cfg"; cfg.mkdir(); out = w / "out"; out.mkdir()
shutil.copy(HERE / "config" / "protected_columns.csv", cfg / "protected_columns.csv")
built, gen, new1, new2 = w / "built.xlsx", w / "gen.json", w / "new1.xlsx", w / "new2.xlsx"
built_book(built)
FR.finalise(built, None, out, cfg, gen, new1)                  # day 1 (first run)
wb = load_workbook(new1); ws = wb["Jobs"]; h = [c.value for c in ws[1]]
ws.cell(row=2, column=h.index("Next action (specific)") + 1, value="Ring the council")   # the cards step writes Claude columns
ws.cell(row=3, column=h.index("Next action (specific)") + 1, value="Old card, job no longer Active")
wb.save(new1)
moved = FR.rebaseline(new1, cfg, gen)
check("baseline after cards: both card cells recorded", moved == 2)
Path(str(gen) + ".pending").replace(gen)                       # published: the pending baseline becomes the baseline
wb = load_workbook(new1); ws = wb["Jobs"]; ws.cell(row=2, column=h.index("Notes") + 1, value="hand note"); wb.save(new1)  # a person edits Notes
res = FR.finalise(built, new1, out, cfg, gen, new2)            # day 2: the live file is yesterday's result
check(f"day 2: only the hand edit is carried (carried {res['carried']})", res["carried"] == 1)
ws2 = load_workbook(new2)["Jobs"]; h2 = [c.value for c in ws2[1]]
check("day 2: the hand edit kept", ws2.cell(row=2, column=h2.index("Notes") + 1).value == "hand note")
check("day 2: a card not refreshed today keeps its last value",
      ws2.cell(row=3, column=h2.index("Next action (specific)") + 1).value == "Old card, job no longer Active"
      and ws2.cell(row=2, column=h2.index("Next action (specific)") + 1).value == "Ring the council")

# ---------------------------------------------------------------- 9: early "already done today?" from the state names
spec = importlib.util.spec_from_file_location("state_sync", HERE / "state_sync.py")
S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
check("early: a good run saved today means done", S.done_today(["emailsync_state_2026-12-08_0645_ok.zip", "emailsync_state_2026-12-07_0640_ok.zip"], "2026-12-08"))
check("early: a failed or board-only save today does not count",
      not S.done_today(["emailsync_state_2026-12-08_0700.zip", "emailsync_state_2026-12-07_0640_ok.zip"], "2026-12-08"))

print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)

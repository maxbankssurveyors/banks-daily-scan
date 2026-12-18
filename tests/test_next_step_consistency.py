"""Every place that shows a job's next step shows the same one: the board task, the Context File PDF, the brief and the
run report, for a fresh card, a stale card and a staff override. No network, made-up data.
Run from the emailsync folder: python tests/test_next_step_consistency.py"""
import sys, tempfile, datetime as dt
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "cards"))
from openpyxl import Workbook
from register import tasks as T, briefs as B, run_report
from shared.next_step import chain_from_rows, rows as sheet_rows
from cards import render

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

SV = "Planning - Test service"
TODAY = dt.date(2026, 12, 18)
HEAD = ["Job ref", "Client ref", "Client (folder)", "Service (standard)", "Job status", "Next action", "Next action (specific)",
        "Last deep check", "Last evidence update", "Confidence", "Days since activity", "Next chase due"]
OVERDUE = dt.date(2026, 12, 10)
JOBS = [  # job, card line, deep check, evidence, override, the step every screen should show
    ("C900-1", "1. Measure the barn for the plan.", "2026-12-10", "2026-12-09", "", "Measure the barn for the plan"),            # fresh card
    ("C900-2", "1. Measure the old shed.", "2026-12-01", "2026-12-15", "", "Draw the site plan"),                                # stale card: the chain
    ("C900-3", "1. Measure the barn for the plan.", "2026-12-10", "2026-12-09", "Write up the survey notes", "Write up the survey notes"),   # staff override
]
wb = Workbook(); wb.active.title = "Jobs"
wb["Jobs"].append(HEAD)
for jr, line, deep, ev, _, _ in JOBS:
    wb["Jobs"].append([jr, "C900", "Test Farm", SV, "Active", "Draw the site plan", line, deep, ev, "high", 3, OVERDUE])
wb.create_sheet("Rules").append(["Service (standard)", "Task no.", "Task (do this)", "Then next task"])
wb["Rules"].append([SV, 1, "Draw the site plan", ""])
cards = wb.create_sheet("Job cards"); cards.append(["Job ref", "Override: next action"])
for jr, *_, over, _ in JOBS: cards.append([jr, over or None])
for name in ("Invoices", "Timeline", "Facts", "Clients"): wb.create_sheet(name)
path = Path(tempfile.mkdtemp()) / "master.xlsx"; wb.save(path)

tasks, _ = T.build_tasks(wb, TODAY, xero=[])
board = {t["job"]: t for t in tasks if "next-step" in t["id"]}

chain = chain_from_rows(sheet_rows(wb, "Rules"))
card_rows = {r["Job ref"]: r for r in sheet_rows(wb, "Job cards")}
job_rows = {r["Job ref"]: r for r in sheet_rows(wb, "Jobs")}

d = Path(tempfile.mkdtemp())
report = run_report.run(None, path, d / "out", {}, print, now=dt.datetime(2026, 12, 18, 6, 30))
overdue = {o["ref"]: o["next"] for o in report["overdue"]}

ix = B.Index(wb)
for jr, *_, want in JOBS:
    t = board.get(jr)
    check(f"{jr}: board task is '{want}'", bool(t) and t["task"] == want)
    pdf = render._next_step(card_rows[jr], job_rows[jr], chain, TODAY)
    check(f"{jr}: PDF step is '{want}'", bool(pdf) and pdf[0] == want)
    lines = B.task_lines(t, B.gather(t, ix, [], [], TODAY)) if t else []
    check(f"{jr}: brief line carries '{want}'", want in " ".join(lines))
    check(f"{jr}: run report step is '{want}'", overdue.get(jr) == want)
    steps = T.next_steps(wb, TODAY)
    check(f"{jr}: Jobs 'Next step' column is '{want}'", steps.get(jr, ("",))[0] == want)

check("test_same_step_everywhere: three different sources, three different steps", len({w for *_, w in JOBS}) == 3)
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

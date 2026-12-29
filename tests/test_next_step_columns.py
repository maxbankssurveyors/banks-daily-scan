"""The board run writes Jobs "Next step" / "Next step source" only with --write-master, and only into the --out copy.
No network, made-up data. Run from the emailsync folder: python tests/test_next_step_columns.py"""
import sys, tempfile, datetime as dt
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import openpyxl
from register import tasks as T

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

SV = "Planning - Test service"
d = Path(tempfile.mkdtemp())
master = d / "master.xlsx"
wb = openpyxl.Workbook(); wb.active.title = "Jobs"
wb["Jobs"].append(["Job ref", "Client ref", "Client (folder)", "Service (standard)", "Job status", "Next action", "Next action (specific)",
                   "Last deep check", "Last evidence update", "Confidence", "Days since activity"])
wb["Jobs"].append(["C900-1", "C900", "Test Farm", SV, "Active", "Draw the site plan", "1. Phone the council about access.",
                   "2026-12-10", "2026-12-09", "high", 3])
wb["Jobs"].append(["C900-2", "C900", "Test Farm", SV, "Active", "Draw the site plan", None, None, None, None, 3])
wb.create_sheet("Rules").append(["Service (standard)", "Task no.", "Task (do this)", "Then next task"])
wb["Rules"].append([SV, 1, "Draw the site plan", ""])
wb.create_sheet("Job cards").append(["Job ref", "Override: next action"])
wb.save(master)

T.publish_board = lambda *a, **k: None          # no SharePoint
T.open_list = lambda *a, **k: (None, {}, None)
T.xero_rows = lambda *a, **k: []                # no Xero

def jobs(path):
    ws = openpyxl.load_workbook(path)["Jobs"]
    head = [c.value for c in ws[1]]
    return head, {r[0]: dict(zip(head, r)) for r in ws.iter_rows(min_row=2, values_only=True)}

out = d / "copy.xlsx"
T.main(["--master", str(master), "--out", str(out), "--top", "0", "--publish", "--today", "2026-12-18"])
head, rows = jobs(master)
check("board run (no --write-master) leaves the master's Jobs unchanged", "Next step" not in head and not out.exists())

T.main(["--master", str(master), "--out", str(out), "--top", "0", "--publish", "--write-master", "--today", "2026-12-18"])
head, rows = jobs(out)
check("--write-master writes Next step and its source into the --out copy",
      rows["C900-1"]["Next step"] == "Phone the council about access" and rows["C900-1"]["Next step source"] == "card"
      and rows["C900-2"]["Next step"] == "Draw the site plan" and rows["C900-2"]["Next step source"] == "next")
check("the master itself is still untouched", "Next step" not in jobs(master)[0])

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

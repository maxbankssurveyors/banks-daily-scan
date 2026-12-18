"""Self-test for the run report (no data, no network): python tests/test_run_report.py"""
import datetime as dt, os, sys, tempfile, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "register"))
from openpyxl import Workbook
import run_report

def book(path, jobs, clients, timeline, unmatched):
    wb = Workbook(); wb.active.title = "Clients"
    wb["Clients"].append(["Client ref", "Company", "Email"]); [wb["Clients"].append(r) for r in clients]
    j = wb.create_sheet("Jobs"); j.append(["Job ref", "Client ref", "Job status", "Next action (specific)", "Action owner", "Next chase due", "Days since activity"])
    [j.append(r) for r in jobs]
    t = wb.create_sheet("Timeline"); t.append(["Job ref", "Client ref", "Date", "Event", "Detail", "Who / party", "Message id"]); [t.append(r) for r in timeline]
    u = wb.create_sheet("Unmatched correspondents"); u.append(["Address"]); [u.append([a]) for a in unmatched]
    wb.save(path)

d = Path(tempfile.mkdtemp()); old, new = d / "old.xlsx", d / "new.xlsx"
book(old, [["C1-1", "C1", "Active", "Chase lease docs", "Luke", dt.date(2026, 12, 10), 3],
           ["C2-1", "C2", "Active", "Book inspection", "Max", None, 9],
           ["C9-1", "C9", "Active", "x", "Max", None, 1]],
     [["C1", "Acme", "a@acme.com"], ["C2", "Bee Farm", "b@bee.com"], ["C9", "Gone Ltd", ""]],
     [["C1-1", "C1", "2026-12-01", "Email in", "Client sent plans", "Client", "m1"]], ["old@x.com"])
book(new, [["C1-1", "C1", "Active", "Draft report", "Luke", dt.date(2026, 12, 1), 4],
           ["C2-1", "C2", "Active", "Book inspection", "Max", None, 10],
           ["C3-1", "C3", "Active", "Send terms", "Max", None, 0],
           ["C4-1", "C4", "Complete", "", "", dt.date(2026, 1, 1), 0]],
     [["C1", "Acme", "new@acme.com"], ["C2", "Bee Farm", "b@bee.com"], ["C3", "New Co", ""]],
     [["C1-1", "C1", "2026-12-01", "Email in", "Client sent plans", "Client", "m1"],
      ["C1-1", "C1", "2026-12-06", "Call", "Confirmed docs posted", "Client", "m2"]], ["old@x.com", "stranger@y.com"])

now = dt.datetime(2026, 12, 7, 6, 30)
ch = run_report.run(old, new, d / "out", {}, print, status="Master register updated in SharePoint", notes=["monday failed: timeout"], cards=2, now=now)
md = (d / "out" / "run_report.md").read_text()
print(md)
assert any(c["ref"] == "C1-1" and c["field"] == "Next action (specific)" and c["important"] for c in ch["changed"])
assert not any(c["field"] == "Days since activity" for c in ch["changed"]), "noisy columns must be ignored"
assert ch["added"]["Jobs"] == ["C3-1", "C4-1"] and ch["added"]["Clients"] == ["C3"]
assert ch["removed"]["Jobs"] == ["C9-1"] and ch["removed"]["Clients"] == ["C9"]
assert len(ch["timeline"]) == 1 and ch["timeline"][0]["event"] == "Call"
assert ch["unmatched"] == ["stranger@y.com"]
assert [o["ref"] for o in ch["overdue"]] == ["C1-1"], "closed jobs are not overdue"
assert "monday failed" in md and "C1 / client record" not in md
assert json.loads((d / "out" / "run_changes.json").read_text())["status"].startswith("Master")
assert (d / "out" / "run_report.html").read_text().startswith("<!DOCTYPE html>")
# nothing changed -> still a report that says so
ch2 = run_report.run(new, new, d / "out2", {}, print, status="Dry run", now=now)
assert "No changes this run" in (d / "out2" / "run_report.md").read_text()
# first run (no live file) -> no false "everything is new"
ch3 = run_report.run(None, new, d / "out3", {}, print, now=now)
assert ch3["first_run"] and not ch3["changed"] and "First run" in (d / "out3" / "run_report.md").read_text()
# SharePoint upload path when writing
class FakeSP:
    def __init__(self): self.up = []
    def upload_small(self, p, b): self.up.append(p)
sp = FakeSP()
run_report.run(old, new, d / "out4", {"REGISTER_PATH": "A/B/Master.xlsx"}, print, sp=sp, write=True, now=now)
assert sp.up == ["A/B/Scan reports/2026-12-07 0630 scan report.html", "A/B/Scan reports/2026-12-07 0630 changes.json"], sp.up
# hand edits kept where the scan now disagrees
run_report.run(old, new, d / "out5", {}, print, now=now, kept_edits=[{"tab": "Clients", "ref": "C2", "column": "Phone", "kept": "0999", "scan": "0777"}])
md5 = (d / "out5" / "run_report.md").read_text()
assert "Hand edits kept" in md5 and "C2 · Phone: kept 0999; the scan now says 0777" in md5 and "1 hand edits kept" in md5
# the overdue list shows the resolved next step: a stale card step loses to the Rules chain (same as the board)
SV = "Planning - Test service"
def step_book(path):
    wb = Workbook(); wb.active.title = "Jobs"
    wb["Jobs"].append(["Job ref", "Client ref", "Service (standard)", "Job status", "Next action", "Next action (specific)", "Next chase due",
                       "Last deep check", "Last evidence update", "Confidence"])
    wb["Jobs"].append(["C900-1", "C900", SV, "Active", "Draw the site plan", "1. Phone the old contact", dt.date(2026, 12, 1),
                       "2026-12-01", "2026-12-05", "high"])
    wb.create_sheet("Rules").append(["Service (standard)", "Task no.", "Task (do this)", "Then next task"])
    wb["Rules"].append([SV, 2, "Draw the site plan", ""])
    wb.create_sheet("Job cards").append(["Job ref", "Override: next action"])
    wb.save(path)
step_book(d / "step.xlsx")
ch6 = run_report.run(None, d / "step.xlsx", d / "out6", {}, print, now=now)
check_next = [o["next"] for o in ch6["overdue"]]
assert check_next == ["Draw the site plan"], check_next    # not the stale card's "Phone the old contact"
print("run report self-test OK")

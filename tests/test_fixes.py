"""Checks for the register fixes (no data, no network): python tests/test_fixes.py
- a cell someone edited by hand in Clients or Jobs survives the next build, and is reported when the scan's own value moves on
- typing the scan's value back into the cell hands it back to the scan
- the first build that tracks a column takes today's file as its baseline (no old value is mistaken for an edit)
- dates and whole numbers read back from Excel are not mistaken for edits
"""
import sys, json, shutil, tempfile, datetime as dt
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R / "register"))
from openpyxl import Workbook, load_workbook
import finalise_register as FR

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

def build(path, email, phone, deadline, fee, stage):
    wb = Workbook(); c = wb.active; c.title = "Clients"
    c.append(["Client ref", "Folder name (SharePoint)", "Email", "Phone"]); c.append(["C1", "C1 - Acme", email, phone])
    j = wb.create_sheet("Jobs")
    j.append(["Job ref", "Client ref", "Instruction name", "Monday link", "Deadline", "Fee / value £", "Stage (auto)"])
    j.append(["C1-1", "C1", "Valuation", None, deadline, fee, stage])
    wb.save(path)

def cell(path, tab, col, row=2):
    ws = load_workbook(path)[tab]; h = [c.value for c in ws[1]]
    return ws.cell(row=row, column=h.index(col) + 1).value

def edit(src, dst, tab, col, value):
    wb = load_workbook(src); ws = wb[tab]; h = [c.value for c in ws[1]]
    ws.cell(row=2, column=h.index(col) + 1, value=value); wb.save(dst)

d = Path(tempfile.mkdtemp()); cfg = d / "config"; cfg.mkdir(); out = d / "out"; out.mkdir()
shutil.copy(R / "config" / "protected_columns.csv", cfg / "protected_columns.csv")
gen = out / "register_generated.json"
def publish(): Path(str(gen) + ".pending").replace(gen)
D = dt.date(2026, 12, 10)

# day 1: first build, nothing to compare against
build(d / "b1.xlsx", "old@acme.com", "0123", D, 1500.0, "Instructed")
FR.finalise(d / "b1.xlsx", None, out, cfg, gen, d / "live1.xlsx"); publish()

# someone corrects the phone number by hand in the master
edit(d / "live1.xlsx", d / "live1e.xlsx", "Clients", "Phone", "0999")

# day 2: the scan finds a new email and a new stage; its phone number is unchanged
build(d / "b2.xlsx", "new@acme.com", "0123", D, 1500.0, "Inspected")
r2 = FR.finalise(d / "b2.xlsx", d / "live1e.xlsx", out, cfg, gen, d / "live2.xlsx"); publish()
check("hand-edited phone is kept", cell(d / "live2.xlsx", "Clients", "Phone") == "0999")
check("untouched email takes the scan's new value", cell(d / "live2.xlsx", "Clients", "Email") == "new@acme.com")
check("untouched stage takes the scan's new value", cell(d / "live2.xlsx", "Jobs", "Stage (auto)") == "Inspected")
check("date read back from Excel is not mistaken for an edit",
      not any(e["column"] == "Deadline" for e in r2["kept"]) and cell(d / "live2.xlsx", "Jobs", "Deadline").date() == D)
check("whole-number fee read back from Excel is not mistaken for an edit", cell(d / "live2.xlsx", "Jobs", "Fee / value £") == 1500)
check("nothing reported while the scan's own value has not moved", r2["kept"] == [])

# day 3: the scan now finds a different phone number: the hand edit stays, and is reported
build(d / "b3.xlsx", "new@acme.com", "0777", D, 1500.0, "Inspected")
r3 = FR.finalise(d / "b3.xlsx", d / "live2.xlsx", out, cfg, gen, d / "live3.xlsx"); publish()
check("hand edit still kept when the scan disagrees", cell(d / "live3.xlsx", "Clients", "Phone") == "0999")
check("disagreement is reported", [(e["ref"], e["column"], e["kept"], e["scan"]) for e in r3["kept"]] == [("C1", "Phone", "0999", "0777")])

# typing the scan's value into the cell hands it back to the scan
edit(d / "live3.xlsx", d / "live3e.xlsx", "Clients", "Phone", "0777")
build(d / "b4.xlsx", "new@acme.com", "0777", D, 1500.0, "Inspected")
FR.finalise(d / "b4.xlsx", d / "live3e.xlsx", out, cfg, gen, d / "live4.xlsx"); publish()
build(d / "b5.xlsx", "new@acme.com", "0555", D, 1500.0, "Inspected")
FR.finalise(d / "b5.xlsx", d / "live4.xlsx", out, cfg, gen, d / "live5.xlsx"); publish()
check("after typing the scan's value, the cell follows the scan again", cell(d / "live5.xlsx", "Clients", "Phone") == "0555")

# upgrading: a column the previous build did not track yet is not treated as edited
g = json.loads(gen.read_text(encoding="utf-8")); g["Clients"].pop("Email", None); gen.write_text(json.dumps(g), encoding="utf-8")
edit(d / "live5.xlsx", d / "live5e.xlsx", "Clients", "Email", "typed@acme.com")
build(d / "b6.xlsx", "scan@acme.com", "0555", D, 1500.0, "Inspected")
FR.finalise(d / "b6.xlsx", d / "live5e.xlsx", out, cfg, gen, d / "live6.xlsx")
check("first build tracking a column uses today's file as its baseline", cell(d / "live6.xlsx", "Clients", "Email") == "scan@acme.com")

# the same value read back as a date or datetime, or as 12 or 12.0, compares equal
check("dates compare equal", FR.norm(dt.date(2026, 1, 2)) == FR.norm(dt.datetime(2026, 1, 2)) == FR.norm("2026-01-02 00:00:00") == "2026-01-02")
check("whole numbers compare equal", FR.norm(12) == FR.norm(12.0) == FR.norm("12.0") == "12")
check("text is left alone", FR.norm(" 'C12-1 ") == "C12-1" and FR.norm("0123") == "0123")
print("register fixes self-test " + ("OK" if ok else "FAILED"))
sys.exit(0 if ok else 1)

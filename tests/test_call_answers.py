"""test_call_answers.py - the Calls to check tab and the answers read back from it (no data, no network):
python tests/test_call_answers.py
- the tab is built from output/calls_to_check.csv, newest first, with earlier answers filled in (by call id, and by number)
- the export reads answers back into output/call_answers.csv: refs and numbers normalised, old answers kept,
  'none' stored as NONE, an unchanged answer keeps its answered_on date
- a typed answer survives the rebuild
"""
import sys, csv, shutil, tempfile
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R / "register"))
from openpyxl import Workbook, load_workbook
import finalise_register as FR

def check(ok, name):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok: raise SystemExit(1)

d = Path(tempfile.mkdtemp()); cfg = d / "config"; cfg.mkdir(); out = d / "out"; out.mkdir()
shutil.copy(R / "config" / "protected_columns.csv", cfg / "protected_columns.csv")
gen = out / "register_generated.json"
def publish(): Path(str(gen) + ".pending").replace(gen)

def write_csv(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)
def read_csv(path): return {r["call_id"]: r for r in csv.DictReader(open(path, encoding="utf-8"))}
def built(path):
    wb = Workbook(); c = wb.active; c.title = "Clients"
    c.append(["Client ref", "Folder name (SharePoint)"]); c.append(["C1", "C1 - Test Farm"])
    j = wb.create_sheet("Jobs"); j.append(["Job ref", "Client ref", "Instruction name", "Monday link"]); j.append(["C1-1", "C1", "Valuation", None])
    wb.create_sheet("Exceptions").append(["Type", "Ref", "Detail"])
    wb.save(path)
def tab(path):
    ws = load_workbook(path)["Calls to check"]; rows = list(ws.iter_rows(values_only=True))
    return list(rows[0]), [dict(zip(rows[0], r)) for r in rows[1:]]
def type_answers(src, dst, answers):
    """Staff type answers on the live file: {call id: {column: value}}."""
    wb = load_workbook(src); ws = wb["Calls to check"]; h = [c.value for c in ws[1]]
    for r in range(2, ws.max_row + 1):
        for col, v in answers.get(ws.cell(row=r, column=1).value, {}).items():
            ws.cell(row=r, column=h.index(col) + 1, value=v)
    wb.save(dst)

CALL_FIELDS = ["call_id", "date", "staff", "number", "direction", "summary", "suggested_job", "suggested_client", "why", "confidence"]
write_csv(out / "calls_to_check.csv", CALL_FIELDS, [
    dict(call_id="K1", date="2026-12-01 09:00", staff="Test A", number="+44 7700 900001", direction="in", summary="about the barn", suggested_job="C1-1", suggested_client="C1", why="number on job", confidence="0.6"),
    dict(call_id="K2", date="2026-12-03 10:00", staff="Test B", number="07700900002", direction="out", summary="quote", suggested_job="", suggested_client="", why="", confidence="0.2"),
    dict(call_id="K3", date="2026-12-02 11:00", staff="Test A", number="07700 900003", direction="in", summary="new call, old number", suggested_job="", suggested_client="", why="", confidence="0.1")])
write_csv(out / "call_answers.csv", FR.CALL_ANSWER_FIELDS, [
    dict(call_id="K1", number="07700900001", job_ref="C1-1", client_ref="C1", belongs_to="", answered_on="2026-11-30"),
    dict(call_id="K0", number="07700900003", job_ref="", client_ref="NONE", belongs_to="Test supplier", answered_on="2026-11-01")])

# 1. the tab
built(d / "b1.xlsx")
FR.finalise(d / "b1.xlsx", None, out, cfg, gen, d / "live1.xlsx"); publish()
h, rows = tab(d / "live1.xlsx")
check(h == FR.CALL_COLS, "tab has the agreed columns")
check([r["Call id"] for r in rows] == ["K2", "K3", "K1"], "rows newest first")
k1 = next(r for r in rows if r["Call id"] == "K1"); k2 = next(r for r in rows if r["Call id"] == "K2"); k3 = next(r for r in rows if r["Call id"] == "K3")
check(k1["Correct job ref"] == "C1-1" and k1["Correct client ref"] == "C1", "earlier answer for the call id is filled in")
check(k3["Correct client ref"] == "NONE" and k3["Number belongs to"] == "Test supplier" and not k3["Correct job ref"], "a known number fills client and owner, not the job")
check(not k2["Correct job ref"] and not k2["Correct client ref"] and not k2["Number belongs to"], "an unanswered call stays blank")
check(k1["Summary"] == "about the barn" and k1["Suggested job"] == "C1-1", "suggestion columns come from the CSV")

# 2. staff answer on the live file, the export reads it back
type_answers(d / "live1.xlsx", d / "live1e.xlsx", {"K2": {"Correct job ref": "c 7-2"}, "K3": {"Correct client ref": "not a client", "Number belongs to": "Test courier"}})
done = FR.export_live_tables(d / "live1e.xlsx", cfg, out, today="2026-12-09")
check("call answers" in done, "export reports the call answers")
a = read_csv(out / "call_answers.csv")
check(a["K2"]["job_ref"] == "C7-2" and a["K2"]["client_ref"] == "C7", "job ref normalised; client ref taken from it")
check(a["K2"]["number"] == "07700900002" and a["K2"]["answered_on"] == "2026-12-09", "number kept; new answer dated today")
check(a["K3"]["client_ref"] == "NONE" and a["K3"]["belongs_to"] == "Test courier" and a["K3"]["number"] == "07700900003", "'not a client' stored as NONE, number as digits")
check(a["K1"]["answered_on"] == "2026-11-30", "an unchanged answer keeps its answered_on")
check("K0" in a and a["K0"]["belongs_to"] == "Test supplier", "answers for calls no longer on the tab are kept")
check(a["K1"]["number"] == "07700900001", "'+44 7700 900001' stored as 07700900001")

# 3. more forms of ref, a changed answer and an invalid one
type_answers(d / "live1e.xlsx", d / "live1f.xlsx", {"K1": {"Correct job ref": "12-3", "Correct client ref": ""},
                                                     "K2": {"Correct job ref": "rubbish", "Correct client ref": "none"}})
FR.export_live_tables(d / "live1f.xlsx", cfg, out, today="2026-12-10")
a = read_csv(out / "call_answers.csv")
check(a["K1"]["job_ref"] == "C12-3" and a["K1"]["client_ref"] == "C12" and a["K1"]["answered_on"] == "2026-12-10", "changed answer replaces the old one and is re-dated")
check(a["K2"]["client_ref"] == "NONE" and a["K2"]["job_ref"] == "C7-2", "'none' -> NONE; an invalid job ref leaves the old answer")
check(a["K3"]["answered_on"] == "2026-12-09", "untouched answer keeps its date")
check(FR.norm_job_ref("C 12-3") == "C12-3" and FR.norm_job_ref("c12-3") == "C12-3" and FR.norm_job_ref("C12") == "", "job ref forms")
check(FR.norm_client_ref("c 12") == "C12" and FR.norm_client_ref("12") == "C12" and FR.norm_client_ref("x") == "", "client ref forms")
check(FR.norm_number("+44 7700 900461") == "07700900461" and FR.norm_number(7700900461.0) == "07700900461", "number forms")

# invalid only: the row is kept, the field blank
write_csv(out / "calls_to_check.csv", CALL_FIELDS, [dict(call_id="K9", date="2026-12-05", staff="Test A", number="07700900009", direction="in", summary="", suggested_job="", suggested_client="", why="", confidence="")])
built(d / "b2.xlsx")
FR.finalise(d / "b2.xlsx", d / "live1f.xlsx", out, cfg, gen, d / "live2.xlsx"); publish()
type_answers(d / "live2.xlsx", d / "live2e.xlsx", {"K9": {"Correct job ref": "not a ref"}})
FR.export_live_tables(d / "live2e.xlsx", cfg, out, today="2026-12-11")
a = read_csv(out / "call_answers.csv")
check("K9" in a and a["K9"]["job_ref"] == "" and a["K9"]["client_ref"] == "" and a["K9"]["number"] == "07700900009", "invalid ref: row kept, field blank")
check(set(a) == {"K0", "K1", "K2", "K3", "K9"}, "file is permanent memory: every answered call is still there")

# 4. the typed answer survives the rebuild
write_csv(out / "calls_to_check.csv", CALL_FIELDS, [dict(call_id="K9", date="2026-12-05", staff="Test A", number="07700900009", direction="in", summary="", suggested_job="", suggested_client="", why="", confidence="")])
type_answers(d / "live2.xlsx", d / "live2g.xlsx", {"K9": {"Number belongs to": "Test neighbour"}})
FR.export_live_tables(d / "live2g.xlsx", cfg, out, today="2026-12-12")
built(d / "b3.xlsx")
FR.finalise(d / "b3.xlsx", d / "live2g.xlsx", out, cfg, gen, d / "live3.xlsx"); publish()
_, rows = tab(d / "live3.xlsx")
check(rows[0]["Number belongs to"] == "Test neighbour", "answer still on the tab after the rebuild")
print("ALL PASS")

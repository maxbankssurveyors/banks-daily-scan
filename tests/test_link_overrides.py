"""test_link_overrides.py - staff corrections on the Email links to check tab stick (no data, no network):
python tests/test_link_overrides.py
- a correction typed on the tab is kept in config/link_overrides.csv and shown again after the tab is rebuilt
- link_all gives a corrected message that job at high, rule "0 staff correction"
- a correction naming a ref that is not on the master is ignored and listed in link_override_rejects
"""
import sys, csv, shutil, tempfile, datetime as dt
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R / "register")); sys.path.insert(0, str(R))
from openpyxl import Workbook, load_workbook
import finalise_register as FR
import mail_layer as ML

ok = True
def check(a, b):
    global ok
    name, cond = (a, b) if isinstance(a, str) else (b, a)
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

d = Path(tempfile.mkdtemp()); cfg = d / "config"; cfg.mkdir(); out = d / "out"; out.mkdir()
shutil.copy(R / "config" / "protected_columns.csv", cfg / "protected_columns.csv")
gen = out / "register_generated.json"
def publish(): Path(str(gen) + ".pending").replace(gen)
def write_csv(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)
def built(path):
    wb = Workbook(); c = wb.active; c.title = "Clients"
    c.append(["Client ref", "Folder name (SharePoint)"]); c.append(["C900", "C900 - Test Farm"])
    j = wb.create_sheet("Jobs"); j.append(["Job ref", "Client ref", "Instruction name", "Monday link"]); j.append(["C900-1", "C900", "Valuation", None])
    wb.create_sheet("Exceptions").append(["Type", "Ref", "Detail"])
    wb.save(path)
def tab(path):
    rows = list(load_workbook(path)["Email links to check"].iter_rows(values_only=True))
    return [dict(zip(rows[0], r)) for r in rows[1:]]
def type_answers(src, dst, answers):
    wb = load_workbook(src); ws = wb["Email links to check"]; h = [c.value for c in ws[1]]
    for r in range(2, ws.max_row + 1):
        if ws.cell(row=r, column=1).value in answers: ws.cell(row=r, column=h.index("Correct job ref") + 1, value=answers[ws.cell(row=r, column=1).value])
    wb.save(dst)

FIND = ["message_id", "date", "subject", "frm", "client_ref", "link_rule", "link_confidence"]
write_csv(out / "email_findings.csv", FIND, [
    dict(message_id="m1", date="2026-12-01", subject="a", frm="x@example.com", client_ref="C900", link_rule="3 address", link_confidence="low"),
    dict(message_id="m2", date="2026-12-02", subject="b", frm="y@example.com", client_ref="C900", link_rule="3 address", link_confidence="low")])

# 1. correction survives rebuild
built(d / "b1.xlsx"); FR.finalise(d / "b1.xlsx", None, out, cfg, gen, d / "live1.xlsx"); publish()
check("blank at first", all(not r["Correct job ref"] for r in tab(d / "live1.xlsx")))
type_answers(d / "live1.xlsx", d / "live1e.xlsx", {"m1": "c900-1", "m2": "C900-99"})
done = FR.export_live_tables(d / "live1e.xlsx", cfg, out, today="2026-12-10")
ov = FR.load_link_overrides(cfg)
check("link corrections" in done and ov["m1"]["job_ref"] == "C900-1" and ov["m1"]["set_on"] == "2026-12-10", "typed ref normalised and saved with date")
built(d / "b2.xlsx"); FR.finalise(d / "b2.xlsx", d / "live1e.xlsx", out, cfg, gen, d / "live2.xlsx"); publish()
t = {r["Message id"]: r for r in tab(d / "live2.xlsx")}
check(t["m1"]["Correct job ref"].upper() == "C900-1" and t["m2"]["Correct job ref"] == "C900-99", "test_correction_survives_rebuild")
FR.export_live_tables(d / "live2.xlsx", cfg, out, today="2026-12-11")
check(FR.load_link_overrides(cfg)["m1"]["set_on"] == "2026-12-10", "unchanged correction keeps its date")
# findings no longer list m1: the correction is still kept
write_csv(out / "email_findings.csv", FIND, [])
built(d / "b3.xlsx"); FR.finalise(d / "b3.xlsx", d / "live2.xlsx", out, cfg, gen, d / "live3.xlsx"); publish()
FR.export_live_tables(d / "live3.xlsx", cfg, out, today="2026-12-12")
check("m1" in FR.load_link_overrides(cfg), "correction kept when the finding leaves the tab")

# 2. link_all uses it
jobs = {"C900-1": dict(client="C900", status="Active"), "C900-2": dict(client="C900", status="Active")}
def ctx(overrides):
    c = dict(jobs=jobs, clients={"C900": {}}, aliases=[], ref_index={}, contact_job={}, addr_client={}, word_job={}, postcode_client={},
             classify=None, today=dt.date(2026, 12, 18), overrides=overrides, override_rejects=[])
    c["tokens"] = lambda j: frozenset(); return c
msgs = {"m1": dict(subject="hello", body="nothing here", frm="x@example.com", to=[]), "m2": dict(subject="hello", body="nothing here", frm="x@example.com", to=[])}
c = ctx({"m1": "C900-2"}); links = ML.link_all(msgs, c)
check(links["m1"] == ("C900-2", "C900", "0 staff correction", "high"), "test_correction_sets_link")
check(links["m2"][3] != "high" and not c["override_rejects"], "other messages unaffected")

# 3. unknown ref
c = ctx({"m1": "C900-99", "m2": "rubbish"}); links = ML.link_all(msgs, c)
check(links["m1"][2] != "0 staff correction" and links["m1"][0] == "", "test_correction_to_unknown_ref_ignored: normal link stays")
check({(r["message_id"], r["job_ref"]) for r in c["override_rejects"]} == {("m1", "C900-99"), ("m2", "rubbish")}, "test_correction_to_unknown_ref_ignored_and_flagged")
print("ALL PASS" if ok else "FAILED"); sys.exit(0 if ok else 1)

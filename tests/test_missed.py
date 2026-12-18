"""Missed tab rows: one check per kind, fictional data. Run: python tests/test_missed.py"""
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "register"))
import missed as M

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

def of(rows, kind): return [r for r in rows if r["Kind"] == kind]

msgs = [dict(frm="ann@example.com", direction="in", link_rule="unmatched", link_confidence="none", role="client?", date="2026-12-01"),
        dict(frm="Ann@example.com", direction="in", link_rule="unmatched", link_confidence="none", role="client?", date="2026-12-09"),
        dict(frm="noreply@example.com", direction="in", link_rule="unmatched", link_confidence="none", role="other", date="2026-12-09"),
        dict(frm="staff@banks.example", direction="in", link_rule="unmatched", link_confidence="none", role="internal", date="2026-12-09"),
        dict(frm="bob@example.com", direction="out", link_rule="unmatched", link_confidence="none", role="other", date="2026-12-09"),
        dict(frm="cat@example.com", direction="in", link_rule="1 job ref", link_confidence="high", role="other", date="2026-12-09")]
r = of(M.missed_rows(msgs, [], [], {}, []), "Sender with no job")
check("sender: only the unmatched human one, counted", len(r) == 1 and r[0]["Item"] == "ann@example.com" and r[0]["Count"] == 2)
check("sender: role and newest date", r[0]["Role"] == "client?" and r[0]["Example date"] == "2026-12-09")
many = [dict(frm=f"p{i}@example.com", direction="in", link_rule="unmatched", link_confidence="none", role="other", date="2026-12-01") for i in range(60)]
check("sender: top 50 only", len(of(M.missed_rows(many, [], [], {}, []), "Sender with no job")) == 50)

files = [dict(ref="C900", job_ref="", path="C900 - Test Client/a.pdf", modified="2026-11-01"),
         dict(ref="C900", job_ref="", path="C900 - Test Client/sub/b.pdf", modified="2026-11-05"),
         dict(ref="C900", job_ref="C900-1", path="C900 - Test Client/C900-1 x/c.pdf", modified="2026-11-05"),
         dict(ref="", job_ref="", path="Other/d.pdf", modified="2026-11-05")]
r = of(M.missed_rows([], files, [], {}, []), "File with client ref, no job ref")
check("files: grouped by client folder", len(r) == 1 and r[0]["Item"] == "C900 - Test Client" and r[0]["Count"] == 2 and r[0]["Example date"] == "2026-11-05")

mon = [dict(board="leads", job_ref="", date="2026-12-02 10:00"), dict(board="leads", job_ref="", date="2026-12-03"),
       dict(board="tasks", job_ref="C900-1", date="2026-12-03"), dict(board="jobs", job_ref="", date="2026-12-01")]
r = of(M.missed_rows([], [], mon, {}, []), "Monday update with no job")
check("monday: grouped by board, jobs excluded", {x["Item"]: x["Count"] for x in r} == {"leads": 2, "jobs": 1})

r = of(M.missed_rows([], [], [], {}, [dict(ref="C900-99", message_id="m1"), dict(ref="C900-99", message_id="m2"), dict(ref="C5-123", message_id="m3")]), "Ref not on master")
check("unknown refs: counted per ref", {x["Item"]: x["Count"] for x in r} == {"C900-99": 2, "C5-123": 1})

r = of(M.missed_rows([], [], [], {}, [], [dict(message_id="m1", job_ref="C900-99", reason="no such job")]), "Staff correction not applied")
check("rejects: listed with reason", len(r) == 1 and "C900-99" in r[0]["Item"] and "no such job" in r[0]["Item"])

r = of(M.missed_rows([], [], [], {"C900-1": {"trimmed": {"events_dropped": 3, "emails_cut": 2}}, "C900-2": {"trimmed": {"events_dropped": 0, "emails_cut": 0}},
                                  "C900-3": {}}, []), "Card trimmed (last run)")
check("trimmed: only jobs that lost something", len(r) == 1 and r[0]["Item"].startswith("C900-1") and r[0]["Count"] == 5)
check("trimmed: csv strings accepted", M.missed_rows([], [], [], {"C900-4": {"trimmed": {"events_dropped": "2", "emails_cut": "x"}}}, [])[0]["Count"] == 2)
check("nothing missing, nothing crashes", M.missed_rows([], [], [], {}, []) == [] and M.missed_rows(None, None, None, None, None) == [])
print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)

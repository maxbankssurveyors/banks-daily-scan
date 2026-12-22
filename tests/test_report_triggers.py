"""Which reports reach the Reports page: every rule in config/report_triggers.csv must name a stage the daily scan
really writes (job_rules.json), and what counts as already written. Invented data only.
Run: python tests/test_report_triggers.py"""
import json
import re
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from register import report_packs as RP  # noqa: E402

bad = 0
def check(name, ok):
    global bad
    print(("PASS " if ok else "FAIL ") + name); bad += not ok

def stage_job(service, stage, name="Job"):
    return {"Service (standard)": service, "Stage (auto)": stage, "Instruction name": name}
T = RP.load_triggers()
# The stage names are job_rules.json's, the ones the daily scan writes on the master. If a step is renamed there, these
# fail until config/report_triggers.csv is changed to match; otherwise that report silently stops reaching the page.
CHAIN = json.load(open(ROOT / "job_rules.json", encoding="utf-8"))["rules"]
def parts(rx):                                  # the alternatives of a rule, not splitting inside brackets
    return re.split(r"\|(?![^()]*\))", rx.pattern)
stale = [f"{t['type']}: {p}" for t in T if t["service"] and t["stage"] for p in parts(t["stage"])
         if not any(re.search(p, r["stage"], re.I) for sv, steps in CHAIN.items() if t["service"].search(sv) for r in steps)]
check(f"every report rule names a stage that exists {stale}", not stale)
APP, PA = "Planning - Application / advice", "Planning - Prior approval / Class Q"
def at(service, stage, name="Job", files=()): return RP.wanted(stage_job(service, stage, name), T, list(files))
check("each report starts at its own stage", at(APP, "Write the planning statement") == ["planning_statement"]
      and at(APP, "Visit the site: measure and photograph") == ["planning_statement"]
      and at(PA, "Draw the existing and proposed plans and elevations", "Class Q barn") == ["class_q"]
      and at(PA, "Write the prior approval report", "Agricultural building") == ["part6_prior_approval"]
      and at("Valuation", "Inspect: measure and photograph") == ["valuation_redbook"]
      and at("Grants - SFI", "Send the SFI actions to the client to agree") == ["sfi_advice_letter"])
check("the yearly SFI declaration starts no advice letter; an offer already sent starts no award letter; terms are a ready-made template",
      not at("Grants - SFI", "Prepare and submit the annual declaration") and not at("Grants - SFI", "Wait for the client to accept the offer")
      and "terms_of_business" not in at("Valuation", "Send the fee proposal and terms of engagement"))
# a gap between two stages of the same report would take it off the page and put it back
def gaps(ty, sv, name):
    on = [ty in at(sv, r["stage"], name) for r in CHAIN[sv]]
    if True not in on: return True
    first, last = on.index(True), len(on) - on[::-1].index(True)
    return not all(on[first:last])
check("no gap in the middle of a report's stages", not [x for x in (("planning_statement", APP, "Job"), ("class_q", PA, "Class Q"), ("part6_prior_approval", PA, "Part 6"),
      ("valuation_redbook", "Valuation", "Job"), ("sales_particulars", "Agency - sale / letting", "Job")) if gaps(*x)])
STAGE = "Write the prior approval report"
check("Class Q: an email or drawing about the job is not the report; the report is", at(PA, STAGE, "Class Q", ["re: c1-1 - class q - barn", "c1-1 class q plans.docx"]) == ["class_q"]
      and not at(PA, STAGE, "Class Q", ["c1-1 class q report.pdf"]) and not at(PA, STAGE, "Class Q", ["c1-1 - class q.docx"]))
check("a biodiversity report is not the planning statement", at(APP, "Write the planning statement", files=["bng planning report.pdf"]) and not at(APP, "Write the planning statement", files=["planning report.docx"]))
tl = [{"Job ref": "C1-1", "Event": "file", "Detail": d} for d in ("C9-2 Planning Statement.docx", "Planning Statement.docx", "C1-1 Planning Statement.docx")]
check("another job's report in the folder does not count", len(RP.files_by_job(tl, lambda x: x)["C1-1"]) == 2)

print("ALL PASS" if not bad else f"{bad} FAILED"); sys.exit(bool(bad))

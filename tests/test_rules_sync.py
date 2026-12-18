"""One rule chain: job_rules.json is what register/rules.py gives, and a staff edit to the Rules tab's "Then next task"
reaches merge_progress (and so every screen). No network, made-up data.
Run from the emailsync folder: python tests/test_rules_sync.py"""
import sys, csv, json, shutil, subprocess, tempfile, os
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
REG = HERE / "register"
if not (REG / "data" / "sla.tsv").exists():   # gitignored: only on a PC with the firm's data
    print("SKIP register/data/sla.tsv not here (gitignored)"); sys.exit(0)
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tools"))
from openpyxl import Workbook
import gen_job_rules as G
from register import rules as RR

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

# ---------------------------------------------------------------- job_rules.json = rules.py
committed = json.load(open(HERE / "job_rules.json", encoding="utf-8"))
check("test_job_rules_json_matches_rules_py", G.generate() == committed)

# ---------------------------------------------------------------- a Rules tab edit reaches merge_progress
EDIT = "Send the surveyor's own wording instead"

def run_merge(live_rules=None):
    """merge_progress on one made-up job. live_rules: (service, {step: Then next task}) written as the live master's Rules tab."""
    d = Path(tempfile.mkdtemp())
    for f in ("services.py", "rules.py", "merge_progress.py"): shutil.copy(REG / f, d / f)
    shutil.copy(REG / "data" / "sla.tsv", d / "sla.tsv")
    with open(d / "jobs_progress.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(["job_ref", "folder_name", "service", "found_in", "invoiced_gbp", "invoice_count", "confidence"])
    (d / "invoices_clean.tsv").write_text("job_ref\tservice\n", encoding="utf-8")
    with open(d / "files_index.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["ref", "job_ref", "path", "name", "modified", "modified_by"])
        w.writerow(["C901", "", "Clients/C901-1 Householder planning application/notes.txt", "notes.txt", "2026-12-10", "Ann"])
    with open(d / "job_timeline.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["job_ref", "date", "event", "stage_marked", "detail", "who / party"])
        w.writerow(["C901-1", "2026-12-01", "email out", "", "Fee proposal and terms of engagement", "client (A Farmer)"])
    env = dict(os.environ, EMAILSYNC_ROOT=str(HERE), XERO_COPY=str(d / "no-xero.csv"))
    env.pop("REGISTER_LIVE_RULES", None)
    if live_rules:
        svc, nexts = live_rules
        wb = Workbook(); ws = wb.active; ws.title = "Rules"
        ws.append(["Service (standard)", "Task no.", "Task (do this)", "Then next task"])
        ch = RR.chain(svc)
        for i, (t, _, _) in enumerate(ch, 1):
            ws.append([svc, i, t, nexts.get(t, ch[i][0] if i < len(ch) else "Close the job")])
        wb.save(d / "live.xlsx"); env["REGISTER_LIVE_RULES"] = str(d / "live.xlsx")
    r = subprocess.run([sys.executable, "merge_progress.py"], cwd=d, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-400:]
    with open(d / "jobs_progress_fixed.csv", encoding="utf-8") as f: return {x["job_ref"]: x for x in csv.DictReader(f)}

base = run_merge()["C901-1"]
svc, stage = base["service"], base["stage"]
check("merge_progress finds the job's service and step (" + svc + " / " + stage + ")", bool(svc and stage and base["next_action"]))

import shared.next_step as NS
SV = "Planning - Test service"
check("rules_tab_edits: an unedited cell is not an edit",
      NS.rules_tab_edits([{"Service (standard)": SV, "Task no.": 1, "Task (do this)": "A", "Then next task": "B"}], {(SV, "a"): "B"}) == {})
check("rules_tab_edits: an edit differing from rules.py and the last build is",
      NS.rules_tab_edits([{"Service (standard)": SV, "Task no.": 1, "Task (do this)": "A", "Then next task": "C"}], {(SV, "a"): "B"}) == {(SV, "a"): "C"})
check("rules_tab_edits: a cell left over from the last build (older rules.py) is not an edit",
      NS.rules_tab_edits([{"Service (standard)": SV, "Task no.": 1.0, "Task (do this)": "A", "Then next task": "Old"}], {(SV, "a"): "B"}, {f"{SV}|1": "Old"}) == {})

edited = run_merge((svc, {stage: EDIT}))["C901-1"]
check("test_rules_tab_edit_reaches_merge_progress: staff edit beats rules.py for that step", edited["next_action"] == EDIT)
same = run_merge((svc, {}))["C901-1"]
check("an unchanged Rules tab leaves rules.py's step", same["next_action"] == base["next_action"])
other = run_merge((svc, {"A step this job is not on": EDIT}))["C901-1"]
check("an edit to another step does not touch this job", other["next_action"] == base["next_action"])

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

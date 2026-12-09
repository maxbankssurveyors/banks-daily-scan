"""Agents foundation checks: noticeboard, send modes, run log, Registrar. No network, no data.
Run from the emailsync folder: python tests/test_agents_foundation.py"""
import sys, csv, json, tempfile, shutil
from pathlib import Path
import openpyxl
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from shared.events import Event, LocalBoard, SharePointListBoard, work_on
from shared import agents, registrar
from shared.runlog import agent_run, teams_alert

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

tmp = Path(tempfile.mkdtemp())
cfg = tmp / "config"; cfg.mkdir()
shutil.copy(HERE / "config" / "agents.csv", cfg / "agents.csv")
# the real protected columns, plus two columns given to agents for the test
rows = list(csv.DictReader(open(HERE / "config" / "protected_columns.csv", encoding="utf-8")))
rows += [{"tab": "Jobs", "column": "Planning pack", "owner": "agent:planning"},
         {"tab": "Jobs", "column": "Invoice drafted", "owner": "agent:invoice"}]
with open(cfg / "protected_columns.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, ["tab", "column", "owner"]); w.writeheader(); w.writerows(rows)

# --- noticeboard
b = LocalBoard(tmp / "events.jsonl")
e1 = b.post(Event("job.opened", "onboarding", "C16-4", {"service": "planning"}))
b.post(Event("job.opened", "onboarding", "C12-2"))
check("posted events get an id, a time and a version", e1.id and e1.created and e1.etag == "1")
check("find filters by type and status", len(b.find(type="job.opened", status="new")) == 2)
try: b.post(Event("JobOpened", "x")); bad = False
except ValueError: bad = True
check("event types must look like noun.verb", bad)

a, c = b.find(job_ref="C16-4")[0], b.find(job_ref="C16-4")[0]   # two runs read the same event
check("first claim wins", b.claim(a, "planning") is True)
check("second claim of the same event loses", b.claim(c, "planning") is False)
b.finish(a, "done")
check("finished event is done", b.find(job_ref="C16-4")[0].status == "done")

def boom(ev):
    if ev.job_ref == "C12-2": raise RuntimeError("no brief")
done, failed = work_on(b, "job.opened", "planning", boom)
check("work_on: a failing event is marked failed with the reason", failed == 1 and "no brief" in b.find(job_ref="C12-2")[0].note)

# --- send modes
check("agents.csv lists all 11 agents", len(agents.load(cfg)) == 11)
check("new agents start off", agents.mode("planning", {}, cfg) == "off")
check("a setting overrides agents.csv", agents.mode("planning", {"agent_planning_mode": "draft"}, cfg) == "draft")
check("a typo in the mode counts as off", agents.mode("planning", {"agent_planning_mode": "liev"}, cfg) == "off")
check("chaser follows auto_chase (dry-run)", agents.mode("chaser", {"auto_chase": "dry-run"}, cfg) == "dry-run")
check("chaser auto_chase=on is live", agents.mode("chaser", {"auto_chase": "on"}, cfg) == "live")
check("draft may save but not deliver", agents.allowed("planning", "save", {"agent_planning_mode": "draft"}, cfg)
      and not agents.allowed("planning", "deliver", {"agent_planning_mode": "draft"}, cfg))
check("dry-run may not save", not agents.allowed("planning", "save", {"agent_planning_mode": "dry-run"}, cfg))
check("Switchboard wakes the planning agent for brief.ready", "planning" in agents.listeners("brief.ready", cfg))
check("only the data agent listens for master.change", agents.listeners("master.change", cfg) == ["data"])

# --- run log
rb = LocalBoard(tmp / "runs.jsonl")
alerts = []
with agent_run(rb, "planning", {}, alert=alerts.append) as run:
    run["done"] += 2
ev = rb.find(type="agent.run")[-1]
check("a run posts agent.run with what it did", ev.status == "done" and ev.data["done"] == 2 and not alerts)
try:
    with agent_run(rb, "invoice", {}, alert=alerts.append): raise ValueError("Xero said no")
except ValueError: pass
ev = rb.find(type="agent.run")[-1]
check("a failed run is logged as failed and alerts", ev.status == "failed" and "Xero said no" in ev.note and alerts)
check("Teams alert with no webhook set does nothing", teams_alert("", "x") is False)
check("Teams alert never raises", teams_alert("https://x", "x", post=lambda *a, **k: 1 / 0) is False)

# --- Registrar
wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Jobs"
ws.append(["Job ref", "Owner", "Planning pack", "Invoice drafted", "Next action (specific)"])
ws.append(["C16-4", "Luke", "", "", ""]); ws.append(["C12-2", "Jess", "", "", ""])
rb = LocalBoard(tmp / "reg.jsonl")
S = {"agent_planning_mode": "draft", "agent_invoice_mode": "draft"}
def change(agent, key, column, value): return rb.post(Event("master.change", agent, key, {"tab": "Jobs", "key": key, "column": column, "value": value}))
change("planning", "C16-4", "Planning pack", "first")
change("planning", "c 16 - 4", "Planning pack", "Drafted 3 Dec")             # same cell, newer: wins
change("planning", "C12-2", "Owner", "Planning bot")                         # human column: refused
change("planning", "C12-2", "Next action (specific)", "x")                   # Claude column: refused
change("planning", "C12-2", "Invoice drafted", "yes")                        # another agent's column: refused
change("invoice", "C99-9", "Invoice drafted", "yes")                         # job not on the master
change("invoice", "C12-2", "Invoice drafted", "Draft INV-0042")
res = registrar.apply(rb, wb, S, cfg, log=lambda s: None)
check("Registrar applies allowed changes", ws["C2"].value == "Drafted 3 Dec" and ws["D3"].value == "Draft INV-0042")
check("newest change to a cell wins; older one skipped", res["skipped"] == 1 and ws["C2"].value == "Drafted 3 Dec")
check("human, Claude and other agents' columns are never touched", ws["B3"].value == "Jess" and ws["E3"].value == "")
check("counts: 2 applied, 4 rejected, 1 skipped", res == {"applied": 2, "rejected": 4, "skipped": 1})
check("rejections say why", any("belongs to human" in e.note for e in rb.find(status="failed")))
check("nothing is left new", not rb.find(type="master.change", status="new"))
rb2 = LocalBoard(tmp / "reg2.jsonl")
rb2.post(Event("master.change", "planning", "C16-4", {"tab": "Jobs", "key": "C16-4", "column": "Planning pack", "value": "x"}))
registrar.apply(rb2, wb, {"agent_planning_mode": "dry-run"}, cfg, log=lambda s: None)
check("an agent in dry-run cannot change the master", ws["C2"].value == "Drafted 3 Dec")

# --- SharePoint list board against a fake Graph
class Resp:
    def __init__(self, code=200, body=None): self.status_code, self._b = code, body or {}
    def json(self): return self._b
    def raise_for_status(self):
        if self.status_code >= 400: raise RuntimeError(self.status_code)
class FakeGraph:
    def __init__(self): self.calls = []
    def post(self, url, headers=None, json=None, timeout=None):
        self.calls.append(("POST", url, json)); return Resp(201, {"id": "7", "eTag": "\"abc,1\"", "createdDateTime": "2026-12-03T06:00:00Z"})
    def get(self, url, headers=None, params=None, timeout=None):
        self.calls.append(("GET", url, params))
        return Resp(200, {"value": [{"id": "7", "eTag": "\"abc,1\"", "createdDateTime": "2026-12-03T06:00:00Z",
                                     "fields": {"Title": "brief.ready", "Agent": "onboarding", "JobRef": "C16-4", "Status": "new", "Data": "{\"a\": 1}"}}]})
    def patch(self, url, headers=None, json=None, timeout=None):
        self.calls.append(("PATCH", url, headers.get("If-Match"), json)); return Resp(412 if headers.get("If-Match") == "stale" else 200)
g = FakeGraph()
sb = SharePointListBoard(lambda: "t", "site", "list", session=g)
posted = sb.post(Event("brief.ready", "onboarding", "C16-4", {"a": 1}))
check("SharePoint: post sends the fields", g.calls[0][2]["fields"]["Title"] == "brief.ready" and posted.id == "7")
found = sb.find(type="brief.ready", status="new")
check("SharePoint: find filters on indexed columns", "fields/Title eq 'brief.ready'" in g.calls[1][2]["$filter"] and found[0].data == {"a": 1})
check("SharePoint: claim sends the version tag", sb.claim(found[0], "planning") and g.calls[-1][2] == "\"abc,1\"")
stale = Event("brief.ready", "onboarding", id="7", etag="stale")
check("SharePoint: a stale claim loses (412)", sb.claim(stale, "planning") is False)

shutil.rmtree(tmp, ignore_errors=True)
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

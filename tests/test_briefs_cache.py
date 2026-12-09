"""Job board briefs are cached: the same inputs on another day reuse Claude's reply (no call); a real change calls Claude.
No network, no real Claude call, made-up data, a temporary cache folder. Run from the emailsync folder: python tests/test_briefs_cache.py"""
import sys, json, re, tempfile, datetime as dt
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import openpyxl
from register import briefs as B

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

def master(waiting="CLIENT – Ann Example, the client: Ann must send the plan. Waiting since 3 Nov 2026."):
    wb = openpyxl.Workbook(); wb.remove(wb.active)
    def tab(name, head, data):
        ws = wb.create_sheet(name); ws.append(head)
        for r in data: ws.append([r.get(h) for h in head])
    tab("Clients", ["Client ref", "Company"], [{"Client ref": "C901", "Company": "Testfold Farm"}])
    tab("Jobs", ["Job ref", "Client ref", "Instruction name", "Service (standard)", "Job status", "Waiting on (who + why)",
                 "Last outbound (date | to | role)"],
        [{"Job ref": "C901-2", "Client ref": "C901", "Instruction name": "Top Barn", "Service (standard)": "Planning", "Job status": "Active",
          "Waiting on (who + why)": waiting, "Last outbound (date | to | role)": "2026-11-03 | ann@example.com | client"}])
    tab("Job cards", ["Job ref", "Where it's at"], [{"Job ref": "C901-2", "Where it's at": "Plans drawn."}])
    tab("Timeline", ["Job ref", "Date", "Event", "Detail", "Who / party"], [])
    return wb

def task(waited):
    return {"id": "C901-2|chase|court", "job": "C901-2", "client_ref": "C901", "task": "Chase Ann for the plan", "kind": "chase",
            "source": "court", "why": f"Ann has not replied for {waited} days.", "waited": waited, "party": "client", "value": 0,
            "due": None, "due_label": "today" if waited % 2 else "tomorrow"}

calls = []
def fake(prompt):
    calls.append(prompt)
    return json.dumps({"about_task": ["Chase Ann Example for the plan."], "draft": "Dear Ann,\nPlease send the plan.\nKind regards,",
                       "you_need": ["Outlook open."], "steps": [{"do": "Open Outlook.", "why": "", "clicks": ["Click New mail."], "check": "Open."}],
                       "done_looks_like": "Sent.", "words": []})

cache = Path(tempfile.mkdtemp())
def run(wb, t, today, cache_dir=cache, runner=fake):
    st = {}
    out = B.write_briefs([t], B.Index(wb), run_claude=runner, log=lambda s: None, today=today, glossary=[], staff=["Ann", "Luke"],
                         stats=st, cache_dir=cache_dir)
    return out[t["id"]], st

d1, d2, d3 = dt.date(2027, 1, 11), dt.date(2027, 1, 12), dt.date(2027, 2, 1)
b1, st1 = run(master(), task(6), d1)
check("first day: Claude writes the brief and it is cached", len(calls) == 1 and st1["claude"] == 1 and st1["cached"] == 0
      and b1["brief_by"] == "claude" and any(p.suffix == ".json" and p.name != "index.json" for p in cache.iterdir()))
b2, st2 = run(master(), task(7), d2)
check("next day, only today and the day counts changed: reused, no Claude call", len(calls) == 1 and st2["cached"] == 1
      and b2["about_task"] == b1["about_task"] and b2["brief_by"] == "claude")
down = []
def signed_out(prompt): down.append(1); raise RuntimeError("Not logged in")
b3, st3 = run(master(), task(7), d2, runner=signed_out)
check("reused even when Claude is not available", st3["cached"] == 1 and b3["brief_by"] == "claude" and not down)
run(master("CLIENT – Ann Example, the client: Ann must send the survey. Waiting since 3 Nov 2026."), task(8), d2)
check("a real change on the master: Claude is called again", len(calls) == 2)
idx = json.loads((cache / "index.json").read_text())
check("dated index kept (file dates are not used)", len(idx) == 2 and set(idx.values()) == {"2027-01-12"})
run(master(), task(9), d3)
idx = json.loads((cache / "index.json").read_text())
check("entries unused for 14 days are dropped", len(idx) == 1 and len([p for p in cache.glob("*.json") if p.name != "index.json"]) == 1)
before = len(calls); run(master(), task(9), d3, cache_dir=None)
check("no cache when asked: Claude is called", len(calls) == before + 1)
check("key ignores today and day counts but not the facts",
      B.brief_key(task(6), B.gather(task(6), B.Index(master()), [], ["Ann"], d1), B.load_howto("chase"))
      == B.brief_key(task(16), B.gather(task(16), B.Index(master()), [], ["Ann"], d3), B.load_howto("chase")))

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

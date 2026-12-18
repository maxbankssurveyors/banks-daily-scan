"""Report packs: which jobs get one, pre-filled answers, and what the run writes to the List. No network."""
import json
import sys
from pathlib import Path

if not (Path(__file__).resolve().parent.parent / "agents" / "kits").is_dir():   # the kits live in a private repo
    print("SKIP agents/kits not here (kept in the private repo)"); sys.exit(0)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from register import report_packs as RP, pack_plan as PP  # noqa: E402
from register.tasks import ref  # noqa: E402

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok = ok and bool(cond)

TABS = {
    "Jobs": [
        {"Job ref": "C1-1", "Client ref": "K1", "Job status": "Active", "Service (standard)": "Agency - sale / letting",
         "Stage (auto)": "Write the particulars", "Instruction name": "Sale of a farmhouse", "Owner": "Ann Example", "Deadline": "2027-02-01"},
        {"Job ref": "C2-1", "Client ref": "K1", "Job status": "Active", "Service (standard)": "Agency - sale / letting",
         "Stage (auto)": "Write the particulars", "Instruction name": "Sale of a field"},              # already written
        {"Job ref": "C3-1", "Client ref": "K1", "Job status": "Complete", "Service (standard)": "Agency - sale / letting",
         "Stage (auto)": "Write the particulars"},                                                       # not Active
        {"Job ref": "C4-1", "Client ref": "K1", "Job status": "Active", "Service (standard)": "Valuation",
         "Stage (auto)": "Issue the report"},                                                            # stage past it
    ],
    "Clients": [{"Client ref": "K1", "Company": "Example Farms", "Address": "1 Lane"}],
    "Job cards": [{"Job ref": "C1-1", "Client": "Example Farms", "Job in short": "Farmhouse sale"}],
    "Timeline": [
        {"Job ref": "C2-1", "Event": "file", "Detail": "C2-1 Sales Particulars.pdf"},
        {"Job ref": "C1-1", "Event": "files", "Detail": "Photos", "Stage it marks": "Visit site", "Date": "2026-12-01"},
    ],
}
rows = lambda wb, tab: TABS.get(tab, [])
tpl = {"sales_particulars": {"type": "sales_particulars", "report": "Sales particulars",
       "questions": [{"id": "vendor", "group": "agent", "q": "Vendor", "prefill": "client.name"},
                     {"id": "price", "group": "office", "q": "Surveyor to decide: guide price"}],
       "photos": [{"id": "front", "area": "House", "shot": "Front", "why": "Cover"}]}}
trig = [t for t in RP.load_triggers() if t["type"] in tpl]
P = RP.packs(None, rows, ref, templates=tpl, triggers=trig)
check("only the Active job at a report stage with no report in its files", list(P) == ["C1-1|sales_particulars"])
p = P["C1-1|sales_particulars"]
check("pre-filled from the master, with its source", p["questions"][0].get("answer") == "Example Farms" and "Clients" in p["questions"][0]["source"])
check("a fee or price is never pre-filled", "answer" not in p["questions"][1])
check("visit date from the Timeline; surveyor's first name", p.get("visit") == {"date": "2026-12-01"} and p["surveyor"] == "Ann")

class FakeList:
    def __init__(self): self.writes = []
    def read(self): return {}
    def write(self, existing, tid, fields):
        existing.setdefault(tid, {}).update(fields); self.writes.append((tid, dict(fields)))

PP.plan(p, True)                                   # research current: the plan is done
lst, ex = FakeList(), {}
RP.publish(lst, P, existing=ex, log=lambda *_: None)
check("pack written once", [w[0] for w in lst.writes] == ["_report|C1-1|sales_particulars"] and ex["_report|C1-1|sales_particulars"]["BoardDate"] == "_reports")
lst.writes.clear(); RP.publish(lst, P, existing=ex, log=lambda *_: None)
check("unchanged pack: nothing written", lst.writes == [])
ex["_report|C1-1|sales_particulars"]["Notes"] = json.dumps({"answers": {"price": {"answer": "x"}}})
RP.publish(lst, {}, existing=ex, log=lambda *_: None)
check("started pack stays when the stage moves on", ex["_report|C1-1|sales_particulars"]["BoardDate"] == "_reports")
RP.publish(lst, {}, existing=ex, log=lambda *_: None, finished=lambda pid: True)
check("started pack leaves once its report is in the files", ex["_report|C1-1|sales_particulars"]["BoardDate"] == "")
ex["_report|C1-1|sales_particulars"].update({"Notes": json.dumps({"dismissed": {"by": "Ann"}}), "BoardDate": ""})
lst.writes.clear(); RP.publish(lst, P, existing=ex, log=lambda *_: None)
check("'not needed' pack never brought back", lst.writes == [])
check("answers (Notes) never written by the run", all("Notes" not in w[1] for w in lst.writes))

# the publish gate: a pack shows once its needs plan is done; until then it waits under _planning
def legacy(jr):
    return RP.build_pack(tpl["sales_particulars"], jr, {"Job ref": jr}, {"Company": "Example Farms"}, {})
def fresh(jr, questions):
    t = {"type": "demo", "report": "Demo", "questions": questions}
    return RP.build_pack(t, jr, {"Job ref": jr}, {"Company": "Example Farms"}, {})
logs = []
lst, ex = FakeList(), {}
planned, unplanned = PP.plan(legacy("C10-1"), True), PP.plan(legacy("C11-1"), False)
RP.publish(lst, {planned["id"]: planned, unplanned["id"]: unplanned}, existing=ex, log=logs.append)
check("planned pack goes to _reports", ex["_report|C10-1|sales_particulars"]["BoardDate"] == "_reports")
check("unplanned pack goes to _planning", ex["_report|C11-1|sales_particulars"]["BoardDate"] == "_planning")
check("log counts planning", any("1 on the Reports page, 1 being planned" in m for m in logs))
ex["_report|C11-1|sales_particulars"]["Notes"] = json.dumps({"answers": {"vendor": {"answer": "x", "ticked": True}}})
RP.publish(lst, {unplanned["id"]: PP.plan(legacy("C11-1"), False)}, existing=ex, log=lambda *_: None)
check("started pack stays on _reports when unplanned", ex["_report|C11-1|sales_particulars"]["BoardDate"] == "_reports")
ex["_report|C10-1|sales_particulars"]["Notes"] = json.dumps({"answers": {"vendor": {"answer": "x"}}})
again = PP.plan(legacy("C10-1"), False)            # its evidence changed, research not redone yet
again["research"] = {"fp": "r1-new", "at": "2026-12-15T06:00:00+00:00", "answers": []}
RP.publish(lst, {again["id"]: again}, existing=ex, log=lambda *_: None)
check("started pack never drops to _planning when its fingerprint changes", ex["_report|C10-1|sales_particulars"]["BoardDate"] == "_reports")
shown = PP.plan(legacy("C12-1"), True)
RP.publish(lst, {shown["id"]: shown}, existing=ex, log=lambda *_: None)
RP.publish(lst, {shown["id"]: PP.plan(legacy("C12-1"), False)}, existing=ex, log=lambda *_: None)   # untouched, research not redone
check("a pack already shown never drops back to _planning", ex["_report|C12-1|sales_particulars"]["BoardDate"] == "_reports")

lst, ex = FakeList(), {}                           # research cannot run (no Claude Code, no evidence here)
only_people = PP.plan(fresh("C12-1", [{"id": "name", "q": "Client name", "who": "office", "get": [{"from": "master", "key": "client.name"}]},
                                      {"id": "fee", "q": "Fee for the work", "who": "surveyor", "judgement": True},
                                      {"id": "keys", "q": "Who holds the keys?", "who": "client", "get": []}]), False)
needs_research = PP.plan(fresh("C13-1", [{"id": "flood", "q": "Flood zone", "who": "office", "get": [{"from": "public", "topic": "flood"}]}]), False)
logs = []
RP.publish(lst, {only_people["id"]: only_people, needs_research["id"]: needs_research}, existing=ex, log=logs.append)
check("no research: a pack with only master, judgement and person needs still shows", ex["_report|C12-1|demo"]["BoardDate"] == "_reports")
check("no research: a pack with sources to research stays _planning, and the log counts it",
      ex["_report|C13-1|demo"]["BoardDate"] == "_planning" and any("1 being planned" in m for m in logs))
RP.publish(lst, {}, existing=ex, log=lambda *_: None)
check("a _planning pack no longer wanted leaves (BoardDate '')", ex["_report|C13-1|demo"]["BoardDate"] == "")
big = PP.plan(fresh("C14-1", [{"id": "flood", "q": "Flood zone", "who": "office", "get": [{"from": "public", "topic": "flood"}]}]), True)
big["research"] = {"fp": "f", "at": "a", "tried": {"evidence": True}, "answers": [{"id": "x", "answer": "y" * 70000}]}
lst, ex = FakeList(), {}
RP.publish(lst, {big["id"]: big}, existing=ex, log=lambda *_: None)
kept = json.loads(ex["_report|C14-1|demo"]["Task"])["research"]
check("trimmed research keeps what was tried", kept.get("tried") == {"evidence": True} and kept["answers"] == [])

real = RP.load_templates()
bad = [k for k, t in real.items() for q in t["questions"] if q.get("prefill") and q["prefill"] not in RP.PREFILL]
check("every template's prefill keys are known", not bad)
check("every trigger has a template", all(t["type"] in real for t in RP.load_triggers()))
kits = sorted(d.name for d in (Path(__file__).resolve().parent.parent / "agents" / "kits").iterdir()
              if d.is_dir() and not d.name.startswith("_"))
have = {t["type"] for t in RP.load_triggers()}
check("every kit has a trigger", kits and not [k for k in kits if k not in have])

def stage_job(service, stage, name="Job"):
    return {"Service (standard)": service, "Stage (auto)": stage, "Instruction name": name}
T = RP.load_triggers()
check("new triggers fire on the master's real stages",
      "accountants_letter" in RP.wanted(stage_job("Grants - Countryside Stewardship Capital", "Answer any RPA information request"), T, [])
      and "form_of_appointment" in RP.wanted(stage_job("Utilities & compensation - Offshore wind / transmission", "Advise client on the notice / consultation"), T, [])
      and "terms_of_business" in RP.wanted(stage_job("Valuation", "Send fee proposal and terms of engagement"), T, [])
      and "rle1_answers" in RP.wanted(stage_job("Grants - SFI", "If needed: update land with the RPA (land cover, field boundaries, add land to SBI)"), T, []))
check("terms of business pack leaves once the terms are in the files",
      "terms_of_business" not in RP.wanted(stage_job("Valuation", "Send fee proposal and terms of engagement"), T, ["c1-1 terms of business.pdf"]))

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

"""Report packs: which jobs get one, pre-filled answers, and what the run writes to the List. No network."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from register import report_packs as RP  # noqa: E402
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

real = RP.load_templates()
bad = [k for k, t in real.items() for q in t["questions"] if q.get("prefill") and q["prefill"] not in RP.PREFILL]
check("every template's prefill keys are known", not bad)
check("every trigger has a template", all(t["type"] in real for t in RP.load_triggers()))

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

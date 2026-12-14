"""Report pack research: answers go in with their source, never over the master's, never for "Surveyor to decide",
and a pack is only researched again when its evidence changes. No network, no Claude."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from register import pack_research as PR  # noqa: E402

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok = ok and bool(cond)

def pack():
    return {"id": "C1-1|sales_particulars", "job_ref": "C1-1", "type": "sales_particulars", "report": "Sales particulars", "stage": "s",
            "questions": [{"id": "vendor", "group": "agent", "q": "Vendor", "answer": "Example Farms", "source": "the master spreadsheet (Clients tab)"},
                          {"id": "acres", "group": "client", "q": "How many acres?"},
                          {"id": "tenure", "group": "agent", "q": "Tenure"},
                          {"id": "price", "group": "office", "q": "Surveyor to decide: guide price"}]}

calls = []
def fake_ask(payload, cfg, log):
    calls.append(payload)
    return {"answers": [{"id": "acres", "answer": "42 acres", "source": "Email from the client, 3 Dec 2026 (E4)", "sure": True},
                        {"id": "tenure", "answer": "Freehold", "source": "Title register (F2)", "sure": False},
                        {"id": "price", "answer": "£500,000", "source": "E5", "sure": True},
                        {"id": "vendor", "answer": "Someone else", "source": "E1", "sure": True}]}

rows = lambda wb, tab: {"Jobs": [{"Job ref": "C1-1", "Client ref": "K1"}], "Clients": [{"Client ref": "K1"}]}.get(tab, [])
ref = lambda s: s
PR.digests_for = lambda refs, wb, today, log: {r: {"ref": r, "hash": "h1", "events": []} for r in refs}

packs = {"C1-1|sales_particulars": pack()}
PR.research(packs, {}, None, rows, ref, {}, log=lambda *_: None, ask=fake_ask)
q = {x["id"]: x for x in packs["C1-1|sales_particulars"]["questions"]}
check("sure answer goes in with its source", q["acres"]["answer"] == "42 acres" and "E4" in q["acres"]["source"])
check("unsure answer marked [check]", q["tenure"]["answer"] == "[check] Freehold")
check("never a 'Surveyor to decide' answer, and it is not even asked", "answer" not in q["price"]
      and all(x["id"] != "price" for x in calls[0]["pack"]["questions"]))
check("the master's answer stands", q["vendor"]["answer"] == "Example Farms")
check("site facts not looked up for a pack with no address", calls[0]["site"] == {})

item = {"Task": json.dumps(packs["C1-1|sales_particulars"])}
packs2 = {"C1-1|sales_particulars": pack()}
calls.clear()
PR.research(packs2, {"_report|C1-1|sales_particulars": item}, None, rows, ref, {}, log=lambda *_: None, ask=fake_ask)
check("unchanged evidence: no new research, earlier answers kept", not calls
      and {x["id"]: x for x in packs2["C1-1|sales_particulars"]["questions"]}["acres"]["answer"] == "42 acres")

PR.digests_for = lambda refs, wb, today, log: {r: {"ref": r, "hash": "h2", "events": []} for r in refs}
packs3 = {"C1-1|sales_particulars": pack()}
PR.research(packs3, {"_report|C1-1|sales_particulars": item}, None, rows, ref, {}, log=lambda *_: None, ask=fake_ask)
check("new evidence: researched again", len(calls) == 1)

PR.digests_for = lambda refs, wb, today, log: {}
packs4 = {"C1-1|sales_particulars": pack()}
calls.clear()
PR.research(packs4, {"_report|C1-1|sales_particulars": item}, None, rows, ref, {}, log=lambda *_: None, ask=fake_ask)
check("no evidence on this machine: earlier answers reused, nothing asked", not calls
      and {x["id"]: x for x in packs4["C1-1|sales_particulars"]["questions"]}["acres"]["answer"] == "42 acres")

PR.digests_for = lambda refs, wb, today, log: {r: {"ref": r, "hash": "h3"} for r in refs}
many = {f"C{i}-1|sales_particulars": dict(pack(), id=f"C{i}-1|sales_particulars", job_ref=f"C{i}-1") for i in range(10)}
calls.clear()
PR.research(many, {}, None, lambda wb, tab: [], ref, {}, log=lambda *_: None, ask=fake_ask, cap=3)
check("at most `cap` packs researched a run", len(calls) == 3)

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

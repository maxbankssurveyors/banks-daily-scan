"""All jobs: each job's latest updates from the Timeline (what changed and when). No network."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from register import tasks as T  # noqa: E402

ok = True
def check(name, cond, detail=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (f": {detail}" if detail and not cond else ""))
    ok = ok and bool(cond)

TL = [
    {"Job ref": "C1-1", "Date": "2026-12-01", "Event": "file", "Detail": "C1-1 Site plan.pdf", "Who / party": "Luke Banks"},
    {"Job ref": "C1-1", "Date": "2026-12-14", "Event": "email in", "Detail": "Re: barn photos", "Who / party": "client"},
    {"Job ref": "C1-1", "Date": "2026-12-14", "Event": "email out", "Detail": "Barn photos", "Who / party": "agent/surveyor", "Stage it marks": "Visit site"},
    {"Job ref": "C1-1", "Date": "2026-12-10", "Event": "photos", "Detail": "38 photo(s)"},
    {"Job ref": "c1-1", "Date": "2026-12-09T10:00:00", "Event": "invoice", "Detail": "INV-0335 £400"},
    {"Job ref": "C1-1", "Date": "", "Event": "file", "Detail": "no date"},
    {"Job ref": "C2-1", "Date": "2026-11-02", "Event": "draft", "Detail": "Fee quote"},
    {"Job ref": "", "Date": "2026-12-15", "Event": "file", "Detail": "no job"},
    {"Job ref": "C3-1", "Date": "2026-12-15", "Event": "file", "Detail": "x" * 400},
]
U = T.updates_by_job(TL, T.ref, n=3)
c1 = U.get("C1-1", [])
check("three newest, newest first", [u["date"] for u in c1] == ["2026-12-14", "2026-12-14", "2026-12-10"], c1)
check("same day: the later Timeline row first", c1[0]["what"].startswith("Email out"), c1)
check("email out names the stage it marks", "Visit site" in c1[0]["what"], c1[0])
check("email in says who from", c1[1]["what"] == "Email in from the client: Re: barn photos", c1[1])
check("photos", c1[2]["what"] == "Photos: 38 photo(s)", c1[2])
check("no date and no job left out", "" not in U and all(u["date"] for us in U.values() for u in us))
check("draft is an unsent email", U["C2-1"][0]["what"] == "Draft email (not sent): Fee quote", U["C2-1"])
check("long detail cut", len(U["C3-1"][0]["what"]) <= 160, len(U["C3-1"][0]["what"]))
U5 = T.updates_by_job(TL, T.ref)
check("dates kept to the day", any(u["date"] == "2026-12-09" for u in U5["C1-1"]), U5["C1-1"])

wb = None
tabs = {"Jobs": [{"Job ref": "C1-1", "Job status": "Active", "Instruction name": "Barn"}, {"Job ref": "C9-1", "Job status": "Active"}],
        "Job cards": [], "Clients": [], "Timeline": TL}
orig = T.rows
T.rows = lambda wb, tab: tabs.get(tab, [])
try:
    cards, short = T.job_cards(wb, people={}, xero={})
    XI = {"C1-1": [{"number": "INV-2", "date": "2026-11-20", "total": 600.0, "due": 600.0},
                   {"number": "INV-1", "date": "2026-10-01", "total": 480.0, "due": 0.0},
                   {"number": "INV-3", "date": "2026-11-02", "total": 240.0, "due": 120.0}]}
    cards_x, short_x = T.job_cards(wb, people={}, xero=XI)
finally:
    T.rows = orig
r1 = next(r for r in short if r["Job ref"] == "C1-1")
check("row has the latest update and its date", r1.get("Updated") == "2026-12-14" and r1.get("Latest update", "").startswith("Email out"), r1)
check("card keeps the recent updates", len(cards["C1-1"].get("Updates", [])) == 5, cards["C1-1"].get("Updates"))
r9 = next(r for r in short if r["Job ref"] == "C9-1")
check("a job with no Timeline rows has no update", not r9.get("Latest update") and not r9.get("Updated"), r9)

rx = next(r for r in short_x if r["Job ref"] == "C1-1")
check("unpaid invoices only, oldest first", [i["number"] for i in rx.get("Unpaid invoices", [])] == ["INV-3", "INV-2"], rx)
check("owed is what is still due", rx.get("Owed £") == 720.0, rx)
check("card has the unpaid invoices too", cards_x["C1-1"].get("Owed £") == 720.0, cards_x["C1-1"])
check("a paid-up job has no debt", "Owed £" not in next(r for r in short_x if r["Job ref"] == "C9-1"))
check("no Xero copy, no debt", "Owed £" not in r1)
check("unreadable amount counts as owed", T.unpaid_invoices([{"number": "X", "date": "", "total": None, "due": None}])[0]["number"] == "X")

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

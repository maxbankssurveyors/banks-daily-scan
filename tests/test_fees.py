"""Fee placeholder checks. No network, made-up data only. Run from the emailsync folder: python tests/test_fees.py"""
import sys, datetime as dt
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from register import fees as F

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

D = dt.date
tab = F.load_table()
check("every service on the master has a row", all(s in tab for s in [
    "Planning - Application / advice", "Valuation", "Landlord & tenant", "Grants - SFI", "Grants - FETF",
    "Utilities & compensation - Gas, electric, water, telecoms", "Agency - sale / letting", "Expert witness", ""]))

new, old = D(2026, 11, 15), D(2026, 11, 14)
check("new grant fee: £400 + 2.5% of the award", F.estimate("Grants - SFI", new, (40000, "a.pdf"), tab)[0] == 1400)
check("old grant fee: £350 + 2% of the award", F.estimate("Grants - SFI", old, (40000, "a.pdf"), tab)[0] == 1150)
check("no start date counts as old fees", F.estimate("Grants - SFI", None, (40000, "a.pdf"), tab)[0] == 1150)
amt, basis, weak = F.estimate("Grants - FETF", new, None, tab)
check("award unknown: never below the submission fee", amt == 400 and "submission-fee floor" in basis and "unknown" in basis)
check("award unknown, old fees: typical job if above the floor", F.estimate("Grants - Countryside Stewardship Capital", old, None, tab)[0] == 900)
amt, basis, weak = F.estimate("Valuation", None, None, tab)
check("other services: typical billed job", amt == 800 and "25 past jobs" in basis and not weak)
check("basis quotes the pricing strategy", "pricing strategy: £750 to £1,500" in basis)
check("thin history is marked weak", F.estimate("Expert witness", None, None, tab)[2] is True)
amt, basis, weak = F.estimate(None, None, None, tab)
check("no service: all-jobs median, weak", amt == 750 and weak and "service not set" in basis)

facts = [
    {"Job ref": "C1-1", "Fact": "money", "Value": "94,888.20", "Evidence (sentence)": "Your agreement total is £94,888.20.", "Source file": "x/C1-1 - Award Letter.pdf"},
    {"Job ref": "C1-1", "Fact": "money", "Value": "350", "Evidence (sentence)": "a submission fee of £350 plus VAT", "Source file": "x/C1-1 - Advice Letter.pdf"},
    {"Job ref": "C2-1", "Fact": "money", "Value": "10,000", "Evidence (sentence)": "2% of £10,000: £200.00 (payable upon successful award of grant)", "Source file": "x/C2-1 - SFI Letter.pdf"},
    {"Job ref": "C3-1", "Fact": "area", "Value": "120 ha", "Evidence (sentence)": "total agreement value", "Source file": "y.pdf"},
]
aw = F.awards(facts)
check("award read from the award letter", aw.get("C1-1") == (94888.20, "C1-1 - Award Letter.pdf"))
check("worked examples in fee letters are not awards", "C2-1" not in aw and "C3-1" not in aw)

jobs = [
    {"Job ref": "C1-1", "Job status": "Active", "Service (standard)": "Grants - Countryside Stewardship Capital", "Fee / value £": None},
    {"Job ref": "C4-1", "Job status": "Active", "Service (standard)": "Valuation", "Fee / value £": 1500},
    {"Job ref": "C5-1", "Job status": "Complete", "Service (standard)": "Valuation", "Fee / value £": None},
]
cols = F.fee_columns(jobs, facts, {"C1-1": old}, tab)
check("fee columns: estimate with its basis", cols["C1-1"][0] == round(350 + 0.02 * 94888.20) and "Award Letter" in cols["C1-1"][1])
check("typed fee or not Active: no estimate", set(cols) == {"C1-1"})

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

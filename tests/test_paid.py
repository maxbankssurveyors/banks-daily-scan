"""test_paid.py - a job is Complete only once its invoices are fully paid in Xero (no data, no network):
python tests/test_paid.py
"""
import sys, tempfile, csv
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R))
from shared import paid as P
from shared.xero import FIELDS
import mail_layer as ML

def check(ok, name):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok: raise SystemExit(1)

d = Path(tempfile.mkdtemp()); f = d / "xero_invoices.csv"
with open(f, "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh); w.writerow(FIELDS)
    w.writerow(["INV-1", "C1-1 grant claim", "A", "2026-06-01", "PAID", 400, 80, 480, 0])
    w.writerow(["INV-2", "C2-1", "B", "2026-07-01", "PAID", 400, 80, 480, 0])
    w.writerow(["INV-3", "C2-1 balance", "B", "2026-08-01", "AUTHORISED", 100, 20, 120, 120])
    w.writerow(["INV-4", "C3-1", "C", "2026-09-01", "AUTHORISED", 100, 20, 120, 60])   # part paid
    w.writerow(["INV-5", "no job here", "D", "2026-09-01", "PAID", 1, 0, 1, 0])
    w.writerow(["INV-6", "C6-1", "E", "2026-09-01", "PAID", 1, 0, 1, "x"])             # unreadable amount
import datetime as dt
NOW = dt.datetime.now(dt.timezone.utc)
(d / "xero_fetched.txt").write_text(NOW.isoformat(), encoding="utf-8")   # read from Xero just now
x = P.load(f)
check(x.fetched is not None and abs((x.fetched - NOW).total_seconds()) < 1, "the copy's read time comes from xero_fetched.txt")
check(set(x) == {"C1-1", "C2-1", "C3-1", "C6-1"}, "Xero rows are keyed by the job ref in their Reference; rows without one are left out")
s, a = P.payment_state("C1-1", x)
check(s == "Complete" and "fee" in a.lower() and "Luke" not in a, "every Xero invoice paid, no fee typed: Complete, and the action says the fee is missing")
check(P.payment_state("C1-1", x, fee=400) == ("Complete", ""), "paid and invoiced ex VAT covers the typed fee: Complete")
check(P.payment_state("C1-1", x, fee=400.01) == ("Complete", ""), "1p short is within tolerance: Complete")
s, a = P.payment_state("C1-1", x, fee=1000)
check(s == "To invoice" and "£600.00" in a and "remaining" in a, "paid but invoiced under the fee: To invoice the remaining £600 (ex VAT, not the £480 gross)")
check(P.payment_state("C1-1", x, fee="£1,000")[0] == "To invoice", "a typed fee as text is read")
check(P.payment_state("C1-1", x, fee=480)[0] == "To invoice", "the fee is ex VAT: £480 gross on a £400 net invoice does not cover £480")
s, a = P.payment_state("C2-1", x)
check(s == "Awaiting payment" and "£120.00" in a and "INV-3" in a, "one invoice still due: Awaiting payment, with the amount and number")
check(P.payment_state("C3-1", x)[0] == "Awaiting payment", "a part-paid invoice is not paid")
check(P.payment_state("C6-1", x)[0] == "Awaiting payment", "an unreadable amount due never counts as paid")
s, a = P.payment_state("C9-1", x)
check(s == "To invoice" and "surveyor" in a and "Luke" not in a and "no fee" in a, "no invoice anywhere: To invoice, fee from the surveyor (a role)")
check("£750.00" in P.payment_state("C9-1", x, fee=750)[1], "no invoice, fee typed: the action names the fee")
s, a = P.payment_state("C9-1", x, [("0137", "02/10/2023")])
check(s == "Payment not confirmed" and "0137" in a, "an old fee account Xero has no record of: Payment not confirmed")
check(P.payment_state("C1-1", x, [("0137", "02/10/2023")])[0] == "Payment not confirmed", "Xero paid, but an older fee account unproven: still not Complete")
check(P.payment_state("C1-1", x, [("INV-1", "2026-06-01")])[0] == "Complete", "a fee account that is the same Xero invoice is covered")
check(P.load(d / "missing.csv") == {} and P.payment_state("C1-1", {})[0] == "To invoice", "no Xero copy: nothing is Complete")
# a stale or undated Xero copy never moves a job to Complete
old = P.load(f); old.fetched = NOW - dt.timedelta(days=3)
s, a = P.payment_state("C1-1", old, fee=400)
check(s == "Payment not confirmed" and "3 days old" in a and "admin" in a, "Xero copy 3 days old: not Complete, ask admin to check the connection")
check(P.payment_state("C1-1", old, fee=400, prev="Awaiting payment")[0] == "Awaiting payment", "stale copy: the last payment status is kept")
check(P.payment_state("C1-1", old, fee=400, prev="Complete")[0] == "Complete", "stale copy: a job already Complete stays so")
check(P.payment_state("C1-1", old, fee=400, prev="Active")[0] == "Payment not confirmed", "stale copy, last status not a payment one: Payment not confirmed")
check(P.payment_state("C2-1", old)[0] == "Awaiting payment", "stale copy still shows money due")
check(P.payment_state("C1-1", dict(x), fee=400)[0] == "Payment not confirmed", "copy with no read time: not Complete")
fresh = P.load(f); fresh.fetched = NOW - dt.timedelta(days=1, hours=23)
check(P.payment_state("C1-1", fresh, fee=400)[0] == "Complete", "copy under 2 days old: Complete")
(d / "xero_fetched.txt").unlink()
check(P.load(f).fetched is None and P.payment_state("C1-1", P.load(f), fee=400)[0] == "Payment not confirmed", "no xero_fetched.txt: age unknown, not Complete")

# human fees come only from the typed "Fee / value £" column on the master's Jobs tab
from openpyxl import Workbook
wb = Workbook(); ws = wb.active; ws.title = "Jobs"
ws.append(["Job ref", "Fee / value £", "Fee estimate £"])
ws.append(["C1-1", 400, 999]); ws.append(["C 2-1", "£1,250", 999]); ws.append(["C3-1", None, 999]); ws.append(["C4-1", "tbc", 999])
wb.save(d / "live.xlsx")
check(P.human_fees(d / "live.xlsx") == {"C1-1": 400.0, "C2-1": 1250.0}, "fees: typed column only, never the estimate; blanks and text left out")
check(P.human_fees(d / "none.xlsx") == {} and P.human_fees(None) == {}, "no master: no fees")
for s in P.PAYMENT_STATUSES:
    check(ML.takes_mail(dict(status=s, last_activity="2026-11-01"), __import__("datetime").date(2026, 12, 8)), f"{s}: recent job still takes email")
print("ALL PASS")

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
x = P.load(f)
check(set(x) == {"C1-1", "C2-1", "C3-1", "C6-1"}, "Xero rows are keyed by the job ref in their Reference; rows without one are left out")
check(P.payment_state("C1-1", x) == ("Complete", ""), "every Xero invoice paid: Complete")
s, a = P.payment_state("C2-1", x)
check(s == "Awaiting payment" and "£120.00" in a and "INV-3" in a, "one invoice still due: Awaiting payment, with the amount and number")
check(P.payment_state("C3-1", x)[0] == "Awaiting payment", "a part-paid invoice is not paid")
check(P.payment_state("C6-1", x)[0] == "Awaiting payment", "an unreadable amount due never counts as paid")
check(P.payment_state("C9-1", x)[0] == "To invoice", "no invoice anywhere: To invoice")
s, a = P.payment_state("C9-1", x, [("0137", "02/10/2023")])
check(s == "Payment not confirmed" and "0137" in a, "an old fee account Xero has no record of: Payment not confirmed")
check(P.payment_state("C1-1", x, [("0137", "02/10/2023")])[0] == "Payment not confirmed", "Xero paid, but an older fee account unproven: still not Complete")
check(P.payment_state("C1-1", x, [("INV-1", "2026-06-01")])[0] == "Complete", "a fee account that is the same Xero invoice is covered")
check(P.load(d / "missing.csv") == {} and P.payment_state("C1-1", {})[0] == "To invoice", "no Xero copy: nothing is Complete")
for s in P.PAYMENT_STATUSES:
    check(ML.takes_mail(dict(status=s, last_activity="2026-11-01"), __import__("datetime").date(2026, 12, 8)), f"{s}: recent job still takes email")
print("ALL PASS")

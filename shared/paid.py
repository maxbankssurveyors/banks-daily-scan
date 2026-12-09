"""shared/paid.py - a job is Complete only once its invoices are fully paid, and Xero is the only proof of payment.

Rule (Maxwell, 8 Dec 2026: "don't assume a job is complete until the invoice is fully paid"):
- Reaching the last task and going quiet is not enough. The job also needs at least one invoice in Xero (sales
  invoice whose Reference carries the job ref), every one of them with nothing left to pay, and no fee account
  from before Xero that Xero cannot vouch for.
- Otherwise the job takes a payment status instead of Complete, and says what to do:
    "To invoice"             - no invoice at all
    "Awaiting payment"       - Xero shows money still due
    "Payment not confirmed"  - invoiced on an old fee account (before Xero) or Xero has no record: ask
- No Xero copy at all means nothing is proven paid, so nothing is Complete.
Read only: this reads output/xero_invoices.csv, written by `python -m shared.xero fetch`.
"""
import csv
from pathlib import Path

from shared.xero import COPY, _ref

PAYMENT_STATUSES = ("To invoice", "Awaiting payment", "Payment not confirmed")


def load(path=COPY):
    """{job ref: [{"number", "date", "status", "total", "due"}]} from the Xero copy; {} when there is none."""
    out = {}
    try:
        f = open(path, newline="", encoding="utf-8")
    except OSError:
        return out
    with f:
        for r in csv.DictReader(f):
            job = _ref(r.get("reference"))
            if not job: continue
            def num(k):
                try: return float(r.get(k) or 0)
                except ValueError: return None   # unreadable amount: never counts as paid
            out.setdefault(job, []).append(dict(number=r.get("invoice_number") or "", date=r.get("invoice_date") or "",
                                                status=(r.get("status") or "").upper(), total=num("amount_total"), due=num("amount_due")))
    return out


def _gbp(x):
    return f"£{x:,.2f}"


def payment_state(job, xero, old_invoices=()):
    """-> (status, next action). status is "Complete" or one of PAYMENT_STATUSES.
    xero: load()'s dict. old_invoices: [(number, date)] fee accounts for this job from before Xero (invoices.csv)."""
    xs = xero.get(job, [])
    due = [x for x in xs if x["due"] is None or x["due"] > 0.005 or x["status"] not in ("PAID",)]
    if due:
        owed = sum(x["due"] or 0 for x in due)
        nums = ", ".join(f"{x['number']} ({x['date']})" for x in due[:3])
        return "Awaiting payment", f"Chase payment: {_gbp(owed)} still due on {nums}"
    old = [(n, d) for n, d in old_invoices if not any(n and n == x["number"] for x in xs)]
    if old:
        nums = ", ".join(f"{n or 'no number'} ({d})" for n, d in old[:3])
        return "Payment not confirmed", f"Check fee account {nums} was paid: it is not in Xero"
    if not xs:
        return "To invoice", "Invoice the client: no invoice found (fee from Luke)"
    return "Complete", ""

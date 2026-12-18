"""shared/paid.py - a job is Complete only once its invoices are fully paid, and Xero is the only proof of payment.

Rule (Maxwell, 8 Dec 2026: "don't assume a job is complete until the invoice is fully paid"):
- Reaching the last task and going quiet is not enough. The job also needs at least one invoice in Xero (sales
  invoice whose Reference carries the job ref), every one of them with nothing left to pay, and no fee account
  from before Xero that Xero cannot vouch for.
- When the human-typed fee ("Fee / value £" on the master's Jobs tab) is known, the invoices must also cover it:
  their total ex VAT (Xero's amount_net) at least the fee, to the penny. Paid but short is part billed: "To invoice"
  with the remaining amount. Fees are only ever the typed column, never an estimate or a placeholder.
- The Xero copy must be fresh: read from Xero in the last STALE_DAYS days (output/xero_fetched.txt). An older copy,
  or one whose age is not known, never moves a job to Complete; the job keeps its last payment status and the
  admin is asked to check the Xero connection.
- Otherwise the job takes a payment status instead of Complete, and says what to do:
    "To invoice"             - no invoice at all, or invoiced less than the fee (part billed)
    "Awaiting payment"       - Xero shows money still due
    "Payment not confirmed"  - invoiced on an old fee account (before Xero), Xero has no record, or the Xero copy is stale
- No Xero copy at all means nothing is proven paid, so nothing is Complete.
Read only: this reads output/xero_invoices.csv, written by `python -m shared.xero fetch`.
"""
import csv
import datetime as dt
from pathlib import Path

from shared.xero import COPY, _ref, fetched_at

PAYMENT_STATUSES = ("To invoice", "Awaiting payment", "Payment not confirmed")
STALE_DAYS = 2      # a Xero copy older than this never makes a job Complete
TOLERANCE = 0.01    # 1p: invoiced ex VAT may fall this far short of the fee and still cover it


class XeroCopy(dict):
    """load()'s {job ref: [invoices]}, plus `fetched`: when the copy was read from Xero (aware UTC), or None."""
    fetched = None


def load(path=COPY):
    """{job ref: [{"number", "date", "status", "net", "total", "due"}]} from the Xero copy; empty when there is none.
    The result's .fetched says when the copy was read from Xero (None if not known)."""
    out = XeroCopy()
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
                                                status=(r.get("status") or "").upper(), net=num("amount_net"),
                                                total=num("amount_total"), due=num("amount_due")))
    out.fetched = fetched_at(path)
    return out


def _money(v):
    """A typed fee cell -> float, or None when blank, zero or unreadable."""
    if isinstance(v, (int, float)) and not isinstance(v, bool): x = float(v)
    else:
        s = str(v or "").replace("£", "").replace(",", "").strip()
        try: x = float(s.split()[0]) if s else None
        except ValueError: x = None
    return x if x and x > 0 else None


def human_fees(master_path):
    """{job ref: fee £} from the master's Jobs tab, human-typed "Fee / value £" only (never the grey estimate).
    {} when there is no file or it cannot be read. Read only."""
    import os
    if not master_path or not os.path.exists(master_path): return {}
    try:
        from openpyxl import load_workbook
        wb = load_workbook(master_path, read_only=True, data_only=True)
    except Exception:
        return {}
    try:
        if "Jobs" not in wb.sheetnames: return {}
        it = wb["Jobs"].iter_rows(values_only=True)
        head = [str(h or "").strip() for h in next(it, ())]
        if "Job ref" not in head or "Fee / value £" not in head: return {}
        i, k = head.index("Job ref"), head.index("Fee / value £")
        out = {}
        for r in it:
            jr = _ref(r[i] if i < len(r) else None)
            fee = _money(r[k] if k < len(r) else None)
            if jr and fee: out[jr] = fee
        return out
    finally:
        wb.close()


def _gbp(x):
    return f"£{x:,.2f}"


def _age_days(xero, now=None):
    """Whole days since the Xero copy was read, or None when not known."""
    fetched = getattr(xero, "fetched", None)
    if fetched is None: return None
    now = now or dt.datetime.now(dt.timezone.utc)
    return max((now - fetched).total_seconds() / 86400, 0.0)


def payment_state(job, xero, old_invoices=(), fee=None, prev=None, now=None):
    """-> (status, next action). status is "Complete" or one of PAYMENT_STATUSES.
    xero: load()'s dict. old_invoices: [(number, date)] fee accounts for this job from before Xero (invoices.csv).
    fee: the human-typed "Fee / value £" for the job, or None when none is typed (human_fees()).
    prev: the job's status from the last run: kept when the Xero copy is too old to prove anything new.
    now: aware UTC datetime for the age of the Xero copy (tests)."""
    fee = _money(fee)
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
        if fee: return "To invoice", f"Invoice the client {_gbp(fee)} + VAT: no invoice found (fee from the surveyor)"
        return "To invoice", "Invoice the client: no invoice found and no fee typed on the master (fee from the surveyor)"
    if fee:
        unread = [x for x in xs if x.get("net") is None]
        if unread:
            nums = ", ".join(f"{x['number']} ({x['date']})" for x in unread[:3])
            return "Payment not confirmed", f"Check invoice {nums} in Xero: its amount ex VAT cannot be read"
        billed = sum(x["net"] for x in xs)
        if billed < fee - TOLERANCE:
            return "To invoice", f"Invoice the remaining {_gbp(fee - billed)} + VAT: {_gbp(billed)} of the {_gbp(fee)} fee invoiced"
    age = _age_days(xero, now)
    if age is None or age > STALE_DAYS:
        keep = prev if prev in PAYMENT_STATUSES + ("Complete",) else "Payment not confirmed"
        why = "Xero data age is not known" if age is None else f"Xero data is {int(age)} days old"
        return keep, f"{why}: check the Xero connection (admin)"
    if not fee:
        return "Complete", "No fee typed on the master: check the invoices cover the fee (surveyor)"
    return "Complete", ""

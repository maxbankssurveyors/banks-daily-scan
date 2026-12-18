"""
fees.py - a fee placeholder for every Active job with no typed fee (agent 1, Data and Registrar).

The placeholder goes in two grey agent columns on Jobs, "Fee estimate £" and "Fee basis". It is a guide for
priority and forecasts only. The Invoice agent may only ever use "Fee / value £", the figure a person typed:
an estimate is never invoiced (Maxwell, 7 Dec 2026).

How a placeholder is worked out, in this order:
1. Grant jobs with a known award (an award letter on the Facts tab):
   £400 + 2.5% of the award for jobs that started on or after 15 Nov 2026, else £350 + 2%.
   A job starts on its first date on the Timeline tab (Created is Monday's import date, so it is not used).
2. Otherwise the service's typical billed total per job (config/fee_placeholders.csv), and for grants never
   below that era's submission fee.
3. A service with fewer than 5 billed jobs, or no service, is marked weak.
The basis also quotes the firm's indicative price for that kind of work, from the pricing strategy
(SharePoint, next to the master: "PRICING STRATEGY - WORKING COPY.docx"), copied into the table's
pricing_strategy column. Those prices are for new work, so the placeholder stays on what jobs have billed.
"""
import csv
import datetime as dt
import re
from pathlib import Path
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # shared/ lives at the repo root
from shared.status import is_live   # noqa: E402  live = Job status Active only

CFG = Path(__file__).resolve().parent.parent / "config"
NEW_FEES_FROM = dt.date(2026, 11, 15)
GRANT = {"new": (400.0, 0.025), "old": (350.0, 0.02)}
AWARD = re.compile(r"agreement (value|total)|total agreement|award(ed)? (value|total)|agreement is worth", re.I)

def load_table(cfg_dir=CFG):
    with open(Path(cfg_dir) / "fee_placeholders.csv", encoding="utf-8") as f:
        return {(r["service"] or "").strip(): r for r in csv.DictReader(f)}

def money(v):
    m = re.search(r"([\d,]+(?:\.\d+)?)", str(v or "").replace("£", ""))
    try: return float(m.group(1).replace(",", "")) if m else None
    except ValueError: return None

def awards(facts):
    """facts: Facts tab rows -> {job ref: (award £, source file)} from award letters."""
    out = {}
    for f in facts:
        if str(f.get("Fact") or "") != "money": continue
        ev, src = str(f.get("Evidence (sentence)") or ""), str(f.get("Source file") or "")
        if not AWARD.search(ev): continue
        amt = money(f.get("Value"))
        if amt and amt >= 1000 and amt > out.get(f.get("Job ref"), (0,))[0]:
            out[f.get("Job ref")] = (amt, src.rsplit("/", 1)[-1])
    return out

def era(start):
    return "new" if start and start >= NEW_FEES_FROM else "old"

def estimate(service, start=None, award=None, table=None):
    """-> (£ ex VAT, basis in words, weak?)."""
    amt, basis, weak = _estimate(service, start, award, table)
    row = (table if table is not None else load_table()).get((service or "").strip()) or {}
    if (row.get("pricing_strategy") or "").strip() and not award:
        basis += f"; pricing strategy: {row['pricing_strategy'].strip()}"
    return amt, basis, weak

def _estimate(service, start=None, award=None, table=None):
    table = table if table is not None else load_table()
    service = (service or "").strip()
    row = table.get(service) or table.get("")
    base, n = float(row["placeholder_gbp"]), row.get("billed_jobs") or "0"
    weak = (row.get("weak") or "").lower() == "yes"
    if service.startswith("Grants"):
        e = era(start)
        sub, pct = GRANT[e]
        when = "started on or after 15 Nov 2026" if e == "new" else "started before 15 Nov 2026"
        if award:
            amt, src = award
            return round(sub + pct * amt), f"grant: £{sub:,.0f} + {pct:.1%} x award £{amt:,.0f} ({src}); {when}", False
        val = max(base, sub)
        floor = " (submission-fee floor)" if val > base else ""
        return val, f"grant, award amount unknown: typical {service[9:]} job £{base:,.0f}{floor}; {when}", weak
    if not service:
        return base, "service not set: median of all billed jobs", True
    return base, f"typical {service} job ({n} past jobs){'; weak' if weak else ''}", weak

def fee_columns(jobs, facts, starts, table=None):
    """-> {job ref: (estimate, basis)} for Active jobs with no typed fee."""
    table = table if table is not None else load_table()
    aw, out = awards(facts), {}
    for j in jobs:
        if not is_live(j.get("Job status")) or money(j.get("Fee / value £")): continue
        ref = j.get("Job ref")
        amt, basis, _ = estimate(j.get("Service (standard)"), starts.get(ref), aw.get(ref), table)
        out[ref] = (amt, basis)
    return out

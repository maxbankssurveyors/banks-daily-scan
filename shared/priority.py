"""
priority.py - one score for every task: the money the firm stands to lose for each day the task waits,
divided by the hours it takes to do (cost of delay per hour, "weighted shortest job first").

    Priority (£/h) = Cost of delay (£/day) / Effort (hours)

Pure functions only: no files, no network. register/tasks.py builds the tasks and calls these.

A task is a dict. The fields used here:
    kind        respond | prospect | chase | bill | build | admin | review | check
    value       £ at stake on the job (unbilled fee; typed fee if there is one, else the estimate)
    estimated   True if value comes from a fee estimate (the Why line then says "(estimate)")
    client_value  £ the client billed in the last 3 years (respond-to-client tasks only, once per client)
    waited      days the other side has waited on us (respond), or we have waited on them (chase)
    cadence     days before a chase is due (chase only)
    due         date the work must be done by (optional)
    loss        share of value lost if the due date is missed (from the policy: statutory, grant, client, internal)
    days_needed working days the work still needs before the due date (default: effort / hours a day)
    effort      hours (default: the policy effort for the kind)
    unblocked   £/day of cost of delay of tasks that wait on this one (optional)
    reason      a short sentence that leads the Why line (optional; check tasks use it)
    fee         the job's whole fee (optional; the Why line then says when part is already billed)
The policy values, and how they were worked out, are in POLICY below and in AGENTS.md.
"""
import datetime as dt
import math

# Starting policy. Each value can be overridden from the Rules tab policy table (policy_from_rules).
POLICY = {
    "loss_statutory": 1.0,      # statutory or appeal deadline missed: the matter is lost
    "loss_grant_round": 1.0,    # grant round or RPA submission window missed
    "loss_client_date": 0.3,    # date agreed with the client (the Deadline column)
    "loss_internal": 0.1,       # our own target
    "loss_card_target": 0.1,    # the job card's "(by ...)" date for its next action: our own target too
    "loss_month_end": 0.3,      # share of an unbilled fee pushed into a later month if not billed this month
    "client_patience": 0.005,   # share of value at risk per day a reply is owed, after the grace days
    "grace_days": 2,            # measured: 2 in 3 client emails are answered the same or next day
    "wait_cap_days": 30,        # measured: 9 in 10 replies go within 26 days; older "reply owed" items are stale
    "stale_deadline_days": 14,  # a deadline passed more than this long ago is probably out of date
    "prospect_patience": 0.10,  # share of a new enquiry's value lost per day without a reply
    "billing_rate": 0.002,      # share of an unbilled fee lost per day the bill waits
    "hours_a_day": 7.5,
}
EFFORT = {"respond": 0.25, "prospect": 0.5, "chase": 0.1, "bill": 0.25, "build": 4.0, "admin": 0.25,
          "review": 0.5, "check": 0.1, "new instruction": 1.0}


# ---------------------------------------------------------------- working days (England and Wales)
def _easter(y):
    a, b, c = y % 19, y // 100, y % 100
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return dt.date(y, month, day + 1)

def _sub(d, taken):
    """The weekday a weekend bank holiday moves to."""
    while d.weekday() >= 5 or d in taken: d += dt.timedelta(days=1)
    return d

def bank_holidays(y):
    """England and Wales bank holidays for year y (the regular ones; one-off holidays are not included)."""
    out = set()
    out.add(_sub(dt.date(y, 1, 1), out))
    e = _easter(y)
    out |= {e - dt.timedelta(days=2), e + dt.timedelta(days=1)}
    first_may = dt.date(y, 5, 1)
    out.add(first_may + dt.timedelta(days=(7 - first_may.weekday()) % 7))
    for month, start in ((5, 31), (8, 31)):          # last Monday of May and of August
        d = dt.date(y, month, start)
        out.add(d - dt.timedelta(days=d.weekday()))
    xmas = _sub(dt.date(y, 12, 25), out); out.add(xmas)
    out.add(_sub(dt.date(y, 12, 26), out))
    return out

def is_working_day(d):
    return d.weekday() < 5 and d not in bank_holidays(d.year)

def working_days(a, b):
    """Working days after a, up to and including b. Negative if b is before a."""
    if b == a: return 0
    step, sign = (1, 1) if b > a else (-1, -1)
    n, d = 0, a
    while d != b:
        d += dt.timedelta(days=step)
        if sign > 0 and is_working_day(d): n += 1
        if sign < 0 and is_working_day(d + dt.timedelta(days=1)): n -= 1
    return n

def month_end(today):
    nxt = (today.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    d = nxt - dt.timedelta(days=1)
    while not is_working_day(d): d -= dt.timedelta(days=1)
    return d

def slack_days(today, due, days_needed=0):
    """Working days left before due, less the days the work still needs."""
    return working_days(today, due) - days_needed


# ---------------------------------------------------------------- policy
def _num(v):
    try: return float(str(v).replace("%", "").replace("£", "").replace(",", "").strip())
    except (TypeError, ValueError): return None

def policy_from_rules(rows, base=None):
    """rows: dicts with 'Policy' (a POLICY key or 'effort <kind>') and 'Value'. Unknown or blank rows are
    ignored, so a typo on the Rules tab can never break the run. Percentages may be typed as '0.5%'."""
    pol, eff = dict(base or POLICY), dict(EFFORT)
    for r in rows or []:
        k = str(r.get("Policy") or "").strip().lower().replace(" ", "_")
        v = _num(r.get("Value"))
        if v is None or not k: continue
        if "%" in str(r.get("Value")): v /= 100
        if k.startswith("effort_") and k[7:].replace("_", " ") in eff: eff[k[7:].replace("_", " ")] = v
        elif k in pol: pol[k] = v
    pol["effort"] = eff
    return pol


# ---------------------------------------------------------------- the formula
def _gbp(x): return f"£{x:,.0f}"

def cost_of_delay(t, policy=None, today=None):
    """-> (£ per day, list of the parts in words). today is needed for due dates and the month-end clock."""
    p = policy or policy_from_rules([])
    kind, v = t["kind"], max(float(t.get("value") or 0), 0.0)
    cap, parts = p["wait_cap_days"], []
    cod = 0.0
    if kind == "respond":
        cv = float(t.get("client_value") or 0)
        days = max(0.0, min(float(t.get("waited") or 0), cap) - p["grace_days"])
        cod = (v + cv) * p["client_patience"] * days
        parts.append(f"waited {int(t.get('waited') or 0)} days ({int(p['grace_days'])} free)")
    elif kind == "prospect":
        days = max(1.0, min(float(t.get("waited") or 0), 1 / p["prospect_patience"]))
        cod = v * p["prospect_patience"] * days
        parts.append(f"enquiry {int(t.get('waited') or 0)} days old")
    elif kind == "chase":
        over = max(0.0, min(float(t.get("waited") or 0), cap) - float(t.get("cadence") or 0))
        cod = v * p["billing_rate"] * over
        parts.append(f"no reply for {int(t.get('waited') or 0)} days, chase due after {int(t.get('cadence') or 0)}")
    elif kind == "bill":
        left = max(working_days(today, month_end(today)), 1) if today else 1
        cod = v * p["billing_rate"] + v * p["loss_month_end"] / left
        parts.append(f"{left} working days to month end")
    elif kind == "check":
        cod = v * p["client_patience"]
    if t.get("due") and kind not in ("check",) and today:
        need = t.get("days_needed")
        if need is None: need = math.ceil(float(t.get("effort") or p["effort"].get(kind, 0.25)) / p["hours_a_day"])
        slack = slack_days(today, t["due"], need)
        loss = float(t.get("loss") or p["loss_internal"])
        cod += v * loss / max(slack, 1)
        parts.append(f"due {t['due']:%d %b}, {slack} days slack" if slack > 0 else f"due {t['due']:%d %b}, no slack left")
    elif kind in ("build", "admin", "review") and today:
        # no date: nobody's clock is running, only drift
        cod += v * p["billing_rate"]
    cod += float(t.get("unblocked") or 0)
    if t.get("unblocked"): parts.append(f"unblocks {_gbp(float(t['unblocked']))}/day of other work")
    return cod, parts

def _day(d, today=None):
    """8 Dec, or 8 Dec 2027 when the year is not this year."""
    s = f"{d.day} {d:%b}"
    return s if today and d.year == today.year else f"{s} {d.year}" if today else s

def why_line(t, policy=None, today=None):
    """The Why line: one or two short plain-English sentences, the reason first, then the money.
    No formula: the working (score £/h, cost of delay) is in the All tasks tab's own columns.
    An estimated fee always says it is an estimate (a placeholder is never presented as fact).
    A task may carry its own reason (t["reason"]), which then comes first."""
    p = policy or policy_from_rules([])
    kind, says = t["kind"], []
    if t.get("reason"): says.append(str(t["reason"]).rstrip(".") + ".")
    w = int(float(t.get("waited") or 0))
    if kind == "respond" and w:
        who = "Client has" if str(t.get("party") or "").startswith("client") else "They have"
        says.append(f"{who} waited {w} day{'s' if w != 1 else ''} for our reply.")
    elif kind == "prospect":
        says.append(f"New enquiry, {w} days old.")
    elif kind == "chase" and w and w > float(t.get("cadence") or 0):
        says.append(f"No reply from them in {w} days (we chase after {int(float(t.get('cadence') or 0))}).")
    elif kind == "bill" and today:
        left = max(working_days(today, month_end(today)), 1)
        says.append(f"Bill before month end: {left} working day{'s' if left != 1 else ''} left.")
    d = t.get("due")
    if d and kind != "check" and today:
        target = "target" in str(t.get("due_label") or "")
        if d < today: says.append(f"{'Target date' if target else 'Deadline'} was {_day(d, today)}.")
        elif d == today: says.append("Due today.")
        else: says.append(f"Due {_day(d, today)}{' (our target)' if target else ''}.")
    if t.get("unblocked"): says.append("Other work waits on this.")
    v, fee = max(float(t.get("value") or 0), 0.0), float(t.get("fee") or 0)
    if not v: says.append("Fee already billed.")
    elif t.get("estimated"): says.append(f"About {_gbp(v)} fee on this job (estimate).")
    elif fee and v < fee - 0.5: says.append(f"{_gbp(v)} still to bill on this job.")
    else: says.append(f"{_gbp(v)} fee on this job.")
    if t.get("client_value") and kind == "respond":
        says.append(f"We have billed this client {_gbp(float(t['client_value']))} in 3 years.")
    return " ".join(says)

def priority(t, policy=None, today=None):
    """-> (£ per hour, the Why line)."""
    p = policy or policy_from_rules([])
    effort = float(t.get("effort") or p["effort"].get(t["kind"], 0.25))
    cod, _ = cost_of_delay(t, p, today)
    score = cod / effort if effort > 0 else 0.0
    return score, why_line(t, p, today)


def pick_board(tasks, hours, max_tasks=40, quick_share=1/3, quick_effort=1.0):
    """Today's board. Cost of delay per hour always puts 6-minute tasks first, so with the board ranked on
    score alone the day's real work (drafting, drawing, reports) would never appear. So the board has two lanes:
    - quick tasks (under quick_effort hours: replies, chases, bills, checks) fill up to quick_share of the hours;
    - longer work fills the rest, best first;
    - if either lane runs short, the other tops it up; at most max_tasks cards (one written brief each).
    Within each lane the order is the score. Tasks must carry 'score' and 'effort'."""
    ranked = sorted(tasks, key=lambda t: -t["score"])
    quick = [t for t in ranked if float(t["effort"]) < quick_effort]
    long_ = [t for t in ranked if float(t["effort"]) >= quick_effort]
    out, used = [], 0.0
    def take(pool, limit):
        nonlocal used
        for t in pool:
            if used >= limit - 1e-6 or len(out) >= max_tasks: break
            if t in out: continue
            out.append(t); used += float(t["effort"])
    take(long_, hours * (1 - quick_share))   # longer work first, so its cards are kept
    take(quick, hours)
    take(long_, hours)
    return sorted(out, key=lambda t: -t["score"])

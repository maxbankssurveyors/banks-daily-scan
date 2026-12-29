"""plan.py - which job comes first, and what fits in each person's day (Luke, 28 Dec 2026).

Order: 1 a fixed deadline within 7 days (legal, council, appeal, grant), soonest first, whatever the fee;
2 a date we promised a client, within 7 days or up to 14 days late; 3 someone waiting on our reply, longest first;
4 everything else by fee value. On the same day the quicker one goes first.
The day is filled by time, not by number of jobs: at most 3 bigger jobs (over 30 minutes) each, quick ones fill the
rest, and 15% of the day is left free for calls and new work.
Pure functions. The page does the same sums with staff's changes during the day (desk/public/day.js);
tests/plan_cases.json is run against both, so they cannot drift.
"""
import datetime as dt
import re

SOON = 7            # days: a fixed deadline this close goes to the top
STALE = 14          # days: a promised date passed longer ago than this is probably out of date
BIG = 0.5           # hours: anything longer is a "bigger job"
MAX_BIG = 3
SHARE = 0.85        # of the day is planned; the rest is for calls and new work

# ---------------------------------------------------------------- the job card's key date
_KEY = re.compile(r"^\s*(\d{4}-\d{2}-\d{2}|\d{1,2} [A-Za-z]+ \d{4})\s+[–-]\s+(.+?)\s*(\(this date has passed\))?\s*$", re.S)
_ACT = re.compile(r"\b(to (serve|appeal|submit|tell|accept|claim|object|respond|reply|file|lodge|send|give|return|comment)|"
                  r"serve (the |a )?notice|accept[- ]by|appeal against|appeal (window|deadline|must|by)|our (appeal|claim|response))\b", re.I)
# grant dates as the job cards word them: the offer's accept-by date, the claim date and the works completion date
_GRANT = re.compile(r"\b(accept[- ]by|accept(ing|ed)?\b[^.;]{0,60}\b(offer|evidence)|offer had to be accepted|claim evidence|"
                    r"evidence for the [\w ]{0,20}claim|(send|sending|withdraw)\b[^.;]{0,20}\bclaim|claim deadline|"
                    r"(works?|roof) (has to|must|to|(is|are) due to) be (finished|completed)|completion date|"
                    r"agency('s)? (final )?deadline(?! to deci)|agency needs\b[^.;]{0,60}\bby|evidence to reach us|"
                    r"proof that the items were bought is due|sign[- ]by date)\b", re.I)
_MET = re.compile(r"\b(we (have )?(already )?accepted|we (have )?sent our acceptance|so it is met|"
                  r"we (have )?(already )?sent( it| them| this| that)? on \d+)\b", re.I)
_PROVISIONAL = re.compile(r"\bprovisional start date\b", re.I)          # the final agreement sets the real one
_THEIRS = re.compile(r"\b(council|lpa|authority|agency|rpa|rpw|inspector(ate)?)\b.*\b(target|deci(de|ding|sion)|determin\w+|has until|have until)\b|"
                     r"\b(target|determination|decision)( date| due)\b", re.I | re.S)
_FIXED = re.compile(r"\b(notice|tenancy|tribunal|court|statutory|legal|appeal|council|planning|lpa|objections?|representations?|"
                    r"consultation|grants?|rpa|rpw|claims?|offer|scheme|agreement)\b", re.I)
_ENDS = re.compile(r"\b(last day|deadline|expires?|ends?|closes?|window|must|final|no later than)\b", re.I)
_PROMISED = re.compile(r"\b(promised|agreed with|told the client|client (needs|wants|expects))\b", re.I)


def _day(s):
    for f in ("%Y-%m-%d", "%d %b %Y", "%d %B %Y"):
        try: return dt.datetime.strptime(s, f).date()
        except ValueError: pass
    return None


def key_date(note):
    """'31 Dec 2026 – Last day to serve notice' -> (date, 'Last day to serve notice'); anything else -> (None, '')."""
    m = _KEY.match(str(note or ""))
    d = _day(m.group(1)) if m else None
    return (d, m.group(2).strip()) if d else (None, "")


def date_kind(what):
    """'fixed' (we lose the right if we miss it), 'met' (already done), 'theirs' (someone else's target, nothing for us
    to miss), 'promise' (promised to a client) or 'ours' (our own aim)."""
    s = str(what or "")
    if _MET.search(s): return "met"
    if _PROVISIONAL.search(s): return "ours"
    if _GRANT.search(s) or (_ACT.search(s) and _FIXED.search(s)): return "fixed"
    if _THEIRS.search(s): return "theirs"
    if _FIXED.search(s) and _ENDS.search(s): return "fixed"
    return "promise" if _PROMISED.search(s) else "ours"


def job_date(deadline, note, today, staff=None):
    """The one date to show for a job: what staff set on the board, else the Deadline column or the card's key date.
    A fixed key date still to come wins over a later, or already passed, Deadline.
    staff["was"] is the date the run gave when staff changed it: a fixed date the run finds later shows again, unless
    staff's own date comes sooner (the page does the same, day.js withState).
    -> {"date", "kind", "what"} or None."""
    if staff is not None:
        d = _day(str(staff.get("date") or "")[:10])
        run = job_date(deadline, note, today) if "was" in staff else None
        if run and run["kind"] == "fixed" and run["date"] >= today and run["date"].isoformat() != str(staff["was"] or "")[:10] \
                and not (d and today <= d <= run["date"]): return run
        return {"date": d, "kind": "fixed" if staff.get("fixed") else "promise", "what": "set on the board"} if d else None
    kd, what = key_date(note)
    kind = date_kind(what) if kd else None
    if kind == "met":                                   # done already: no date to meet, whatever the Deadline column says
        if deadline == kd: return None
        kd = None
    if deadline and kd == deadline: return {"date": kd, "kind": "promise" if kind == "ours" else kind, "what": what}
    if kd and (not deadline or (kind == "fixed" and kd >= today and (kd < deadline or deadline < today))):
        return {"date": kd, "kind": kind, "what": what}
    return {"date": deadline, "kind": "promise", "what": "the agreed deadline"} if deadline else None


# ---------------------------------------------------------------- the order
def tier(t, today):
    """t: {date, date_kind, replying, waited, value, hours}. -> 1 to 4."""
    d = t.get("date")
    left = (d - today).days if d else None
    if left is not None and t.get("date_kind") == "fixed" and -STALE <= left <= SOON: return 1
    if left is not None and t.get("date_kind") == "promise" and -STALE <= left <= SOON: return 2
    return 3 if t.get("replying") else 4


def order_key(t, today):
    n, h = tier(t, today), float(t["hours"])
    if n <= 2:                                      # soonest first; a fixed date already passed comes after those to come,
        days = (t["date"] - today).days             # the latest one first (it is the likeliest to be saved)
        passed = n == 1 and days < 0
        return (n, passed, abs(days) if passed else days, h, str(t["id"]))
    if n == 3: return (n, -float(t.get("waited") or 0), h, str(t["id"]))
    return (n, -float(t.get("value") or 0), h, str(t["id"]))


def first_key(t, today):
    """order_key for a task as the pipeline makes it (effort, kind)."""
    return order_key(dict(t, hours=t["effort"], replying=t["kind"] == "respond"), today)


class Day:
    """One person's day: what is on it and the time left."""

    def __init__(self, hours):
        self.room, self.used, self.big, self.items = round(float(hours) * SHARE, 4), 0.0, 0, []

    def add(self, t, must=False):
        """Puts t on the day if it fits. must: goes on whatever the time (a fixed deadline, or picked by a person).
        A job longer than the whole day may be the day's first bigger job: it is started, and takes the time left."""
        h, left = float(t["hours"]), self.room - self.used
        big = h > BIG
        starts = big and h > self.room and self.big == 0 and left > BIG
        if not must and ((big and self.big >= MAX_BIG) or (h > left + 1e-6 and not starts)): return False
        self.used += min(h, left) if starts else h
        self.big += big
        self.items.append(t)
        return True


def fill(items, hours, today):
    """One person's items -> (on the day, left over), both in priority order. "picked" items (Do today) go first.
    "claimed" items always go on, in their usual place."""
    day, left = Day(hours), []
    for t in sorted(items, key=lambda t: (not t.get("picked"), order_key(t, today))):
        if not day.add(t, must=bool(t.get("picked") or t.get("claimed")) or tier(t, today) == 1): left.append(t)
    return day.items, left


# ---------------------------------------------------------------- the whole team (the morning board)
def share_out(tasks, team, today, max_cards=60):
    """How much goes on the board. -> [(task, whose time it was counted against)] in priority order; that name is only for the
    sums and is never shown or saved, as people claim their own work (shared/board_list.plan_team). A claimed task is its claimer's, whatever time they have (in or not), and
    gets their time first; admin work goes to the admin staff first,
    then a surveyor; surveying work to the job's owner, or with no owner in the firm to the surveyor with most time left.
    When the owner is off, only a fixed deadline moves to whoever has the most time ("covering")."""
    days = {m["name"]: Day(m["hours"]) for m in team}
    role = {m["name"]: str(m.get("role") or "").lower() for m in team}
    free = lambda r: sorted((n for n in days if role[n] == r), key=lambda n: days[n].used - days[n].room)
    out = []
    for t in sorted(tasks, key=lambda t: (not t.get("picked"), not t.get("claimer"), order_key(t, today))):
        if len(out) >= max_cards: break
        claimer, owner = t.get("claimer"), t.get("owner")
        if claimer and claimer not in days: out.append((t, claimer)); continue     # theirs still: no one else's time
        must = bool(t.get("picked") or claimer) or tier(t, today) == 1
        if claimer: who = [claimer]
        elif t.get("role") == "Admin": who = free("admin") + free("surveying")
        elif owner in days: who = [owner]
        elif owner and not must: continue
        else: who = free("surveying") or free("admin")
        n = next((n for n in who if days[n].add(t)), None)
        if n is None and must and who: n = who[0]; days[n].add(t, must=True)
        if n: out.append((t, n))
    out.sort(key=lambda x: (not x[0].get("picked"), order_key(x[0], today)))      # time given out; now the order to show
    return out, {n: d.used for n, d in days.items()}

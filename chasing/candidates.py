"""
Which jobs are due a chase today. Everything comes from the master spreadsheet (Maxwell, 3 Dec 2026: "use the master
spreadsheet, and the master spreadsheet only"); run_chase.read_master() turns its tabs into the dict used here.
Pure logic: no network, no files.

Whether we are waiting on someone is read from the job's Timeline (Maxwell: "just check job timelines on the
spreadsheet to see if we're waiting on an email"):
  Timeline tab    per job and party (Who / party): our latest "email out" to them with no "email in" from them on or
                  after that date = we are waiting on them. Its Message id / Mailbox / Detail = the email we reply to.
                  A "draft" on the job since then = someone is already writing: no chase.
  Jobs tab        Job status Active, Pause chasing blank; Last outbound address when it is that same email
  Job contacts    otherwise the address of that party on the job (latest seen); the name for "Dear Sam,"
  Chase log tab   chase number and spacing
  Do not chase    address, @domain or job ref
Clients are never chased here.
"""
import re, datetime as dt
from collections import defaultdict
from config import role_rule

NEVER_ROLES = ("client", "client?", "internal", "other", "draft", "")
NOREPLY = re.compile(r"no-?reply|do-?not-?reply|mailer-daemon|postmaster|notifications?@", re.I)
INVOICE = re.compile(r"\binvoice|\bfee account|\bremittance|\bstatement of account", re.I)   # Xero's reminders chase money, not this


def domain(a):
    return a.split("@", 1)[1].lower() if "@" in (a or "") else ""

def base(role):
    return (role or "").split(" (")[0].strip()

def day(v):
    """Any date-ish master cell -> date or None."""
    if v is None or v == "": return None
    if isinstance(v, dt.datetime): return v.date()
    if isinstance(v, dt.date): return v
    try: return dt.date.fromisoformat(str(v).strip()[:10])
    except ValueError: return None

def parts(v):
    """'2026-11-09 | info@drainage.example | drainage consultant' -> (date, address, role)"""
    p = [x.strip() for x in str(v or "").split("|")]
    return (day(p[0]) if p else None, (p[1].lower() if len(p) > 1 else ""), (p[2] if len(p) > 2 else ""))

def working_days_after(d, n, holidays=()):
    while n > 0:
        d += dt.timedelta(days=1)
        if d.weekday() < 5 and d not in holidays: n -= 1
    return d

def blocked(entries, job_ref, recipients):
    """Do not chase tab: an email address, an @domain or a job ref."""
    for e in entries:
        e = (e or "").strip().lower()
        if not e or e.startswith("example"): continue
        if e == (job_ref or "").lower(): return f"do not chase: {e}"
        for a in recipients:
            if e == a or (e.startswith("@") and a.endswith(e)) or e == domain(a): return f"do not chase: {e}"
    return ""

def waits(events):
    """A job's Timeline email rows -> {party: (our latest email to them, our first unanswered email date)} for every party
    we emailed and who has not emailed us on or after that day (same day counts as answered: dates only)."""
    out = {}
    parties = {e["party"] for e in events if e["event"] == "email out" and e["date"]}
    for p in parties:
        ours = [e for e in events if e["event"] == "email out" and e["party"] == p and e["date"]]
        theirs = [e["date"] for e in events if e["event"] == "email in" and base(e["party"]) == base(p) and e["date"]]
        last = max(ours, key=lambda e: e["date"])
        last_in = max(theirs, default=None)
        if last_in and last_in >= last["date"]: continue
        first = min(e["date"] for e in ours if not last_in or e["date"] > last_in)
        out[p] = (last, first, last_in)
    return out


def find(master, cad, settings, mailboxes, today, own_domain="banks-surveyors.co.uk", do_not_chase=(), holidays=(), extra_log=()):
    """
    master: {"jobs": {ref: Jobs tab row}, "timeline": {ref: [email out / email in / draft rows]},
             "contacts": {ref: [Job contacts rows]}, "names": {email: name}, "log": [Chase log rows]}
    extra_log: local chase_log rows, only so a chase sent when the master upload then failed is not sent twice
    -> (due: list of dicts, status: {job_ref: [str, ...]}, skipped: [(job_ref, reason)])
    """
    mailboxes = {m.lower() for m in mailboxes}
    lookback = int(settings.get("chase_lookback_days") or 120)
    sent = defaultdict(list); seen = set()
    for r in list(master.get("log", [])) + list(extra_log):
        k = (r.get("job_ref"), r.get("role"), r.get("run_at"))
        if r.get("mode") == "sent" and k not in seen: seen.add(k); sent[(r.get("job_ref"), base(r.get("role")))].append(r)
    due, status, skipped = [], defaultdict(list), []
    for ref, j in master.get("jobs", {}).items():
        if str(j.get("Job status") or "") != "Active": continue
        events = master.get("timeline", {}).get(ref, [])
        for role, (last, first_d, last_in) in sorted(waits(events).items()):
            def skip(why): skipped.append((ref, f"{role}: {why}"))
            if base(role) in NEVER_ROLES: continue                              # clients and unknowns: never chased here
            days, auto, max_n = role_rule(cad, role)
            if not auto: skip(f"role {role} not set to auto chase"); continue
            # the address: Jobs "Last outbound" when it is this email, otherwise this party's contact on the job
            lo_d, lo_to, lo_role = parts(j.get("Last outbound (date | to | role)"))
            if lo_d == last["date"] and lo_role == role and "@" in lo_to: to = lo_to
            else:
                cs = [c for c in master.get("contacts", {}).get(ref, []) if c["role"] == role and "@" in c["email"]]
                to = max(cs, key=lambda c: c["last_seen"])["email"].lower() if cs else ""
            if not to: skip("no address for this party on the Jobs or Job contacts tab"); continue
            if domain(to) == own_domain or NOREPLY.search(to): skip("no one to chase at that address"); continue
            who = f"{role} ({to})"
            pause = str(j.get("Pause chasing") or "").strip()
            if pause: status[ref].append(f"Paused: {who} not chased ({pause})"); skip("paused on the register"); continue
            if INVOICE.search(last["detail"]): skip("about an invoice: Xero's reminders do this"); continue
            if any(e["event"] == "draft" and e["date"] and e["date"] >= last["date"] for e in events): skip("draft on the job since our email"); continue
            why = blocked(do_not_chase, ref, [to])
            if why: skip(why); continue
            chases = [r for r in sent.get((ref, base(role)), []) if not last_in or (r.get("run_at") or "")[:10] > last_in.isoformat()]
            n = len(chases) + 1
            if n > max_n:
                status[ref].append(f"URGENT: phone {who} - {len(chases)} chases unanswered since {first_d.isoformat()}")
                skip("all chases sent: phone"); continue
            if (today - first_d).days > lookback: skip(f"unanswered since {first_d}, older than {lookback} days"); continue
            last_chase = max((day(r.get("run_at")) for r in chases if day(r.get("run_at"))), default=last["date"])
            next_d = max(last["date"], last_chase) + dt.timedelta(days=days)
            if today < next_d:
                status[ref].append(f"Waiting on {who}: chase {n} of {max_n} due {next_d.isoformat()}"); continue
            # the email to reply to: our latest to them on the Timeline, from a chasing mailbox, the Sent Items copy first
            rows = [e for e in events if e["event"] == "email out" and e["party"] == role and e["date"] == last["date"] and e["mailbox"].lower() in mailboxes]
            if not rows: skip("our email is not in a chasing mailbox"); continue
            t = sorted(rows, key=lambda e: e["folder"] == "Sent Items")[-1]
            name = (master.get("names", {}).get(to) or "").strip()
            first_name = name.split()[0] if name and "@" not in name and len(name.split()) <= 4 and name[:1].isupper() and name.split()[0].isalpha() else ""
            try: pr = float(j.get("Priority score") or 0)
            except (TypeError, ValueError): pr = 0.0
            due.append(dict(job_ref=ref, mailbox=t["mailbox"].lower(), chased_message_id=t["message_id"], to=to, role=role, chase_no=n, max_chases=max_n,
                            first_unanswered=first_d.isoformat(), subject=t["detail"], first_name=first_name, priority=pr,
                            phone_by=working_days_after(today, 5, holidays).isoformat(), who=who,
                            today=today.isoformat()))   # the run's date: wording.py adds the year to any date not in it
    due.sort(key=lambda d: (-d["priority"], d["first_unanswered"]))
    return due, status, skipped


def apply_caps(due, settings):
    """One chase per job and party a day, at most N per recipient address, at most the daily cap. -> (send, held)"""
    cap = int(settings.get("chase_daily_cap") or 25); per = int(settings.get("chase_per_recipient_per_day") or 3)
    send, held, per_addr, seen = [], [], defaultdict(int), set()
    for d in due:
        k = (d["job_ref"], base(d["role"]))
        if k in seen or per_addr[d["to"]] >= per or len(send) >= cap: held.append(d); continue
        seen.add(k); per_addr[d["to"]] += 1; send.append(d)
    return send, held

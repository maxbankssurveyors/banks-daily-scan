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
Clients are never chased by find(). The one exception is find_terms(): unsigned terms of business out for signature
on BanksSign, chased to the signer whose turn it is only (Maxwell, 18 Dec 2026).
"""
import re, datetime as dt
from collections import defaultdict
from config import role_rule, TERMS_ROLE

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
                            phone_by=working_days_after(today, 5, holidays).isoformat(), who=who))
    due.sort(key=lambda d: (-d["priority"], d["first_unanswered"]))
    return due, status, skipped


TERMS_TITLE = re.compile(r"^\s*terms of business\b", re.I)

def _jobs_for(jobs, ref):
    """A BanksSign job box holds a job ref (C12-3) or, for client-level terms, a client ref (C12). -> master job refs."""
    ref = (ref or "").strip()
    if ref in jobs: return [ref]
    if re.fullmatch(r"C\d+", ref, re.I): return sorted(r for r in jobs if r.split("-")[0].lower() == ref.lower())
    return []

def find_terms(master, agreements, settings, mailboxes, today, own_domain="banks-surveyors.co.uk", do_not_chase=(), holidays=(), extra_log=()):
    """
    Unsigned terms of business on BanksSign -> chases to the one signer whose turn it is.
    agreements: BanksSign Envelopes as GET /api/agreements answers them (status, job_ref, title, notify, sender_email,
    expires_at, signers [{position, name, email, status, emailed_at, turn, link}]).
    A chase needs: title starting "Terms of business", envelope status "out" (completed / declined / voided stop it), link
    not expired, BanksSign emailed the signer from a chasing mailbox (the chase replies in that thread), an Active job
    on the master for the ref, not paused, not on Do not chase, and chase_terms_days working days since the signing
    email or the last terms chase. The address is the pending signer's own, from the envelope, and nothing else.
    -> (due, status, skipped) like find()
    """
    mailboxes = {m.lower() for m in mailboxes}
    try: days = max(int(float(settings.get("chase_terms_days") or 2)), 1)
    except ValueError: days = 2
    jobs = master.get("jobs", {}) if master else {}
    log = [r for r in list(master.get("log", []) if master else []) + list(extra_log) if r.get("mode") == "sent" and r.get("role") == TERMS_ROLE]
    due, status, skipped = [], defaultdict(list), []
    for env in agreements or []:
        title = str(env.get("title") or "").strip()
        if not TERMS_TITLE.match(title): continue                                   # only terms of business
        ref = str(env.get("job_ref") or "").strip()
        def skip(why): skipped.append((ref, f"terms ({title}): {why}"))
        if str(env.get("status") or "") != "out": continue                          # signed, declined or withdrawn: never chased
        exp = day(env.get("expires_at"))
        if exp and exp < today: skip("signing link expired: send the terms again"); continue
        signers = sorted(env.get("signers") or [], key=lambda x: int(x.get("position") or 0))
        pending = next((x for x in signers if x.get("status") != "signed"), None)
        if not pending or pending.get("status") != "waiting": skip("no signer waiting"); continue
        if any(x.get("turn") for x in signers) and not pending.get("turn"): skip("signing order unclear"); continue
        to = str(pending.get("email") or "").strip().lower()
        if "@" not in to: skip("no email for the signer whose turn it is"); continue
        if domain(to) == own_domain.lower() or NOREPLY.search(to): skip("the signer whose turn it is is not a client"); continue
        refs = [r for r in _jobs_for(jobs, ref) if str(jobs[r].get("Job status") or "") == "Active"]
        if not refs: skip("no Active job on the master for this ref"); continue
        who = f"terms signer ({to})"
        pause = next((str(jobs[r].get("Pause chasing") or "").strip() for r in refs if str(jobs[r].get("Pause chasing") or "").strip()), "")
        if pause:
            for r in refs: status[r].append(f"Paused: {who} not chased ({pause})")
            skip("paused on the register"); continue
        why = next((b for b in (blocked(do_not_chase, r, [to]) for r in [ref] + refs) if b), "")
        if why: skip(why); continue
        mailbox = str(env.get("sender_email") or "").strip().lower()
        if mailbox not in mailboxes: skip(f"sent from {mailbox or 'no mailbox'}, not a chasing mailbox"); continue
        emailed = day(pending.get("emailed_at"))
        if str(env.get("notify") or "") != "email" or not emailed: skip("BanksSign never emailed the signer: no thread to chase in"); continue
        chases = [r for r in log if r.get("job_ref") == ref and (r.get("to") or "").lower() == to and day(r.get("run_at")) and day(r.get("run_at")) >= emailed]
        last = max([day(r.get("run_at")) for r in chases] + [emailed])
        next_d = working_days_after(last, days, holidays)
        n = len(chases) + 1
        if today < next_d:
            for r in refs: status[r].append(f"Terms unsigned: {who} chase {n} due {next_d.isoformat()}")
            continue
        name = str(pending.get("name") or "").strip()
        first_name = name.split()[0] if name and "@" not in name and name.split()[0].isalpha() and name[:1].isupper() else ""
        pr = 0.0
        for r in refs:
            try: pr = max(pr, float(jobs[r].get("Priority score") or 0))
            except (TypeError, ValueError): pass
        due.append(dict(kind="terms", job_ref=ref, status_refs=refs, mailbox=mailbox, chased_message_id="", to=to, role=TERMS_ROLE,
                        chase_no=n, max_chases=0, first_unanswered=emailed.isoformat(), subject=f"Please sign: {title}", title=title,
                        link=str(pending.get("link") or ""), envelope_id=str(env.get("id") or ""), first_name=first_name, priority=pr,
                        phone_by=working_days_after(today, 5, holidays).isoformat(), who=who))
    due.sort(key=lambda d: (-d["priority"], d["first_unanswered"]))
    return due, status, skipped


def apply_caps(due, settings, cap=None):
    """One chase per job and party a day, at most N per recipient address, at most the run cap. -> (send, held)
    cap: most chases this run (config.run_cap(); 0 = no limit); None = the chase_daily_cap setting."""
    if cap is None: cap = int(settings.get("chase_daily_cap") or 5)
    per = int(settings.get("chase_per_recipient_per_day") or 3)
    send, held, per_addr, seen = [], [], defaultdict(int), set()
    for d in due:
        k = (d["job_ref"], base(d["role"]))
        if k in seen or per_addr[d["to"]] >= per or (cap and len(send) >= cap): held.append(d); continue
        seen.add(k); per_addr[d["to"]] += 1; send.append(d)
    return send, held

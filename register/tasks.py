"""
tasks.py - every open task on every Active job, ranked by shared/priority.py, and today's Job board.

Where tasks come from (the master spreadsheet is the truth):
- "Waiting on / whose court": us -> a reply owed (respond); them -> a chase once the chase cadence has passed.
  The title names the person or body when the Jobs columns know it ("Ball in court (thread)", "Last inbound",
  the card's "Waiting on (who + why)"), else "the client" / "the other side".
- The job's next task, from the first of these that has one (source in the task id):
  1. "staff": "Override: next action" on the Job cards tab;
  2. "card": the job card's "Next action (specific)", first line, when "Last deep check" is within 14 days
     and Confidence is not low ("1. Luke: Do this. (by 8 Dec 2026)" -> task "Do this", due 8 Dec; the task's person is
     the role, Surveyor or Admin, never the name the card gives);
  3. "next": the Rules chain's "Next action": raise a fee account (bill), write or draw something (build), send or
     submit (admin), and so on. A step that only sets up the job ref or folder is skipped for a job already on the
     master with a ref, and "Chase signed terms" is skipped when "Stages reached" shows it or a later step:
     the chain's following step is used instead.
- A Deadline, or a date in "Internal deadline", adds urgency to the job's next action.
- Stale items become short check tasks instead of emergencies: a reply owed for more than 30 days,
  a deadline passed more than 14 days ago, or a bill for a job Xero already shows as invoiced.
- The client's last 3 years of billing counts once per client: on that client's highest-ranked reply.

Invoices are read from the master's Invoices tab and, when given, from a Xero export (CSV). The master's tab
is built from invoice files in the job folders and stops when the firm moved to Xero (May 2026).

Dry-run on a copy of the master:
    python -m register.tasks --master output/register/live.xlsx --out <copy.xlsx> [--xero invoices.csv] [--today 2026-12-07]
"""
import argparse
import collections
import csv
import datetime as dt
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from shared import priority as P          # noqa: E402
from register import fees as FEES         # noqa: E402
from shared import plan as PLAN           # noqa: E402  key dates, priority order
from register import rules as RR          # noqa: E402  old step names -> today's (current_name)
from shared.next_step import (            # noqa: E402,F401  the one resolver; re-exported so callers and tests keep working
    TITLE_MAX, DUE_BY, date_words, card_action, DRAFT_TASK, no_draft, CARD_KINDS, card_kind, NEXT_KINDS, next_kind,
    SETUP_STEP, SIGNED_TERMS, rules_chain, chain_from_rows, reached, chain_step, card_fresh, resolve, step_key, day, num, rows)

CFG = ROOT / "config"
JOBREF = re.compile(r"\bC?\s?(\d{1,3})\s?-\s?(\d{1,3})\b", re.I)
ISO = re.compile(r"(\d{4}-\d{2}-\d{2})")
VAT = 1.2
TAB = "All tasks"
COLS = ["Task id", "Job ref", "Client", "Task", "Kind", "Due", "Score £/h", "Cost of delay £/day", "Effort h",
        "Why", "Source", "Status", "On today's board", "Person"]
WIDTHS = [30, 9, 26, 60, 9, 11, 10, 12, 8, 90, 14, 10, 10, 10]


def ref(s):
    m = JOBREF.search(str(s or ""))
    return f"C{int(m.group(1))}-{int(m.group(2))}" if m else None

# day, num and rows have one copy, in shared/next_step.py (imported above)

def read_xero(path):
    """Xero sales invoices export -> list of {job, date, net, total, number, status, due}."""
    out = []
    if not path or not Path(path).exists(): return out
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            out.append({"job": ref(r.get("reference")), "date": day(r.get("invoice_date")),
                        "net": num(r.get("amount_net")) or 0.0, "total": num(r.get("amount_total")) or 0.0,
                        "number": r.get("invoice_number"), "status": r.get("status"),
                        "due": num(r.get("amount_due")) or 0.0})
    return out

def invoiced(master_invoices, xero):
    """-> ({job: £ ex VAT billed}, {client ref: [(date, £ ex VAT)]}, {job: [xero invoices]}).
    A Xero invoice that is also on the master (same job and total) is counted once."""
    by_job, by_client, xj = collections.defaultdict(float), collections.defaultdict(list), collections.defaultdict(list)
    seen = set()
    for i in master_invoices:
        j, tot = ref(i.get("Job ref")), num(i.get("Total £ (inc VAT)"))
        if not j or not tot: continue
        by_job[j] += tot / VAT
        by_client[j.split("-")[0]].append((day(i.get("Date")), tot / VAT))
        seen.add((j, round(tot)))
    for x in xero:
        if not x["job"]: continue
        xj[x["job"]].append(x)
        if (x["job"], round(x["total"])) in seen: continue
        by_job[x["job"]] += x["net"]
        by_client[x["job"].split("-")[0]].append((x["date"], x["net"]))
    return by_job, by_client, xj

def job_starts(timeline):
    out = {}
    for t in timeline:
        j, d = ref(t.get("Job ref")), day(t.get("Date"))
        if j and d and (j not in out or d < out[j]): out[j] = d
    return out

def cadences(cfg_dir=CFG):
    with open(Path(cfg_dir) / "chase_cadence.csv", encoding="utf-8") as f:
        return {r["role"].strip().lower(): float(r["days"]) for r in csv.DictReader(f)}

def chaser_mode(cfg_dir=CFG):
    """The Settings tab's auto_chase (off | dry-run | on), as the run copied it into config/settings.csv."""
    p = Path(cfg_dir) / "settings.csv"
    if not p.exists(): return "dry-run"
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if (r.get("setting") or "").strip() == "auto_chase": return (r.get("value") or "dry-run").strip().lower()
    return "dry-run"

CLIENT_PARTIES = ("client", "client?")

def is_client(party):
    return str(party or "").strip().lower() in CLIENT_PARTIES

def chaser_covers(job, party, mode):
    """True when the Chaser (chasing/) is sending this job's chase to that third party, so the board leaves it off:
    no double chasing. Only when auto_chase is on, and only for a party the Jobs "Auto chasing" column shows it is
    chasing (it leaves out a party with no address, a paused job, an invoice email and so on: those stay a person's
    task). Clients are never covered: they are emailed and called by a person."""
    if mode != "on" or is_client(party): return False
    p = str(party or "").strip().lower()
    for item in str(job.get("Auto chasing") or "").split(" | "):
        low = item.strip().lower()
        if not low or low.startswith(("paused", "urgent")): continue
        if p in ("other", "others") or p.split(" ")[0] in low: return True
    return False

def chaser_urgent(job):
    """The Chaser's "URGENT: phone ..." items: every chase went unanswered, so a person phones them."""
    return [x.strip() for x in str(job.get("Auto chasing") or "").split(" | ") if x.strip().startswith("URGENT")]

def team_hours(today, cfg_dir=CFG):
    key = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"][today.weekday()]
    with open(Path(cfg_dir) / "staff.csv", encoding="utf-8") as f:
        return sum(num(r.get(key)) or 0.0 for r in csv.DictReader(f))


# ---------------------------------------------------------------- task kinds
def court(text):
    """'us (reply owed to client)' -> ('us', 'client'); 'them (council)' -> ('them', 'council')."""
    t = str(text or "").strip().lower()
    m = re.match(r"(us|them)\b(?:\s*\((?:reply owed to )?([^)]*)\))?", t)
    if m: return m.group(1), (m.group(2) or "other").strip().rstrip("?").strip() or "other"
    if t in ("client", "others", "council", "rpa"): return "them", t
    return None, None

PARTY = {"client": "the client", "other": "the other side", "others": "the other side", "council": "the council",
         "solicitor": "the solicitor", "rpa": "the RPA", "rpw": "the RPW", "utility": "the utility company",
         "utility / developer": "the utility company or developer", "internal": "the team", "agent/surveyor": "the agent"}

def party_name(p):
    p = str(p or "").strip().rstrip("?").lower()
    return PARTY.get(p, f"the {p}" if p else "the other side")

def short(s, n=TITLE_MAX):
    """One line, at most n characters: cut at the last clause (a comma, "and", "then", "so") that leaves at least
    40 characters, else at a word, and marked with "…"."""
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    if len(s) <= n: return s
    head = s[:n - 1]
    cuts = [m.start() for m in re.finditer(r",\s| and | then | so | – | - |; ", head) if m.start() >= 40]
    cut = head[:cuts[-1]] if cuts else head.rsplit(" ", 1)[0]
    return cut.rstrip(",;:-– ") + "…"

def staff_names(cfg_dir=CFG):
    try:
        with open(Path(cfg_dir) / "staff.csv", encoding="utf-8") as f:
            return {str(r.get("name") or "").strip().lower() for r in csv.DictReader(f)} - {""}
    except OSError:
        return set()


# ---------------------------------------------------------------- who does it: by kind of work (Maxwell, 7 Dec 2026)
# A task names a role, never a person (Maxwell, 18 Dec 2026): "Surveyor" for surveying work (replies, drafts, reviews,
# enquiries), "Admin" for bills, admin, chases and checks. The role column of config/staff.csv says who holds which.
ADMIN_KINDS = {"bill", "admin", "chase", "check"}

def staff_roles(cfg_dir=CFG):
    """{"admin": ["Jessica"], "surveying": ["Luke", "Josh"]} from config/staff.csv (names in file order)."""
    out = {}
    try:
        with open(Path(cfg_dir) / "staff.csv", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                name, role = str(r.get("name") or "").strip(), str(r.get("role") or "").strip().lower()
                if name and role: out.setdefault(role, []).append(name)
    except OSError:
        pass
    return out

def who_does(kind, suggested=None, roles=None):
    """The role that picks the task up: the role the card gives ("surveyor: ..."), else "Admin" for bills, admin, chases
    and checks and "Surveyor" for the rest. Never a person's name: a name the card suggests is ignored."""
    if suggested in ("Admin", "Surveyor"): return suggested
    return "Admin" if kind in ADMIN_KINDS else "Surveyor"


# ---------------------------------------------------------------- who: the person or body on the other side
NOT_A_PERSON = re.compile(r"@|^tel:|\d{5}|via monday|no-?reply|automated|notification|mailer|^(us|them|not known|unknown|none)$", re.I)

def _role(role):
    """'council (Ribble Valley)' -> ('council', 'Ribble Valley'); 'client?' -> ('client', '')."""
    s = str(role or "").strip()
    m = re.match(r"^(.*?)\s*\(([^)]*)\)\s*$", s)
    base, place = (m.group(1), m.group(2).strip()) if m else (s, "")
    return base.strip().rstrip("?").strip().lower(), place

def _person(s, staff):
    """A person's name fit for a title, or None (an email address, a system, or one of our own staff)."""
    s = re.sub(r"\s+", " ", str(s or "")).strip().strip('"')
    if not s or NOT_A_PERSON.search(s): return None
    m = re.match(r"^([^,]+),\s*([^,]+)$", s)                 # "Tucker, Jane" -> "Jane Tucker"
    if m: s = f"{m.group(2).strip()} {m.group(1).strip()}"
    if s.split()[0].lower() in staff: return None
    return s if len(s) <= 40 else None

def _org(base, place):
    if base == "council" and place: return place if re.search(r"council$", place, re.I) else f"{place} Council"
    if base in ("rpa", "rpw"): return "the " + base.upper()
    return None

def _thread(text):
    """'us (reply owed to council (Ribble Valley): Jane Tucker)' -> ('us', 'council (Ribble Valley)', 'Jane Tucker')."""
    m = re.match(r"^\s*(us|them)\s*\((?:reply owed to )?(.*)\)\s*$", str(text or ""), re.I | re.S)
    if not m: return None, "", ""
    role, _, contact = m.group(2).partition(": ")
    return m.group(1).lower(), role, contact

CARD_PARTY = {"CLIENT": lambda b: b == "client", "COUNCIL": lambda b: b in ("council", "rpa", "rpw"),
              "THIRD PARTY": lambda b: b not in ("client", "internal")}

def _card_who(text, base):
    """The card's "Waiting on (who + why)": 'COUNCIL – Ribble Valley Council: ...' -> 'Ribble Valley Council',
    when its kind of party agrees with the court's. 'US' and 'UNCLEAR' name no one."""
    m = re.match(r"^\s*([A-Z][A-Z ]*?)\s*[–-]\s*(.+?)(?::\s|$)", str(text or ""))
    if not m or not CARD_PARTY.get(m.group(1).strip(), lambda b: False)(base): return None
    who = re.sub(r"\s*\([^)]*\)", "", m.group(2).split(",")[0]).strip()
    if not who or NOT_A_PERSON.search(who) or len(who) > 40 or who.lower().startswith(("not known", "ask ")): return None
    return "the" + who[3:] if who.startswith("The ") else who

def _label(person, org, base):
    if person and org and org.lower().replace("the ", "") not in person.lower(): return f"{person} at {org}"
    if person: return f"{person} (client)" if base == "client" else person
    return org

def who_for(job, side, party, staff, card_ok=False):
    """Names for the other side of a reply or chase, best first, ending with the plain fallback ("the client",
    "the other side"). From the Jobs columns "Ball in court (thread)", "Last inbound (date | from | role)" and, when
    the card is fresh, the card's "Waiting on (who + why)" (first choice for a chase: it is the checked view of who
    we wait on). A name is used only when its role agrees with the court's party."""
    base = _role(party)[0]
    person = org = None
    tside, trole, contact = _thread(job.get("Ball in court (thread)"))
    tb, place = _role(trole)
    if tside == side and tb == base:
        person, org = _person(contact, staff), _org(tb, place)
    parts = [x.strip() for x in str(job.get("Last inbound (date | from | role)") or "").split("|")]
    if len(parts) == 3 and _role(parts[2])[0] == base:
        person = person or _person(parts[1], staff)
        org = org or _org(*_role(parts[2]))
    card = _card_who(job.get("Waiting on (who + why)"), base) if card_ok else None
    card = _label(card, None, base) if card else None
    names = ([card] if side == "them" and card else []) + [_label(person, org, base), person and _label(person, None, base), org, card,
                                                         party_name(base)]
    out = []
    for n in names:
        if n and n not in out: out.append(n)
    return out

def titled(make, names, n=TITLE_MAX):
    """The first title, from the best name down, that fits in n characters."""
    for nm in names:
        if len(make(nm)) <= n: return make(nm)
    return short(make(names[-1]), n)


# ---------------------------------------------------------------- the job card's next action

# ---------------------------------------------------------------- the Rules chain
def cadence_for(party, cad):
    p = party.lower()
    for k in (p, p.split(" ")[0], "agent/surveyor" if "agent" in p else "", "default"):
        if k and k in cad: return cad[k]
    return 14.0

def due_from(job, service, today, policy, found=None):
    """-> (due date, loss, label, stale?) from the job's date (`found`, shared/plan.job_date), else its Deadline, else the
    dated part of Internal deadline. Someone else's target ("theirs") is not a date for us to meet."""
    if found and found["kind"] == "theirs": return None
    d = found["date"] if found else day(job.get("Deadline"))
    if found and found["kind"] == "fixed": label, loss = "the fixed deadline", policy["loss_statutory"]
    elif found and found["kind"] == "ours": label, loss = "our target date", policy["loss_internal"]
    elif d: label, loss = "the agreed deadline", policy["loss_client_date"]
    else:
        txt = str(job.get("Internal deadline") or "")
        if not txt or "backlog if no progress" in txt.lower(): return None
        m = re.search(r"(deadline|target)(?: was)? (\d{4}-\d{2}-\d{2})", txt, re.I)
        if not m: return None
        d = day(m.group(2))
        if "not evidenced" in txt.lower(): return d, 0, "the submission deadline", True
        if m.group(1).lower() == "target": label, loss = "our internal target", policy["loss_internal"]
        elif "submission" in txt.lower() and service.startswith("Grants"): label, loss = "the grant submission deadline", policy["loss_grant_round"]
        else: label, loss = "the deadline", policy["loss_client_date"]
    stale = (today - d).days > policy["stale_deadline_days"]
    return d, loss, label, stale


# ---------------------------------------------------------------- building tasks
def _d(d): return f"{d.day} {d:%b %Y}" if d else "an unknown date"

ACCEPT_BY = re.compile(r"\baccept[- ]by\b|\baccept(ing|ed)?\b[^.;]{0,60}\boffer\b", re.I)
ACCEPTED = re.compile(r"(?<!once )(?<!until )(?<!when )(?<!if )(?<!after )(?<!before )\bwe (have )?(already )?(accepted (the |this |that )?"
                      r"(grant |agreement )?offer|(emailed|sent|returned|submitted) (our |the )?(signed )?acceptance)\b", re.I)
_ON = r"(\d{1,2} [A-Za-z]{3,9} \d{4})"
AHEAD = re.compile(rf"\bon {_ON}\b[^.;]{{0,20}}\bto (?:chase|remind|follow up)\b|^(?:from|after) {_ON}\b", re.I)

def hold_until(step, found, today):
    """The day a step waits for when it says so itself: "Email Pat on 11 Jan 2027 to chase a reply", "From 4 Jan 2027, ...".
    None when that day has come, or when a deadline or promise falls first. A mention of some other date (a visit) is not one."""
    m = AHEAD.search(step["text"]) if step["source"] in ("staff", "card") else None
    d = date_words(m.group(1) or m.group(2)) if m else None
    if not d or d <= today: return None
    if found and found["kind"] in ("fixed", "promise"):
        left = (found["date"] - today).days
        if today <= found["date"] <= d or (found["kind"] == "fixed" and -PLAN.STALE <= left <= PLAN.SOON): return None
    return d

def card_date(job, card, today, state=None):
    """The one date for a job (shared/plan.job_date): staff's own on the board, the Deadline column, or the card's key date."""
    note = (card or {}).get("Deadline note")
    kd, what = PLAN.key_date(note)              # an offer we have accepted has no accept-by date left to meet
    if kd and ACCEPT_BY.search(what) and ACCEPTED.search(str((card or {}).get("Where it's at") or "")):
        note = f"{kd.isoformat()} – We accepted"
    return PLAN.job_date(day((card or {}).get("Deadline")) or day(job.get("Deadline")), note, today, (state or {}).get("deadline"))

def open_status(job, found, today):
    """True when the job can give tasks: Active, or in any other state but with a fixed deadline in the next 7 days
    (a job waiting for its invoice to be paid can still have a legal date)."""
    if str(job.get("Job status") or "").strip() == "Active": return True
    return bool(found and found["kind"] == "fixed" and 0 <= (found["date"] - today).days <= PLAN.SOON)

def build_tasks(wb, today, xero=None, policy=None, cfg_dir=CFG, states=None):
    """-> (tasks, fee estimates {job: (£, basis)}). Each task has id, job, client, task, kind, due, score,
    cod, effort, why, source, person (the role: "Surveyor" or "Admin", never a name) and, when the title is cut, detail.
    states: {job ref: what staff changed on the board} (board_list.job_states); a job completed there gives no tasks."""
    states = states or {}
    pol = policy or P.policy_from_rules(rule_policy_rows(wb))
    jobs, inv, tl, facts = rows(wb, "Jobs"), rows(wb, "Invoices"), rows(wb, "Timeline"), rows(wb, "Facts")
    starts = job_starts(tl)
    est = FEES.fee_columns(jobs, facts, starts, FEES.load_table(cfg_dir))
    billed, by_client, xj = invoiced(inv, xero or [])
    since = today - dt.timedelta(days=3 * 365)
    client_value = {c: sum(v for d, v in xs if d and d >= since) for c, xs in by_client.items()}
    cad, out, mode = cadences(cfg_dir), [], chaser_mode(cfg_dir)
    staff, chain, roles = staff_names(cfg_dir), rules_chain(wb), staff_roles(cfg_dir)
    cards = {ref(c.get("Job ref")): c for c in rows(wb, "Job cards")}

    for j in jobs:
        jr = ref(j.get("Job ref"))
        if not jr: continue
        st = states.get(jr) or {}
        found = card_date(j, cards.get(jr), today, st)
        closed = st.get("completed") or {}
        # completed on the board with the bill still to raise: only the bill is left, until Xero has a new invoice for it
        to_bill = closed.get("invoiced") == "no" and len(xj.get(jr, [])) <= int(closed.get("n") or 0)
        if (closed and not to_bill) or not (to_bill or open_status(j, found, today)): continue
        service = str(j.get("Service (standard)") or "").strip()
        typed = FEES.money(j.get("Fee / value £"))
        fee = typed if typed else (est.get(j.get("Job ref")) or (None,))[0] or 0.0
        unbilled = max(fee - billed.get(jr, 0.0), 0.0)
        base = {"job": jr, "client_ref": jr.split("-")[0], "client": j.get("Client (folder)") or "",
                "service": service, "estimated": not typed, "fee": fee,
                "owner": st["owner"] if st.get("owner") is not None else str(j.get("Owner") or "").strip().split(" ")[0]}
        # the job's date is carried by one task only, the step it is about, so a fixed deadline never lifts the
        # job's other tasks (the bill, a reply, "set the service") to the top with it
        dated = {"date": found["date"], "date_kind": found["kind"]} if found else {}
        waited = num(j.get("Days since activity")) or 0.0
        who, party = court(j.get("Waiting on / whose court"))
        card = cards.get(jr)
        fresh = card_fresh(j, card)

        # where the next task comes from: staff override, a fresh job card, the Rules chain (see shared/next_step.py).
        # The Monday text is not a task here: only the board's step column shows it.
        step = resolve(j, card, chain, today)
        src, nxt, nk, person, cdue = step["source"], step["text"], step["kind"], step["person"], step["due"]
        if src == "monday": src, nxt, nk, person, cdue = "next", "", None, "", None
        extra = {"person": person or ""}
        if step["detail"]: extra["detail"] = step["detail"]

        def add(kind, text, source, subject, **kw):
            # the id is the job, the kind and what the task is about, never where it came from: a card, staff or chain
            # step that says the same thing keeps one id (and so its done, snooze and notes) when the source changes
            if re.fullmatch(r"(court|chaser\d*|card|staff|next|deadline|service)", step_key("", "", subject).split("|")[2]):
                subject = "x-" + str(subject)     # never an old-format source name: board_list.legacy_id reads those as old ids
            t = dict(base, kind=kind, task=text, source=source, id=step_key(jr, kind, subject))
            t.update(kw)
            t.setdefault("value", unbilled)
            t["person"] = who_does(kind, t.get("person"), roles)
            role = RR.ROLE_OF.get((service, text)) if source == "next" else None   # the Rules chain says whose step it is
            if role in RR.STAFF_ROLES: t["person"] = role.capitalize()
            last = st.get("step_done") or {}            # done on the board, now waiting: each is back on its chase date
            parked = {last.get("task"): last.get("chase"), **(st.get("parked") or {})}
            if today.isoformat() < str(parked.get(t["id"]) or ""): return t
            if parked.get(t["id"]): t["due_back"] = True      # so an old tick on its card does not hide it (carry_over)
            mine = st["hours_task"] == t["id"] if st.get("hours_task") else kind not in ("chase", "check")
            t["effort"] = float((st.get("hours") if mine else None) or t.get("effort") or pol["effort"].get(kind, 0.25))
            out.append(t)
            return t

        if to_bill:
            add("bill", "Raise fee account", "staff", "fee-account", value=max(unbilled, fee), reason="Completed on the board, not yet invoiced")
            continue
        hold = hold_until(step, found, today)       # the step itself says to wait until a day

        # 1. whose court
        names = who_for(j, who, party, staff, fresh) if who else []
        if who == "us":
            if waited > pol["wait_cap_days"]:
                add("check", titled(lambda n: f"Check a reply to {n} is still owed ({int(waited)} days)", names), "court", party,
                    value=max(unbilled, fee), waited=waited, party=party,
                    reason=f"No activity for {int(waited)} days, so this may be out of date")
            else:
                add("respond", titled(lambda n: f"Reply to {n}", names), "court", party, waited=waited, party=party)
        elif who == "them":
            c = cadence_for(party, cad)
            if waited > c and is_client(party):
                # clients are never chased by the Chaser: a person phones them and follows up by email
                add("chase", titled(lambda n: f"Call and email {n}: no reply in {int(waited)} days", names), "court", party,
                    waited=waited, cadence=c, party=party)
            elif waited > c and not chaser_covers(j, party, mode):
                add("chase", titled(lambda n: f"Chase {n}: no reply in {int(waited)} days", names), "court", party,
                    waited=waited, cadence=c, party=party)
        for i, u in enumerate(chaser_urgent(j)):
            # every automatic chase went unanswered: a person phones them
            m = re.match(r"URGENT: phone (\S+)", u)
            add("chase", short(u.replace("URGENT: phone", "Phone", 1)), "chaser" + (str(i + 1) if i else ""),
                "chaser-" + (m.group(1) if m else "other") + (str(i + 1) if i else ""), waited=waited,
                party=m.group(1) if m else "other", reason="The Chaser's emails had no reply")

        # 2. the next task, with any due date: the job's deadline first, else the card's "(by ...)" date
        dl = due_from(j, service, today, pol, found)
        if (st.get("deadline") and not found) or hold: dl = None     # taken off on the board, or a passed date behind a dated chase
        due_kw = {}
        if dl and not dl[3]: due_kw = dict(due=dl[0], loss=dl[1], due_label=dl[2])
        elif cdue: due_kw = dict(due=cdue, loss=pol.get("loss_card_target", pol["loss_internal"]), due_label="our target date")
        carrier = None                  # the task that takes the job's date
        if src == "next" and nk == "chase" and who == "them": nk = None   # the court chase above is the same task
        if nk == "chase" and chaser_covers(j, party, mode): nk = None    # the Chaser is emailing them
        if nk == "bill":
            xs = sorted(xj.get(jr, []), key=lambda x: x["date"] or dt.date.min)
            if xs:
                x = xs[-1]
                add("check", f"Check if Xero invoice {x['number']} already covers this fee", src, x["number"], value=fee,
                    reason=f"Xero has {x['number']} of {_d(x['date'])} for £{x['total']:,.2f}", **extra)
            elif unbilled > 0:
                add("bill", short(nxt) or "Raise fee account", src, "fee-account", **extra)
            else:
                add("check", "Check a fee account is still due", src, "fee-account", value=fee,
                    reason="The fee on the master is already billed", **extra)
        elif nk in ("respond", "chase") and src != "next":
            # the card's own words for the reply or chase the court found: one task, not two
            kw = {}
            for t in [t for t in out if t["job"] == jr and t["source"] == "court"
                      and (t["kind"] == nk or (nk == "respond" and t["kind"] == "check"))]:
                out.remove(t)
                kw.update({k: t[k] for k in ("waited", "party", "cadence") if k in t})
            if nk == "chase": kw.setdefault("waited", waited); kw.setdefault("cadence", cadence_for(party or "client", cad))
            else: kw.setdefault("waited", waited if who == "us" else 0)
            kw.setdefault("party", party or "")
            if not hold: carrier = add(nk, short(nxt), src, "next-step", **kw, **due_kw, **dated, **extra)
        elif hold: pass
        elif nk in ("build", "admin", "review", "chase", "check"):
            kw = {"waited": waited, "cadence": cadence_for("client", cad)} if nk == "chase" else {}
            carrier = add(nk, short(nxt), src, "next-step", **kw, **due_kw, **dated, **extra)
        if dl and dl[3]:
            check = add("check", f"Confirm or update {dl[2]}: {_d(dl[0])} has passed", "deadline", "deadline-date", value=fee,
                        reason=f"The date passed {(today - dl[0]).days} days ago", **({} if carrier else dated))
            carrier = carrier or check
        elif dl and not carrier:        # no step, or only a bill: the date still needs a task of its own
            add("admin", f"Check the job is on track for {dl[2]} ({_d(dl[0])})", "deadline", "deadline-date",
                due=dl[0], loss=dl[1], due_label=dl[2], **dated)

        # 3. no service: the fee estimate and the Rules chain need one
        if not service:
            add("check", "Set the service for this job (Service column on Jobs)", "service", "set-service", value=fee,
                reason="The fee estimate and the next steps need it")

    # client value counts once: on the client's best reply-to-client task
    for t in out: t["score"], t["why"] = P.priority(t, pol, today); t["cod"] = P.cost_of_delay(t, pol, today)[0]
    best = {}
    for t in out:
        if t["kind"] == "respond" and t.get("party") == "client" and client_value.get(t["client_ref"]):
            trial = dict(t, client_value=client_value[t["client_ref"]])
            s = P.priority(trial, pol, today)[0]
            if s > best.get(t["client_ref"], (None, -1))[1]: best[t["client_ref"]] = (t, s)
    for c, (t, _) in best.items():
        t["client_value"] = client_value[c]
        t["score"], t["why"] = P.priority(t, pol, today); t["cod"] = P.cost_of_delay(t, pol, today)[0]
    out.sort(key=lambda t: (-t["score"], t["id"]))
    seen = set()                     # a job ref on two Active rows of the master: its best task of each id only
    out = [t for t in out if not (t["id"] in seen or seen.add(t["id"]))]
    return out, est

def rule_policy_rows(wb):
    """Rows of a 'Policy' / 'Value' table on the Rules tab, if one has been added. None yet."""
    return [r for r in rows(wb, "Rules") if r.get("Policy") not in (None, "")]


# ---------------------------------------------------------------- writing (to the open workbook; the caller saves)
def write_all_tasks(wb, tasks, board_ids):
    from openpyxl.styles import Alignment, Font, PatternFill
    if TAB in wb.sheetnames: del wb[TAB]
    ws = wb.create_sheet(TAB, index=wb.sheetnames.index("Jobs") + 1 if "Jobs" in wb.sheetnames else None)
    grey, hf, hfill = PatternFill("solid", fgColor="EDEDED"), Font(name="Arial", bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3864")
    f = Font(name="Arial", size=10)
    ws.append(COLS)
    for i, c in enumerate(ws[1], 1):
        c.font, c.fill = hf, hfill
        ws.column_dimensions[c.column_letter].width = WIDTHS[i - 1]
    for t in tasks:
        ws.append([t["id"], t["job"], t["client"], t["task"], t["kind"], t.get("due"), round(t["score"]), round(t["cod"], 2),
                   t["effort"], t["why"], t["source"], "open", "yes" if t["id"] in board_ids else "", t.get("person") or ""])
    for row in ws.iter_rows(min_row=2):
        for c in row: c.font, c.fill = f, grey
        row[5].number_format = "dd/mm/yyyy"; row[6].number_format = "£#,##0"; row[7].number_format = "£#,##0.00"
        row[9].alignment = Alignment(wrap_text=False)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    return ws

def write_fee_columns(wb, est):
    """Fill the grey "Fee estimate £" and "Fee basis" columns on Jobs, after "Fee / value £". Rows with a typed
    fee, or not Active, are left blank. Never touches a human column."""
    from openpyxl.styles import Font, PatternFill
    ws = wb["Jobs"]
    head = [str(c.value).strip() if c.value is not None else "" for c in ws[1]]
    if "Fee estimate £" not in head:
        at = head.index("Fee / value £") + 2
        ws.insert_cols(at, 2)
        ws.cell(1, at, "Fee estimate £"); ws.cell(1, at + 1, "Fee basis")
        for c in (ws.cell(1, at), ws.cell(1, at + 1)):
            c.font, c.fill = Font(name="Arial", bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3864")
        ws.column_dimensions[ws.cell(1, at).column_letter].width = 12
        ws.column_dimensions[ws.cell(1, at + 1).column_letter].width = 60
        head = [str(c.value).strip() if c.value is not None else "" for c in ws[1]]
    ce, cb, cr = head.index("Fee estimate £") + 1, head.index("Fee basis") + 1, head.index("Job ref") + 1
    grey, f = PatternFill("solid", fgColor="EDEDED"), Font(name="Arial", size=10)
    for r in range(2, ws.max_row + 1):
        e = est.get(ws.cell(r, cr).value)
        a, b = ws.cell(r, ce, e[0] if e else None), ws.cell(r, cb, e[1] if e else None)
        for c in (a, b): c.fill, c.font = grey, f
        a.number_format = "£#,##0"


STEP_COLS = ("Next step", "Next step source")

def next_steps(wb, today):
    """{job ref: (step text, source)} for every job on Jobs, from the one resolver (shared/next_step.py). Jobs with no
    step at all are left out. A problem on one job leaves that job out and never stops the run."""
    chain = chain_from_rows(rows(wb, "Rules"))
    cards = {ref(c.get("Job ref")): c for c in rows(wb, "Job cards")}
    out = {}
    for j in rows(wb, "Jobs"):
        jr = ref(j.get("Job ref"))
        if not jr: continue
        try: step = resolve(j, cards.get(jr), chain, today)
        except Exception as e:                  # noqa: BLE001
            print(f"Next step: {jr} left out ({type(e).__name__})"); continue
        if step["text"]: out[jr] = (step["text"], step["source"])
    return out

def write_next_step_columns(wb, steps):
    """Fill the grey "Next step" and "Next step source" columns on Jobs (added at the end if the master has no such
    columns yet). Every job row is rewritten, so a step that has gone leaves a blank. Never touches a human column."""
    from openpyxl.styles import Font, PatternFill
    ws = wb["Jobs"]
    head = [str(c.value).strip() if c.value is not None else "" for c in ws[1]]
    for title in STEP_COLS:
        if title in head: continue
        at = len(head) + 1
        c = ws.cell(1, at, title)
        c.font, c.fill = Font(name="Arial", bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3864")
        ws.column_dimensions[c.column_letter].width = 60 if title == "Next step" else 14
        head.append(title)
    cs, cc, cr = head.index("Next step") + 1, head.index("Next step source") + 1, head.index("Job ref") + 1
    grey, f = PatternFill("solid", fgColor="EDEDED"), Font(name="Arial", size=10)
    for r in range(2, ws.max_row + 1):
        e = steps.get(ref(ws.cell(r, cr).value))
        for col, v in ((cs, e[0] if e else None), (cc, e[1] if e else None)):
            c = ws.cell(r, col, v); c.fill, c.font = grey, f


XERO_COPY = ROOT / "output" / "xero_invoices.csv"     # output/ is kept in the SharePoint state, never in git

def xero_rows(export=None, settings_path=None, log=print, fetch=None, today=None):
    """Invoices from an export if one is given; else today's copy (the daily run reads Xero in its own step,
    `python -m shared.xero fetch`, before the state is saved); else read live (read only); else the last copy.
    Returns [] when there is no Xero at all: the board is then built from the master alone.
    How old a copy is comes from the time saved beside it (output/xero_fetched.txt), not the file's date: the
    state's unzip re-dates every file. `today` is a UTC date (default today in UTC)."""
    if export: return read_xero(export)
    from shared import xero as X
    today = today or dt.datetime.now(dt.timezone.utc).date()
    read_at = X.fetched_at(XERO_COPY) if XERO_COPY.exists() else None
    if read_at and read_at.date() == today:
        log(f"Xero: using today's invoices (read {read_at:%H:%M} UTC)")
        return read_xero(XERO_COPY)
    try:
        rows = (fetch or X.fetch)(X.settings(settings_path or ROOT / "settings.env"))
        if rows is not None:
            X.save_csv(rows, XERO_COPY)
            log(f"Xero: {len(rows)} invoices read (read only)")
            return rows
        log("Xero: not set up (no XERO_CLIENT_ID in settings); invoices from the master only")
    except Exception as e:
        log(f"Xero: could not read invoices ({e})")
    if XERO_COPY.exists():
        read_at = X.fetched_at(XERO_COPY)
        if read_at: log(f"Xero: using the last copy read, {(today - read_at.date()).days} days old (read {read_at:%Y-%m-%d %H:%M} UTC)")
        else: log("Xero: using the last copy read; when it was read is not known")
        return read_xero(XERO_COPY)
    return []


# ---------------------------------------------------------------- every job, for the page's "All jobs"
CARD_KEYS = ["Job in short", "In plain English", "Client story", "Where it's at", "Steps", "Next action",
             "Next steps (Context File)", "Deadline note", "Watch out", "Register correction", "Who's who", "Terms explained",
             "Reference numbers", "Card timeline", "Checks", "Confidence", "Card updated", "Override: next action", "Human note",
             "Waiting on", "Last activity"]


def _txt(v):
    if v is None: return ""
    if isinstance(v, (dt.date, dt.datetime)): return v.isoformat()[:10]
    return str(v).strip()


UPDATE_LABEL = {"email in": "Email in", "email out": "Email out", "file": "File", "photos": "Photos", "invoice": "Invoice",
                "draft": "Draft email (not sent)"}


def updates_by_job(timeline, ref, n=5):
    """Timeline tab -> {job ref: [{"date", "what"}, ...]}: each job's n latest updates, newest first (on the same day
    the later Timeline row first). For "All jobs": what changed on the job and when."""
    out = {}
    for i, r in enumerate(timeline):
        jr, day = ref(r.get("Job ref")), _txt(r.get("Date"))[:10]
        if not jr or not day: continue
        ev = _txt(r.get("Event")).lower()
        label = UPDATE_LABEL.get(ev, ev.capitalize() or "Update")
        who = _txt(r.get("Who / party"))
        if ev in ("email in", "email out") and _txt(r.get("From → to")): label += ", " + _txt(r.get("From → to"))
        elif ev == "email in" and who: label += " from " + ("the client" if who.lower() == "client" else who)
        what = label + (f": {_txt(r.get('Detail'))}" if _txt(r.get("Detail")) else "")
        if _txt(r.get("Stage it marks")): what += f" (stage: {_txt(r.get('Stage it marks'))})"
        if len(what) > 160: what = what[:157].rstrip() + "..."
        out.setdefault(jr, []).append((day, i, what))
    return {jr: [{"date": d, "what": w} for d, _, w in sorted(us, reverse=True)[:n]] for jr, us in out.items()}


# people outside Banks seen on a job's emails (mail_layer, output/job_contacts.csv): Banks-E-Sign's signer pick list.
# Only those with a known part in the job (client, solicitor, council, utility...); automated senders never.
PEOPLE_NOISE = re.compile(r"no-?reply|donotreply|do-not-reply|notification|newsletter|mailer|marketing|receipt|orders?@|news@", re.I)


def people_by_job(path=None, n=12):
    """-> {job ref: [{name, email, role}]}, newest first, at most n a job. Nothing when the file is missing."""
    path = Path(path) if path else ROOT / "output" / "job_contacts.csv"
    if not path.exists(): return {}
    out, seen = {}, set()
    rows_ = sorted(csv.DictReader(open(path, encoding="utf-8", newline="")), key=lambda c: c.get("last_seen") or "", reverse=True)
    for c in rows_:
        jr, e, role = (c.get("job_ref") or "").strip().upper(), (c.get("email") or "").strip().lower(), (c.get("role") or "").strip()
        if not jr or not e or role in ("", "other") or (jr, e) in seen or PEOPLE_NOISE.search(e): continue
        if len(out.get(jr, [])) >= n: continue
        seen.add((jr, e))
        out.setdefault(jr, []).append({"name": (c.get("name") or "").strip()[:120], "email": e[:200], "role": role.rstrip("?")[:60]})
    return out


def unpaid_invoices(invs):
    """A job's Xero invoices ({"number", "date", "total", "due"}, from shared.paid.load) -> the ones with money
    still to pay, oldest first, for the board's Debtors list. An unreadable amount (None) is never shown as paid."""
    out = [{"number": i.get("number") or "", "date": i.get("date") or "", "total": i.get("total"), "due": i.get("due")}
           for i in invs or [] if i.get("due") is None or i.get("due") > 0.005]
    return sorted(out, key=lambda i: (i["date"], i["number"]))


def job_plans(tasks, today, planned=None, claimed=()):
    """{job ref: what the page needs to plan the day}: each job's first task in the priority order, how long it takes, how
    long they have waited for our reply, and who the morning run gave it to (planned: {task id: name}).
    A step someone claimed (claimed: task ids) stays the job's step, so the claim still shows."""
    out = {}
    first = lambda t: PLAN.order_key(dict(t, hours=t["effort"], replying=t["kind"] == "respond"), today)
    for t in sorted(tasks, key=lambda t: (t["id"] not in claimed, first(t))):
        p = {"task": t["id"], "step": t["task"], "kind": t["kind"], "hours": t["effort"], "role": t.get("person") or "",
             "value": round(t.get("value") or 0), "waited": int(t.get("waited") or 0) if t["kind"] == "respond" else 0}
        who = (planned or {}).get(t["id"])
        if who: p["for"] = who
        had = out.get(t["job"])
        if not had or (who and "for" not in had and had["task"] not in claimed): out[t["job"]] = p
    return out


def job_cards(wb, people=None, xero=None, today=None, plans=None):
    """The master -> ({ref: card}, [short rows]) for every job on the Jobs tab: the Job cards row (as on the job's
    PDF), with the job's status, stage, owner and fee from Jobs, the client's contact details from Clients, the
    people seen on the job's emails (people_by_job) and the job's unpaid Xero invoices (xero: {job ref: invoices},
    read from the Xero copy by default; read only)."""
    people = people_by_job() if people is None else people
    if xero is None:
        from shared import paid as PAID
        xero = PAID.load()
    cards_tab = {ref(c.get("Job ref")): c for c in rows(wb, "Job cards")}
    clients = {_txt(c.get("Client ref")): c for c in rows(wb, "Clients")}
    updates = updates_by_job(rows(wb, "Timeline"), ref)
    chain, today = chain_from_rows(rows(wb, "Rules")), today or dt.date.today()
    cards, short = {}, []
    for j in rows(wb, "Jobs"):
        jr = ref(j.get("Job ref"))
        if not jr or jr in cards: continue
        c, cl = cards_tab.get(jr, {}), clients.get(_txt(j.get("Client ref")), {})
        fee = j.get("Fee / value £")
        card = {k: _txt(c.get(k)) for k in CARD_KEYS if _txt(c.get(k))}
        card.update({
            "Job ref": jr,
            "Client": _txt(c.get("Client")) or _txt(j.get("Client (folder)")),
            "Job in short": card.get("Job in short") or _txt(c.get("Job")) or _txt(j.get("Instruction name")),
            "Service": _txt(j.get("Service (standard)")) or _txt(c.get("Service")),
            "Stage": _txt(j.get("Stage (auto)")) or _txt(j.get("Stage (monday)")),
            "Surveyor": _txt(j.get("Owner")).split(" ")[0],
            "Job status": _txt(j.get("Job status")),
            "Fee £": fee if isinstance(fee, (int, float)) else None,
            "Last activity": card.get("Last activity") or _txt(j.get("Last file date (needs daily run)")) or _txt(j.get("Last updated (monday)")),
            "Waiting on": card.get("Waiting on") or _txt(j.get("Waiting on / whose court")),
            "client_contact": {k: _txt(cl.get(k)) for k in ("Phone", "Email", "Address") if _txt(cl.get(k))},
            "folder": _txt(cl.get("SharePoint folder")),
            "pdf": _txt(c.get("Card PDF")),
        })
        found = card_date(j, c, today)              # the Deadline box: the Deadline column, or the card's key date
        if found: card.update({"Deadline": found["date"].isoformat(), "Deadline kind": found["kind"], "Deadline what": found["what"]})
        side = court(j.get("Waiting on / whose court"))[0]
        if xero.get(jr): card["Xero n"] = len(xero[jr])     # so a bill raised after Completed can be told from an old one
        if side: card["Court"] = side
        if (plans or {}).get(jr): card["Plan"] = plans[jr]
        if xero.get(jr) and not unpaid_invoices(xero[jr]): card["Xero paid"] = True     # proven, as in shared/paid.py
        try:                                        # the one next step, as on the board (the desk reads this, not "Next action")
            step = resolve(j, cards_tab.get(jr), chain, today)
            if step["text"]: card["Next step"] = step["text"]
            hold = hold_until(step, found, today)
            if hold: card["Hold"] = hold.isoformat()        # waiting until then (day.js laneOf)
        except Exception as e:                      # noqa: BLE001
            print(f"Job cards: no next step for {jr} ({type(e).__name__})")
        if people.get(jr): card["people"] = people[jr]
        ups = updates.get(jr, [])
        if ups: card.update({"Updates": ups, "Updated": ups[0]["date"], "Latest update": ups[0]["what"]})
        unpaid = unpaid_invoices(xero.get(jr))
        if unpaid:                                  # money still owed on the job, as Xero shows it
            card.update({"Unpaid invoices": unpaid, "Owed £": round(sum(i["due"] or 0 for i in unpaid), 2)})
        cards[jr] = card
        row = {k: card.get(k) for k in ("Job ref", "Client", "Job in short", "Service", "Stage", "Surveyor", "Job status",
                                        "Fee £", "Deadline", "Last activity", "Waiting on", "Updated", "Latest update",
                                        "Deadline kind", "Deadline what", "Court", "Plan", "Xero paid", "Xero n", "Hold")}
        row = {k: v for k, v in row.items() if v is not None or k in ("Fee £", "Deadline")}
        if card["client_contact"].get("Address"): row["Address"] = card["client_contact"]["Address"][:120]
        if unpaid: row.update({"Unpaid invoices": unpaid, "Owed £": card["Owed £"]})
        row["find"] = " ".join(card.get(k, "") for k in ("In plain English", "Where it's at", "Who's who", "Reference numbers"))[:300]
        short.append(row)
    return cards, short


def open_list(settings_path):
    """-> (the "Job board" List, settings, token function), or (None, settings, None) when no List is set up."""
    import msal
    from shared import board_list as BL
    cfg = {}
    for line in Path(settings_path).read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1); cfg[k.strip()] = v.strip()
    board_ids = CFG / "board_list.env"            # the List's ids are not secret, so they live in config
    if board_ids.exists():
        for line in board_ids.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1); cfg.setdefault(k.strip(), v.strip())
    if not (cfg.get("BOARD_SITE_ID") and cfg.get("BOARD_LIST_ID")): return None, cfg, None
    app = msal.ConfidentialClientApplication(cfg["CLIENT_ID"], authority=f"https://login.microsoftonline.com/{cfg['TENANT_ID']}",
                                             client_credential=cfg["CLIENT_SECRET"])
    token = lambda: app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])["access_token"]  # msal caches it
    return BL.JobBoardList(token, cfg["BOARD_SITE_ID"], cfg["BOARD_LIST_ID"]), cfg, token


def publish_board(tasks, today, opened, force=False, wb=None, jobs_only=False):
    """Write today's board to the 'Job board' List. -> the tasks on the page: today's new board, or, when nothing
    was written (today's is already up, or no one is in today), the board the List shows now. None if there is no
    List or it has never had a board."""
    from shared import board_list as BL
    lst, cfg, token = opened
    if lst is None:
        print("Job board: no List set up yet (BOARD_SITE_ID, BOARD_LIST_ID); board not published"); return None
    planned = {}
    def extras():                               # Leads, All jobs, report packs: after the board, so they never delay it
        if not jobs_only:                           # the leads the scan found, for the Leads page (register/enquiries.py)
            try:
                from register import enquiries as EQ
                EQ.publish_saved(lst, cfg, ROOT / "output")
            except Exception as e:                  # noqa: BLE001  (its text could quote a lead)
                print(f"Job board: leads not published ({type(e).__name__})")
        if wb is not None:                          # every job for "All jobs"; a problem here never stops the board
            try:
                claimed = BL.claimed_ids(tasks, lst.last_read)
                BL.publish_jobs(lst, *job_cards(wb, today=today, plans=job_plans(tasks, today, planned, claimed)))
            except Exception as e:                  # noqa: BLE001
                print(f"Job board: all jobs not written ({type(e).__name__}: {str(e)[:200]})")
            try:                                    # the report packs for the Reports page (register/report_packs.py)
                from register import report_packs as RP, pack_research as PR, pack_plan as PP
                packs, existing = RP.packs(wb, rows, ref), lst.read()
                current = set()
                try:                                # fill in what every source can answer; never stops the packs
                    current = PR.research(packs, existing, wb, rows, ref, cfg, cap=PR.research_cap(cfg), token_fn=token)
                except Exception as e:              # noqa: BLE001
                    print(f"Job board: report pack research not done ({type(e).__name__}: {str(e)[:200]})")
                for pid, p in packs.items():        # found / check / ask, and what was tried (register/pack_plan.py)
                    PP.plan(p, pid in current)
                waiting = sum(1 for p in packs.values() if not p["plan"]["done"])
                print(f"Report packs: research current for {len(current)}; {waiting} still being planned"
                      + (" (research has not run on their job's latest evidence yet)" if waiting else ""))
                RP.publish(lst, packs, existing=existing, finished=RP.finished_fn(wb, rows, ref))
            except Exception as e:                  # noqa: BLE001
                print(f"Job board: report packs not written ({type(e).__name__}: {str(e)[:200]})")
    if jobs_only:
        extras(); return []
    from register import board_timeline
    board_timeline.record(lst)                  # the team's done ticks and notes for the Timeline; never stops the board
    def brief_fn(board):                        # the brief behind each card; only called for a board being written
        from register import briefs as BR       # here, so a problem loading it only costs the briefs, never the board
        return BR.write_briefs(board, wb, cap=BL.MAX_CARDS, workers=6)
    board = BL.publish(lst, tasks, today, BL.team_today(today, CFG), force=force,
                       brief_fn=brief_fn if wb is not None else None)
    planned.update({t["id"]: t["planned_for"] for t in board or [] if t.get("planned_for")})
    if board is None: planned.update(BL.planned_on(lst.last_read))    # a weekend, or already up: who has what stays as it is
    extras()
    if board is not None: return board
    shown = BL.on_board(lst.last_read)
    return None if shown is None else [t for t in tasks if t["id"] in shown]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--master", required=True)
    ap.add_argument("--out", required=True, help="where to save the copy (never the live master; saved without --publish, or when --write-master is set)")
    ap.add_argument("--xero", help="Xero sales invoices export (CSV). Without it, Xero is read live if settings.env has XERO_CLIENT_ID")
    ap.add_argument("--settings", default=str(ROOT / "settings.env"))
    ap.add_argument("--today", help="YYYY-MM-DD (default: today)")
    ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--publish", action="store_true",
                    help="also write today's board to the SharePoint 'Job board' List (needs BOARD_SITE_ID and BOARD_LIST_ID)")
    ap.add_argument("--force", action="store_true", help="with --publish: rebuild today's board even if it is already up")
    ap.add_argument("--write-master", action="store_true",
                    help="also write Jobs 'Next step' and 'Next step source' into the --out copy (the daily run only; never the mid-day board run)")
    ap.add_argument("--jobs-only", action="store_true", help="with --publish: write only the All jobs list, not the board")
    a = ap.parse_args(argv)
    if Path(a.out).resolve() == Path(a.master).resolve(): sys.exit("--out must be a copy, not the master itself")
    import openpyxl
    today = dt.date.fromisoformat(a.today) if a.today else dt.date.today()
    # --publish (the daily run): the board goes to the SharePoint List and the copy is deleted straight after, so the
    # master is opened read only and no copy is saved. Without --publish the copy gets the All tasks tab and fee columns.
    wb = openpyxl.load_workbook(a.master, read_only=a.publish and not a.write_master)   # writing columns needs it editable
    opened, states = open_list(a.settings) if a.publish else (None, {}, None), {}
    if opened[0]: states = opened[0].job_states()   # what staff changed on the board; if it can't be read, nothing is published
    if a.jobs_only:                              # only the All jobs list: Xero is not read live (its token rotates)
        publish_board(build_tasks(wb, today, read_xero(XERO_COPY), states=states)[0], today, opened, wb=wb, jobs_only=True); return
    tasks, est = build_tasks(wb, today, xero_rows(a.xero, a.settings), states=states)
    for t in tasks:
        if t.get("estimated") and t["job"] in est: t["fee_basis"] = est[t["job"]][1]
    hours = team_hours(today)
    board = publish_board(tasks, today, opened, a.force, wb=wb) if a.publish else None
    if board is None: board = P.pick_board(tasks, hours)
    if a.write_master:                           # the daily run's grey columns; a problem here never stops the board
        try:
            write_next_step_columns(wb, next_steps(wb, today))
            if a.publish: wb.save(a.out)             # without --publish the save below covers it
        except Exception as e:                       # noqa: BLE001
            print(f"Next step columns not written ({type(e).__name__}: {str(e)[:200]})")
    if not a.publish:
        write_all_tasks(wb, tasks, {t["id"] for t in board})
        write_fee_columns(wb, est)
        wb.save(a.out)
    kinds = collections.Counter(t["kind"] for t in tasks)
    print(f"{len(tasks)} tasks ({', '.join(f'{k} {n}' for k, n in kinds.most_common())}); "
          f"{len(est)} fee estimates; board {len(board)} tasks, {sum(t['effort'] for t in board):.1f} of {hours:g} team hours "
          f"({', '.join(f'{k} {n}' for k, n in collections.Counter(t['kind'] for t in board).most_common())})")
    for i, t in enumerate(tasks[:a.top], 1):
        print(f"{i:>2}. £{t['score']:>6,.0f}/h  {t['job']:<8} {t['kind']:<7} {t['task'][:70]}\n      {t['why']}")


if __name__ == "__main__":
    main()

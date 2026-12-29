"""One next step per job. Every consumer (board, Context File PDF, briefs, run report) calls resolve(), so they
cannot drift. Pure: no I/O. Order: staff override, a fresh job card, the Rules chain, the Monday text."""
import datetime as dt
import re

from register import fees as FEES         # money() for typed numbers
from register import rules as RR          # old step names -> today's (current_name)

TITLE_MAX = 72                     # a title stays short; a longer line is kept whole in "detail"
ISO = re.compile(r"(\d{4}-\d{2}-\d{2})")


def day(v):
    if isinstance(v, dt.datetime): return v.date()
    if isinstance(v, dt.date): return v
    m = ISO.search(str(v or ""))
    try: return dt.date.fromisoformat(m.group(1)) if m else None
    except ValueError: return None


def num(v):
    try: return float(v)
    except (TypeError, ValueError): return FEES.money(v)

def rows(wb, tab):
    if tab not in wb.sheetnames: return []
    it = wb[tab].iter_rows(values_only=True)
    head = [str(h).strip() if h is not None else "" for h in next(it, [])]
    return [dict(zip(head, r)) for r in it if any(v not in (None, "") for v in r)]


# ---------------------------------------------------------------- task kinds
NEXT_KINDS = [
    ("none", r"^(wait|await|monitor|receive decision|nothing)"),
    ("bill", r"\braise\b.*\bfee account\b|raise (the )?invoice|send (the )?invoice"),
    ("chase", r"^chase"),
    ("review", r"^(review|check)"),
    ("build", r"\b(write|draft|draw|prepare|complete|do the|progress the work|inspect|measure|mark items|issue the report|produce)\b"),
]

def next_kind(text):
    t = str(text or "").strip().lower()
    if not t or t in ("-", "—"): return None
    for kind, pat in NEXT_KINDS:
        if re.search(pat, t): return kind
    return "admin"


# ---------------------------------------------------------------- the job card's next action
DUE_BY = re.compile(r"\s*\((?:by|do by|due)\s+([^)]+)\)\s*\.?\s*$", re.I)

ROLE_PREFIX = re.compile(r"^(surveyor|admin):\s+(.+)$", re.I)

def date_words(s):
    """'8 Dec 2026', '8 December 2026' or '2026-12-08' -> a date, else None."""
    s = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", str(s or "").strip().rstrip("."))
    for f in ("%d %b %Y", "%d %B %Y", "%Y-%m-%d", "%d/%m/%Y"):
        try: return dt.datetime.strptime(s, f).date()
        except ValueError: pass
    return None

def card_action(text):
    """'1. Luke: Open the application. (by 8 Dec 2026)' -> ('Open the application', 'Luke', date(2026, 12, 8)),
    from the first line. No name or no date -> None for it."""
    line = next((l for l in str(text or "").splitlines() if l.strip()), "").strip()
    line = re.sub(r"^(?:\d+\s*[.)]|[-•*])\s*", "", line)
    due, m = None, DUE_BY.search(line)
    if m: due, line = date_words(m.group(1)), line[:m.start()]
    person, m = None, re.match(r"^([A-Z][\w'’.-]*(?:\s+(?:and\s+)?[A-Z][\w'’.-]*){0,2}):\s+(.+)$", line)
    if m: person, line = m.group(1), m.group(2)
    else:
        m = ROLE_PREFIX.match(line)            # "surveyor: Chase the council": the role in any case, never part of the task
        if m: person, line = m.group(1).capitalize(), m.group(2)
    line = line[:1].upper() + line[1:]
    return no_draft(line.strip().rstrip(".").strip()), person, due

# A drafted email sits in one person's Outlook, so no one else can finish or check it (Maxwell, 14 Dec 2026).
# The task is to send the email; the draft is only context, in the brief.
DRAFT_TASK = re.compile(
    r"^(?:finish(?:\s+off)?|complete|check|review|approve|look over|tidy up|finali[sz]e|send|sign off)\s+"
    r"(?:(?:the|your|a|an|[A-Z][a-z]+['’]s)\s+)?(?:unsent\s+)?draft(?:ed)?\s+(?:email|e-mail|reply|response|message|letter)?\s*"
    r"(?:(?:in|from)\s+(?:the\s+|[A-Z][a-z]+['’]s\s+)?drafts(?:\s+folder)?\s+)?(?:to|for)\s+(?P<who>.+?)"
    r"(?:\s+(?:about|on|re|regarding|asking (?:for|about))\s+(?P<what>.+?))?(?:,?\s+because\s+(?P<why>.+))?$", re.I)

# Wider net than DRAFT_TASK, used only to reject steps that handle an EXISTING unsent draft, which no one but its
# owner can do: a handling verb then "draft" alone or "draft email/reply/response/message" (a draft document such as a
# lease or report is a real task), or any mention of the Drafts folder. Never a step that starts "Draft ...".
DRAFT_WORDING = re.compile(
    r"^(?:send|check|review|finish(?:\s+off)?|complete|approve|look over|tidy up|finali[sz]e|sign off)\s+"
    r"(?:(?:the|your|a|an|\S+['’]s)\s+)?(?:unsent\s+)?draft(?:ed)?(?=\s*$|\s+(?:email|e-mail|reply|response|message|in|from)\b)|"
    r"\bdrafts\s+folder\b|\bin\s+(?:(?:the|\S+['’]s)\s+)?drafts\b", re.I)

def is_draft_task(text):
    """True for a step that tells someone to send, check or finish an unsent draft."""
    t = str(text or "").strip()
    return bool(t and (DRAFT_TASK.match(t) or DRAFT_WORDING.search(t)))

def no_draft(action):
    """'Finish the draft reply to Jane Tucker about the access licence' -> 'Send Jane Tucker an email about the access
    licence'. Anything else comes back as it was."""
    m = DRAFT_TASK.match(str(action or "").strip())
    if not m: return action
    out = f"Send {m.group('who').strip()} an email about {(m.group('what') or 'this job').strip()}"
    return out + (f" because {m.group('why').strip()}" if m.group("why") else "")

CARD_KINDS = [
    ("none", r"^(wait|await|monitor|nothing|no action)\b"),
    ("bill", r"^(raise|send|issue|prepare|draft)\b.*\b(fee account|invoice)"),
    ("respond", r"^(reply|respond|email|e-mail|answer|write back)\b"),
    ("chase", r"^(chase|follow up|remind)\b"),
    ("build", r"^(draft|write|prepare|rewrite|draw|produce)\b"),
    ("check", r"^check\b"),
    ("review", r"^review\b"),
]

def card_kind(text):
    """The kind of a card or staff action, from its first verb; anything else is admin."""
    t = str(text or "").strip().lower()
    if not t or t in ("-", "—"): return None
    for kind, pat in CARD_KINDS:
        if re.search(pat, t): return kind
    return "admin"


# ---------------------------------------------------------------- the Rules chain
SETUP_STEP = re.compile(r"\bissue (a |the )?c-?ref\b|\b(create|set up|make) (the |a )?job folder\b", re.I)
SIGNED_TERMS = re.compile(r"\bchase (the )?signed terms\b|\bwait for the client to sign the terms\b", re.I)

def rules_chain(wb):
    """{(service, step lower): (task no., following step)} from the Rules tab."""
    return chain_from_rows(rows(wb, "Rules"))

def chain_from_rows(rule_rows):
    """The same chain from Rules rows already read as dicts (the run report reads its tabs that way)."""
    out = {}
    for r in rule_rows:
        sv, step = str(r.get("Service (standard)") or "").strip(), str(r.get("Task (do this)") or "").strip()
        if sv and step: out[(sv, step.lower())] = (num(r.get("Task no.")), str(r.get("Then next task") or "").strip())
    return out

def rules_tab_edits(rule_rows, defaults, baseline=None):
    """Staff edits to "Then next task" on the Rules tab: {(service, step lower): text}. An edit is a non-blank cell that
    differs from what rules.py gives for that step and from what the last build wrote there (`baseline`, {"service|no": text},
    so a cell merely left over from an older rules.py is not taken for an edit). `defaults` is {(service, step lower): text}."""
    out = {}
    for r in rule_rows:
        sv, step = str(r.get("Service (standard)") or "").strip(), str(r.get("Task (do this)") or "").strip()
        live = str(r.get("Then next task") or "").strip()
        if not (sv and step and live): continue
        no = num(r.get("Task no."))
        was = (baseline or {}).get(f"{sv}|{int(no) if no is not None and no == int(no) else no}")
        if live == defaults.get((sv, step.lower()), "") or (was is not None and live == str(was).strip()): continue
        out[(sv, step.lower())] = live
    return out

def live_rules_edits(live_path, defaults, generated_path=None):
    """rules_tab_edits() from the live master's Rules tab on disk. {} when there is no file or it cannot be read."""
    import json, os
    from openpyxl import load_workbook
    if not live_path or not os.path.exists(live_path): return {}
    base = None
    if generated_path and os.path.exists(generated_path):
        try: base = json.load(open(generated_path, encoding="utf-8")).get("Rules", {}).get("Then next task")
        except Exception: base = None
    wb = load_workbook(live_path, read_only=True)
    try: return rules_tab_edits(rows(wb, "Rules"), defaults, base)
    finally: wb.close()

def reached(job):
    """Steps in "Stages reached (timeline)": 'A (2026-04-01) > B (2026-05-08)' -> ['a', 'b']."""
    txt = str(job.get("Stages reached (timeline)") or "")
    return [re.sub(r"\s*\(\d{4}-\d{2}-\d{2}\)\s*$", "", x).strip().lower() for x in txt.split(">") if x.strip()]

def chain_step(step, service, chain, done):
    """The Rules chain's next action, moved on past steps already done: one that only sets up the job ref or folder
    (the job is on the master with a ref), and "Chase signed terms" once Stages reached (`done`) shows it or a later
    step. -> the step to do, or None if the chain has nothing after it."""
    seen = set()
    # the master may still hold a step's old name: today's name, when the Rules tab has that and not the old one
    fix = lambda x: x if (service, x.lower()) in chain else RR.current_name(x, service)
    step = fix(step) if step else step
    done = set(done) | {fix(d).lower() for d in done}
    while step and step.lower() not in seen:
        seen.add(step.lower())
        no = (chain.get((service, step.lower())) or (None,))[0]
        later = step.lower() in done or (no is not None and any(
            (chain.get((service, d)) or (None,))[0] is not None and chain[(service, d)][0] >= no for d in done))
        if not (SETUP_STEP.search(step) or (SIGNED_TERMS.search(step) and later)): return step
        step = (chain.get((service, step.lower())) or (None, None))[1]
    return None


# ---------------------------------------------------------------- the resolver
def card_fresh(job, card):
    """The job card can lead the next task: it was deep-checked on or after the last evidence update (a blank
    evidence date counts as old), and its Confidence is not low or fallback. Job first, card as the fallback place
    for each field."""
    pick = lambda k: job.get(k) if job.get(k) not in (None, "") else (card or {}).get(k)
    checked = day(pick("Last deep check"))
    if not checked: return False
    evidence = day(pick("Last evidence update"))
    if evidence and checked < evidence: return False
    return str(pick("Confidence") or "").strip().lower() not in ("low", "fallback")

def step_key(job_ref, kind, subject):
    """A stable id for a board task: 'C900-1|chase|planning-officer'. The subject is slugged to 40 characters."""
    slug = re.sub(r"[^a-z0-9]+", "-", str(subject or "").lower()).strip("-")[:40].strip("-")
    return f"{job_ref}|{kind}|{slug}"

def _level(text, kind_of, source):
    """One level's answer, or None to fall through: nothing there, or only an unsent-draft step."""
    if not str(text or "").strip(): return None
    action, person, due = card_action(text) if source in ("staff", "card") else (no_draft(str(text).strip()), None, None)
    if not action or is_draft_task(action): return None
    return {"text": action, "kind": kind_of(action), "source": source, "person": person or "", "due": due,
            "detail": action if len(action) > TITLE_MAX else ""}

def resolve(job, card, chain, today):
    """The job's next step: staff override, then a fresh job card's step, then the Rules chain, then the Monday text.
    -> {text, kind, source, person, due, detail}; text is "" and source "next" when there is nothing at all.
    `person` is only what the card line named; callers turn it into a role. `today` is for callers' due-date maths."""
    card = card or {}
    service = str(job.get("Service (standard)") or "").strip()
    out = _level(card.get("Override: next action"), card_kind, "staff")
    if not out and card_fresh(job, card):
        out = _level(job.get("Next action (specific)"), card_kind, "card")
    monday = str(job.get("Next action") or "").strip()
    if not out and monday:
        try: step = chain_step(monday, service, chain, reached(job))
        except Exception: step = None          # a bad chain must never stop the board
        out = _level(step, next_kind, "next")
        if not out and not step: out = _level(monday, next_kind, "monday")
    return out or {"text": "", "kind": None, "source": "next", "person": "", "due": None, "detail": ""}

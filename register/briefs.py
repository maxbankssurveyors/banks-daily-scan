"""
briefs.py - the click-by-click brief behind each card on the Job board, written for a new hire with no surveying background.

For each task on today's board:
1. gather(task, wb) collects the facts from the master: the Clients row, the Jobs row, the job's Job card text (summary,
   waiting on, next action, staff overrides and notes), the last few Timeline events and file names, the latest email
   in, glossary terms that appear, and the job folder link. A fact that is not on the master stays missing: never guessed.
2. The how-to for the task's kind (config/howto/<kind>.md: reply, chase, bill, check, review, draft, admin, service)
   gives the firm's real folders and buttons, with [check] where they are not known yet.
3. Claude (headless, on the firm's plan, exactly like the Job cards in cards/ai_step.py: no tools, no MCP servers, no
   settings or hooks, no session saved, an empty folder) fills the how-to with this job's facts and replies with JSON.
   The reply is checked and trimmed; any amount, job ref or date in it that is not in the facts gets [check] after it.
   For a chase or a reply, Claude also writes a ready-to-send draft, which goes into the writing step.
   If Claude fails or replies with junk, a plain brief is built from the facts alone: "What this task is" says who,
   what and since when for this job (task_lines), any missing one marked [check], and the how-to gives the steps.

The "who the client is" and "what the job is" panels, the links, the email panel and "ask" come from the master and
the Job card, never from Claude, so the board never contradicts the card. The "why" line stays the one register/tasks.py
wrote (it follows the fee rules: an estimate is always called an estimate).

Nothing here touches email, SharePoint or Monday. It reads the workbook it is given and calls run_claude(prompt).
"""
import csv
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CFG = ROOT / "config"
HOWTO = CFG / "howto"
WORK = ROOT / "output" / "briefs"

CACHE = WORK / "cache"     # Claude's reply per brief, keyed on its inputs (kept between runs by the state zip)
CACHE_DAYS = 14            # a cached reply not used for this many days (by the index's dates, not file dates) is dropped
DAYCOUNT = re.compile(r"\d+\s*(?:day|week)s?(?:\(s\))?", re.I)   # "waited 12 days" changes daily without news
BRIEF_MAX = 40000          # characters of brief JSON; board_list.page_task's limit for the whole card is 60,000
CHECK = "[check]"
JOBREF = re.compile(r"\bC?\s?(\d{1,4})\s?-\s?(\d{1,3})\b", re.I)
ISO = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")

# register/tasks.py task kinds -> the how-to file (config/howto/<name>.md)
HOWTO_FOR = {"respond": "reply", "prospect": "reply", "chase": "chase", "bill": "bill", "check": "check",
             "review": "review", "build": "draft", "admin": "admin"}

# Office words every brief uses. config/glossary.csv (the cards' glossary) wins where it has the same term.
HOUSE_WORDS = [
    ("SharePoint", "The firm's online filing system. Every client and job has a folder there. It opens in your web browser."),
    ("job folder", "The SharePoint folder for one piece of work, inside the client's folder. Its name starts with the job reference."),
    ("job reference", "The job's code, such as C12-3: C12 is the client, 3 is the job. It goes on every letter, file name and bill."),
    ("Job card", "A one-page summary of a job (a PDF in its job folder named '00 Job card - ' and the job reference): what the job is, where it is up to and what happens next."),
    ("master spreadsheet", "The firm's main Excel file listing every client and job. The Clients tab holds names and addresses; the Jobs tab holds each job's stage and fee."),
    ("Outlook", "The firm's email program."),
    ("Teams", "Microsoft Teams, the firm's chat program."),
    ("fee account", "What the firm calls a bill or invoice to a client."),
    ("Drafts", "The Outlook folder where emails you have written but not sent are kept."),
]

RULES = """You write the brief behind one task card on the Job board of Banks Chartered Surveyors, a small rural surveying firm.
The reader is a new hire with no surveying background who does not know the client, the job or any industry terms.

RULES (all of them matter):
1. "about_task" is "What this task is" for THIS job only: who (name and organisation), what we need from them or what they asked us, and since when (the date of the last email, ours for a chase, theirs for a reply). One or two sentences, at most 40 words, using only FACTS. Never explain what a chase, a reply or a bill is in general, or why such tasks matter.
2. If FACTS lack the who, the what or the date, add one short line for each, ending [check], e.g. "Who we are waiting for is not on the master [check]".
3. Plain British English. Short sentences. Every term a new hire might not know goes in "words" with a one-line plain meaning. Use the GLOSSARY meaning when a term is in it.
4. "steps" are only the concrete actions for THIS task, in order, starting with the first real action (e.g. "Reply to Jane Tucker's email of 3 Dec 2026 about the access licence"). Never a step to read the card, find out what has to be done, or check that things are ready in general. Every step names a real thing from FACTS: a person, an email (sender, date, subject), a file, a website, a reference number. If a step would read the same on another job, drop it. Use the HOW-TO only for the firm's folders, buttons and rules. Each click is one short instruction. "why" only when the reason is not obvious, otherwise "".
5. Anything not in FACTS or the HOW-TO is written with [check] straight after it. Never invent names, amounts, file names, folder paths, dates, phone numbers or email addresses. Keep every [check] the HOW-TO already has.
6. No advice that needs a surveyor's judgement (a value, whether planning or a grant will succeed, a legal point, what to tell a client about their chances): say "ask the surveyor" instead.
7. Anything that goes to a client or another party is checked before it goes, as the HOW-TO says.
11. A drafted email sits in one person's Outlook and no one else can open it. Never write a step to finish, check, review or send a draft in Outlook. An unsent draft may be mentioned in "about_task" as context (whose Drafts, to whom, what about). The action is: "Send <who> an email about <what> because <why>."
8. A bill uses only a fee a person typed (FACTS task.value_is_estimate is false). If the value is an estimate, the steps say to ask the surveyor for the fee; never put an estimate on a bill.
9. When TASK KIND is chase or reply, "draft" is a ready-to-send email: 2 to 4 plain sentences in British English, starting "Dear" and their first name when FACTS have it. It names the exact thing we need (for a reply: answers what they asked, and leaves out anything needing judgement, which the steps say to ask the surveyor about) and refers to the last email by its date (ours for a chase, theirs for a reply). It ends "Kind regards,". The draft is only what the recipient reads: never mention colleagues, our checks, the board, [check] reasons or how we work. Do not invent a date to ask for: if FACTS give none, leave the date out. It is put into the writing step for you: do not repeat it in the steps. For any other kind, "draft" is "".
10. The task is for a role, never a named person: FACTS task.suggested_person is "Admin" (bills, admin, chases, checks) or "Surveyor" (replies, drafts, reviews). Write the steps for that role and never name a member of staff as the one to do or check something: say "the surveyor" or "admin". Admin steps never give a professional view: they ask the surveyor.

Reply with ONE JSON object and nothing else, in this shape:
{"about_task": ["What this task is, at most 40 words", "any [check] line for a missing who, what or date"],
 "draft": "the ready-to-send email for a chase or reply, else empty",
 "you_need": ["what to have open before starting"],
 "steps": [{"do": "...", "why": "", "clicks": ["...", "..."], "check": "..."}],
 "done_looks_like": "one sentence",
 "words": [{"term": "...", "meaning": "..."}]}
Limits: you_need at most 4 items; 2 to 5 steps, each with at most 4 clicks; at most 12 words."""


# ---------------------------------------------------------------- small helpers
def ref(s):
    m = JOBREF.search(str(s or ""))
    return f"C{int(m.group(1))}-{int(m.group(2))}" if m else None

def client_ref(s):
    m = re.search(r"\bC\s?(\d{1,4})\b", str(s or ""), re.I)
    return f"C{int(m.group(1))}" if m else None

def iso(v):
    if isinstance(v, dt.datetime): return v.date().isoformat()
    if isinstance(v, dt.date): return v.isoformat()
    m = ISO.search(str(v or ""))
    return m.group(1) if m else None

def txt(v, n=1500):
    """A cell as tidy text, cut to n characters; None when blank."""
    if v is None: return None
    if isinstance(v, float) and v.is_integer(): v = int(v)
    if isinstance(v, (dt.date, dt.datetime)): return iso(v)
    s = str(v).strip()
    if not s or s in ("-", "—", "None"): return None
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"

def prune(x):
    """Drop blank values all the way down, so a missing fact is simply absent."""
    if isinstance(x, dict):
        out = {k: prune(v) for k, v in x.items()}
        return {k: v for k, v in out.items() if v not in (None, "", [], {})}
    if isinstance(x, list):
        out = [prune(v) for v in x]
        return [v for v in out if v not in (None, "", [], {})]
    return x

def rows(wb, tab):
    if tab not in wb.sheetnames: return []
    it = wb[tab].iter_rows(values_only=True)
    head = [str(h).strip() if h is not None else "" for h in next(it, [])]
    return [dict(zip(head, r)) for r in it if any(v not in (None, "") for v in r)]

def load_glossary(path=None):
    p = Path(path or CFG / "glossary.csv")
    if not p.exists(): return []
    with open(p, encoding="utf-8") as f:
        return [{"term": (r.get("term") or "").strip(), "meaning": (r.get("meaning") or "").strip(),
                 "also": [a.strip() for a in (r.get("also") or "").split(";") if a.strip()]}
                for r in csv.DictReader(f) if (r.get("term") or "").strip()]

def load_staff(path=None):
    p = Path(path or CFG / "staff.csv")
    if not p.exists(): return []
    with open(p, encoding="utf-8") as f:
        return [r["name"].strip() for r in csv.DictReader(f) if (r.get("name") or "").strip()]

def _uses(blob, word):
    w = str(word or "").strip().lower()
    return bool(w) and re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", blob) is not None

def terms_in(text, glossary):
    """Glossary entries (then the house words) whose term or an alias appears in the text."""
    blob, out, seen = str(text or "").lower(), [], set()
    for g in glossary + [{"term": t, "meaning": m, "also": []} for t, m in HOUSE_WORDS]:
        key = g["term"].lower()
        if key in seen or not any(_uses(blob, w) for w in [g["term"]] + g.get("also", [])): continue
        seen.add(key); out.append({"term": g["term"], "meaning": g["meaning"]})
    return out


# ---------------------------------------------------------------- the how-to library
def load_howto(kind, folder=None):
    """config/howto/<kind>.md -> {"kind", "title", "note", "about", "you_need", "steps", "done", "text"}."""
    p = Path(folder or HOWTO) / f"{kind}.md"
    if not p.exists(): p = Path(folder or HOWTO) / "admin.md"
    text = p.read_text(encoding="utf-8")
    out = {"kind": kind, "title": "", "note": "", "about": "", "you_need": [], "steps": [], "done": "", "text": text}
    sec = None
    for line in text.splitlines():
        s = line.strip()
        if not s: continue
        if s.startswith("# "): out["title"] = s[2:].strip(); continue
        if s.startswith(">"): out["note"] = s.lstrip("> ").strip(); continue
        if s.startswith("## "):
            head = s[3:].strip()
            if head.lower().startswith("step:"):
                out["steps"].append({"do": head[5:].strip(), "why": "", "clicks": [], "check": ""}); sec = "step"
            else:
                sec = {"about": "about", "you need": "need", "done looks like": "done"}.get(head.lower())
            continue
        item = s[2:].strip() if s.startswith("- ") else s
        if sec == "about": out["about"] = (out["about"] + " " + item).strip()
        elif sec == "done": out["done"] = (out["done"] + " " + item).strip()
        elif sec == "need": out["you_need"].append(item)
        elif sec == "step" and out["steps"]:
            st, low = out["steps"][-1], item.lower()
            if low.startswith("why:"): st["why"] = item[4:].strip()
            elif low.startswith("click:"): st["clicks"].append(item[6:].strip())
            elif low.startswith("check:"): st["check"] = item[6:].strip()
    return out

def howto_kind(task):
    if task.get("source") == "service": return "service"
    if task.get("kind") == "chase" and str(task.get("party") or "").strip().lower() in ("client", "client?"):
        return "chase-client"   # clients are phoned and emailed by a person, never by the Chaser
    return HOWTO_FOR.get(task.get("kind"), "admin")


# ---------------------------------------------------------------- facts from the master
class Index:
    """The workbook's tabs, indexed once per run (by job ref and client ref)."""

    def __init__(self, wb):
        self.jobs, self.by_client, self.clients, self.cards, self.timeline, self.first = {}, {}, {}, {}, {}, {}
        for j in rows(wb, "Jobs"):
            r = ref(j.get("Job ref"))
            if not r: continue
            self.jobs[r] = j
            c = client_ref(j.get("Client ref")) or r.split("-")[0]
            self.by_client.setdefault(c, []).append(r)
            self._first(c, j.get("Created"))
        for c in rows(wb, "Clients"):
            cr = client_ref(c.get("Client ref"))
            if cr: self.clients[cr] = c
        for c in rows(wb, "Job cards"):
            r = ref(c.get("Job ref"))
            if r: self.cards[r] = c
        for t in rows(wb, "Timeline"):
            r = ref(t.get("Job ref"))
            if not r: continue
            self.timeline.setdefault(r, []).append(t)
            self._first(r.split("-")[0], t.get("Date"))
        for r in self.timeline: self.timeline[r].sort(key=lambda t: iso(t.get("Date")) or "")

    def _first(self, c, v):
        d = iso(v)
        if d and (c not in self.first or d < self.first[c]): self.first[c] = d


def _folder_links(card, client):
    """-> (job folder link or None, client folder link or None). The job folder is the folder the Job card PDF is in."""
    pdf = txt((card or {}).get("Card PDF"), 2000)
    job = pdf.rsplit("/", 1)[0] if pdf and "/" in pdf else None
    cl = txt((client or {}).get("SharePoint folder"), 2000)
    return job, cl

def _staff(name, staff):
    n = str(name or "").strip().lower()
    return next((s for s in staff if n and (n == s.lower() or n.split()[0] == s.lower())), None)

def _mailbox_owner(mailbox, staff):
    local = str(mailbox or "").split("@")[0].strip().lower()
    return next((s for s in staff if local and local == s.lower()), None)

def _pipe(v):
    """'2026-10-26 | at@example.co.uk | other' -> {"date", "who", "role"}; {} when blank."""
    parts = [p.strip() or None for p in str(v or "").split("|")]
    if len(parts) < 2 or not iso(parts[0]): return {}
    return {"date": iso(parts[0]), "who": parts[1], "role": parts[2] if len(parts) > 2 else None}

def _master_email(col, tl, event, staff):
    """Our last email out (or their last email in) on the job: the date and who from the Jobs column
    ("Last outbound (date | to | role)" / "Last inbound (date | from | role)"), the subject and mailbox from the
    Timeline row of that date. Without the column, the Timeline's latest such email that is not internal."""
    c = _pipe(col)
    rows_ = [t for t in tl if str(t.get("Event") or "").lower() == event
             and str(t.get("Who / party") or "").strip().lower() not in ("internal", "draft")]
    if c:
        same = [t for t in rows_ if iso(t.get("Date")) == c["date"]]
        role = str(c.get("role") or "").lower()
        row = next((t for t in reversed(same) if role and str(t.get("Who / party") or "").strip().lower() == role),
                   same[-1] if same else None)
    else:
        row = rows_[-1] if rows_ else None
        if not row: return None
        c = {"date": iso(row.get("Date")), "who": None, "role": txt(row.get("Who / party"), 80)}
    return {"date": c["date"], "who": txt(c.get("who"), 120), "role": txt(c.get("role"), 80),
            "subject": txt(row.get("Detail"), 200) if row else None,
            "summary": txt(row.get("One-line summary"), 300) if row else None,
            "mailbox_owner": _mailbox_owner(row.get("Mailbox"), staff) if row else None,
            "from_to": txt(row.get("From → to"), 200) if row else None}

def gather(task, wb, glossary=None, staff=None, today=None):
    """Facts for one task, from the workbook (or an Index of it). Pure: reads only what it is given.
    Missing facts are left out, never guessed."""
    ix = wb if isinstance(wb, Index) else Index(wb)
    glossary = load_glossary() if glossary is None else glossary
    staff = load_staff() if staff is None else staff
    jr = ref(task.get("job")) or task.get("job")
    cr = client_ref(task.get("client_ref")) or (jr.split("-")[0] if jr else None)
    job, card, client = ix.jobs.get(jr, {}), ix.cards.get(jr, {}), ix.clients.get(cr, {})
    tl = ix.timeline.get(jr, [])
    kind = howto_kind(task)
    value = task.get("value") or task.get("fee") or 0

    events = [{"date": iso(t.get("Date")), "what": txt(t.get("Event"), 40), "detail": txt(t.get("Detail"), 300),
               "party": txt(t.get("Who / party"), 80), "summary": txt(t.get("One-line summary"), 300),
               "from_to": txt(t.get("From → to"), 200),
               "stage": txt(t.get("Stage it marks"), 120)}
              for t in tl if str(t.get("Event") or "").lower() not in ("file", "photos")][-6:]
    files = [txt(t.get("Detail"), 200) for t in tl if str(t.get("Event") or "").lower() == "file"][-8:]
    last_in = next((t for t in reversed(tl) if str(t.get("Event") or "").lower() == "email in"), None)
    email = None
    if last_in:
        email = {"from": txt(last_in.get("Who / party"), 120), "date": iso(last_in.get("Date")),
                 "from_to": txt(last_in.get("From → to"), 200),
                 "subject": txt(last_in.get("Detail"), 300), "summary": txt(last_in.get("One-line summary"), 400),
                 "mailbox_owner": _mailbox_owner(last_in.get("Mailbox"), staff)}
    ours = _master_email(job.get("Last outbound (date | to | role)"), tl, "email out", staff)
    theirs = _master_email(job.get("Last inbound (date | from | role)"), tl, "email in", staff)
    others = [f"{r} {txt(ix.jobs[r].get('Instruction name'), 80) or txt(ix.jobs[r].get('Service (standard)'), 60) or ''}".strip()
              for r in sorted(ix.by_client.get(cr, [])) if r != jr and str(ix.jobs[r].get("Job status") or "").strip() == "Active"]
    job_folder, client_folder = _folder_links(card, client)

    facts = {
        "today": (today or dt.date.today()).isoformat(),
        "task": {"id": task.get("id"), "title": task.get("task"), "detail": task.get("detail"), "source": task.get("source"),
                 "suggested_person": task.get("person") or None, "kind": kind, "job_ref": jr, "why": task.get("why"),
                 "due": iso(task.get("due")), "due_label": task.get("due_label"), "effort_hours": task.get("effort"),
                 "party": task.get("party"), "days_waited": int(task["waited"]) if task.get("waited") else None,
                 "value": round(value) if value else None, "value_is_estimate": bool(task.get("estimated")) if value else None,
                 "fee_basis": task.get("fee_basis")},
        "client": {"ref": cr, "name": txt(client.get("Company"), 200) or txt(task.get("client"), 200),
                   "folder_name": txt(client.get("Folder name (SharePoint)"), 200),
                   "type": txt(client.get("Client type (guess)"), 100), "enterprise": txt(client.get("Enterprise (from files)"), 300),
                   "land_area": txt(client.get("Land area (from files)"), 200), "livestock": txt(client.get("Livestock (from files)"), 200),
                   "contact_people": txt(client.get("Contact people"), 300), "agents_third_parties": txt(client.get("Agents / third parties"), 300),
                   "first_on_record": (ix.first.get(cr) or "")[:4] or None,
                   "phone": txt(client.get("Phone"), 120) if kind == "chase-client" else None,
                   "email": txt(client.get("Email"), 200) if kind == "chase-client" else None,
                   "address": txt(client.get("Address"), 300) if kind == "bill" else None,
                   "billing_address": txt(client.get("Billing address (latest invoice)"), 300) if kind == "bill" else None,
                   "other_live_jobs": others},
        "job": {"name": txt(job.get("Instruction name"), 200), "type": txt(job.get("Job type"), 100),
                "service": txt(job.get("Service (standard)"), 100) or txt(task.get("service"), 100),
                "stage": txt(job.get("Stage (auto)"), 200), "deadline": iso(job.get("Deadline")),
                "internal_deadline": txt(job.get("Internal deadline"), 300), "owner": txt(job.get("Owner"), 60),
                "contact": txt(job.get("Contact"), 120), "waiting_on": txt(job.get("Waiting on / whose court"), 200),
                "next_action": txt(job.get("Next action"), 300), "fee_typed": txt(job.get("Fee / value £"), 40),
                "invoiced_inc_vat": txt(job.get("Invoiced £ (inc VAT)"), 40), "notes": txt(job.get("Notes"), 600),
                "waiting_on_checked": txt(job.get("Waiting on (who + why)"), 600),
                "next_action_specific": txt(job.get("Next action (specific)"), 600),
                "action_owner": txt(job.get("Action owner"), 60), "verified_stage": txt(job.get("Verified stage"), 300),
                "ball_in_court": txt(job.get("Ball in court (thread)"), 200), "next_chase_due": iso(job.get("Next chase due")),
                "linked_refs": txt(job.get("Linked refs"), 300)},
        "job_card": {"in_short": txt(card.get("Job in short"), 300), "what_this_job_is": txt(card.get("In plain English")),
                     "where_its_at": txt(card.get("Where it's at"), 800), "waiting_on": txt(card.get("Waiting on"), 200),
                     "waiting_on_why": txt(card.get("Waiting on (why)"), 600), "next_action": txt(card.get("Next action"), 800),
                     "action_owner": txt(card.get("Action owner"), 60), "do_by": iso(card.get("Do by")),
                     "deadline_note": txt(card.get("Deadline note"), 300), "watch_out": txt(card.get("Watch out"), 600),
                     "whos_who": txt(card.get("Who's who"), 800), "reference_numbers": txt(card.get("Reference numbers"), 600),
                     "context": txt(card.get("Context"), 800),
                     "staff_override_waiting_on": txt(card.get("Override: waiting on"), 300),
                     "staff_override_next_action": txt(card.get("Override: next action"), 300),
                     "staff_note": txt(card.get("Human note"), 600), "card_pdf": txt(card.get("Card PDF"), 2000)},
        "timeline_latest": events,
        "files_latest": files,
        "latest_email_in": email,
        "our_last_email": ours,
        "their_last_email": theirs,
        "job_folder": job_folder,
        "client_folder": client_folder,
    }
    facts = prune(facts)
    blob = json.dumps(facts, ensure_ascii=False, default=str)
    facts["glossary"] = terms_in(blob + " " + str(task.get("task") or ""), glossary)
    return prune(facts)


# ---------------------------------------------------------------- the parts that come from the master, not Claude
def fixed_parts(task, facts, staff=None):
    """client, job, links, email and ask: from the master and the Job card only."""
    staff = load_staff() if staff is None else staff
    c, j, card = facts.get("client", {}), facts.get("job", {}), facts.get("job_card", {})
    about = []
    if c.get("type"): about.append(f"{c['type']}.")
    if c.get("enterprise"): about.append(f"Farming or business: {c['enterprise']}.")
    if c.get("land_area"): about.append(f"Land: {c['land_area']}.")
    if c.get("phone"): about.append(f"Phone: {c['phone']}.")
    client = {"name": c.get("name") or task.get("client") or "", "about": " ".join(about),
              "since": c.get("first_on_record") or "", "other_jobs": c.get("other_live_jobs", [])}
    if card.get("what_this_job_is"):
        job = card["what_this_job_is"] + (f" Where it's at: {card['where_its_at']}" if card.get("where_its_at") else "")
    else:
        bits = [j.get("name"), f"({j['service']})" if j.get("service") else None,
                f"Stage: {j['stage']}." if j.get("stage") else None]
        job = " ".join(b for b in bits if b) or (task.get("service") or "")
    links = []
    if facts.get("job_folder"): links.append({"label": "Job folder", "href": facts["job_folder"], "kind": "folder"})
    elif facts.get("client_folder"): links.append({"label": "Client folder", "href": facts["client_folder"], "kind": "folder"})
    if card.get("card_pdf"): links.append({"label": "Job card (PDF)", "href": card["card_pdf"], "kind": "card"})
    e, email = facts.get("latest_email_in"), None
    if e and e.get("mailbox_owner") and e.get("date"):
        who = e.get("from") or ""
        if who.lower() in ("other", "others"): who = "another party"
        elif who[:1].islower(): who = "the " + who          # a role from the Timeline ("client", "council (Fylde)")
        if e.get("from_to"): who = e["from_to"].split(" → ")[0]   # the sender by name
        email = {"from": who or "someone outside the firm", "date": e["date"],
                 "summary": e.get("summary") or e.get("subject") or "", "owner": e["mailbox_owner"], "href": ""}
    ask = "Surveyor"   # who to ask for a professional view: the role, never a named person
    return {"client": client, "job": job, "links": links, "email": email, "ask": ask}

def folder_line(facts):
    if facts.get("job_folder"): return "The job folder: use the 'Job folder' button under 'Where things are'."
    if facts.get("client_folder"):
        return (f"The client's folder (button under 'Where things are'). Inside it, the job folder's name should start with "
                f"{facts.get('task', {}).get('job_ref', 'the job reference')}. {CHECK} The job folder is not linked on the master.")
    return f"{CHECK} The job folder is not on the master: ask the surveyor where this job's files are kept."


# ---------------------------------------------------------------- "What this task is", from this job's facts only
FACTS_ONLY = f"{CHECK} Made from the master's facts only; Claude did not write this brief."
THEM = ("CLIENT", "THIRD PARTY", "COUNCIL")
NEED = re.compile(r"\b(need|needs|must|until|waiting for|before|so we can|so that)\b", re.I)

def day_text(v):
    """'2026-10-25' -> '25 Oct 2026'."""
    d = iso(v)
    if not d: return None
    d = dt.date.fromisoformat(d)
    return f"{d.day} {d:%b %Y}"

def _sentences(s):
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+(?=[A-Z£0-9\"'(])", str(s or "").strip()) if x.strip()]

def _end(s):
    s = str(s or "").strip()
    return s if not s or s[-1] in ".!?…" else s + "."

def waiting(text):
    """The Jobs column "Waiting on (who + why)" ('CLIENT – Jane Tucker, the client: Jane must send the plan. Waiting
    since 3 Nov 2026.') -> {"cat", "who", "need", "since"}. "need" is the sentence that says what is needed."""
    s = re.sub(r"\s+", " ", str(txt(text) or "")).strip()
    if not s: return {}
    m = re.match(r"([A-Z][A-Z /]*?)\s+[–—-]\s+(.*)$", s)
    cat, rest = (m.group(1).strip().upper(), m.group(2)) if m else ("", s)
    who, why = rest.split(": ", 1) if ": " in rest else ("", rest)
    since = re.search(r"Waiting since (\d{1,2} [A-Za-z]{3,9}\.? \d{4}|[^.]+)", why)
    why = re.sub(r"\s*Waiting since (\d{1,2} [A-Za-z]{3,9}\.? \d{4}|[^.]+)\.?", "", why).strip()
    sents = _sentences(why)
    need = next((x for x in sents if NEED.search(x)), sents[0] if sents else "")
    who = who.strip(" –-")
    if re.match(r"(The|A|An) [a-z]", who): who = who[0].lower() + who[1:]      # "The council team" mid-sentence
    return {"cat": cat, "who": who, "need": _end(_s(need, 240)),
            "since": since.group(1).strip() if since else None}

def _court_party(text):
    """'them (client: a@b.com)' -> 'the client (a@b.com)'; 'us (reply owed to RPA: Payments Rural)' -> 'Payments Rural (RPA)'."""
    m = re.match(r"\s*(?:us|them)\s*\((?:reply owed to\s+)?([^:)]+?)(?::\s*([^)]+))?\)", str(text or ""), re.I)
    if not m: return None
    role, name = m.group(1).strip(), (m.group(2) or "").strip()
    if role.lower() in ("other", "others"): role = "other party"
    return f"{name} ({role})" if name and "@" not in name else (f"the {role} ({name})" if name else f"the {role}")

def _who(name, role):
    name, role = str(name or "").strip(), str(role or "").strip()
    if not name: return f"the {role}" if role and role.lower() not in ("other", "others") else None
    return f"{name} ({role})" if role and role.lower() not in name.lower() and role.lower() not in ("other", "others") else name

def _email_line(e, ours=True):
    """'Our last email: 26 Oct 2026, to x ("Subject"), from Luke's mailbox.'"""
    bits = [day_text(e["date"])]
    who = _who(e.get("who"), e.get("role"))
    if e.get("from_to"): bits.append(e["from_to"])
    elif who: bits.append(("to " if ours else "from ") + who)
    line = ("Our last email: " if ours else "Their last email: ") + ", ".join(bits)
    if e.get("subject"): line += f' ("{_s(e["subject"], 90)}")'
    if e.get("mailbox_owner"): line += f", in {e['mailbox_owner']}'s mailbox"
    return line + "."

def task_lines(task, facts):
    """'What this task is' for THIS job, from its facts only: who, what we need (or what they asked), and since when,
    in one or two short sentences. Each missing key fact is one plain line marked [check]. No general explanation."""
    t, j = facts.get("task", {}), facts.get("job", {})
    kind = t.get("kind") or howto_kind(task)
    w = waiting(j.get("waiting_on_checked"))
    lines = []
    if kind in ("chase", "chase-client"):
        ours = facts.get("our_last_email")
        if w.get("cat") in THEM and w.get("who"):
            who, need = w["who"], w.get("need")
        else:
            who = _court_party(j.get("ball_in_court")) or (f"the {t['party']}" if t.get("party") and t["party"] not in ("other", "others") else None)
            need = None
        first = f"Chase {_s(who, 160)}." if who else ""
        if need: first = (first + " " + need).strip()
        if first: lines.append(first)
        when = _email_line(ours) if ours else ""
        if w.get("since") and not (ours and w["since"] == day_text(ours["date"])):
            when = (when + f" Waiting since {w['since']}.").strip()
        if when: lines.append(when)
        if not who and w.get("cat") != "UNCLEAR": lines.append(f"Who we are waiting for is not on the master {CHECK}")
        elif not need and w.get("cat") not in ("US", "UNCLEAR"):
            lines.append(f"What we need from them is not on the master {CHECK}")
        if not ours: lines.append(f"Our last email to them is not on the master {CHECK}")
        if w.get("cat") == "US":
            lines.append(f"The master's latest check says the next move is ours, not theirs: {w.get('need') or 'see the Job card'} {CHECK}")
        elif w.get("cat") == "UNCLEAR":
            lines.append(f"The master is not sure who we are waiting for: {w.get('need') or 'ask the surveyor'} {CHECK}")
    elif kind == "reply":
        e = facts.get("their_last_email")
        who = _who(e.get("who"), e.get("role")) if e else None
        who = who or _court_party(j.get("ball_in_court")) or (f"the {t['party']}" if t.get("party") else None)
        first = f"Reply to {_s(who, 160)}" if who else "Reply"
        if e and e.get("subject"): first += f' about "{_s(e["subject"], 90)}"'
        if e: first += f", their email of {day_text(e['date'])}"
        if e and e.get("mailbox_owner"): first += f" (in {e['mailbox_owner']}'s mailbox)"
        lines.append(first + ".")
        if w.get("cat") == "US" and w.get("need"): lines.append(w["need"])
        elif e and e.get("summary"): lines.append(_end(_s(e["summary"], 240)))
        if not e: lines.append(f"The email we owe a reply to is not on the master {CHECK}")
        elif not (w.get("cat") == "US" and w.get("need")) and not e.get("summary"):
            lines.append(f"What they asked is not on the master: read their email {CHECK}")
        if w.get("cat") in THEM:
            lines.append(f"The master's latest check says we are waiting for {_s(w.get('who') or 'them', 120)}, "
                         f"not owing a reply {CHECK}")
    else:
        name = j.get("name") or j.get("service")
        first = _end(f"{task.get('task') or t.get('title') or 'This task'}"
                     + (f" ({name})" if name and t.get("job_ref") and t["job_ref"] in name
                        else f" ({name}, {t.get('job_ref')})" if name else f" ({t.get('job_ref')})" if t.get("job_ref") else ""))
        if kind == "bill" and t.get("value"):
            first += (f" The fee is only an estimate: ask the surveyor for the fee before billing {CHECK}" if t.get("value_is_estimate")
                      else f" Unbilled fee on the master: £{t['value']:,}.")
        if t.get("due"): first += f" Due {day_text(t['due'])}" + (f" ({t['due_label']})." if t.get("due_label") else ".")
        lines.append(first)
        # the task's own line (the board's resolved next step), never the card's raw step: they can differ
        nxt = _s(t.get("detail") or t.get("title"), 240)
        if nxt and nxt != _s(t.get("title"), 240): lines.append(_end("Next step: " + nxt))
    return lines


# ---------------------------------------------------------------- Claude's reply: parse, check, trim
def parse_reply(text):
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(text or "").strip())
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j <= i: raise ValueError("no JSON object in the reply")
    obj = json.loads(t[i:j + 1])
    if not isinstance(obj, dict): raise ValueError("the reply is not a JSON object")
    return obj

def _s(v, n):
    if isinstance(v, (int, float)) and not isinstance(v, bool): v = str(v)
    if not isinstance(v, str): return ""
    v = re.sub(r"\s+", " ", v).strip()
    return v if len(v) <= n else v[:n - 1].rstrip() + "…"

def _strs(v, n_items, n_chars):
    if isinstance(v, str): v = [v]
    if not isinstance(v, list): return []
    return [s for s in (_s(x, n_chars) for x in v) if s][:n_items]

def clean_brief(obj):
    """Claude's JSON -> the brief's own fields, with bad fields dropped or repaired and lengths capped.
    Raises ValueError if nothing usable is left (no steps)."""
    if not isinstance(obj, dict): raise ValueError("not an object")
    steps = []
    for st in obj.get("steps") if isinstance(obj.get("steps"), list) else []:
        if isinstance(st, str) and st.strip():
            steps.append({"do": _s(st, 300), "why": "", "clicks": [], "check": ""}); continue
        if not isinstance(st, dict): continue
        do = _s(st.get("do") or st.get("step"), 300)
        if not do: continue
        steps.append({"do": do, "why": _s(st.get("why"), 400), "clicks": _strs(st.get("clicks"), 10, 300),
                      "check": _s(st.get("check"), 300)})
    steps = steps[:10]
    if not steps: raise ValueError("no usable steps")
    words = []
    for w in obj.get("words") if isinstance(obj.get("words"), list) else []:
        if isinstance(w, dict) and _s(w.get("term"), 60) and _s(w.get("meaning"), 300):
            words.append({"term": _s(w["term"], 60), "meaning": _s(w["meaning"], 300)})
    return {"about_task": _strs(obj.get("about_task"), 4, 600), "draft": _s(obj.get("draft"), 1200),
            "you_need": _strs(obj.get("you_need"), 6, 400),
            "steps": steps, "done_looks_like": _s(obj.get("done_looks_like"), 600), "words": words[:30]}

WRITE_STEP = re.compile(r"\b(write|draft|type)\b", re.I)
SEND_STEP = re.compile(r"\b(reply|chase|email)\b", re.I)

def place_draft(brief):
    """Put Claude's ready-to-send draft into the step that writes the email (first click), so it sits where it is used.
    No such step: it becomes the first click of the first step that mentions a reply, chase or email, else a line
    of "What this task is". The draft also stays as its own field."""
    d = brief.get("draft")
    if not d: return brief
    click = f'Type this, changing anything marked {CHECK}: "{d}"'
    steps = brief.get("steps", [])
    st = next((s for s in steps if WRITE_STEP.search(s["do"])), None) or next((s for s in steps if SEND_STEP.search(s["do"])), None)
    if st: st["clicks"] = [click] + st["clicks"]
    else: brief["about_task"] = brief.get("about_task", []) + [f'Draft to send: "{d}"']
    return brief


MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}
MONEY = re.compile(r"£\s?(\d[\d,]*(?:\.\d{1,2})?)")
LONG_DATE = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(f"{m[:3]}(?:{m[3:]})?" for m in MONTHS)
                       + r"|sept)\.?\s+(\d{4})\b", re.I)     # 25 October 2026, 25 Oct 2026
SLASH_DATE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
REF_IN_TEXT = re.compile(r"\bC\d{1,4}-\d{1,3}\b")

def _num(s):
    s = str(s).replace(",", "")
    try: f = float(s)
    except ValueError: return s
    return str(int(f)) if f == int(f) else f"{f:.2f}"

class Known:
    """What the facts and the how-to contain, so anything else in Claude's text can be flagged [check]."""

    def __init__(self, facts, howto_text):
        blob = json.dumps(facts, ensure_ascii=False, default=str) + " " + (howto_text or "")
        self.blob = blob
        self.nums = {_num(n) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", blob)}
        for k in ("value",):                     # VAT at 20% on the task's value is arithmetic, not invention
            v = (facts.get("task") or {}).get(k)
            if v: self.nums |= {_num(round(v * 0.2, 2)), _num(round(v * 1.2, 2))}
        self.dates = set(ISO.findall(blob)) | {facts.get("today", "")}
        for m in LONG_DATE.finditer(blob):
            self.dates.add(self._long(m))
        self.refs = {r.upper() for r in REF_IN_TEXT.findall(blob)}

    @staticmethod
    def _long(m):
        mon = next((i for name, i in MONTHS.items() if name.startswith(m.group(2).lower()[:3])), 0)
        try: return dt.date(int(m.group(3)), mon, int(m.group(1))).isoformat()
        except ValueError: return m.group(0)

    def flag(self, text):
        """Put [check] after any amount, job ref or date not found in the facts or the how-to."""
        if not text: return text
        spans = []
        for m in MONEY.finditer(text):
            if _num(m.group(1)) not in self.nums: spans.append(m.end())
        for m in REF_IN_TEXT.finditer(text):
            if m.group(0).upper() not in self.refs: spans.append(m.end())
        for m in ISO.finditer(text):
            if m.group(1) not in self.dates: spans.append(m.end())
        for m in LONG_DATE.finditer(text):
            if self._long(m) not in self.dates: spans.append(m.end())
        for m in SLASH_DATE.finditer(text):
            try: d = dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
            except ValueError: d = ""
            if d not in self.dates: spans.append(m.end())
        for end in sorted(set(spans), reverse=True):
            if not text[end:].lstrip().startswith(CHECK): text = text[:end] + " " + CHECK + text[end:]
        return text

def flag_unknown(brief, known):
    b = dict(brief)
    b["about_task"] = [known.flag(s) for s in b.get("about_task", [])]
    if b.get("draft"): b["draft"] = known.flag(b["draft"])
    b["you_need"] = [known.flag(s) for s in b.get("you_need", [])]
    b["done_looks_like"] = known.flag(b.get("done_looks_like", ""))
    b["steps"] = [{"do": known.flag(s["do"]), "why": known.flag(s["why"]), "clicks": [known.flag(c) for c in s["clicks"]],
                   "check": known.flag(s["check"])} for s in b.get("steps", [])]
    return b

def merge_words(brief, glossary):
    """Claude's words plus every glossary or house term the brief uses. The glossary's meaning wins."""
    text = " ".join([*brief.get("about_task", []), *brief.get("you_need", []), brief.get("done_looks_like", ""),
                     brief.get("job", "") if isinstance(brief.get("job"), str) else ""] +
                    [" ".join([s.get("do", ""), s.get("why", ""), *s.get("clicks", []), s.get("check", "")])
                     if isinstance(s, dict) else str(s) for s in brief.get("steps", [])])
    gl = {g["term"].lower(): g for g in glossary}
    alias = {a.lower(): g for g in glossary for a in g.get("also", [])}
    out, seen = [], set()
    for w in brief.get("words", []):
        g = gl.get(w["term"].lower()) or alias.get(w["term"].lower())
        key = (g["term"] if g else w["term"]).lower()
        if key in seen: continue
        seen.add(key); out.append({"term": w["term"], "meaning": g["meaning"] if g else w["meaning"]})
    for w in terms_in(text, glossary):
        if w["term"].lower() not in seen:
            seen.add(w["term"].lower()); out.append(w)
    return out

def fit(brief, limit=BRIEF_MAX):
    """Trim until the brief's JSON is under the limit, cutting the least useful parts first."""
    size = lambda: len(json.dumps(brief, ensure_ascii=False, default=str))
    cuts = [lambda: brief.update(words=[{"term": w["term"], "meaning": _s(w["meaning"], 150)} for w in brief["words"][:20]]),
            lambda: brief.update(steps=[dict(s, clicks=[_s(c, 200) for c in s["clicks"]][:6], why=_s(s["why"], 250))
                                        for s in brief["steps"]]),
            lambda: brief.update(about_task=[_s(p, 600) for p in brief["about_task"][:2]],
                                 you_need=[_s(n, 200) for n in brief["you_need"][:5]]),
            lambda: brief.update(steps=brief["steps"][:6]),
            lambda: brief.update(steps=[dict(s, clicks=s["clicks"][:3]) for s in brief["steps"]][:4], words=brief["words"][:10])]
    for cut in cuts:
        if size() <= limit: break
        cut()
    return brief


# ---------------------------------------------------------------- building one brief
def build_prompt(task, facts, howto):
    kind = facts.get("task", {}).get("kind") or howto_kind(task)
    return "\n\n".join([RULES,
                        f"TASK ID: {task['id']}\nTASK: {task.get('task')}\nTASK KIND: {kind}"
                        + ("\nWrite the \"draft\" (rule 9)." if kind in ("chase", "chase-client", "reply") else "\n\"draft\" is \"\"."),
                        "THIS TASK FROM THE MASTER (built from FACTS; make it clearer, never more general):\n"
                        + "\n".join(task_lines(task, facts)),
                        "HOW-TO (the firm's procedure for this kind of task):\n" + howto["text"],
                        "GLOSSARY (use these meanings):\n" + json.dumps(facts.get("glossary", []), ensure_ascii=False),
                        "FACTS (from the master spreadsheet and the Job card; nothing else is known):\n"
                        + json.dumps({k: v for k, v in facts.items() if k != "glossary"}, ensure_ascii=False, indent=1, default=str)])

def finish(own, task, facts, howto, glossary, staff, source):
    """Own parts (from Claude or the fallback) + the fixed parts -> a brief for board_list.page_task."""
    fixed = fixed_parts(task, facts, staff)
    brief = dict(own)
    if not facts.get("job_folder"):          # no link to the job folder on the master: say so, marked [check]
        brief["you_need"] = [folder_line(facts)] + brief["you_need"]
    brief.update(fixed)
    brief["words"] = merge_words(brief, glossary)
    brief["brief_by"] = source
    return fit(brief)

def fallback_brief(task, facts, howto, glossary=None, staff=None):
    """No Claude: "What this task is" from this job's facts only (task_lines), the steps from the how-to. Says so in
    one line, and adds nothing that is not in either."""
    glossary = load_glossary() if glossary is None else glossary
    own = {"about_task": task_lines(task, facts) + [FACTS_ONLY],
           "you_need": list(howto["you_need"]),
           "steps": [dict(s, clicks=list(s["clicks"])) for s in howto["steps"]],
           "done_looks_like": howto["done"], "words": []}
    return finish(own, task, facts, howto, glossary, staff, "facts")


# ---------------------------------------------------------------- calling Claude, like the Job cards do
SYSTEM = "You write task briefs for a small firm's job board. Reply with one JSON object only, nothing else."

def _cards_modules():
    p = str(ROOT / "cards")
    if p not in sys.path: sys.path.insert(0, p)
    import ai_step, common          # noqa: E401  (cards/ai_step.py finds Claude Code; common reads settings.env)
    return ai_step, common

def claude_runner(cfg=None, timeout=300):
    """run_claude(prompt) -> reply text, with Claude Code headless on the firm's plan, exactly as cards/ai_step.py
    calls it: Sonnet, no tools, strict MCP config (none), no settings or hooks, no session saved, an empty folder.
    The token counts go in run_claude.usage."""
    ai_step, common = _cards_modules()
    cfg = common.settings() if cfg is None else cfg
    exe = ai_step.find_claude(cfg)
    if not exe: raise RuntimeError("Claude Code not found (install it or set CLAUDE_EXE in settings.env)")
    effort = cfg.get("briefs_effort") or cfg.get("cards_effort") or cfg.get("CARDS_EFFORT") or "medium"
    cwd = WORK / "ai_cwd"; cwd.mkdir(parents=True, exist_ok=True)
    sysfile = WORK / "system.md"; sysfile.write_text(SYSTEM, encoding="utf-8")
    env = dict(os.environ)
    for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"): env.pop(k, None)
    if cfg.get("CLAUDE_CODE_OAUTH_TOKEN"): env["CLAUDE_CODE_OAUTH_TOKEN"] = cfg["CLAUDE_CODE_OAUTH_TOKEN"]
    args = [exe, "-p", "--model", "sonnet", "--effort", effort, "--tools", "", "--strict-mcp-config", "--setting-sources", "",
            "--system-prompt-file", str(sysfile), "--no-session-persistence", "--output-format", "json"]
    lock = threading.Lock()

    def run(prompt):
        r = subprocess.run(args, input=prompt, capture_output=True, text=True, encoding="utf-8", cwd=cwd, env=env, timeout=timeout)
        raw = (r.stdout or "").strip()
        try: res = json.loads(raw)
        except ValueError: raise RuntimeError((raw or r.stderr or "no reply")[:200].replace("\n", " "))
        u = res.get("usage") or {}
        with lock:
            run.usage["input_tokens"] += sum(int(u.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
            run.usage["output_tokens"] += int(u.get("output_tokens") or 0)
        if res.get("is_error"): raise RuntimeError(str(res.get("result"))[:200])
        return res.get("result") or ""
    run.usage = {"input_tokens": 0, "output_tokens": 0}
    return run


def brief_key(task, facts, howto):
    """Hash of everything a brief is written from (the whole prompt), without today's date or day counts, so a task
    whose job, card and how-to did not change gets the same key tomorrow."""
    f = json.loads(json.dumps(facts, ensure_ascii=False, default=str))
    f.pop("today", None)
    for k in ("days_waited", "due_label"): (f.get("task") or {}).pop(k, None)
    return hashlib.sha1(DAYCOUNT.sub("", build_prompt(task, f, howto)).encode("utf-8")).hexdigest()[:20]

class BriefCache:
    """{key}.json holds Claude's raw reply; index.json says when each key was last used (file dates are useless:
    restoring the state resets them). Entries unused for CACHE_DAYS are dropped on save."""
    def __init__(self, folder, today):
        self.dir, self.today = Path(folder), today.isoformat()
        self.dir.mkdir(parents=True, exist_ok=True)
        try: self.index = json.loads((self.dir / "index.json").read_text(encoding="utf-8"))
        except (ValueError, OSError): self.index = {}
        self.lock = threading.Lock()

    def get(self, key):
        p = self.dir / f"{key}.json"
        try: raw = json.loads(p.read_text(encoding="utf-8"))["reply"]
        except (ValueError, OSError, KeyError, TypeError): return None
        with self.lock: self.index[key] = self.today
        return raw

    def put(self, key, raw):
        (self.dir / f"{key}.json").write_text(json.dumps({"reply": raw}, ensure_ascii=False), encoding="utf-8")
        with self.lock: self.index[key] = self.today

    def save(self):
        cut = (dt.date.fromisoformat(self.today) - dt.timedelta(days=CACHE_DAYS)).isoformat()
        for k, used in list(self.index.items()):
            if used < cut:
                (self.dir / f"{k}.json").unlink(missing_ok=True); del self.index[k]
        for f in self.dir.glob("*.json"):           # a reply file the index does not know (a crash before save)
            if f.name != "index.json" and f.stem not in self.index: f.unlink(missing_ok=True)
        (self.dir / "index.json").write_text(json.dumps(self.index, sort_keys=True), encoding="utf-8")


def write_briefs(board, wb, run_claude=None, cap=40, workers=6, log=print, today=None, glossary=None, staff=None,
                 stats=None, retries=1, cache_dir="auto"):
    """-> {task_id: brief} for the tasks on today's board, in board order.
    The first `cap` tasks are written by Claude (batched `workers` at a time); any after the cap, and any Claude
    could not do, get a plain brief from the facts and the how-to. run_claude(prompt) -> str is injectable (tests);
    by default it is Claude Code headless, as the Job cards use it. stats, if given, is filled with the counts.
    cache_dir: where Claude's replies are kept, keyed on the brief's inputs without today's date (brief_key); a task
    whose inputs did not change reuses its reply with no Claude call. "auto" = output/briefs/cache for real runs
    (run_claude None) and no cache when a test passes its own run_claude; None = no cache."""
    t0 = time.time()
    ix = wb if isinstance(wb, Index) else Index(wb)
    glossary = load_glossary() if glossary is None else glossary
    staff = load_staff() if staff is None else staff
    st = stats if stats is not None else {}
    st.update(claude=0, facts=0, calls=0, failed_calls=0, prompt_chars=0, reply_chars=0, cached=0)
    if cache_dir == "auto": cache_dir = CACHE if run_claude is None else None
    cache = BriefCache(cache_dir, today or dt.date.today()) if cache_dir else None
    lock, stop = threading.Lock(), threading.Event()
    howtos = {}

    def howto(kind):
        with lock:
            if kind not in howtos: howtos[kind] = load_howto(kind)
            return howtos[kind]

    if run_claude is None and board[:cap]:
        try: run_claude = claude_runner()
        except Exception as e:
            log(f"Briefs: Claude not available ({e}); every brief is from the facts only")

    def one(item):
        n, t = item
        facts = gather(t, ix, glossary, staff, today)
        h = howto(howto_kind(t))
        key = brief_key(t, facts, h) if cache else None
        raw = cache.get(key) if cache else None
        if raw is not None:   # same inputs as a brief Claude already wrote: reuse it, checked against today's facts
            try:
                own = place_draft(flag_unknown(clean_brief(parse_reply(raw)), Known(facts, h["text"])))
                brief = finish(own, t, facts, h, glossary, staff, "claude")
                with lock: st["claude"] += 1; st["cached"] += 1
                return t["id"], brief
            except (ValueError, TypeError, KeyError):
                pass
        if run_claude is not None and n < cap:
            prompt = build_prompt(t, facts, h)
            known = Known(facts, h["text"])
            for attempt in range(1 + max(0, retries)):
                if stop.is_set(): break
                with lock: st["calls"] += 1; st["prompt_chars"] += len(prompt)
                try:
                    raw = run_claude(prompt)
                except Exception as e:
                    msg = (str(e) or type(e).__name__).replace("\n", " ")[:200]
                    with lock: st["failed_calls"] += 1
                    log(f"  brief {t['id']}: Claude call failed (attempt {attempt + 1}): {msg}")
                    if any(w in msg.lower() for w in ("login", "logged in", "auth", "not found")): stop.set()
                    continue
                with lock: st["reply_chars"] += len(raw or "")
                try:
                    own = place_draft(flag_unknown(clean_brief(parse_reply(raw)), known))
                    brief = finish(own, t, facts, h, glossary, staff, "claude")
                    with lock: st["claude"] += 1
                    if cache: cache.put(key, raw)
                    return t["id"], brief
                except (ValueError, TypeError, KeyError) as e:
                    with lock: st["failed_calls"] += 1
                    log(f"  brief {t['id']}: reply not usable (attempt {attempt + 1}): {str(e)[:200]}")
        with lock: st["facts"] += 1
        return t["id"], fallback_brief(t, facts, h, glossary, staff)

    with ThreadPoolExecutor(max_workers=max(1, int(workers))) as pool:
        out = dict(pool.map(one, list(enumerate(board))))
    if cache:
        try: cache.save()
        except OSError as e: log(f"Briefs: cache not saved ({str(e)[:120]})")
    usage = getattr(run_claude, "usage", None)
    tokens = f"; {usage['input_tokens']:,} tokens in, {usage['output_tokens']:,} out" if usage else ""
    log(f"Briefs: {len(out)} for {len(board)} tasks: {st['claude']} by Claude ({st['cached']} reused unchanged), {st['facts']} from the facts only "
        f"(cap {cap}); {st['calls']} Claude calls ({st['failed_calls']} failed), {st['prompt_chars']:,} prompt characters, "
        f"{st['reply_chars']:,} reply characters{tokens}; {time.time() - t0:.0f}s")
    return out

"""
to_register.py - puts the cards on the master register (the only place card information is kept).

Job cards tab: one row per job. Fact columns refresh every run from the digest (no AI); the AI columns change only when
the job's evidence changed. The three human columns (Override: waiting on, Override: next action, Human note) are never
written by the script: they are carried from the live file every run.
Jobs tab: the existing Claude columns (Verified stage, Waiting on, Next action, ...) get the card's summary.
"""
import re, datetime as dt
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from common import uk, money, d, norm_ref
import digest   # REFUSED_HASH

# Same order as the card: what the job is, where it's up to, what we've done, who we wait for, what happens next, then detail.
# "In plain English" holds "What this job is" (the name is kept so older formulas and the Jobs tab link still work).
COLS = ["Job ref", "Client", "Job", "Job in short", "In plain English", "Client story", "Service", "Fee £", "Waiting on", "Waiting on (why)",
        "Where it's at", "Steps", "What we've done so far", "Next action", "Next steps (Context File)", "Action owner", "Do by", "Deadline", "Days late",
        "Deadline note", "Last activity", "Days since activity", "Watch out", "Register correction", "Context", "Who's who",
        "Terms explained", "Reference numbers", "Card timeline", "Checks", "Confidence", "Card updated", "Evidence hash",
        "Card PDF", "Override: waiting on", "Override: next action", "Human note"]
HUMAN = ["Override: waiting on", "Override: next action", "Human note"]
WRAP = {"In plain English", "Client story", "Next steps (Context File)", "Waiting on (why)", "Where it's at", "Steps", "What we've done so far", "Next action", "Deadline note", "Watch out",
        "Register correction", "Who's who", "Terms explained", "Reference numbers", "Card timeline", "Checks"}
WIDTH = {"Job ref": 9, "Client": 22, "Job": 30, "Job in short": 30, "In plain English": 60, "Client story": 70, "Next steps (Context File)": 70, "Service": 22, "Fee £": 9, "Waiting on": 26,
         "Waiting on (why)": 40, "Where it's at": 40, "Steps": 34, "What we've done so far": 60, "Next action": 50, "Action owner": 10,
         "Do by": 11, "Deadline": 11, "Days late": 7, "Deadline note": 36, "Last activity": 11, "Days since activity": 8, "Watch out": 45,
         "Who's who": 50, "Terms explained": 50, "Reference numbers": 30, "Card timeline": 80}
STEP_MARK = {"done": "Done", "now": "Now", "next": "Next"}
HF = Font(name="Arial", bold=True, color="FFFFFF"); HFILL = PatternFill("solid", fgColor="1F3864")
GREY = PatternFill("solid", fgColor="EDEDED"); YELLOW = PatternFill("solid", fgColor="FFF2CC"); RED = PatternFill("solid", fgColor="F8CBAD")
F = Font(name="Arial", size=10)
ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")

def clean(v):
    if not isinstance(v, str): return v
    v = ILLEGAL.sub("", v)[:32000]
    return ("'" + v) if v[:1] in ("=", "+", "@") else v

def last_activity(f):
    vals = [d(f.get(k)) for k in ("last_file", "last_email_in", "last_email_out")]
    vals = [v for v in vals if v]
    return max(vals) if vals else None

def fact_cells(dg):
    f = dg["facts"]
    return {"Job ref": dg["ref"], "Client": f["client"], "Job": f["job_name"], "Service": f["service"],
            "Fee £": f["fee"] if f["fee"] not in ("", None) else None, "Deadline": d(f["deadline"]), "Last activity": last_activity(f)}

def glossary_lookup(glossary, terms, texts):
    """Terms the AI listed plus any Glossary term that appears on the card -> 'Term: meaning' lines.
    The Glossary tab wins; a term it lacks keeps the AI's plain meaning (staff can add it to the tab)."""
    blob = " ".join(texts).lower(); out, seen = [], set()
    ai = [(t.get("term"), t.get("meaning") or "") if isinstance(t, dict) else (t, "") for t in (terms or [])]
    on_card = lambda w: bool(w) and re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", blob)
    for t, meaning in ai + [(g["term"], None) for g in glossary]:
        key = str(t or "").strip().lower()
        if not key: continue
        # "Rural Payments Agency (RPA)" -> also covers "RPA"; skip a term already given, or one not used on the card
        short = re.findall(r"\(([^)]+)\)", key); full = re.sub(r"\s*\([^)]*\)", "", key).strip()
        if meaning is not None and not any(on_card(w) for w in short + [full, key]): continue
        g = next((g for g in glossary if g["term"].lower() == key or key in [a.strip().lower() for a in g.get("also", "").split(";") if a.strip()]), None)
        name = g["term"] if g else str(t).strip()
        names = {name.lower(), full, *short} - {""}
        if names & seen: continue
        if g and (meaning is not None or on_card(g["term"].lower())):
            # the Glossary meaning, under the words the card uses ("Countryside Stewardship", not its code "CS")
            label = str(t).strip() if meaning is not None else g["term"]
            gm = re.sub(r"^" + re.escape(label) + r"\s*:\s*", "", g["meaning"], flags=re.I)   # no "X – X: ..." repeat
            seen |= names; out.append(f"{label}: {gm[:1].upper() + gm[1:]}")
        elif not g and meaning:
            seen |= names; out.append(f"{name}: {meaning}")
    return "\n".join(out)

def _who(row, sent):
    """" [Jane Tucker (client) → Luke]": who sent the emails a history row cites, from their headers, never the AI."""
    found = list(dict.fromkeys(sent[c] for c in row.get("cites") or [] if c in sent))
    if not found: return ""
    more = f"; +{len(found) - 2} more" if len(found) > 2 else ""
    return f" [{'; '.join(found[:2])}{more}]"

def ai_cells(dg, card, problems, glossary, today):
    from validate import reader_text
    wf = card.get("waiting_for") or {}
    party = str(wf.get("party") or "UNCLEAR").upper()
    who = str(wf.get("who") or "").strip()
    people = {p.get("name"): p for p in dg.get("people", [])}
    whos = []
    for p in card.get("people") or []:
        dp = people.get(p.get("name")) or {}
        contact = dp.get("phone") or dp.get("email") or ""   # one way to reach them
        bits = [p.get("name") or "", f"({p.get('organisation')})" if p.get("organisation") and p.get("organisation") != p.get("name") else "",
                "–", p.get("role") or "", ("· " + contact) if contact else ""]
        whos.append(" ".join(b for b in bits if b))
    steps = [f"{STEP_MARK.get(s.get('status'), 'Next')}: {s.get('step')}" + (f" ({s.get('date')})" if s.get("date") else "") for s in card.get("steps") or []]
    done = [f"{i.get('date')} – {i.get('text')}" if i.get("date") else str(i.get("text")) for i in card.get("done_so_far") or []]
    # a next step the scan could never see done is not set as a task: the job falls back to its Rules chain
    refused = any(str(p).startswith("next step refused:") for p in problems)   # a draft or named-person step: blank it, ask again next run
    unprovable = refused or any(str(p).startswith("the next step leaves no record") for p in problems)
    nxt = [] if unprovable else [f"{n}. {s.get('who')}: {s.get('action')}" + (f" (by {s.get('by')})" if s.get("by") else "")
                                 for n, s in enumerate(card.get("next_steps") or [], 1)]
    # the Context File shows the one next step without a name: "action ¦ context ¦ by ¦ how (· between points) ¦ done when"
    nxt_file = [" ¦ ".join([str(s.get("action") or ""), str(s.get("context") or ""), str(s.get("by") or ""),
                            " · ".join(str(h) for h in (s.get("how") or []) if h), str(s.get("done_when") or "")]) for s in (card.get("next_steps") or [])[:1]] if not refused else []
    first = (card.get("next_steps") or [{}])[0]
    kd = card.get("key_date") or {}
    key = (f"{kd.get('date')} – {kd.get('what')}" + (" (this date has passed)" if kd.get("passed") else "")) if kd.get("date") else ""
    sent = {e.get("id"): e.get("from_to") for e in dg.get("events", []) if e.get("from_to")}
    tl = [f"{r.get('date')} · {r.get('src') or 'FILE'} · {r.get('text')}{_who(r, sent)}" for r in card.get("history") or []]
    rc = card.get("register_correction") or {}
    why = str(wf.get("what") or "") + (f" Waiting since {wf['since']}." if wf.get("since") else "")
    return {"Job in short": card.get("job_title") or "", "In plain English": card.get("summary") or "", "Client story": card.get("client_story") or "",
            "Next steps (Context File)": "\n".join(nxt_file),
            "Waiting on": f"{party} – {who}" if who else party, "Waiting on (why)": why.strip(), "Where it's at": card.get("status_now") or "",
            "Steps": "\n".join(steps), "What we've done so far": "\n".join(done), "Next action": "\n".join(nxt),
            "Action owner": "" if refused else first.get("who") or "", "Do by": None if refused else d(first.get("by_sort")), "Deadline note": key,
            "Watch out": "\n".join(str(w) for w in card.get("watch_out") or []), "Register correction": rc.get("text") or "",
            "Context": card.get("context") or "", "Who's who": "\n".join(whos),
            "Terms explained": glossary_lookup(glossary, card.get("terms"), [reader_text(card)]),
            "Reference numbers": "\n".join(f"{r.get('what')}: {r.get('ref')}" for r in card.get("references") or [] if r.get("ref")),
            "Card timeline": "\n".join(tl),
            "Checks": "\n".join(problems), "Confidence": card.get("confidence") or "", "Card updated": today, "Evidence hash": digest.REFUSED_HASH if refused else dg["hash"]}

NOT_YET = "Full card not written yet – due in the next few days."

def fallback_cells(dg, today, why):
    """No AI card yet (over the daily limit, AI not signed in, or failed). The row only holds the register's own view;
    there is no PDF for it (Maxwell, 3 Dec 2026: no half-made cards in job folders)."""
    f = dg["facts"]
    return {"Job in short": "", "In plain English": "", "Waiting on": (f["register_waiting_on"] or "UNCLEAR").upper(), "Waiting on (why)": "",
            "Where it's at": NOT_YET, "Steps": "", "What we've done so far": "", "Next action": f["register_next_action"],
            "Deadline note": f["internal_deadline"], "Watch out": "", "Card timeline": "", "Who's who": "", "Terms explained": "",
            "Reference numbers": "", "Checks": why, "Confidence": "fallback", "Card updated": today, "Evidence hash": "", "Card PDF": None}

def write(wb, entries, live_cards, glossary, today, run_note=None):
    """entries: {ref: dict(dg=digest, cells=dict of AI cells or None)}. live_cards: {ref: previous row dict}."""
    if "Job cards" in wb.sheetnames:
        pos = wb.sheetnames.index("Job cards"); del wb["Job cards"]
    else:
        pos = wb.sheetnames.index("Jobs") + 1 if "Jobs" in wb.sheetnames else None
    ws = wb.create_sheet("Job cards", pos)
    for i, c in enumerate(COLS, 1): ws.cell(row=1, column=i, value=c)
    ci = {c: i + 1 for i, c in enumerate(COLS)}
    refs = sorted(set(entries) | set(live_cards), key=lambda r: (int(r[1:].split("-")[0]), int(r.split("-")[1])) if re.fullmatch(r"C\d+-\d+", r) else (9999, 0))
    for n, ref in enumerate(refs, 2):
        prev = live_cards.get(ref, {}); e = entries.get(ref)
        row = {c: prev.get(c) for c in COLS}
        if e:
            row.update(fact_cells(e["dg"]))
            if e.get("cells"): row.update(e["cells"])
        for c in COLS:
            if c in ("Days late", "Days since activity"): continue
            v = row.get(c)
            cell = ws.cell(row=n, column=ci[c], value=clean(v) if v not in ("", None) else None)
            cell.font = F; cell.alignment = Alignment(wrap_text=c in WRAP, vertical="top")
            if c in HUMAN: cell.fill = YELLOW
            elif c == "Checks" and v: cell.fill = RED
            else: cell.fill = GREY
            if c in ("Deadline", "Last activity", "Do by", "Card updated") and v: cell.number_format = "DD/MM/YYYY"
            if c == "Fee £" and v not in ("", None): cell.number_format = "£#,##0"
        dl, la = get_column_letter(ci["Deadline"]), get_column_letter(ci["Last activity"])
        ws.cell(row=n, column=ci["Days late"], value=f'=IF({dl}{n}="","",MAX(0,TODAY()-{dl}{n}))').font = F
        ws.cell(row=n, column=ci["Days since activity"], value=f'=IF({la}{n}="","",TODAY()-{la}{n})').font = F
    for i, c in enumerate(COLS, 1):
        h = ws.cell(row=1, column=i); h.font = HF; h.fill = HFILL; h.alignment = Alignment(wrap_text=True, vertical="center")
        if c in HUMAN: h.fill = PatternFill("solid", fgColor="BF8F00")
        ws.column_dimensions[get_column_letter(i)].width = WIDTH.get(c, 18)
    ws.freeze_panes = "B2"; ws.auto_filter.ref = f"A1:{get_column_letter(len(COLS))}1"
    # Jobs tab: the Claude columns show the card summary
    if "Jobs" in wb.sheetnames:
        wj = wb["Jobs"]; hj = [c.value for c in wj[1]]
        m = {"Verified stage": "Where it's at", "Waiting on (who + why)": None, "Next action (specific)": "Next action", "Action owner": "Action owner",
             "Corrections / contradictions": "Register correction", "Plain-English summary": "In plain English", "Confidence": "Confidence",
             "Needs human check": "Checks", "Last deep check": "Card updated"}
        cards = {}
        for ref in refs:
            prev = live_cards.get(ref, {}); e = entries.get(ref) or {}
            r = dict(prev); r.update(e.get("cells") or {})
            if prev.get("Override: waiting on"): r["Waiting on"] = prev["Override: waiting on"]; r["Waiting on (why)"] = "(set by staff)"
            if prev.get("Override: next action"): r["Next action"] = prev["Override: next action"]
            cards[ref] = r
        if "Job ref" in hj:
            jc = hj.index("Job ref") + 1
            for rr in range(2, wj.max_row + 1):
                ref = norm_ref(str(wj.cell(row=rr, column=jc).value or ""))
                c = cards.get(ref)
                if not c or not c.get("Card updated"): continue
                for col, src in m.items():
                    if col not in hj: continue
                    v = f"{c.get('Waiting on') or ''}: {c.get('Waiting on (why)') or ''}".strip(": ") if src is None else c.get(src)
                    if isinstance(v, (dt.date, dt.datetime)): v = v.strftime("%Y-%m-%d") if hasattr(v, "strftime") else v
                    wj.cell(row=rr, column=hj.index(col) + 1, value=clean(v) if v not in ("", None) else None)
    if run_note and "Read me" in wb.sheetnames:
        rm = wb["Read me"]; target = None
        for r in range(1, rm.max_row + 1):
            if str(rm.cell(row=r, column=1).value or "").startswith("Last job-card run"): target = r; break
        rm.cell(row=target or rm.max_row + 2, column=1, value=clean("Last job-card run: " + run_note))
    return ws

"""
finalise_register.py
Takes the freshly built workbook and:
  1. adds the script-owned evidence columns to Jobs, and the Claude-owned columns (created empty, never written by the script);
  2. replaces Timeline with the scan's timeline (mailbox, folder, isDraft, isRead, message id, keywords) + Claude's 'One-line summary',
     plus the Job board's done ticks and notes (output/board_events.csv, event "board");
  3. adds tabs: Job references, Job contacts, Curated notes, Unread important, Email links to check, Calls to check, Change Queue, Run log,
     and the yellow config tables (Ref aliases, Keywords, Domain roles, Chase cadence, Settings, Protected columns);
  4. carries every protected cell (yellow human columns + Claude-owned columns) across from the live workbook:
        a protected cell keeps the live value if someone changed it since the last build, otherwise takes the new value.
     'What the last build wrote' is kept in output/register_generated.json so human/Claude edits can be told apart.
"""
import csv, json, re, datetime as dt
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
import missed
import board_timeline   # done ticks and notes from the Job board (output/board_events.csv)

HF = Font(name="Arial", bold=True, color="FFFFFF"); HFILL = PatternFill("solid", fgColor="1F3864")
GREY = PatternFill("solid", fgColor="EDEDED"); YELLOW = PatternFill("solid", fgColor="FFF2CC"); F = Font(name="Arial", size=10)
ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
def clean(v):
    if not isinstance(v, str): return v
    v = ILLEGAL.sub("", v)[:32000]
    return ("'" + v) if v[:1] in ("=", "+", "@") or (v[:1] == "-" and not re.fullmatch(r"-?[\d.,]+", v)) else v

SCRIPT_COLS = [("Last inbound (date | from | role)", "last_inbound"), ("Last outbound (date | to | role)", "last_outbound"), ("Ball in court (thread)", "ball_in_court"),
               ("Days since client contact", "days_since_client_contact"), ("Next chase due", "next_chase_due"), ("External deadline (date | source)", "external_deadline"),
               ("Linked refs", "linked_refs"), ("Unsent drafts (count | oldest)", "unsent_drafts"), ("Unread important", "unread_important"),
               ("Script flags", "script_flags"), ("Cross-reference detail", "cross_reference_detail"), ("Client email differs", "client_email_differs"),
               ("Evidence pack", "evidence_pack"), ("Last evidence update", "last_evidence_update")]
# "Next step" and "Next step source" return here with the live-master write (register/tasks.py --write-master)
CLAUDE_COLS = ["Verified stage", "Waiting on (who + why)", "Next action (specific)", "Action owner", "Corrections / contradictions",
               "Plain-English summary", "Confidence", "Needs human check", "Last deep check"]
KEYS = {"Clients": ["Client ref"], "Jobs": ["Job ref", "Monday link", "Instruction name"], "Timeline": ["Message id", "Job ref", "Date", "Event", "Detail"],
        "Grants": ["Client ref", "Job ref", "Scheme (standard service)"], "Exceptions": ["Type", "Ref", "Detail"], "Rules": ["Service (standard)", "Task no."],
        "Email findings to check": ["Ref", "Field", "Value"], "Unmatched correspondents": ["Address"], "Email links to check": ["Message id"],
        "Calls to check": ["Call id"], "Missed": ["Kind", "Item"]}
CONFIG_TABS = [("Ref aliases", "ref_aliases"), ("Keywords", "keywords"), ("Domain roles", "domain_roles"), ("Chase cadence", "chase_cadence"),
               ("Settings", "settings"), ("Protected columns", "protected_columns"), ("Glossary", "glossary"),   # Glossary: plain meanings used on job cards
               ("Chase wording", "chase_wording"), ("Chase senders", "chase_senders"), ("Do not chase", "do_not_chase")]   # automatic chasing (chasing/)
CHASE_LOG_COLS = ["run_at", "mode", "job_ref", "mailbox", "to", "role", "chase_no", "first_unanswered", "send_at", "subject", "text", "note"]
RED = PatternFill("solid", fgColor="F4CCCC")

def headers(ws): return [c.value for c in next(ws.iter_rows(min_row=1, max_row=1))]
def norm(v):
    """A cell as text for comparing builds. Blank is None, and dates and whole-number floats are written one way, because
    Excel and openpyxl can hand the same value back as a date or a datetime, or as 12 or 12.0."""
    if v is None: return ""
    if isinstance(v, dt.datetime): v = v.date() if v.time() == dt.time() else v.replace(microsecond=0)
    if isinstance(v, float): v = round(v, 6)
    s = str(v).strip().lstrip("'")
    s = re.sub(r"^(\d{4}-\d\d-\d\d)[ T]00:00:00$", r"\1", s)
    if re.fullmatch(r"-?\d+\.\d+", s):
        f = round(float(s), 6); s = str(int(f)) if f.is_integer() else str(f)
    return s
def rowkey(ws, hdr, r, keys):
    if keys and keys[0] == "Message id" and "Message id" in hdr:
        v = norm(ws.cell(row=r, column=hdr.index("Message id") + 1).value)
        if v: return "msg:" + v
        keys = keys[1:]
    if keys == KEYS["Jobs"] and "Job ref" in hdr:   # job ref + monday link + name: monday has jobs that share a ref
        return "|".join(norm(ws.cell(row=r, column=hdr.index(k) + 1).value) for k in keys if k in hdr).strip("|")
    return "|".join(norm(ws.cell(row=r, column=hdr.index(k) + 1).value) for k in keys if k in hdr)

class _W:   # tiny adapter so rowkey works on a values row
    def __init__(s, row): s.row = row
    def cell(s, row, column): return type("c", (), {"value": s.row[column - 1] if column - 1 < len(s.row) else None})

def key_map(ws, hdr, keys):
    """{row key: row number} for a sheet; a repeated key gets #2, #3..."""
    out, seen = {}, {}
    for r in range(2, ws.max_row + 1):
        k = rowkey(ws, hdr, r, keys)
        if k:
            seen[k] = seen.get(k, 0) + 1
            out[k if seen[k] == 1 else f"{k}#{seen[k]}"] = r
    return out

def live_keys(lrows, keys):
    """[(row key, values row)] for a values-only tab (header first), numbered like key_map."""
    lh = list(lrows[0]); out, seen = [], {}
    for lr in lrows[1:]:
        k = rowkey(_W(lr), lh, 0, keys)
        if not k: continue
        seen[k] = seen.get(k, 0) + 1
        out.append((k if seen[k] == 1 else f"{k}#{seen[k]}", lr))
    return out

def rebaseline(result: Path, cfg_dir: Path, gen_file: Path):
    """After the job cards step: the cards write the Claude columns into the finished workbook after finalise saved its
    baseline, so next run every card value looked like a hand edit ("carried 3686 protected cells"). This records what
    the file now really holds in the Claude-owned columns as the pending baseline. Human columns are not touched, so a
    hand edit is still told apart. -> number of Claude cells whose baseline moved."""
    pend = Path(str(gen_file) + ".pending")
    if not pend.exists() or not Path(result).exists(): return 0
    gen = json.loads(pend.read_text(encoding="utf-8"))
    claude = [(r["tab"], r["column"]) for r in csv.DictReader(open(cfg_dir / "protected_columns.csv", encoding="utf-8")) if r["owner"] == "claude"]
    wb = load_workbook(result, read_only=True); moved = 0; keyed = {}
    try:
        for tab, col in claude:
            if tab not in wb.sheetnames or col not in gen.get(tab, {}): continue
            if tab not in keyed: keyed[tab] = list(wb[tab].iter_rows(values_only=True))
            lrows = keyed[tab]
            if not lrows: continue
            lh = list(lrows[0])
            if col not in lh: continue
            ci = lh.index(col); g = gen[tab][col]
            for k, lr in live_keys(lrows, KEYS.get(tab, [lh[0]])):
                v = norm(lr[ci] if ci < len(lr) else None)
                if k in g and g[k] != v: g[k] = v; moved += 1
    finally:
        wb.close()
    pend.write_text(json.dumps(gen), encoding="utf-8")
    return moved

def style_header(ws, widths):
    for i, w in enumerate(widths, 1):
        c = ws.cell(row=1, column=i); c.font = HF; c.fill = HFILL; c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"; ws.auto_filter.ref = f"A1:{get_column_letter(ws.max_column)}1"
def table_tab(wb, title, cols, rows_, widths=None, fill=None, before=None):
    if title in wb.sheetnames: del wb[title]
    ws = wb.create_sheet(title, index=wb.sheetnames.index(before) if before and before in wb.sheetnames else None)
    for i, c in enumerate(cols, 1): ws.cell(row=1, column=i, value=c)
    for r_i, r in enumerate(rows_, 2):
        for i, c in enumerate(cols, 1):
            cell = ws.cell(row=r_i, column=i, value=clean(r.get(c, "")) if isinstance(r, dict) else clean(r[i - 1]))
            cell.font = F
            if fill: cell.fill = fill
    style_header(ws, widths or [18] * len(cols))
    return ws

# Calls to check: phone calls the scan could not place for certain (output/calls_to_check.csv). Staff type the right
# job ref / client ref / who the number is; export_live_tables reads those answers back into output/call_answers.csv,
# which is permanent memory (a number answered once is known for good).
CALL_COLS = ["Call id", "Date", "Staff", "Number", "Direction", "Summary", "Suggested job", "Suggested client", "Why", "Confidence",
             "Correct job ref", "Correct client ref", "Number belongs to"]
CALL_ANSWER_FIELDS = ["call_id", "number", "job_ref", "client_ref", "belongs_to", "answered_on"]
NOT_A_CLIENT = ("none", "not a client")
def norm_job_ref(v):
    """'c12-3', 'C 12-3', '12-3' -> 'C12-3'; anything else -> ''."""
    m = re.fullmatch(r"c?\s*(\d{1,4})\s*-\s*(\d{1,4})", norm(v), re.I)
    return f"C{int(m.group(1))}-{int(m.group(2))}" if m else ""
def norm_client_ref(v):
    """'c12', 'C 12', '12' (or a job ref, which gives its client) -> 'C12'; 'none' / 'not a client' -> 'NONE'; else ''."""
    s = norm(v)
    if s.lower() in NOT_A_CLIENT: return "NONE"
    m = re.fullmatch(r"c?\s*(\d{1,4})", s, re.I)
    if m: return f"C{int(m.group(1))}"
    j = norm_job_ref(s)
    return j.split("-")[0] if j else ""
def norm_number(v):
    """A phone number as digits only, UK form starting 0: '+44 7700 900461' -> '07700900461'."""
    if isinstance(v, float) and v.is_integer(): v = int(v)
    d = re.sub(r"\D", "", norm(v))
    if d.startswith("0044"): d = "0" + d[4:]
    elif d.startswith("44") and len(d) >= 12: d = "0" + d[2:]
    elif len(d) == 10 and not d.startswith("0"): d = "0" + d   # Excel dropped the leading 0
    return d
def load_call_answers(out_dir: Path):
    p = Path(out_dir) / "call_answers.csv"
    return {r["call_id"]: r for r in csv.DictReader(open(p, encoding="utf-8"))} if p.exists() else {}
def call_rows(out_dir: Path):
    """Rows for the Calls to check tab, newest first, with any earlier answer filled in: by call id, and (client ref and
    who the number belongs to only) by number, so a number answered once shows its answer on every later call."""
    p = Path(out_dir) / "calls_to_check.csv"
    calls = list(csv.DictReader(open(p, encoding="utf-8"))) if p.exists() else []
    answers = load_call_answers(out_dir); by_number = {}
    for a in sorted(answers.values(), key=lambda a: a.get("answered_on", "")):   # the newest answer for a number wins
        if a.get("number"): by_number[a["number"]] = a
    out = []
    for c in sorted(calls, key=lambda c: (c.get("date", ""), c.get("call_id", "")), reverse=True):
        a = answers.get(c.get("call_id", ""), {}); n = by_number.get(norm_number(c.get("number", "")), {})
        out.append({"Call id": c.get("call_id", ""), "Date": c.get("date", ""), "Staff": c.get("staff", ""), "Number": c.get("number", ""),
                    "Direction": c.get("direction", ""), "Summary": c.get("summary", ""), "Suggested job": c.get("suggested_job", ""),
                    "Suggested client": c.get("suggested_client", ""), "Why": c.get("why", ""), "Confidence": c.get("confidence", ""),
                    "Correct job ref": a.get("job_ref", ""),
                    "Correct client ref": a.get("client_ref", "") or n.get("client_ref", ""),
                    "Number belongs to": a.get("belongs_to", "") or n.get("belongs_to", "")})
    return out

def finalise(built: Path, live: Path | None, out_dir: Path, cfg_dir: Path, gen_file: Path, result: Path):
    wb = load_workbook(built)
    def rows(name):
        p = out_dir / name
        return list(csv.DictReader(open(p, encoding="utf-8"))) if p.exists() else []
    # 1. Jobs: script-owned evidence columns + Claude-owned columns
    wj = wb["Jobs"]; hj = headers(wj)
    fields = {r["job_ref"]: r for r in rows("jobs_progress.csv")}
    base = len(hj)
    for i, (title, key) in enumerate(SCRIPT_COLS, 1):
        wj.cell(row=1, column=base + i, value=title)
    for i, title in enumerate(CLAUDE_COLS, 1):
        wj.cell(row=1, column=base + len(SCRIPT_COLS) + i, value=title)
    jr_col = hj.index("Job ref") + 1
    for r in range(2, wj.max_row + 1):
        f = fields.get(norm(wj.cell(row=r, column=jr_col).value), {})
        for i, (title, key) in enumerate(SCRIPT_COLS, 1):
            c = wj.cell(row=r, column=base + i, value=clean(f.get(key, "") or None)); c.fill = GREY; c.font = F
        for i in range(1, len(CLAUDE_COLS) + 1):
            c = wj.cell(row=r, column=base + len(SCRIPT_COLS) + i); c.fill = GREY; c.font = F
    # automatic chasing: what the chaser did or will do (script), and a yellow column to pause it for a job (human)
    chase = {r_["job_ref"]: r_["chasing"] for r_ in rows("chase_status.csv")}
    ca = base + len(SCRIPT_COLS) + len(CLAUDE_COLS) + 1
    wj.cell(row=1, column=ca, value="Auto chasing"); wj.cell(row=1, column=ca + 1, value="Pause chasing")
    for r in range(2, wj.max_row + 1):
        v = chase.get(norm(wj.cell(row=r, column=jr_col).value), "")
        c = wj.cell(row=r, column=ca, value=clean(v) or None); c.font = F; c.fill = RED if "URGENT" in v else GREY
        c = wj.cell(row=r, column=ca + 1); c.font = F; c.fill = YELLOW
    style_header(wj, [wj.column_dimensions[get_column_letter(i)].width or 14 for i in range(1, base + 1)] + [24] * len(SCRIPT_COLS) + [30] * len(CLAUDE_COLS) + [44, 18])
    # 2. Timeline from the scan
    folder_of = {}
    for r in range(2, wb["Clients"].max_row + 1):
        folder_of[norm(wb["Clients"].cell(row=r, column=1).value)] = norm(wb["Clients"].cell(row=r, column=2).value)
    tl = rows("job_timeline.csv")
    if tl:
        tl = board_timeline.merge(tl, out_dir / "board_events.csv")   # every board event, every day: the file is the record
        cols = ["Job ref", "Client ref", "Client (folder)", "Date", "Event", "Stage it marks", "Detail", "Who / party", "Mailbox", "Folder", "isDraft", "isRead", "Message id", "Matched keywords", "One-line summary", "From → to"]
        data = [{"Job ref": t["job_ref"], "Client ref": t["job_ref"].split("-")[0], "Client (folder)": folder_of.get(t["job_ref"].split("-")[0], ""), "Date": t["date"], "Event": t["event"],
                 "Stage it marks": t.get("stage_marked", ""), "Detail": t.get("detail", ""), "Who / party": t.get("who / party", ""), "Mailbox": t.get("mailbox", ""), "Folder": t.get("folder", ""),
                 "isDraft": t.get("is_draft", ""), "isRead": t.get("is_read", ""), "Message id": t.get("message_id", ""), "Matched keywords": t.get("matched_keywords", ""), "From → to": t.get("from_to", "")} for t in tl]
        pos = wb.sheetnames.index("Timeline") if "Timeline" in wb.sheetnames else None
        ws = table_tab(wb, "Timeline", cols, data, [10, 9, 24, 11, 10, 30, 60, 22, 22, 14, 7, 7, 14, 24, 40])
        if pos is not None: wb.move_sheet(ws, offset=pos - wb.sheetnames.index("Timeline"))
    # 3. new tabs
    before = "Exceptions"
    table_tab(wb, "Job references", ["job_ref", "type", "value", "source", "date"], rows("job_references.csv"), [10, 18, 22, 60, 11], GREY, before)
    table_tab(wb, "Job contacts", ["job_ref", "name", "email", "phone", "organisation", "role", "first_seen", "last_seen", "source"], rows("job_contacts.csv"), [10, 22, 30, 14, 22, 24, 11, 11, 26], GREY, before)
    table_tab(wb, "Curated notes", ["job_ref", "date", "source", "line"], rows("curated_notes.csv"), [10, 11, 30, 100], GREY, before)
    table_tab(wb, "Unread important", ["job_ref", "mailbox", "date", "frm", "role", "subject"], rows("unread_important.csv"), [10, 26, 11, 30, 20, 60], GREY, before)
    kept_links = load_link_overrides(cfg_dir)   # a correction typed earlier stays on the tab
    el = [dict(r, **{"Message id": r["message_id"], "Correct job ref": kept_links.get(r["message_id"], {}).get("job_ref", "")}) for r in rows("email_findings.csv")]
    table_tab(wb, "Email links to check", ["Message id", "date", "subject", "frm", "client_ref", "link_rule", "link_confidence", "Correct job ref"], el, [14, 11, 60, 30, 9, 30, 10, 14], GREY, before)
    table_tab(wb, "Calls to check", CALL_COLS, call_rows(out_dir), [14, 16, 14, 14, 9, 60, 12, 12, 40, 10, 14, 14, 30], GREY, before)
    table_tab(wb, "Monday updates", ["job_ref", "client_ref", "date", "author", "item_name", "text", "board", "item_id", "update_id", "reply_to"], rows("monday_updates.csv"), [10, 9, 18, 18, 30, 100, 12, 12, 12, 12], GREY, before)
    try:   # a bad row must not stop the finalise: an empty Missed tab is better than no master
        dg_ = {r_["job_ref"]: {"trimmed": {"events_dropped": r_.get("events_dropped"), "emails_cut": r_.get("emails_cut")}} for r_ in rows("digest_trimmed.csv") if r_.get("job_ref")}   # last run's: cards run after this step
        mr = missed.missed_rows(rows("messages_index.csv"), rows("files_index.csv"), rows("monday_updates.csv"), dg_, rows("unknown_refs.csv"), rows("link_override_rejects.csv"))
    except Exception as e_:
        print(f"Missed tab left empty: {type(e_).__name__}: {e_}"); mr = []
    table_tab(wb, "Missed", missed.COLS, mr, [30, 70, 8, 16, 12], GREY, before)   # key: Kind + Item
    q = rows("change_queue.csv")
    table_tab(wb, "Change Queue", ["run_date", "job_ref", "what_changed", "status", "processed_date"], q, [11, 10, 90, 10, 12], GREY, before)
    table_tab(wb, "Run log", ["start", "end", "messages_per_mailbox", "jobs_changed", "jobs_queued", "packs_written", "flags_by_type", "errors"], rows("run_log.csv"), [20, 20, 40, 10, 10, 10, 50, 40], GREY, before)
    table_tab(wb, "Chase log", CHASE_LOG_COLS, sorted(rows("chase_log.csv"), key=lambda r_: r_.get("run_at", ""), reverse=True),
              [18, 10, 10, 26, 30, 18, 8, 12, 18, 50, 80, 40], GREY, before)
    for title, name in CONFIG_TABS:
        p = cfg_dir / f"{name}.csv"
        if p.exists():
            rs = list(csv.DictReader(open(p, encoding="utf-8")))
            cols = list(rs[0].keys()) if rs else next(csv.reader(open(p, encoding="utf-8")))
            table_tab(wb, title, cols, rs, [28] * len(cols), YELLOW)
    # 4. carry protected cells from the live workbook
    prot = [(r["tab"], r["column"], r["owner"]) for r in csv.DictReader(open(cfg_dir / "protected_columns.csv", encoding="utf-8"))]
    # Every other column in Clients and Jobs is protected too, so a cell someone corrected by hand is never overwritten
    # (key columns excepted: they are how rows are matched). Hand edits are told apart from the scan's own values as above.
    have = {(t, c) for t, c, _ in prot}
    for tab in ("Clients", "Jobs"):
        if tab in wb.sheetnames:
            prot += [(tab, c, "any edit") for c in headers(wb[tab]) if c and c not in KEYS.get(tab, []) and (tab, c) not in have]
    first_run = not gen_file.exists()
    prev_gen = json.loads(gen_file.read_text(encoding="utf-8")) if gen_file.exists() else {}
    new_gen, carried, orphans, kept, live_rows = {}, 0, [], [], {}
    lw = load_workbook(live, read_only=True) if live and Path(live).exists() else None
    new_maps, live_keyed = {}, {}   # row keys, worked out once per tab (not once per protected column)
    for tab, col, owner in prot:
        if tab not in wb.sheetnames: continue
        ws = wb[tab]; hdr = headers(ws)
        if col not in hdr: continue
        ci = hdr.index(col) + 1; keys = KEYS.get(tab, [hdr[0]])
        if tab not in new_maps: new_maps[tab] = key_map(ws, hdr, keys)
        new_map = new_maps[tab]
        gen = {k: norm(ws.cell(row=r, column=ci).value) for k, r in new_map.items()}
        new_gen.setdefault(tab, {})[col] = gen
        if not lw or tab not in lw.sheetnames or first_run: continue   # first automated run: today's file is the baseline
        if col not in prev_gen.get(tab, {}): continue   # first build that tracks this column: today's file is its baseline
        if tab not in live_rows: live_rows[tab] = list(lw[tab].iter_rows(values_only=True))   # each live tab is read once
        lrows = live_rows[tab]
        if not lrows: continue
        lh = list(lrows[0])
        if col not in lh: continue
        if tab not in live_keyed: live_keyed[tab] = live_keys(lrows, keys)
        lci = lh.index(col); last_gen = prev_gen.get(tab, {}).get(col, {})
        for k, lr in live_keyed[tab]:
            live_v = norm(lr[lci] if lci < len(lr) else None)
            if live_v == norm(last_gen.get(k, "")):   # nobody changed it: the new build wins
                # A Claude column is never written by the build (always blank here), so the job card's last value stays,
                # e.g. for a job no longer Active whose card is not refreshed. Not counted: it is not an edit.
                if owner == "claude" and live_v and k in new_map and not gen.get(k, ""):
                    ws.cell(row=new_map[k], column=ci, value=clean(lr[lci]))
                continue
            if k in new_map:
                ws.cell(row=new_map[k], column=ci, value=clean(lr[lci]) if live_v else None); carried += 1   # the edit, as typed (dates stay dates)
                if owner != "claude" and gen.get(k, "") not in (live_v, norm(last_gen.get(k, ""))):   # the scan's own value has moved on since the edit
                    kept.append(dict(tab=tab, ref=k.split("|")[0], column=col, kept=live_v, scan=gen.get(k, "")))
            elif live_v:
                orphans.append(f"{tab} / {col} / {k}: {live_v[:80]}")
    # what this build wrote in protected columns; becomes the baseline only once the file is actually published
    Path(str(gen_file) + ".pending").write_text(json.dumps(new_gen), encoding="utf-8")
    # hidden metadata
    if "_meta" in wb.sheetnames: del wb["_meta"]
    m = wb.create_sheet("_meta"); m.sheet_state = "hidden"
    for i, (k, v) in enumerate([("protected cells carried from live file", carried), ("orphaned protected values", len(orphans))], 1):
        m.cell(row=i, column=1, value=k); m.cell(row=i, column=2, value=v)
    wb.active = 0
    wb.save(result)
    return dict(carried=carried, orphans=orphans, first_run=first_run, kept=kept)

def export_live_tables(live: Path, cfg_dir: Path, out_dir: Path, today=None):
    """Before a run: the live workbook's yellow config tabs and Change Queue statuses are the source of truth,
    and the answers typed on Calls to check are kept in output/call_answers.csv."""
    if not live or not Path(live).exists(): return []
    lw = load_workbook(live, read_only=True); done = []
    for title, name in CONFIG_TABS:
        if title in lw.sheetnames:
            rs = [r for r in lw[title].iter_rows(values_only=True)]
            if rs and rs[0] and any(rs[0]):
                with open(cfg_dir / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
                    w = csv.writer(f)
                    for r in rs:
                        if any(v not in (None, "") for v in r): w.writerow([norm(v) for v in r])
                done.append(name)
    if "Change Queue" in lw.sheetnames:   # Claude marks rows done in the workbook: bring those statuses back
        rs = list(lw["Change Queue"].iter_rows(values_only=True))
        if rs:
            h = list(rs[0]); live_q = {(norm(r[h.index("run_date")]), norm(r[h.index("job_ref")])): r for r in rs[1:] if r and r[0]}
            qp = out_dir / "change_queue.csv"
            if qp.exists():
                q = list(csv.DictReader(open(qp, encoding="utf-8")))
                for r in q:
                    lr = live_q.get((r["run_date"], r["job_ref"]))
                    if lr and norm(lr[h.index("status")]) in ("done", "error"):
                        r["status"] = norm(lr[h.index("status")]); r["processed_date"] = norm(lr[h.index("processed_date")])
                with open(qp, "w", newline="", encoding="utf-8") as f:
                    w = csv.DictWriter(f, fieldnames=["run_date", "job_ref", "what_changed", "status", "processed_date"]); w.writeheader(); w.writerows(q)
                done.append("change queue statuses")
    if "Email links to check" in lw.sheetnames:   # staff correct an email's job: kept in config/link_overrides.csv (state, never git)
        read_link_overrides(list(lw["Email links to check"].iter_rows(values_only=True)), cfg_dir, today)
        done.append("link corrections")
    if "Calls to check" in lw.sheetnames:   # staff say which job / client a call belongs to: every answer is kept for good
        read_call_answers(list(lw["Calls to check"].iter_rows(values_only=True)), out_dir, today)
        done.append("call answers")
    return done

LINK_OVERRIDE_FIELDS = ["message_id", "job_ref", "set_on"]
def load_link_overrides(cfg_dir: Path):
    p = Path(cfg_dir) / "link_overrides.csv"
    return {r["message_id"]: r for r in csv.DictReader(open(p, encoding="utf-8"))} if p.exists() else {}

def read_link_overrides(rs, cfg_dir: Path, today=None):
    """Merge the Email links to check tab's "Correct job ref" answers (header row first) into config/link_overrides.csv
    (message_id, job_ref, set_on). Earlier corrections stay (the tab only lists the current findings); a blank cell
    changes nothing; a newer answer replaces the old and moves set_on to today. Text that is not a job ref is kept
    as typed, so the scan flags it as naming no job instead of dropping it unseen."""
    today = today or dt.date.today().isoformat()
    kept = load_link_overrides(cfg_dir)
    if not rs or not rs[0]: return kept
    h = [norm(c) for c in rs[0]]
    if "Message id" not in h or "Correct job ref" not in h: return kept
    mi, ji = h.index("Message id"), h.index("Correct job ref")
    for r in rs[1:]:
        mid = norm(r[mi]) if mi < len(r) else ""; typed = norm(r[ji]) if ji < len(r) else ""
        if not mid or not typed: continue
        ref = norm_job_ref(typed) or typed
        old = kept.get(mid)
        kept[mid] = {"message_id": mid, "job_ref": ref, "set_on": today if not old or old["job_ref"] != ref else old.get("set_on", "") or today}
    Path(cfg_dir).mkdir(parents=True, exist_ok=True)
    with open(Path(cfg_dir) / "link_overrides.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=LINK_OVERRIDE_FIELDS); w.writeheader(); w.writerows(kept.values())
    return kept

def read_call_answers(rs, out_dir: Path, today=None):
    """Merge the Calls to check tab's answers (header row first) into output/call_answers.csv. Earlier answers stay;
    a newer non-blank answer replaces the old one, and answered_on moves to today only when an answer is new or changed."""
    today = today or dt.date.today().isoformat()
    answers = load_call_answers(out_dir)
    if not rs or not rs[0]: return answers
    h = [norm(c) for c in rs[0]]
    def get(r, col): return r[h.index(col)] if col in h and h.index(col) < len(r) else None
    for r in rs[1:]:
        cid = norm(get(r, "Call id"))
        typed = [norm(get(r, c)) for c in ("Correct job ref", "Correct client ref", "Number belongs to")]
        if not cid or not any(typed): continue
        job = norm_job_ref(typed[0]); client = norm_client_ref(typed[1])
        if job and not client: client = job.split("-")[0]
        new = {"number": norm_number(get(r, "Number")), "job_ref": job, "client_ref": client, "belongs_to": typed[2]}
        old = answers.get(cid, {}); row = {"call_id": cid}
        for k, v in new.items(): row[k] = v or old.get(k, "")
        changed = not old or any(row[k] != old.get(k, "") for k in ("job_ref", "client_ref", "belongs_to"))
        row["answered_on"] = today if changed else old.get("answered_on", "") or today
        answers[cid] = row
    with open(Path(out_dir) / "call_answers.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CALL_ANSWER_FIELDS); w.writeheader(); w.writerows(answers.values())
    return answers

"""run_report.py - the report after each daily run: what the run changed in the master register, and what needs a person.

Compares the register as it was when the run started (the live file downloaded from SharePoint) with the register the
run produced (new.xlsx), cell by cell, and writes:
  output/register/run_report.md      readable report (also shown on the GitHub Actions run page)
  output/register/run_report.html    the same, for SharePoint and email
  output/register/run_changes.json   every change as a structured line (for later agents: "what's new since yesterday")

Then, only when the run writes to SharePoint (WRITE_TO_SHAREPOINT=yes):
  - uploads the HTML and JSON to REPORT_FOLDER (default: a "Scan reports" folder next to the master spreadsheet)
  - emails the report if REPORT_EMAIL_TO and REPORT_EMAIL_FROM are set in settings.env
    (needs the app registration to have the Microsoft Graph Mail.Send application permission)

A report is written every run, even when nothing changed ("No changes this run"), so a missing report means the run
itself did not happen. A problem in this step never fails the run or touches the register: it only logs.
"""
import datetime as dt, html, json, os, re
from collections import defaultdict
from pathlib import Path

KEYS = {"Clients": ["Client ref"], "Jobs": ["Job ref"]}
TIMELINE_KEY = ["Message id", "Job ref", "Date", "Event", "Detail"]

# Columns that matter most: a change here goes to "Needs attention". The first name found in the sheet is used.
NEXT_STEP = ["Next action (specific)", "Next action"]
OWNER = ["Action owner", "Owner"]
WAITING = ["Waiting on (who + why)", "Waiting on / whose court", "Ball in court (thread)"]
CONTACT_COL = "Emails by role (client told us)"
WATCH = NEXT_STEP + OWNER + WAITING + ["Job status", "Verified stage", "Stage (auto)", "Deadline", "Internal deadline",
                                        "External deadline (date | source)", "Next chase due", "Flag", "Needs human check"]
# Columns that change most days by themselves (counters, timestamps): left out so the report shows real changes.
NOISY = {"Days since activity", "Days since client contact", "Priority score", "Last evidence update", "Evidence pack",
         "Last updated (monday)", "Last file date (needs daily run)", "Last deep check", "Confidence"}
DUE = ["Next chase due", "Internal deadline", "Deadline", "External deadline (date | source)"]
CLOSED = re.compile(r"complete|closed|lost|cancel|dead|archiv|declined|on hold", re.I)
LIVE = "Active"   # the master's Job status is the truth: only Active jobs are live, so only they can be overdue
# Internal deadline is text ("OVERDUE: submission late (deadline 2026-11-01)", "Visit target passed (target ...)").
# Only a date named as a deadline or target counts (as in tasks.py due_from); "no movement since D", "submitted D",
# "check: ... not evidenced (due D)" and "backlog if no progress by D" are not due dates.
INTERNAL_DUE = re.compile(r"\b(deadline|target)(?: was)? (\d{4}-\d{2}-\d{2})", re.I)
TABS = ("Clients", "Jobs", "Timeline", "Unmatched correspondents")


def _s(v):
    """A cell as comparable text: None and '' are the same, dates without a time drop the 00:00."""
    if v is None: return ""
    if isinstance(v, dt.datetime): return v.strftime("%Y-%m-%d") if v.time() == dt.time() else v.strftime("%Y-%m-%d %H:%M")
    if isinstance(v, dt.date): return v.strftime("%Y-%m-%d")
    if isinstance(v, float) and v.is_integer(): return str(int(v))
    return str(v).strip()


def _short(v, n=140):
    v = re.sub(r"\s+", " ", _s(v))
    return (v[:n - 1] + "…") if len(v) > n else (v or "(blank)")


def load(path):
    """-> {tab: (headers, [row dicts])} for the tabs the report reads; {} if there is no file (first run)."""
    if not path or not Path(path).exists(): return {}
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True); out = {}
    for t in TABS:
        if t not in wb.sheetnames: continue
        rows = list(wb[t].iter_rows(values_only=True))
        if not rows: continue
        h = [str(c).strip() if c is not None else "" for c in rows[0]]
        out[t] = (h, [dict(zip(h, r)) for r in rows[1:] if r and any(c not in (None, "") for c in r)])
    wb.close()
    return out


def _first(h, names):
    return next((n for n in names if n in h), None)


def _date(v):
    """The first date in a cell (a date, '2026-12-01', '01/12/2026', '2026-12-01 | letter'), or None."""
    if isinstance(v, dt.datetime): return v.date()
    if isinstance(v, dt.date): return v
    s = _s(v)
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    try:
        if m: return dt.date(int(m[1]), int(m[2]), int(m[3]))
        m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
        if m: return dt.date(int(m[3]), int(m[2]), int(m[1]))
    except ValueError:
        return None
    return None


def _due(col, v):
    """The due date in a due column, or None. Internal deadline only counts its deadline/target date."""
    if col != "Internal deadline": return _date(v)
    s = _s(v)
    if not s or "backlog if no progress" in s.lower(): return None
    m = INTERNAL_DUE.search(s)
    return _date(m.group(2)) if m else None


def _pick(r, h, names):
    """The first non-blank of these columns (the job card's column, then the scan's), or ''."""
    return next((_s(r.get(n)) for n in names if n in h and _s(r.get(n))), "")


def compare(old, new, today=None):
    """-> the structured change log for one run."""
    today = today or dt.date.today()
    ch = {"first_run": not old, "added": {}, "removed": {}, "changed": [], "timeline": [], "unmatched": [], "overdue": [],
          "needs_check": [], "client_of": {}}
    for tab, keys in KEYS.items():
        if tab not in new: continue
        nh, nrows = new[tab]; oh, orows = old.get(tab, ([], []))
        key = keys[0]
        if key not in nh: continue
        nm = {_s(r.get(key)): r for r in nrows if _s(r.get(key))}
        om = {_s(r.get(key)): r for r in orows if _s(r.get(key))} if key in oh else {}
        if tab == "Jobs":
            for k, r in nm.items(): ch["client_of"][k] = _s(r.get("Client ref"))
        if not old: continue  # first run: everything would be "new"; only the checks below apply
        ch["added"][tab] = [k for k in nm if k not in om]
        ch["removed"][tab] = [k for k in om if k not in nm]
        cols = [c for c in nh if c and c in oh and c not in NOISY and c != key]
        for k, r in nm.items():
            o = om.get(k)
            if o is None: continue
            for c in cols:
                a, b = _s(o.get(c)), _s(r.get(c))
                if a != b:
                    ch["changed"].append({"tab": tab, "ref": k, "client": _s(r.get("Client ref")) if tab == "Jobs" else k,
                                          "field": c, "old": a, "new": b, "important": c in WATCH})
    if old and "Clients" in new:   # a client told us which email addresses to use: someone updates Xero and monday
        nh, nrows = new["Clients"]; oh, orows = old.get("Clients", ([], []))
        if CONTACT_COL in nh and CONTACT_COL not in oh:   # first run with the column: what it holds is new
            for r in nrows:
                if _s(r.get(CONTACT_COL)) and _s(r.get("Client ref")):
                    ch["changed"].append({"tab": "Clients", "ref": _s(r.get("Client ref")), "client": _s(r.get("Client ref")),
                                          "field": CONTACT_COL, "old": "", "new": _s(r.get(CONTACT_COL)), "important": True})
    if "Timeline" in new and old.get("Timeline"):
        nh, nrows = new["Timeline"]; oh, orows = old["Timeline"]
        kc = [c for c in TIMELINE_KEY if c in nh and c in oh]
        if kc:
            seen = {tuple(_s(r.get(c)) for c in kc) for r in orows}
            for r in nrows:
                if tuple(_s(r.get(c)) for c in kc) not in seen:
                    ch["timeline"].append({"job": _s(r.get("Job ref")), "client": _s(r.get("Client ref")), "date": _s(r.get("Date")),
                                           "event": _s(r.get("Event")), "detail": _short(r.get("Detail"), 200),
                                           "who": _s(r.get("Who / party"))})
    if "Unmatched correspondents" in new and old:
        nh, nrows = new["Unmatched correspondents"]
        before = {_s(r.get("Address")).lower() for r in old.get("Unmatched correspondents", ([], []))[1]}
        ch["unmatched"] = [_s(r.get("Address")) for r in nrows if _s(r.get("Address")) and _s(r.get("Address")).lower() not in before]
    if "Jobs" in new:
        h, rows = new["Jobs"]
        status = _first(h, ["Job status"])
        check = _first(h, ["Needs human check"])
        for r in rows:
            ref = _s(r.get("Job ref"))
            if not ref: continue
            nxt, own = _pick(r, h, NEXT_STEP), _pick(r, h, OWNER)   # the card's next action, else the scan's
            if check and _s(r.get(check)).lower() in ("yes", "y", "true", "1") and not (status and CLOSED.search(_s(r.get(status)))):
                ch["needs_check"].append({"ref": ref, "client": _s(r.get("Client ref")), "next": nxt})
            if status and _s(r.get(status)) != LIVE: continue   # Quiet, Dormant, Complete...: not live, so not overdue
            for c in DUE:
                d = _due(c, r.get(c)) if c in h else None
                if d and d < today:
                    ch["overdue"].append({"ref": ref, "client": _s(r.get("Client ref")), "field": c, "date": d.isoformat(),
                                          "days": (today - d).days, "next": nxt, "owner": own})
                    break
        ch["overdue"].sort(key=lambda x: -x["days"])
    return ch


def render(ch, run, now=None):
    """-> (markdown, html) report. run = {"status", "notes", "problems", "cards"}."""
    now = now or dt.datetime.now()
    md = [f"# Daily scan report: {now:%a %d %b %Y, %H:%M}", "", f"**{run.get('status') or 'Run finished'}**", ""]
    issues = list(run.get("problems") or []) + list(run.get("notes") or [])
    jobs_changed = {c["ref"] for c in ch["changed"] if c["tab"] == "Jobs"}
    clients_touched = {c["client"] for c in ch["changed"] if c["client"]} | {t["client"] for t in ch["timeline"] if t["client"]}
    added = ch["added"]; removed = ch["removed"]
    counts = [f"{len(clients_touched)} clients with changes", f"{len(jobs_changed)} jobs updated",
              f"{len(ch['timeline'])} new timeline entries", f"{len(added.get('Jobs', []))} new jobs",
              f"{len(added.get('Clients', []))} new clients"]
    if run.get("cards") is not None: counts.append(f"{run['cards']} job cards rewritten")
    md += [" · ".join(counts), ""]
    if ch["first_run"]:
        md += ["_First run with no earlier register to compare against: changes are reported from the next run._", ""]
    nothing = not (ch["changed"] or ch["timeline"] or any(added.values()) or any(removed.values()) or ch["unmatched"])
    if nothing and not ch["first_run"]:
        md += ["**No changes this run.** The scan ran and found nothing new.", ""]

    # Needs attention
    att = []
    for i in issues: att.append(f"⚠️ Run problem: {i}")
    for tab in ("Jobs", "Clients"):
        if removed.get(tab): att.append(f"⚠️ {len(removed[tab])} {tab.lower()} disappeared from the register: {', '.join(removed[tab][:15])}")
    by_ref = defaultdict(list)
    for c in ch["changed"]:
        if c["important"] and c["tab"] == "Jobs": by_ref[c["ref"]].append(c)
    for ref, cs in sorted(by_ref.items()):
        bits = "; ".join(f"{c['field']}: {_short(c['old'], 70)} → {_short(c['new'], 90)}" for c in cs[:4])
        att.append(f"{ref} ({ch['client_of'].get(ref, '')}): {bits}")
    for c in ch["changed"]:
        if c["tab"] == "Clients" and c["field"] == CONTACT_COL and c["new"]:
            att.append(f"{c['ref']} told us which email addresses to use: {_short(c['new'], 220)}. The register now uses them; "
                       "update the contact in Xero and monday too")
    for ref in added.get("Jobs", []): att.append(f"New job {ref} ({ch['client_of'].get(ref, '')})")
    for ref in added.get("Clients", []): att.append(f"New client {ref}")
    if run.get("kept"): att.append(f"{len(run['kept'])} hand edits kept where the scan now finds something different (see below)")
    if ch["unmatched"]: att.append(f"{len(ch['unmatched'])} new email addresses not matched to a client: {', '.join(ch['unmatched'][:10])}")
    md += ["## Needs attention", ""] + ([f"- {a}" for a in att] if att else ["- Nothing new needs attention."]) + [""]

    if ch["overdue"]:
        md += ["## Overdue", "", "| Job | Client | What | Due | Days over | Next action | Owner |", "|---|---|---|---|---|---|---|"]
        for o in ch["overdue"][:40]:
            md.append(f"| {o['ref']} | {o['client']} | {o['field']} | {o['date']} | {o['days']} | {_short(o['next'], 80)} | {o['owner']} |")
        if len(ch["overdue"]) > 40: md.append(f"\n_…and {len(ch['overdue']) - 40} more._")
        md.append("")
    kept = run.get("kept") or []
    if kept:
        md += ["## Hand edits kept, but the scan now finds something different", "",
               "_Someone changed these cells by hand, so the scan left them alone. Check which is right: to go with the scan, "
               "type the scan's value into the cell and it will follow the scan again from the next run._", ""]
        md += [f"- {e.get('ref', '')} · {e.get('column', '')}: kept {_short(e.get('kept'), 70)}; the scan now says {_short(e.get('scan'), 90)}"
               for e in kept[:60]]
        if len(kept) > 60: md.append(f"- …and {len(kept) - 60} more")
        md.append("")
    if ch["needs_check"]:
        md += ["## Marked “needs human check”", ""] + [f"- {n['ref']} ({n['client']}): {_short(n['next'], 120)}" for n in ch["needs_check"][:30]] + [""]

    # Every change, grouped by client
    if ch["changed"] or ch["timeline"]:
        md += ["## All changes by client", ""]
        groups = defaultdict(lambda: {"changes": [], "timeline": []})
        for c in ch["changed"]: groups[c["client"] or "(no client ref)"]["changes"].append(c)
        for t in ch["timeline"]: groups[t["client"] or "(no client ref)"]["timeline"].append(t)
        for client in sorted(groups, key=lambda x: (x.startswith("("), x)):
            g = groups[client]
            md.append(f"### {client}")
            for c in g["changes"][:25]:
                where = c["ref"] if c["tab"] == "Jobs" else "client record"
                md.append(f"- {where} · {c['field']}: {_short(c['old'], 80)} → {_short(c['new'], 120)}")
            if len(g["changes"]) > 25: md.append(f"- …and {len(g['changes']) - 25} more field changes")
            for t in g["timeline"][:15]:
                md.append(f"- Timeline {t['job'] or ''} {t['date']}: {t['event']}{' (' + t['who'] + ')' if t['who'] else ''} · {t['detail']}")
            if len(g["timeline"]) > 15: md.append(f"- …and {len(g['timeline']) - 15} more timeline entries")
            md.append("")
    text = "\n".join(md)
    return text, _html(text)


def _html(md):
    """Small markdown-to-HTML for the report's own shapes (headings, bullets, tables, bold, italics)."""
    out, table = [], []
    def inline(s):
        s = html.escape(s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
        return re.sub(r"(?<!\w)_(.+?)_(?!\w)", r"<i>\1</i>", s)
    def flush():
        if not table: return
        rows = [r for r in table if not re.fullmatch(r"\|[-| ]+\|", r)]
        cells = [[c.strip() for c in r.strip("|").split("|")] for r in rows]
        out.append("<table>" + "".join("<tr>" + "".join(f"<{'th' if i == 0 else 'td'}>{inline(c)}</{'th' if i == 0 else 'td'}>" for c in r) + "</tr>"
                                       for i, r in enumerate(cells)) + "</table>")
        table.clear()
    in_list = False
    for line in md.splitlines():
        if line.startswith("|"): table.append(line); continue
        flush()
        if line.startswith("- "):
            if not in_list: out.append("<ul>"); in_list = True
            out.append(f"<li>{inline(line[2:])}</li>"); continue
        if in_list: out.append("</ul>"); in_list = False
        if line.startswith("### "): out.append(f"<h3>{inline(line[4:])}</h3>")
        elif line.startswith("## "): out.append(f"<h2>{inline(line[3:])}</h2>")
        elif line.startswith("# "): out.append(f"<h1>{inline(line[2:])}</h1>")
        elif line.strip(): out.append(f"<p>{inline(line)}</p>")
    flush()
    if in_list: out.append("</ul>")
    style = ("body{font-family:Segoe UI,Arial,sans-serif;font-size:14px;color:#222;max-width:1000px;margin:24px auto;padding:0 16px}"
             "h1{font-size:20px}h2{font-size:16px;margin-top:24px;border-bottom:1px solid #ddd;padding-bottom:4px}h3{font-size:14px;margin:16px 0 4px}"
             "table{border-collapse:collapse;font-size:13px}td,th{border:1px solid #ddd;padding:4px 8px;text-align:left;vertical-align:top}"
             "th{background:#f3f3f3}li{margin:2px 0}")
    return f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Daily scan report</title><style>{style}</style></head><body>{''.join(out)}</body></html>"


def _email(cfg, token_fn, subject, body_html, log):
    import requests
    to = [a.strip() for a in re.split(r"[;,]", cfg.get("REPORT_EMAIL_TO", "")) if a.strip()]
    sender = cfg.get("REPORT_EMAIL_FROM", "").strip()
    if not to or not sender: return
    r = requests.post(f"https://graph.microsoft.com/v1.0/users/{sender}/sendMail",
                      headers={"Authorization": "Bearer " + token_fn(), "Content-Type": "application/json"},
                      json={"message": {"subject": subject, "body": {"contentType": "HTML", "content": body_html},
                                        "toRecipients": [{"emailAddress": {"address": a}} for a in to]}, "saveToSentItems": False},
                      timeout=60)
    if r.status_code in (401, 403):
        log("  report email NOT sent: the app needs the Microsoft Graph Mail.Send application permission"); return
    r.raise_for_status(); log(f"  report emailed to {', '.join(to)}")


def run(old_path, new_path, out_dir, cfg, log, sp=None, token_fn=None, write=False, status="", notes=(), problems=(), cards=None, now=None,
        kept_edits=None):
    """Build the report, save it locally, and (when write) put it in SharePoint and email it. -> the change log."""
    now = now or dt.datetime.now()
    ch = compare(load(old_path), load(new_path), now.date())
    md, page = render(ch, {"status": status, "notes": list(notes), "problems": list(problems), "cards": cards,
                           "kept": list(kept_edits or [])}, now)
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "run_report.md").write_text(md, encoding="utf-8")
    (out_dir / "run_report.html").write_text(page, encoding="utf-8")
    log_json = dict(ch, run_at=now.isoformat(timespec="seconds"), status=status, notes=list(notes), problems=list(problems),
                    kept_edits=list(kept_edits or []))
    (out_dir / "run_changes.json").write_text(json.dumps(log_json, indent=1, ensure_ascii=False), encoding="utf-8")
    log(f"  run report: {len(ch['changed'])} field changes, {len(ch['timeline'])} timeline entries, {len(ch['overdue'])} overdue")
    if os.environ.get("GITHUB_STEP_SUMMARY"):  # shows the report on the GitHub Actions run page
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f: f.write(md + "\n")
    if write and sp:
        folder = cfg.get("REPORT_FOLDER") or (cfg.get("REGISTER_PATH", "").rsplit("/", 1)[0] + "/Scan reports")
        stamp = f"{now:%Y-%m-%d %H%M}"
        sp.upload_small(f"{folder}/{stamp} scan report.html", page.encode("utf-8"))
        sp.upload_small(f"{folder}/{stamp} changes.json", json.dumps(log_json, indent=1, ensure_ascii=False).encode("utf-8"))
        log(f"  run report saved to SharePoint: {folder}/{stamp} scan report.html")
        if token_fn:
            sec = md.split("## Needs attention", 1)[-1].split("\n## ", 1)[0]
            n_att = 0 if "Nothing new needs attention" in sec else sec.count("\n- ")
            subject = f"Daily scan {now:%d %b}: " + ("problems in the run" if problems or any("failed" in n for n in notes)
                                                     else f"{n_att} item{'s' if n_att != 1 else ''} need attention")
            try: _email(cfg, token_fn, subject, page, log)
            except Exception as e: log(f"  report email NOT sent: {str(e)[:160]}")
    return ch

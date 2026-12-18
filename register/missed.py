"""missed.py - what the pipeline failed to link to a job, for the grey "Missed" tab on the master.
Pure: rows in, rows out. No network."""
import collections, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mail_layer import NOISE_ADDR

COLS = ["Kind", "Item", "Count", "Role", "Example date"]
NOISE = re.compile(r"mailer-daemon|postmaster", re.I)   # on top of mail_layer.NOISE_ADDR
TOP_SENDERS = 50

def _int(v):
    s = str(v if v is not None else "").strip()
    return int(s) if s.isdigit() else 0

def _row(kind, item, count, role="", date=""):
    return {"Kind": kind, "Item": item, "Count": count, "Role": role, "Example date": date}

def _top(group):   # (count, newest date)
    return len(group), max((g for g in group if g), default="")

def missed_rows(msg_rows, files, monday_updates, digests, unknown_refs, rejects=()):
    """msg_rows: messages_index rows. files: files_index rows. monday_updates: monday_updates rows.
    digests: {job_ref: digest or {"trimmed": {...}}}. unknown_refs / rejects: rows of the two CSVs written by the scan."""
    out = []
    # senders mail could not place: inbound, not us, not automatic
    senders = collections.defaultdict(list); roles = {}
    for m in msg_rows or []:
        if (m.get("link_confidence") or "") != "unmatched" or (m.get("direction") or "") != "in": continue
        frm = (m.get("frm") or "").strip().lower()
        if not frm or NOISE_ADDR.search(frm) or NOISE.search(frm) or (m.get("role") or "") == "internal": continue
        senders[frm].append(m.get("date") or ""); roles[frm] = m.get("role") or ""
    for frm, ds in sorted(senders.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:TOP_SENDERS]:
        n, last = _top(ds); out.append(_row("Sender with no job", frm, n, roles[frm], last))
    # files in a client folder with no job ref
    folders = collections.defaultdict(list)
    for f in files or []:
        if (f.get("ref") or "") and not (f.get("job_ref") or ""):
            folders[(f.get("path") or "").split("/")[0] or f["ref"]].append(f.get("modified") or "")
    for folder, ds in sorted(folders.items()):
        n, last = _top(ds); out.append(_row("File with client ref, no job ref", folder, n, "", last))
    # Monday updates with no job, by board
    boards = collections.defaultdict(list)
    for u in monday_updates or []:
        if not (u.get("job_ref") or "").strip(): boards[u.get("board") or "(no board)"].append((u.get("date") or "")[:10])
    for b, ds in sorted(boards.items()):
        n, last = _top(ds); out.append(_row("Monday update with no job", b, n, "", last))
    # refs seen in mail that name no job on the master
    refs = collections.Counter((u.get("ref") or "").strip() for u in unknown_refs or [] if (u.get("ref") or "").strip())
    for ref, n in sorted(refs.items()): out.append(_row("Ref not on master", ref, n))
    # staff "Correct job ref" answers that were rejected
    rj = collections.Counter(((r.get("job_ref") or "").strip(), (r.get("reason") or "").strip()) for r in rejects or [])
    for (ref, why), n in sorted(rj.items()): out.append(_row("Staff correction not applied", f"{ref} - {why}" if why else ref, n))
    # cards whose evidence was cut
    for ref in sorted(digests or {}):
        t = (digests[ref] or {}).get("trimmed") or {}
        ed, ec = _int(t.get("events_dropped")), _int(t.get("emails_cut"))
        if ed or ec: out.append(_row("Card trimmed (last run)", f"{ref} ({ed} events dropped, {ec} emails cut)", ed + ec))
    return out

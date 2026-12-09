"""
board_timeline.py - what the team does on the Job board (done ticks and notes) onto the master's Timeline tab.

1. The board step (register/tasks.py --publish) calls record(lst) once it has the List. Every done tick and note made
   on the page since the last read is added to output/board_events.csv:
       job_ref, date, event, source ("board"), key (task id | done or note | the time it was made)
   The key stops a re-run (the 07:30 safety net, a retry) from adding the same event twice. The time of the last read
   is kept beside it in output/board_events_since.txt, so each morning only reads what is new. The read goes back one
   day further than that (OVERLAP), so a tick saved just as the List was read, or by a clock a little behind, is not
   missed; the key drops the repeats.
2. The next morning's master build (finalise_register.py, step 2) adds every row of the file to the Timeline as an
   event "board". The Timeline is rebuilt from scratch each run, so the file is the lasting record: a done tick that
   is later cleared on the board stays on the Timeline as history.

The file is in output/, which state_sync.py saves to SharePoint after each run. Notes written by the board itself
("Board", e.g. "Marked done ... but the master still shows it open") are left out. Only the Timeline tab is written,
and only through the build: never a yellow (human) column. Nothing here touches email.
"""
import csv
import datetime as dt
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVENTS = ROOT / "output" / "board_events.csv"
COLS = ["job_ref", "date", "event", "source", "key"]
OVERLAP = dt.timedelta(days=1)
ISO_FMT = "%Y-%m-%dT%H:%M:%SZ"
WHO = re.compile(r"^(?:Board: done|Note) by (.+?):(?: |$)")


def since_file(path):
    """output/board_events.csv -> output/board_events_since.txt"""
    path = Path(path)
    return path.with_name(path.stem + "_since.txt")


def _now():
    return dt.datetime.now(dt.timezone.utc).strftime(ISO_FMT)


def _read(path):
    path = Path(path)
    if not path.exists(): return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def events(existing, since):
    """List items ({TaskId: fields}) -> done ticks and notes made after `since` (an ISO time), each with its key.
    The same events, in the same words, as shared/board_list.timeline_rows."""
    from shared import board_list as BL          # only the board step needs it; the master build does not
    out = []
    for tid, f in existing.items():
        if tid == BL.META: continue
        job, st = tid.split("|")[0].strip(), BL.state_of(f)
        done = st["done"]
        if isinstance(done, dict) and str(done.get("at", "")) > since:
            at = str(done["at"])
            out.append({"job_ref": job, "date": at[:10], "source": "board", "key": f"{tid}|done|{at}",
                        "event": f"Board: done by {done.get('by')}: {done.get('what') or ''}".strip()})
        for n in st["notes"] if isinstance(st["notes"], list) else []:
            if not isinstance(n, dict) or n.get("by") == "Board": continue
            at = str(n.get("at", ""))
            if at > since:
                out.append({"job_ref": job, "date": at[:10], "source": "board", "key": f"{tid}|note|{at}",
                            "event": f"Note by {n.get('by')}: {n.get('text', '')}"})
    return sorted(out, key=lambda r: (r["date"], r["job_ref"], r["key"]))


def collect(existing, path=EVENTS, now=None):
    """Add the board's new done ticks and notes to the events file. -> the rows added.
    `existing` is the List as read (JobBoardList.read()); `now` the time of that read (ISO, UTC), default now."""
    path, now = Path(path), now or _now()
    old = _read(path)
    since = ""
    sf = since_file(path)
    if path.exists() and sf.exists():             # without the file, start again from the List's whole history
        try:
            last = dt.datetime.strptime(sf.read_text(encoding="utf-8").strip(), ISO_FMT)
            since = (last - OVERLAP).strftime(ISO_FMT)
        except ValueError:
            since = ""
    seen = {r.get("key") for r in old}
    new = []
    for e in events(existing, since):
        if e["key"] in seen: continue
        seen.add(e["key"]); new.append(e)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not path.exists() or path.stat().st_size == 0
    if new or write_header:
        with open(path, "a", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
            if write_header: w.writeheader()
            w.writerows(new)
    sf.write_text(now + "\n", encoding="utf-8")    # only after the rows are saved: a failed run reads them again
    return new


def record(lst, path=EVENTS, log=print):
    """The board step's call: read the List and save its new events. A problem here never stops the board."""
    try:
        now = _now()
        new = collect(lst.read(), path, now)
        log(f"Job board: {len(new)} new done ticks and notes saved for the master's Timeline")
        return new
    except Exception as e:                        # noqa: BLE001 - the board matters more than its history
        log(f"Job board: done ticks and notes not saved this run ({str(e)[:200]}); they are read again tomorrow")
        return []


# ---------------------------------------------------------------- the master build (finalise_register.py)
def timeline_rows(path=EVENTS):
    """The events file as rows in output/job_timeline.csv's shape, event "board"."""
    out = []
    for r in _read(path):
        job = (r.get("job_ref") or "").strip()
        if not job or not r.get("date"): continue
        m = WHO.match(r.get("event") or "")
        out.append({"job_ref": job, "date": r["date"], "event": "board", "stage_marked": "",
                    "detail": r.get("event") or "", "who / party": m.group(1) if m else ""})
    return out


def _order(t):
    """Same order as daily_scan.py writes job_timeline.csv: job ref by number, then date."""
    j = t.get("job_ref") or ""
    m = re.fullmatch(r"C(\d+)-(\d+)", j)
    return ((int(m.group(1)), int(m.group(2))) if m else (9999, 0), t.get("date") or "")


def merge(tl, path=EVENTS):
    """The scan's timeline plus the board's events, in Timeline order (the scan's own rows keep their order)."""
    return sorted(list(tl) + timeline_rows(path), key=_order)

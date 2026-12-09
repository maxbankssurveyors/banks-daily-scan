"""
registrar.py - the only way an agent changes the master spreadsheet.

Agents never open the master. They post a "master.change" event:
    Event(type="master.change", agent="planning", job_ref="C16-4",
          data={"tab": "Jobs", "key": "C16-4", "column": "Planning pack", "value": "Drafted 3 Dec", "reason": "..."})

The Registrar (part of the daily run, so there is still one writer and one upload with its version check)
applies them to the workbook in the order they were posted. A change is applied only if
config/protected_columns.csv gives that column to that agent (owner "agent:<name>"), so an agent can never
overwrite a human column, a Claude column or another agent's column. Several changes to the same cell: the
newest wins, and the older ones are marked skipped.
"""
import csv, re
from pathlib import Path
from .events import work_on  # noqa: F401  (re-exported for agents that only need the board helpers)
from .agents import allowed

CFG = Path(__file__).resolve().parent.parent / "config"
KEYS = {"Jobs": "Job ref", "Clients": "Client ref"}     # the column that identifies a row on each tab
JOBREF = re.compile(r"\bC\s?(\d{1,3})\s?-\s?(\d{1,3})\b", re.I)

def owners(cfg_dir=CFG):
    """-> {(tab, column): owner} from protected_columns.csv."""
    with open(Path(cfg_dir) / "protected_columns.csv", encoding="utf-8") as f:
        return {(r["tab"], r["column"]): r["owner"] for r in csv.DictReader(f)}

def norm_key(tab, v):
    v = str(v or "").strip()
    if tab == "Jobs":
        m = JOBREF.search(v)
        return f"C{int(m.group(1))}-{int(m.group(2))}" if m else v
    return v.lower()

def check_change(ev, own, settings=None, cfg_dir=CFG):
    """-> None if the change may be applied, else the reason it may not."""
    d = ev.data or {}
    for k in ("tab", "key", "column"):
        if not d.get(k): return f"missing {k}"
    if "value" not in d: return "missing value"
    if d["tab"] not in KEYS: return f"agents may only change the {' and '.join(KEYS)} tabs"
    owner = own.get((d["tab"], d["column"]))
    if owner is None: return f"column '{d['column']}' on {d['tab']} is not given to any agent in protected_columns.csv"
    if owner != f"agent:{ev.agent}": return f"column '{d['column']}' on {d['tab']} belongs to {owner}, not agent:{ev.agent}"
    if not allowed(ev.agent, "save", settings, cfg_dir): return f"agent {ev.agent} is not allowed to save changes in its current mode"
    return None

def _locate(ws, tab):
    head = [str(c.value).strip() if c.value is not None else "" for c in ws[1]]
    rows = {}
    if KEYS[tab] in head:
        kc = head.index(KEYS[tab]) + 1
        for r in range(2, ws.max_row + 1):
            v = ws.cell(r, kc).value
            if v not in (None, ""): rows.setdefault(norm_key(tab, v), r)
    return head, rows

def apply(board, wb, settings=None, cfg_dir=CFG, by="data", log=print):
    """Apply every new master.change event to the open workbook (not saved here: the daily run saves and
    uploads it with its version check). Returns {'applied': n, 'rejected': n, 'skipped': n}."""
    own = owners(cfg_dir)
    events = board.find(type="master.change", status="new")   # in posting order
    reasons = {ev.id: check_change(ev, own, settings, cfg_dir) for ev in events}
    latest = {}
    for ev in events:   # oldest first, so the newest permitted change to a cell is the one kept
        if reasons[ev.id]: continue   # a refused change never knocks out a permitted one
        d = ev.data or {}
        latest[(d.get("tab"), norm_key(d.get("tab"), d.get("key")), d.get("column"))] = ev.id
    sheets, counts = {}, {"applied": 0, "rejected": 0, "skipped": 0}
    for ev in events:
        if not board.claim(ev, by): continue
        d = ev.data or {}
        cell = (d.get("tab"), norm_key(d.get("tab"), d.get("key")), d.get("column"))
        why = reasons[ev.id]
        if not why and latest.get(cell) != ev.id:
            board.finish(ev, "skipped", "superseded by a newer change to the same cell"); counts["skipped"] += 1; continue
        if not why:
            if d["tab"] not in wb.sheetnames: why = f"tab {d['tab']} is not in the master"
            else:
                head, rows = sheets.setdefault(d["tab"], _locate(wb[d["tab"]], d["tab"]))
                if d["column"] not in head: why = f"column '{d['column']}' is not on the {d['tab']} tab"
                elif cell[1] not in rows: why = f"{KEYS[d['tab']]} {d['key']} is not on the {d['tab']} tab"
                else:
                    wb[d["tab"]].cell(rows[cell[1]], head.index(d["column"]) + 1).value = d["value"]
                    board.finish(ev, "done", f"{d['tab']} {d['key']} '{d['column']}' set"); counts["applied"] += 1
                    continue
        board.finish(ev, "failed", why); counts["rejected"] += 1
        log(f"  registrar: rejected change from {ev.agent} ({d.get('tab')} {d.get('key')} '{d.get('column')}'): {why}")
    return counts

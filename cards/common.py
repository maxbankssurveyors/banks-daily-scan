"""Shared paths, settings and small helpers for the job cards. No network here."""
import csv, json, re, datetime as dt
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent          # the emailsync folder
OUT = HERE / "output"; CFG = HERE / "config"; CARDS = HERE / "cards"
WORK = OUT / "cards"; WORK.mkdir(parents=True, exist_ok=True)
JOBREF = re.compile(r"\bC\s?(\d{1,3})\s?-\s?(\d{1,3})\b", re.I)
# name of the file in the job folder; daily_scan ignores these. "00 " keeps it at the top of the folder, which
# SharePoint sorts by name (Maxwell, 10 Dec 2026)
CARD_FILE = "00 {ref} Context File.pdf"
# its earlier names ("00 Job card - C12-3.pdf" before 9 Dec 2026, "C12-3 Context File.pdf" 9-10 Dec 2026): each is
# moved to the recycle bin once the file under the current name is saved, and only if this app created it
OLD_CARD_FILES = ("00 Job card - {ref}.pdf", "{ref} Context File.pdf")
OLD_CARD_FILE = OLD_CARD_FILES[0]
CARD_FILE_RE = re.compile(r"^(00 Job card - |(00 )?C\d{1,3}-\d{1,3} Context File)", re.I)

def settings():
    cfg = {}
    for line in (HERE / "settings.env").read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1); cfg[k.strip()] = v.strip()
    p = CFG / "settings.csv"   # yellow Settings tab (setting,value)
    if p.exists():
        for r in csv.DictReader(open(p, encoding="utf-8")):
            if r.get("setting"): cfg.setdefault(r["setting"].strip(), (r.get("value") or "").strip())
    return cfg

def rows(name):
    p = OUT / name
    return list(csv.DictReader(open(p, encoding="utf-8"))) if p.exists() else []

def norm_ref(s):
    m = JOBREF.search(s or "")
    return f"C{int(m.group(1))}-{int(m.group(2))}" if m else ""

def d(s):
    """Any date-ish value -> date or None."""
    if s is None or s == "": return None
    if isinstance(s, dt.datetime): return s.date()
    if isinstance(s, dt.date): return s
    s = str(s).strip()[:10]
    try: return dt.date.fromisoformat(s)
    except ValueError: return None

def uk(x):
    x = d(x)
    return f"{x.day} {x:%b %Y}" if x else ""

def money(v):
    try: v = float(str(v).replace("£", "").replace(",", ""))
    except (TypeError, ValueError): return ""
    return f"£{v:,.0f}" if v == int(v) else f"£{v:,.2f}"

def mailbox_chip(mb):
    """luke@... -> LUKE, jessica@... -> JESS, calls -> CALL (a recorded phone call, calls.py), others -> first part
    of the address in capitals."""
    mb = (mb or "").lower().split("@")[0]
    return {"luke": "LUKE", "jessica": "JESS", "calls": "CALL"}.get(mb, mb.upper()[:6] or "EMAIL")

def read_sheet(wb, name):
    """-> (headers, list of dict rows) from an openpyxl workbook tab, or ([], [])."""
    if wb is None or name not in wb.sheetnames: return [], []
    it = wb[name].iter_rows(values_only=True)
    h = [str(c) if c is not None else "" for c in next(it, ())]
    out = []
    for r in it:
        if r and any(v not in (None, "") for v in r): out.append({h[i]: r[i] for i in range(min(len(h), len(r))) if h[i]})
    return h, out

def save_json(p, obj): Path(p).write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
def load_json(p, default=None):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default

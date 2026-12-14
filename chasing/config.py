"""
Chase settings and the yellow config tables the chaser uses.

The config folder is replaced every run (first by the saved state, then by the live register's yellow tabs), so a
CSV shipped in the repo never reaches the cloud run. ensure_config() therefore adds anything the chaser needs that
is missing (new tabs, new columns, new rows, new settings) from the defaults below, and never changes a value
someone has already set on the register.
"""
import csv
from pathlib import Path

# role -> (days, auto_chase, max_chases). Roles are matched in full first ("council (Fylde)"), then by the part
# before " (" ("council"), then "default". Clients are never chased automatically (Maxwell, 3 Dec 2026).
CADENCE = [
    ("client", 7, "no", 0), ("client?", 7, "no", 0),
    ("council", 14, "yes", 3), ("RPA", 28, "yes", 3), ("RPW", 28, "yes", 3),
    ("solicitor", 10, "yes", 3), ("agent/surveyor", 10, "yes", 3),
    ("electricity", 14, "yes", 3), ("gas", 14, "yes", 3), ("water", 14, "yes", 3),
    ("telecoms", 14, "yes", 3), ("transmission", 14, "yes", 3),
    ("default", 14, "yes", 3),   # every other third party (ecologist, developer, tenant...) is chased too (Maxwell, 14 Dec 2026)
]

SETTINGS = [
    ("auto_chase", "dry-run"),          # off | dry-run | on. "off" stops all chasing on the next run.
    ("chase_daily_cap", "25"),          # most chase emails in one run, across all mailboxes
    ("chase_per_recipient_per_day", "3"),
    ("chase_send_hour", "9"),           # chases sent before this hour (GMT) wait in the Outbox until then
    ("chase_lookback_days", "120"),     # an unanswered email older than this is not chased
]

# Plain text. {greeting} is "Dear Sam," or "Hello,". The sender's signature (Chase senders tab) is added below.
WORDING = [
    ("default", "1", "{greeting}\n\nI am following up my email of {date_sent} below. Could you let me know where this stands, "
                     "or when we can expect to hear from you?\n\nMany thanks,"),
    ("default", "2", "{greeting}\n\nI have not yet had a reply to my email of {date_sent} below. Could you let me know when you "
                     "will be able to respond? A short update would be very helpful, as our client is waiting on this.\n\nKind regards,"),
    ("default", "3", "{greeting}\n\nI am sorry to chase again about my email of {date_sent} below. If I have not heard from you "
                     "by {phone_by}, I will give you a call to discuss.\n\nKind regards,"),
    ("council", "1", "{greeting}\n\nI am following up my email of {date_sent} below. Could you let me know the current position, "
                     "or when we can expect a response?\n\nMany thanks,"),
]

SENDERS = [
    ("luke@banks-surveyors.co.uk", "Luke Banks\nBanks Chartered Surveyors"),
    ("jessica@banks-surveyors.co.uk", "Jessica Boulton\nBanks Chartered Surveyors"),
    ("josh@banks-surveyors.co.uk", "Josh\nBanks Chartered Surveyors"),
    ("maxwell@banks-surveyors.co.uk", "Maxwell Lloyd Stafford\nBanks Chartered Surveyors"),
]

DO_NOT_CHASE = [("example: someone@firm.co.uk, @firm.co.uk or C12-3", "why")]

PROTECTED = [("Jobs", "Pause chasing", "human")]


def _read(p):
    p = Path(p)
    if not p.exists(): return [], []
    with open(p, encoding="utf-8", newline="") as f:
        r = csv.reader(f); rows = [x for x in r]
    if not rows: return [], []
    return rows[0], rows[1:]

def _write(p, header, rows):
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)

def ensure_config(cfg_dir):
    """Add what the chaser needs to the config CSVs without touching values already set. -> list of what was added."""
    cfg_dir = Path(cfg_dir); added = []
    # Chase cadence: keep role/days as they are (the scan reads them); add the two chaser columns and missing roles
    h, rows = _read(cfg_dir / "chase_cadence.csv")
    if not h: h = ["role", "days"]
    h = [c.strip() for c in h]
    for col in ("auto_chase", "max_chases"):
        if col not in h: h.append(col); added.append(f"Chase cadence column {col}")
    rows = [r + [""] * (len(h) - len(r)) for r in rows]
    have = {r[h.index("role")].strip(): r for r in rows if r and r[0].strip()}
    for role, days, auto, mx in CADENCE:
        r = have.get(role)
        if r is None:
            r = [""] * len(h); r[h.index("role")] = role; r[h.index("days")] = str(days); rows.append(r); added.append(f"Chase cadence role {role}")
        if not r[h.index("auto_chase")].strip(): r[h.index("auto_chase")] = auto
        if not r[h.index("max_chases")].strip(): r[h.index("max_chases")] = str(mx)
    _write(cfg_dir / "chase_cadence.csv", h, rows)
    # Settings
    h, rows = _read(cfg_dir / "settings.csv")
    if not h: h = ["setting", "value"]
    keys = {r[0].strip() for r in rows if r}
    for k, v in SETTINGS:
        if k not in keys: rows.append([k, v]); added.append(f"setting {k}={v}")
    _write(cfg_dir / "settings.csv", h, rows)
    # New tabs: only created when missing
    for name, header, default in (("chase_wording", ["role", "chase_no", "text"], WORDING),
                                  ("chase_senders", ["mailbox", "signature"], SENDERS),
                                  ("do_not_chase", ["entry", "why"], DO_NOT_CHASE)):
        if not (cfg_dir / f"{name}.csv").exists():
            _write(cfg_dir / f"{name}.csv", header, [list(x) for x in default]); added.append(f"tab {name}")
    # Protected columns: the Pause chasing column must survive every run
    h, rows = _read(cfg_dir / "protected_columns.csv")
    if h:
        have = {(r[0], r[1]) for r in rows if len(r) >= 2}
        for t, c, o in PROTECTED:
            if (t, c) not in have: rows.append([t, c, o]); added.append(f"protected column {t}/{c}")
        _write(cfg_dir / "protected_columns.csv", h, rows)
    return added

def dict_rows(cfg_dir, name):
    p = Path(cfg_dir) / f"{name}.csv"
    if not p.exists(): return []
    with open(p, encoding="utf-8", newline="") as f:
        return [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]

def settings(cfg_dir):
    s = dict(SETTINGS)
    for r in dict_rows(cfg_dir, "settings"):
        if r.get("setting") and r.get("value", "") != "": s[r["setting"]] = r["value"]
    return s

def cadence(cfg_dir):
    """-> {role: (days, auto: bool, max_chases)} with the defaults filling any gap."""
    out = {role: (d, a == "yes", m) for role, d, a, m in CADENCE}
    for r in dict_rows(cfg_dir, "chase_cadence"):
        role = r.get("role")
        if not role: continue
        d0, a0, m0 = out.get(role, out["default"])
        try: d = int(float(r.get("days") or d0))
        except ValueError: d = d0
        a = (r.get("auto_chase") or ("yes" if a0 else "no")).lower().startswith("y")
        try: m = int(float(r.get("max_chases") or m0))
        except ValueError: m = m0
        out[role] = (d, a, m)
    return out

def role_rule(cad, role):
    role = (role or "").strip()
    return cad.get(role) or cad.get(role.split(" (")[0]) or cad["default"]

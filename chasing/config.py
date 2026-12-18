"""
Chase settings and the yellow config tables the chaser uses.

The config folder is replaced every run (first by the saved state, then by the live register's yellow tabs), so a
CSV shipped in the repo never reaches the cloud run. ensure_config() therefore adds anything the chaser needs that
is missing (new tabs, new columns, new rows, new settings) from the defaults below, and never changes a value
someone has already set on the register.
"""
import csv, datetime as dt
from pathlib import Path

# The one start date for live chasing. Nothing is sent before it, whatever auto_chase says (dry run until then).
# The Settings tab can move it (chase_start_date); start_date() is the only place it is read.
CHASE_START = "2027-01-01"
LAUNCH_WORKING_DAYS = 10   # the first 10 working days from CHASE_START send at most chase_daily_cap a run
# Unsigned terms of business: the one client chase (Maxwell, 18 Dec 2026). Only the signer whose turn it is, fixed
# wording, every chase_terms_days working days, and never once the terms are signed, declined or withdrawn.
TERMS_ROLE = "client (terms)"
TERMS_FEED = "banksign_agreements.json"   # in the output folder: GET /api/agreements?status=all's answer (see README)

# role -> (days, auto_chase, max_chases). Roles are matched in full first ("council (Fylde)"), then by the part
# before " (" ("council"), then "default". Clients are never chased automatically (Maxwell, 3 Dec 2026), except unsigned
# terms of business (TERMS_ROLE, Maxwell 18 Dec 2026), which candidates.find_terms() handles on its own.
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
    ("chase_daily_cap", "5"),           # most chase emails sent in one run during the first 10 working days from the start date
    ("chase_daily_cap_after", "0"),     # most chase emails sent in one run after that; 0 = no limit (also used by the dry run)
    ("chase_per_recipient_per_day", "3"),
    ("chase_send_hour", "9"),           # chases sent before this hour (GMT) wait in the Outbox until then
    ("chase_lookback_days", "120"),     # an unanswered email older than this is not chased
    ("chase_start_date", CHASE_START),  # nothing is sent before this date, whatever auto_chase says (dry run until then)
    ("chase_terms", "off"),             # on: also chase unsigned terms of business (BanksSign), to the pending signer only
    ("chase_terms_days", "2"),          # working days between terms chases
]
OLD_DAILY_CAP = "25"   # the shipped chase_daily_cap before the launch cap; a register still on it moves to the launch cap

# Plain text, in each sender's own voice (from their Sent Items, 14 Dec 2026). Rows: (mailbox, role, chase_no, text).
# A blank mailbox is the wording for any other mailbox. {greeting} is the sender's greeting (Chase senders tab).
# {topic} is the subject without RE:/FW: or the job reference. Our own questions, quoted word for word from the email
# being chased, go after the paragraph with {date_sent}, or where {ask} is put.
# {date_sent} and {phone_by} read like "18th November" and "Monday 21st December". No sign-off here: the sender's own
# ("Kind Regards") comes with their signature.
LUKE, JESS, JOSH, MAX = "luke@banks-surveyors.co.uk", "jessica@banks-surveyors.co.uk", "josh@banks-surveyors.co.uk", "maxwell@banks-surveyors.co.uk"
WORDING = [
    (LUKE, "default", "1", "{greeting}\n\nI hope you are keeping well.\n\nI just wanted to follow up on my email of {date_sent} regarding {topic}. "
                           "When you have a moment, could you please let me know where things stand?\n\n"
                           "If you require anything further from me in the meantime, then please do not hesitate to get in touch."),
    (LUKE, "default", "2", "{greeting}\n\nI hope you are keeping well.\n\nApologies for chasing, but I wanted to follow up again on my email of " "{date_sent} regarding {topic}, as our client is keen to move things forward. I would be grateful if you could let me know "
                           "when you expect to be able to respond.\n\nThank you in advance for your help."),
    (LUKE, "default", "3", "{greeting}\n\nI hope you are keeping well.\n\nI am sorry to chase again on my email of {date_sent} regarding {topic}. "
                           "I appreciate you will be busy, but if I have not heard from you by {phone_by}, I will give you a call so that "
                           "we can discuss it.\n\nThank you for your help."),
    (JESS, "default", "1", "{greeting}\n\nI hope you are well.\n\nI am just following up on my email of {date_sent} regarding {topic}. If you could "
                           "kindly let me know where this is up to at your earliest convenience, that would be much appreciated."),
    (JESS, "default", "2", "{greeting}\n\nApologies for chasing again, but I wanted to follow up on my email of {date_sent} regarding {topic}, as our "
                           "client is waiting to hear back. If you could kindly let me know when we can expect a response, that would be "
                           "really helpful.\n\nThank you in advance."),
    (JESS, "default", "3", "{greeting}\n\nI am sorry to chase again about my email of {date_sent} regarding {topic}. If I have not heard back by "
                           "{phone_by}, I will give you a call to discuss.\n\nThank you for your help."),
    (JOSH, "default", "1", "{greeting}\n\nI hope you're well. Just following up on my email of {date_sent} regarding {topic}. Could you let me know "
                           "where this is up to when you get a chance?\n\nThanks very much."),
    (JOSH, "default", "2", "{greeting}\n\nSorry to chase, but I wanted to follow up again on my email of {date_sent} regarding {topic}, as our client "
                           "is keen to keep things moving. I'd be grateful if you could let me know when you'll be able to come back to me."
                           "\n\nThanks for your help."),
    (JOSH, "default", "3", "{greeting}\n\nSorry to chase again on my email of {date_sent} regarding {topic}. If I haven't heard from you by {phone_by}, "
                           "I'll give you a ring so we can talk it through.\n\nThanks again."),
    (MAX, "default", "1", "{greeting}\n\nI hope you are well. I am just following up on my email of {date_sent} regarding {topic}. When you have a "
                          "moment, could you please let me know where this stands?\n\nThank you very much."),
    (MAX, "default", "2", "{greeting}\n\nApologies for chasing, but I wanted to follow up again on my email of {date_sent} regarding {topic}, as our "
                          "client is waiting on this. I would be grateful if you could let me know when you expect to be able to reply."
                          "\n\nThank you for your help."),
    (MAX, "default", "3", "{greeting}\n\nI am sorry to chase again about my email of {date_sent} regarding {topic}. If I have not heard from you by "
                          "{phone_by}, I will give you a call to discuss.\n\nMany thanks."),
    ("", "default", "1", "{greeting}\n\nI hope you are well. I am just following up on my email of {date_sent} regarding {topic}. When you have a "
                         "moment, could you please let me know where this stands?\n\nThank you very much."),
    ("", "default", "2", "{greeting}\n\nApologies for chasing, but I wanted to follow up again on my email of {date_sent} regarding {topic}, as our "
                         "client is waiting on this. I would be grateful if you could let me know when you expect to be able to reply."
                         "\n\nThank you for your help."),
    ("", "default", "3", "{greeting}\n\nI am sorry to chase again about my email of {date_sent} regarding {topic}. If I have not heard from you by "
                         "{phone_by}, I will give you a call to discuss.\n\nMany thanks."),
]
# Unsigned terms of business: fixed wording for any sender. A Chase wording row with role "terms" (this sender's, then a
# blank mailbox) wins; {title} is what was sent for signing, {date_sent} when the signing email went, {link} the signer's
# own signing link. It is a reply in the BanksSign "Please sign" thread, so the original email is quoted below it.
TERMS_WORDING = ("{greeting}\n\nI hope you are well. I am just following up on the {title} I sent you on {date_sent} for signing. "
                 "When you have a moment, could you please read and sign it online using your personal link below?\n\n{link}\n\n"
                 "If anything needs changing, or you have any questions, please just reply to this email.")
WORDING.append(("", "terms", "1", TERMS_WORDING))
WORDING_COLS = ["mailbox", "role", "chase_no", "text"]
# Said instead of the quote when our email asked nothing (e.g. evidence sent with "Please find attached"). On the Chase
# wording tab, a row with chase_no "ask" for a role does the same and wins over these.
ROLE_ASKS = {
    "RPA": "Could you please confirm you have received the evidence and let me know where the claim is up to?",
    "RPW": "Could you please confirm you have received the evidence and let me know where the claim is up to?",
}

# Each person's email as they send it by hand (read from their Sent Items, 14 Dec 2026): font, size, sign-off, a line
# above the name or not, and the signature lines (the first is the name, in bold). The website link and the firm's
# logo (chasing/banks-logo.png, the one in every signature) are added below the signature.
SENDER_COLS = ["mailbox", "greeting", "greeting_no_name", "ask_intro", "font", "font_size", "sign_off", "line", "signature"]
SENDERS = [
    dict(mailbox="luke@banks-surveyors.co.uk", ask_intro="For reference, my email said:", greeting="Good Morning {first_name}", greeting_no_name="Good Morning",
         font="Calibri", font_size="12", sign_off="Kind Regards", line="yes",
         signature="Luke Banks BSc (Hons) MRICS FAAV\nChartered Surveyor – Registered Valuer\n\nMobile – 07857877925"),
    dict(mailbox="jessica@banks-surveyors.co.uk", ask_intro="For reference, my email said:", greeting="Dear {first_name}", greeting_no_name="Dear Sir/Madam",
         font="Calibri Light", font_size="12", sign_off="Kind Regards", line="no",
         signature="Jessica Boulton\nAdministration Assistant\n\nTelephone: 01772610777"),
    dict(mailbox="josh@banks-surveyors.co.uk", ask_intro="Just for reference, my email said:", greeting="Hi {first_name},", greeting_no_name="Dear Sir/Madam,",
         font="Calibri", font_size="12", sign_off="Kind regards,", line="no",
         signature="Josh Forrest\nLand Agent"),
    dict(mailbox="maxwell@banks-surveyors.co.uk", ask_intro="For reference, my email said:", greeting="Hi {first_name},", greeting_no_name="Good morning,",
         font="Aptos", font_size="11", sign_off="Kind Regards", line="yes",
         signature="Maxwell Lloyd-Stafford\nAdministrative Assistant"),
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
    if "chase_daily_cap_after" not in keys:   # a register from before the launch cap: the old shipped 25 becomes the launch cap
        for r in rows:
            if len(r) > 1 and r[0].strip() == "chase_daily_cap" and r[1].strip() == OLD_DAILY_CAP:
                r[1] = dict(SETTINGS)["chase_daily_cap"]; added.append(f"setting chase_daily_cap {OLD_DAILY_CAP} -> {r[1]} (launch cap)")
    for k, v in SETTINGS:
        if k not in keys: rows.append([k, v]); added.append(f"setting {k}={v}")
    _write(cfg_dir / "settings.csv", h, rows)
    # New tabs: only created when missing
    for name, header, default in (("chase_wording", WORDING_COLS, WORDING),
                                  ("chase_senders", SENDER_COLS, [[d[c] for c in SENDER_COLS] for d in SENDERS]),
                                  ("do_not_chase", ["entry", "why"], DO_NOT_CHASE)):
        if not (cfg_dir / f"{name}.csv").exists():
            _write(cfg_dir / f"{name}.csv", header, [list(x) for x in default]); added.append(f"tab {name}")
    # Chase senders made before fonts were added: add the new columns, filled for each known mailbox
    h, rows = _read(cfg_dir / "chase_senders.csv")
    h = [c.strip() for c in h]
    if h and any(c not in h for c in SENDER_COLS):
        known = {d["mailbox"]: d for d in SENDERS}
        for c in SENDER_COLS:
            if c in h: continue
            h.append(c); added.append(f"Chase senders column {c}")
            for r in rows:
                r += [""] * (len(h) - 1 - len(r))
                r.append(known.get((r[0] if r else "").strip().lower(), {}).get(c, ""))
        _write(cfg_dir / "chase_senders.csv", h, rows)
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

def start_date(s):
    """The date live chasing starts: the Settings tab's chase_start_date, else CHASE_START."""
    try: return dt.date.fromisoformat(str(s.get("chase_start_date") or CHASE_START).strip()[:10])
    except ValueError: return dt.date.fromisoformat(CHASE_START)

def _int(v, default):
    try: return int(float(str(v).strip()))
    except (TypeError, ValueError): return default

def in_launch(s, today, holidays=()):
    """True during the first LAUNCH_WORKING_DAYS working days from the start date (the start date counts if it is one)."""
    start = start_date(s)
    if today < start: return False
    n, d = 0, start
    while d <= today:
        if d.weekday() < 5 and d not in holidays: n += 1
        d += dt.timedelta(days=1)
    return n <= LAUNCH_WORKING_DAYS

def run_cap(s, today, holidays=(), live=False):
    """Most chases in this run: chase_daily_cap when sending live in the launch window, otherwise chase_daily_cap_after.
    0 = no limit. A dry run is never held by the launch cap."""
    if live and in_launch(s, today, holidays): return max(_int(s.get("chase_daily_cap"), 5), 0)
    return max(_int(s.get("chase_daily_cap_after"), 0), 0)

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

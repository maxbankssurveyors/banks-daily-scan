"""calls.py - recorded phone calls as evidence (no network here; daily_scan.py reads the files, read only).

The call notes live in SharePoint, "Banks Chartered surveyors/Call Transcripts/<year>/<year-month>/", one Markdown
file per call, named "2026-12-04 0928 - Jessica - 01632 960555.md". Each has a table (Date, Time, Length,
Other party, Line, Direction, Recording file) and, once reviewed, a Summary, Action items and Key details, then the
transcript.

Each call becomes one entry in the mail store (messages.jsonl), so it is linked to a job by the same rules as an
email (job ref, planning or claim ref, the caller's number, property name, postcode) and reaches the timeline,
evidence packs and job cards like an email does:
- id "call:<SharePoint item id>", mailbox "calls" (cards show it as CALL), folder "Calls"
- the other party is "tel:<digits>" (07700900461), so a client's phone number works like a client's email address
- our side is the staff member's address (the "Line"), so calls in and out set whose court and chase dates
- the text is the Summary, Action items and Key details only (written for people); the raw transcript is used only
  when a call has no summary yet, and then only its first part
Card numbers, expiry dates and security codes said on a call are removed before anything is stored.
"""
import re
import datetime as dt

CALL_PREFIX = "call:"
MAILBOX = "calls"
TEL = "tel:"
TEXT_MAX = 4000          # characters of a call kept in the store (summary + actions + details)
RAW_MAX = 3500           # characters of transcript kept when a call has no summary yet
NAME_RX = re.compile(r"^(\d{4}-\d{2}-\d{2}) (\d{2})(\d{2}) - (.+?)(?: - (.+?))?\.md$", re.I)


def norm_phone(s):
    """'07700 900461', '+44 7700 900461', '(01632) 960555' -> '07700900461'; anything else -> ''."""
    d = re.sub(r"\D", "", str(s or ""))
    if d.startswith("44") and len(d) in (12, 13): d = "0" + d[2:]
    if d.startswith("0044"): d = "0" + d[4:]
    return d if d.startswith("0") and len(d) in (10, 11) else ""


def tel(phone):
    p = norm_phone(phone)
    return TEL + p if p else ""


# a card number said aloud: 12 to 19 digits, in groups or one run (a UK phone number has 10 or 11)
CARD_RX = re.compile(r"(?<!\d)(?:\d[ \-.,]?){11,18}\d(?!\d)")
SECRET_WORDS = re.compile(r"\b(expir\w*|valid (?:from|to|until)|security|cvv|cv2|cvc|three digits?|"
                          r"last three|long number|card|sort code|account number|pin)\b", re.I)


SECRET_AFTER = 6   # lines after a card question that may hold the answer ("Expiry?" ... "0431" ... "185")


def redact(text):
    """Remove payment card details said on a call: long digit runs anywhere; and every number on a line that talks
    about cards, expiry dates, security codes, account or sort-code numbers, and on the next few lines (the answer
    usually comes on the other speaker's line)."""
    out, left = [], 0
    for line in (text or "").splitlines():
        hit = bool(CARD_RX.search(line)) or bool(SECRET_WORDS.search(line))
        line = CARD_RX.sub("[card number removed]", line)
        if hit or left > 0:
            line = re.sub(r"(\*\*\[\d\d:\d\d\])|\d[\d \-/.,]*\d|\d", lambda m: m.group(1) or "[removed]", line)   # keep the [mm:ss] stamp
        left = SECRET_AFTER if hit else left - 1
        out.append(line)
    return "\n".join(out)


def _section(text, title):
    m = re.search(r"^##\s+" + re.escape(title) + r"[^\n]*\n(.*?)(?=^##\s|\n---\s*\n|\Z)", text, re.S | re.M | re.I)
    return m.group(1).strip() if m else ""


def _field(text, name):
    m = re.search(r"^\|\s*" + re.escape(name) + r"\s*\|\s*(.*?)\s*\|\s*$", text, re.M | re.I)
    return m.group(1).strip() if m else ""


def parse(name, text):
    """One call file -> dict, or None for a file that is not a call (the daily index)."""
    m = NAME_RX.match(name or "")
    if not m or "daily index" in name.lower(): return None
    day, hh, mm, staff, number = m.groups()
    rec = _field(text, "Recording file")
    direction = _field(text, "Direction").lower()
    if not direction:   # from_202_to_01632960555_... = we rang out; from_07700..._to_202 = they rang in
        direction = "outbound" if re.match(r"from_\d{2,4}_to_", rec) else "inbound" if re.match(r"from_[^_]+_to_\d{2,4}_", rec) else ""
    other = _field(text, "Other party")
    phone = norm_phone(other) or norm_phone(number or "")
    line = _field(text, "Line")
    if not staff or staff.lower().startswith("unknown"): staff = line.split()[0] if line and line.lower() != "not shown" else ""
    return dict(date=day, time=f"{hh}:{mm}", staff=(staff or "").strip(), line=line, phone=phone, direction=direction,
                length=_field(text, "Length"), summary=_section(text, "Summary"), actions=_section(text, "Action items"),
                details=_section(text, "Key details"), transcript=_section(text, "Transcript"),
                reviewed=bool(_field(text, "Reviewed by Claude")))


def body_of(c):
    """The text a call adds to the evidence: summary, action items, key details; else the start of the transcript."""
    parts = []
    if c["summary"]: parts.append(c["summary"])
    if c["actions"]: parts.append("Action items:\n" + c["actions"])
    if c["details"]: parts.append("Key details:\n" + c["details"])
    if not parts and c["transcript"]:
        parts.append("Automatic transcript, not yet reviewed (names and numbers may be misheard):\n" + c["transcript"][:RAW_MAX])
    head = f"Phone call, {c['length'] or 'length not known'}, {c['direction'] or 'direction not known'}, {c['staff'] or 'staff not known'}."
    return redact(head + "\n" + "\n\n".join(parts))[:TEXT_MAX]


def to_message(item_id, name, text, own_domain, own_phones=None):
    """A call file -> a mail-store entry (see the module notes), or None when it is not a call."""
    c = parse(name, text)
    if not c: return None
    own_phones = own_phones or {}
    staff_addr = f"{c['staff'].split()[0].lower()}@{own_domain}" if c["staff"] else f"office@{own_domain}"
    other = own_phones.get(c["phone"]) or (TEL + c["phone"] if c["phone"] else "")   # a call to Luke's mobile is internal
    when = f"{c['date']}T{c['time']}:00Z"
    out_call = c["direction"] == "outbound"
    first = (c["summary"].split(". ")[0] if c["summary"] else "") or "no summary yet"
    subj = f"Phone call {'to' if out_call else 'from'} {c['phone'] or 'an unknown number'}: {first}"
    return dict(id=CALL_PREFIX + item_id, internet_id="", conversation_id="", mailbox=MAILBOX, folder="Calls",
                sent=when, received=when, frm=(staff_addr if out_call else other), frm_name="",
                to=([other] if other else []) if out_call else [staff_addr], cc=[],
                subject=redact(subj)[:250], body=body_of(c), is_draft=False, is_read=True, has_attachments=False,
                attachments=[], importance="normal", categories=[], flag="", kind="call", call_file=name)


def phone_book(client_rows, contacts, own_phones=()):
    """-> {"tel:<digits>": client ref} from the register's Clients tab (Client ref, Phone) and the job contacts
    whose role is client. A number on two clients, or one of ours, belongs to none. Council and other third-party
    numbers are never used: one switchboard serves many jobs, so those calls are linked by what was said."""
    seen = {}
    def add(p, c):
        t = tel(p)
        if t and c and t[len(TEL):] not in own_phones: seen.setdefault(t, set()).add(c)
    for r in client_rows:
        for p in re.split(r"[;,/]|\bor\b|\band\b", str(r.get("Phone") or "")): add(p, str(r.get("Client ref") or "").strip())
    for r in contacts:
        if (r.get("role") or "") == "client":
            for p in (r.get("phone") or "").split(";"): add(p, (r.get("job_ref") or "").split("-")[0])
    return {t: next(iter(cs)) for t, cs in seen.items() if len(cs) == 1}


def own_phone_map(setting, own_domain):
    """OWN_PHONES setting "07700900999=luke;07700900998=jessica" -> {"07700900999": "luke@<own domain>"}."""
    out = {}
    for part in (setting or "").split(";"):
        if "=" in part:
            p, who = part.split("=", 1)
            if norm_phone(p) and who.strip(): out[norm_phone(p)] = f"{who.strip().lower()}@{own_domain}"
    return out

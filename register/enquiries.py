"""enquiries.py - new leads in the mail and calls the morning scan already holds (docs/agents/02-enquiries.md).

Rules first (candidates), then Claude for the rest (ask), headless with no tools and the prompt in
config/enquiry_prompt.md; its answer becomes a lead (to_lead). Then publish puts the leads on the Job board's List
and moves those we have answered to Replied (replied_at). The morning run calls scan (daily_scan.py) and then
publish_saved (register/tasks.py); both do nothing while the enquiries agent is off (current_mode). Only publish
reads or writes SharePoint; nothing here sends anything. Log lines hold no name, number, address or message: the workflow's run page is public.
"""
import csv
import datetime as dt
import hashlib
import json
import re
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import calls as CA
import calls_match as CM
import mail_layer as ML
from register.services import SERVICES
from shared import agents as AG
from shared import board_list as BL
from register.tasks import PEOPLE_NOISE

CFG = CM.HERE / "config"
PROMPT_FILE = CFG / "enquiry_prompt.md"
PER_RUN = 200                   # new messages read a run unless the ENQUIRIES_PER_RUN setting says otherwise
KEEP_ANSWERS, KEEP_SENT = 60, 90   # days: Claude's answers, and our sends kept for replied_at
# the step sits in the middle of the morning scan, so its time and its calls to Claude are limited
MINUTES = 6                     # for the whole step, unless the ENQUIRIES_MINUTES setting says otherwise
CALL_SECONDS = 120              # the longest one call may take
MAX_CALLS, MAX_SINGLES = 60, 16   # calls a run, and how many of them may ask about one message on its own again
CLOSING = 20                    # days old: a message never tried goes to the front of the queue
ASK_A_PERSON = 25               # days old: a message that has failed becomes a lead to check (never tried: its last day)
_clock = time.monotonic         # tests replace it
# enquiries these pass on arrive from automated addresses: kept, and Claude separates them from their marketing
PASSED_ON = {"portal": ("rightmove.co.uk", "rightmove.com", "onthemarket.com", "zoopla.co.uk"),
             "social": ("facebook.com", "facebookmail.com", "linkedin.com")}
SERVICE_NAMES = tuple(dict.fromkeys(name.replace(" (early)", "") for name, _ in SERVICES))
VERDICTS = ("lead", "not", "unsure")
SENT_TO_AI = ("id", "kind", "way", "date", "from_name", "from_email", "number", "direction", "subject", "text", "known_client")
FIELDS = ("name", "email", "phone", "postcode", "wants", "service", "source")
TEXT_SENT = 4000   # characters of a message sent to Claude
# our office numbers, public on the website (its src/_data/site.js): never a lead's
OFFICE_PHONES = ("01772610777", "01200422007")
LEAD, LEADS = "_lead|", "_leads"   # a lead's TaskId prefix and BoardDate on the "Job board" List
OPEN = ("to_reply", "replied")     # the groups a new contact can join
WRITTEN = ("website", "email", "portal", "social")   # ways in where the contact itself needs an answer
TRIES = 3   # goes at saving a lead that someone else is saving at the same moment
BLANKS = ("name", "email", "phone", "postcode", "wants", "service", "way", "source")   # filled by a later contact
MAX_RECORD = 60000   # the Task column holds up to 63,999 characters


def _way(addr):
    dom = addr.split("@")[-1]
    return next((w for w, doms in PASSED_ON.items() if any(dom == d or dom.endswith("." + d) for d in doms)), "email")


def _when(m):
    return m.get("sent") or m.get("received") or ""


def _last_sunday(year, month):
    """01:00 UTC on the last Sunday of March or October, when the UK changes its clocks."""
    end = dt.datetime(year, month, 31, 1, tzinfo=dt.timezone.utc)
    return end - dt.timedelta(days=(end.weekday() + 1) % 7)


def _sent(mid, m):
    """When a message was sent, in UTC. calls.py marks a call's time Z, but it is UK time: an hour ahead in summer.
    Worked out by rule, as not every PC has time zone data."""
    when = _when(m)
    at = _time(when) if mid.startswith(CA.CALL_PREFIX) else None
    if not at: return when
    earlier = at - dt.timedelta(hours=1)
    if _last_sunday(at.year, 3) <= earlier < _last_sunday(at.year, 10): at = earlier
    return at.strftime("%Y-%m-%dT%H:%M:%SZ")


def _candidate(mid, m, key, **extra):
    lead_id = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]
    subject, text = m.get("subject") or "", m.get("body") or ""
    said = hashlib.sha256(f"{subject}\n{text[:TEXT_SENT]}".encode("utf-8")).hexdigest()[:16]
    # cache_key changes when the text does (a call read before its summary was written is asked about again)
    return dict(id=mid, lead_id=lead_id, cache_key=f"{lead_id}:{said}", at=_sent(mid, m), date=_sent(mid, m)[:10],
                subject=subject, text=text) | extra


def candidates(store, links, call_ai, roles, client_emails, own, today, days=30):
    """The messages to ask Claude about, oldest first. links: {id: (job, client, rule, confidence)}; call_ai:
    {call id: calls_match result}. lead_id is the id its lead will have (the same for every mailbox's copy);
    keep Claude's answer under cache_key."""
    since = (today - dt.timedelta(days=days)).isoformat()
    first, copies, out = {}, {}, []   # conversation -> (time, internet id) of its first message; internet id -> ids
    for mid, m in store.items():
        if mid.startswith(CA.CALL_PREFIX) or m.get("is_draft"): continue
        key = m.get("internet_id") or mid
        copies.setdefault(key, []).append(mid)
        conv = m.get("conversation_id") or key
        first[conv] = min(first.get(conv, (_when(m), key)), (_when(m), key))

    for key, mids in copies.items():
        mids.sort(key=lambda i: (_when(store[i]), i))
        mid, m = mids[0], store[mids[0]]
        frm = (m.get("frm") or "").lower()
        if "@" not in frm or _when(m)[:10] < since: continue
        role, way = ML.role_of(frm, roles, client_emails, own), _way(frm)
        if role == "internal" or (way == "email" and PEOPLE_NOISE.search(frm)): continue
        # not new if any mailbox holds something earlier in the same conversation. Property websites and social media
        # send different people's enquiries under one subject, so each of theirs counts
        if way == "email" and any(first[store[i].get("conversation_id") or key][1] != key for i in mids): continue
        linked = [links.get(i) or ("", "", "", "") for i in mids]
        if way == "email" and role not in ("client", "client?", "other") and any(l[0] for l in linked): continue
        out.append(_candidate(mid, m, "mail|" + key, kind="email", way=way, from_name=m.get("frm_name") or "", from_email=frm,
                              number="", direction="in", known_client=next((l[1] for l in linked if l[1]), "")))

    for mid, m in store.items():
        # "#" marks the per-client copies of a call between staff
        if not mid.startswith(CA.CALL_PREFIX) or "#" in mid or _when(m)[:10] < since: continue
        ai = call_ai.get(mid) or {}
        if ai.get("party") in ("internal", "wrong_number") or (ai.get("party") == "third_party" and ai.get("confidence") == "high"): continue
        frm = m.get("frm") or ""
        ends = [frm] + list(m.get("to") or [])
        # staff on both sides (a withheld number leaves the caller empty, so is_internal would drop it too)
        if frm and len(ends) > 1 and all(a.endswith("@" + own) for a in ends): continue
        num = next((a[len(CA.TEL):] for a in ends if a.startswith(CA.TEL)), "")
        out.append(_candidate(mid, m, "call|" + mid, kind="call", way="phone", from_name="", from_email="", number=num,
                              direction="in" if frm.startswith(CA.TEL) or not frm else "out",
                              known_client=(links.get(mid) or ("", ""))[1] or ai.get("client_ref") or ""))
    return sorted(out, key=lambda c: (c["at"], c["id"]))


class _Limits:
    """What one run may spend on Claude. A call starts only with a whole call's time left, within MAX_CALLS and
    MAX_SINGLES, and not after two calls running were not reached. sent: the ids of the messages sent."""
    def __init__(self, minutes=MINUTES):
        self.end = _clock() + minutes * 60
        self.calls = self.singles = self.misses = 0
        self.answered, self.sent, self._lock = False, set(), threading.Lock()

    def take(self, batch, single=False):
        """single: one message that has failed before, asked on its own."""
        with self._lock:
            if (self.misses >= 2 or self.calls >= MAX_CALLS or (single and self.singles >= MAX_SINGLES)
                    or self.end - _clock() < CALL_SECONDS): return False
            self.calls += 1; self.singles += single
            self.sent.update(c["id"] for c in batch)
            return True

    def heard(self, reached):
        with self._lock:
            self.misses = 0 if reached else self.misses + 1
            self.answered = self.answered or reached


def _prompt():
    return PROMPT_FILE.read_text(encoding="utf-8").replace("{SERVICES}", "\n".join(SERVICE_NAMES))


def ask(batch, cfg, log, runner=None, limits=None, single=False):
    """batch: [candidate] -> {id: result}. The same contract as calls_match.ask: None when Claude was not reached, {}
    when the reply could not be read. A message with no readable verdict is left out, so it is asked again next run.
    When a batch's reply cannot be read, each of its messages is asked once more on its own, so that one message
    cannot hold up the rest. limits: the run's _Limits; a call they refuse is not made. single: batch is one message
    that has failed before."""
    prompt, limits = _prompt(), limits or _Limits()
    if runner is None:
        runner = CM.headless_runner(cfg, prompt, "enquiry_prompt.md", timeout=CALL_SECONDS)
        if not runner:
            log("  enquiries: skipped (Claude Code not found)"); return None
    if not limits.take(batch, single): return None
    got = _ask_once(batch, prompt, log, runner)
    limits.heard(got is not None)
    if got is not False: return got
    if len(batch) == 1: return {}   # already on its own
    out, missed = {}, False
    for c in batch:
        if not limits.take([c], single=True): break
        got = _ask_once([c], prompt, log, runner)
        limits.heard(got is not None)
        missed = missed or got is None
        out.update(got or {})
    return out or (None if missed else {})


def _ask_once(batch, prompt, log, runner):
    """One call to Claude -> {id: result}, None when it was not reached, False when the reply could not be read."""
    payload = [{k: c[k] for k in SENT_TO_AI} | {"text": c["text"][:TEXT_SENT]} for c in batch]
    try:
        reply = runner(prompt, "MESSAGES:\n" + json.dumps(payload, ensure_ascii=False))
    except Exception as e:   # the error's text could quote a message, so only its kind is logged
        log(f"  enquiries: AI not reached, tried again next run ({type(e).__name__})"); return None
    try:
        reply = re.sub(r"```(?:json)?", "", reply)
        arr, _ = json.JSONDecoder().raw_decode(reply[reply.index("["):])
        if not isinstance(arr, list) or not any(isinstance(a, dict) for a in arr): raise ValueError("no answers")
    except Exception as e:
        log(f"  enquiries: AI reply problem ({type(e).__name__})"); return False
    asked, out = {c["id"] for c in batch}, {}
    for a in arr:
        if not isinstance(a, dict) or not isinstance(a.get("id"), str) or a["id"] not in asked: continue
        verdict = _verdict(a)
        if verdict: out[a["id"]] = {k: str(a.get(k) or "") for k in FIELDS} | {"verdict": verdict, "owed": _owed(a)}
    return out


def _verdict(result):
    v = _squash(result.get("verdict"))
    return v if v in VERDICTS else ""


def _owed(result):
    """Owed unless clearly not, so nobody is forgotten."""
    return _squash(result.get("owed")) != "false"


def _line(value, limit):
    return " ".join(str(value or "").split())[:limit]


def _our_address(email, own):
    domain = email.split("@")[-1]
    return domain == own or domain.endswith("." + own)


def _email_in(email, text):
    """True when the whole address is written in the text (case, and spaces around "@" and ".", aside)."""
    pattern = r"[ \t]*".join(re.escape(p) for p in re.split(r"([@.])", email))
    return bool(re.search(rf"(?<![\w.%+-]){pattern}(?![\w-]|\.\w)", text, re.I))


def _postcode_in(postcode, text):
    """True when it is a postcode, or a district like PR3, written whole in the text (case and spaces aside)."""
    m = re.fullmatch(r"([A-Z]{1,2}\d[A-Z\d]?)(\d[A-Z]{2})?", _squash(postcode).upper())
    if not m: return False
    district, rest = m.groups()
    pattern = district + (r"\s*" + rest if rest else r"(?!\s*\d[A-Z]{2}\b)")
    return bool(re.search(rf"(?<![A-Z0-9]){pattern}(?![A-Z0-9])", text, re.I))


def _squash(s):
    return "".join(str(s).lower().split())


def _phone_in(number, text):
    """True when the normalised number is written in the text, as 07700 900461, +44 (0)7700 900461 and the like."""
    gap = r"[ \-.()]*"
    return bool(re.search(rf"(?<!\d)(?:\+44|0044|44|0){gap}(?:\(0\){gap})?" + gap.join(number[1:]) + r"(?!\d)", text))


def to_lead(candidate, result, own, own_phones):
    """Claude's answer about one candidate -> the lead item (with its "id"), or None when it is not a lead or the
    verdict cannot be read. own: our email domain; own_phones: our staff's numbers, parsed from the OWN_PHONES
    setting by calls.own_phone_map (never the setting's text). Neither those nor the office numbers are ever given
    to a lead."""
    if isinstance(own_phones, str): raise TypeError("own_phones: pass calls.own_phone_map(...), not the OWN_PHONES text")
    verdict = _verdict(result) if isinstance(result, dict) else ""
    if verdict not in ("lead", "unsure"): return None
    way = candidate["way"]
    def line(key, limit): return _line(result.get(key), limit)
    # a property website's or social network's own address and name are not the person's
    passed_on = way in PASSED_ON
    text = " ".join([candidate["subject"], candidate["text"], candidate["from_name"], "" if passed_on else candidate["from_email"]])

    email = _squash(result.get("email") or "")
    if "@" not in email or not _email_in(email, text) or _way(email) != "email": email = ""
    if way == "email": email = candidate["from_email"]
    if _our_address(email, own): email = ""
    ours = {CA.norm_phone(p) for p in own_phones} | set(OFFICE_PHONES)
    phone = CA.norm_phone(str(result.get("phone") or "").replace("(0)", ""))
    if phone in ours or (phone != candidate["number"] and not _phone_in(phone, text)): phone = ""
    phone = phone or ("" if candidate["number"] in ours else candidate["number"])
    postcode = line("postcode", 10).upper()
    if not _postcode_in(postcode, text): postcode = ""

    at, wants, lead_id = candidate["at"], line("wants", 200), candidate["lead_id"]
    replied = candidate["kind"] == "call" and not _owed(result)   # someone spoke to them
    service = str(result.get("service") or "")
    return dict(id=lead_id, name=line("name", 120) or ("" if passed_on else _line(candidate["from_name"], 120)), email=email,
                phone=phone, postcode=postcode, wants=wants,
                service=service if service in SERVICE_NAMES else "", way=way, source=line("source", 120), at=at,
                needs_reply=True, check=verdict == "unsure", dry=False,
                auto=dict(status="replied" if replied else "to_reply", at=at if replied else ""),
                touches=[dict(id=lead_id, way=way, at=at, wants=wants)])


# ---------------------------------------------------------------- the Job board
# _norm_phone, same_lead, merge_lead and _fit give the same answers as normPhone, sameLead, mergeLead and fit in
# desk/worker/src/leads.js (tests/test_enquiries.py runs both): change them together.
def _text(v):
    return str(v) if isinstance(v, (str, int, float)) and not isinstance(v, bool) else ""


def _norm_phone(value):
    """calls.norm_phone, but also reading '+44 (0)7700 900461'."""
    d = re.sub(r"[^0-9]", "", _text(value))
    if d.startswith("44") and len(d) in (12, 13): d = "0" + d[2:].removeprefix("0")
    if d.startswith("0044"): d = "0" + d[4:].removeprefix("0")
    return d if d.startswith("0") and len(d) in (10, 11) else ""


def _low(value):
    return " ".join(_text(value).split()).lower()


def _post(value):
    return "".join(_text(value).split()).upper()


def _touches(lead):
    got = lead.get("touches")
    return [t for t in got if isinstance(t, dict)] if isinstance(got, list) else []


def same_lead(a, b):
    """The same person: same email, same phone, or same name and postcode."""
    def both(key, read): return read(a.get(key)) != "" and read(a.get(key)) == read(b.get(key))
    return both("email", _low) or both("phone", _norm_phone) or (both("name", _low) and both("postcode", _post))


def _too_big(lead):
    # counted as JavaScript counts a string's length
    text = json.dumps(lead, ensure_ascii=False, separators=(",", ":"))
    return len(text.encode("utf-16-le", "surrogatepass")) // 2 >= MAX_RECORD


def _fit(lead):
    """Keeps the record small enough to save: the words of the oldest contacts after the first go first, and only
    then whole contacts."""
    touches, i = lead["touches"], 1
    while i < len(touches) and _too_big(lead):
        touches[i] = touches[i] | {"wants": ""}; i += 1
    while len(touches) > 1 and _too_big(lead):
        del touches[1]
    return lead


def merge_lead(old, fresh):
    """A new contact from someone already on the board: blanks filled, nothing overwritten, the contact added, with
    its own name, email and phone where they are not the lead's. A contact that still needs an answer puts them back
    under To reply: anything written, or a call where something is owed."""
    out = dict(old)
    for k in BLANKS:
        if not _text(out.get(k)): out[k] = fresh.get(k) or ""     # an odd value (not text) counts as blank
    own = {k: fresh[k] for k, read in (("name", _low), ("email", _low), ("phone", _norm_phone))
           if fresh.get(k) and read(fresh[k]) != read(out[k])}
    touches = _touches(old)
    seen = {t.get("id") for t in touches}
    out["touches"] = touches + [t | own for t in fresh["touches"] if t.get("id") not in seen]
    way = fresh.get("way")
    owed = way in WRITTEN or (way == "phone" and (fresh.get("auto") or {}).get("status") == "to_reply")
    if fresh.get("needs_reply") and owed and (old.get("auto") or {}).get("status") != "to_reply":
        out["auto"] = dict(status="to_reply", at="")
    return _fit(out)


def _time(value):
    """An ISO time -> datetime, or None. The website's times have milliseconds and the mail's do not."""
    try: return dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError: return None


def _last_contact(lead):
    """The time of their latest contact, or None."""
    return max(filter(None, (_time(t.get("at")) for t in _touches(lead) or [lead])), default=None)


def replied_at(lead, store, own):
    """The time of our first email to the lead's address, or call to their number, after their latest contact;
    else "". The addresses and numbers are the lead's and every contact's."""
    since = _last_contact(lead)
    if not since: return ""
    people = [lead] + _touches(lead)
    emails = {_low(p.get("email")) for p in people} - {""}
    phones = {_norm_phone(p.get("phone")) for p in people} - {""}
    found = []
    for mid, m in store.items():
        frm = (m.get("frm") or "").lower()
        if m.get("is_draft") or "@" not in frm or not _our_address(frm, own): continue
        to = list(m.get("to") or [])
        if mid.startswith(CA.CALL_PREFIX):
            hit = any(a.startswith(CA.TEL) and _norm_phone(a[len(CA.TEL):]) in phones for a in to)
        else:
            hit = any(a.lower() in emails for a in to + list(m.get("cc") or []))
        when = _sent(mid, m) if hit else ""
        at = _time(when)
        if at and at > since: found.append((at, when))
    return min(found)[1] if found else ""


def _object(value):
    try: got = json.loads(value)
    except (TypeError, ValueError): return None
    return got if isinstance(got, dict) else None


def _read_lead(fields):
    """One lead item -> (record, what staff pressed), or None when the record cannot be read."""
    record = _object(fields.get("Task"))
    return None if record is None else (record, _object(fields.get("Notes")) or {})


def _board_leads(existing):
    """The List as read -> {TaskId: (record, what staff pressed)}. An item whose record cannot be read is left
    out, so nothing writes to it."""
    read = {tid: _read_lead(f) for tid, f in existing.items() if tid.startswith(LEAD)}
    return {tid: lead for tid, lead in read.items() if lead}


def _is_dry(record):
    return record.get("dry") is True


def _group(record, marks):
    """As leadGroup in leads.js."""
    if marks.get("lost"): return "lost"
    if marks.get("not_lead"): return "hidden"
    if record.get("needs_reply") is False: return "alerts"
    return "replied" if (record.get("auto") or {}).get("status") == "replied" else "to_reply"


def _ids(record):
    return {t.get("id") for t in _touches(record)} - {None}


def _join(old, record):
    """old with every contact of record added (merge_lead, one contact at a time). It stays Replied, or becomes so,
    when we answered or spoke to them after their latest contact: a call where we spoke leaves no reply to find."""
    out = old
    for t in _touches(record):
        who = {k: t.get(k) or record.get(k) for k in ("name", "email", "phone")}
        out = merge_lead(out, record | who | {"way": t.get("way"), "touches": [t]})
    last = _last_contact(out)
    for auto in (old.get("auto") or {}, record.get("auto") or {}):
        at = _time(auto.get("at")) if auto.get("status") == "replied" else None
        if at and (not last or at >= last): return out | {"auto": auto}
    return out


def _turned_down(leads, record):
    """Whether staff marked one of these leads, for the same person, Lost or Not a lead after record's latest contact."""
    last = _last_contact(record)
    for old, marks in leads:
        mark = marks.get("lost") or marks.get("not_lead")
        at = _time(mark.get("at")) if isinstance(mark, dict) else None
        if at and (not last or at > last) and same_lead(old, record): return True
    return False


def _add(existing, fresh, dry):
    """Where a contact found by the scan goes -> (TaskId, record, "new" or "merged"), or None when it is on the
    board already, or staff turned that person down (a real lead) after it was made. Dry and real leads are never merged
    here, so a dry run changes no real lead, and a dry lead left behind cannot hide a new contact."""
    leads = _board_leads(existing)
    tid = LEAD + fresh["id"]
    record = {k: v for k, v in fresh.items() if k != "id"} | {"dry": dry}
    if tid in existing or any(_ids(record) & _ids(old) for old, _ in leads.values()): return None
    if _turned_down([v for v in leads.values() if not _is_dry(v[0])], record): return None
    for old_tid, (old, marks) in leads.items():
        if _is_dry(old) == dry and _group(old, marks) in OPEN and same_lead(old, record):
            return old_tid, _join(old, record), "merged"
    return tid, record, "new"


def _go_live(existing, tid):
    """A dry-run lead once the agent is live -> (TaskId, record, what) to write, or None to leave it dry, where only
    the checker sees it. Never the same person on the page twice: one who is there already gets its contacts."""
    leads = _board_leads(existing)
    record, marks = leads.get(tid) or ({}, {})
    if not _is_dry(record) or marks.get("lost") or marks.get("not_lead"): return None   # the checker said no
    real = {k: v for k, v in leads.items() if not _is_dry(v[0])}
    held = set().union(*(_ids(old) for old, _ in real.values()))
    if _ids(record) & held:   # moved over on an earlier run: only what has arrived since still counts
        new = [t for t in _touches(record) if t.get("id") not in held]
        if not new: return None
        record = record | {"touches": new, "way": new[0].get("way"), "at": new[0].get("at"), "wants": new[0].get("wants")}
    for old_tid, (old, old_marks) in real.items():
        if _group(old, old_marks) in OPEN and same_lead(old, record):
            return old_tid, _join(old, record), "merged"
    if _turned_down(real.values(), record): return None   # after the last contact the dry lead holds
    return tid, record | {"dry": False}, ""


def _answered(existing, tid, store, own, dry):
    """(TaskId, record, "replied") when a lead under To reply has had our answer, else None. Once live, a lead
    still dry is left as it is."""
    record, marks = _read_lead(existing.get(tid) or {}) or ({}, {})
    if not record or (_is_dry(record) and not dry) or _group(record, marks) != "to_reply": return None
    when = replied_at(record, store, own)
    return (tid, record | {"auto": dict(status="replied", at=when)}, "replied") if when else None


def publish(lst, leads, store, own, mode, log=print):
    """Puts the leads found (to_lead) on the board and moves those we have answered to Replied.
    lst: a board_list.JobBoardList; store: the mail and call store; mode: the enquiries agent's send mode. "off"
    (or anything unknown) does nothing; "live" writes real leads, after turning the dry-run ones into real ones
    (_go_live); otherwise they are dry-run leads, which only the checker sees. Only Task, Title and BoardDate are
    written: Notes is what staff pressed.
    -> {"new": n, "merged": n, "replied": n}"""
    counts = dict(new=0, merged=0, replied=0)
    if mode not in ("dry-run", "draft", "live"): return counts
    dry = mode != "live"
    failed = Counter()

    def save(existing, plan):
        """plan(List as read) -> what to write, or None. When there is something, the List is read again first and
        the write is refused if the item has changed since, so a form that has just arrived is not overwritten: then
        read, plan and write again. -> the List as last read. One lead failing is counted and the rest carry on."""
        try:
            if not plan(existing): return existing
            for go in range(1, TRIES + 1):
                existing = lst.read()
                got = plan(existing)
                if not got: break
                tid, record, what = got
                task = json.dumps(record | {"dry": _is_dry(record)}, ensure_ascii=False, separators=(",", ":"))
                try:
                    lst.write(existing, tid, {"Title": str(record.get("name") or "")[:120], "BoardDate": LEADS, "Task": task},
                              etag=existing.get(tid, {}).get("etag"))
                except BL.Changed:
                    if go == TRIES: raise
                    continue
                if what: counts[what] += 1
                break
        except Exception as e:   # the error's text could quote a lead, so only its kind is logged
            failed[type(e).__name__] += 1
        return existing

    existing = lst.read()
    if not dry:
        waiting = sorted((str(record.get("at") or ""), tid) for tid, (record, _) in _board_leads(existing).items() if _is_dry(record))
        for _, tid in waiting:
            existing = save(existing, lambda now: _go_live(now, tid))
    for fresh in sorted(leads, key=lambda l: (str(l.get("at") or ""), str(l.get("id") or ""))):
        existing = save(existing, lambda now: _add(now, fresh, dry))
    for tid in [t for t in existing if t.startswith(LEAD)]:
        existing = save(existing, lambda now: _answered(now, tid, store, own, dry))
    if failed:
        log(f"  Leads: {sum(failed.values())} not saved, tried again next run ("
            + ", ".join(f"{kind} x{n}" for kind, n in sorted(failed.items())) + ")")
    return counts


# ---------------------------------------------------------------- the morning run
def current_mode(settings, cfg_dir=None):
    """The enquiries agent's send mode: the Settings tab (config/settings.csv, as the run copied it), else
    agent_enquiries_mode in settings.env, else config/agents.csv (shared/agents.py)."""
    cfg_dir = cfg_dir or CFG
    p, tab = cfg_dir / "settings.csv", {}
    if p.exists():
        with open(p, encoding="utf-8") as f:
            tab = {r["setting"]: r["value"] for r in csv.DictReader(f) if r.get("value")}
    return AG.mode("enquiries", {**settings, **tab}, cfg_dir)


def _load(path):
    try: got = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError): return {}
    return got if isinstance(got, dict) else {}


def _save(path, data):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8"); tmp.replace(path)


def _days_ago(today, days):
    return (today - dt.timedelta(days=days)).isoformat()


def _ask_all(todo, failed_before, settings, log, runner, limits):
    """ask in batches of 8, except that a message that has failed before (its id in failed_before) goes on its own, so
    it cannot hold others back: one call at a time until Claude has answered, then six at once, all within limits."""
    untried = [c for c in todo if c["id"] not in failed_before]
    parts = [untried[i:i + 8] for i in range(0, len(untried), 8)] + [[c] for c in todo if c["id"] in failed_before]
    if not parts: return {}
    if runner is None:   # built once: each build writes the prompt's file, which calls under way are reading
        runner = CM.headless_runner(settings, _prompt(), "enquiry_prompt.md", timeout=CALL_SECONDS)
        if not runner:
            log("  enquiries: skipped (Claude Code not found)"); return {}
    def one(part): return ask(part, settings, log, runner, limits, single=part[0]["id"] in failed_before) or {}
    out = {}
    while parts and not limits.answered: out.update(one(parts.pop(0)))
    with ThreadPoolExecutor(max_workers=6) as pool:
        for got in pool.map(one, parts): out.update(got)
    return out


def _for_a_person(c):
    """An answer standing in for Claude's on a message it has not judged, so that the lead is checked by a person."""
    what = "this call" if c["kind"] == "call" else c["subject"]
    return dict(verdict="unsure", owed="true", wants=f"Not read automatically, please check: {what}")


def _our_sends(store, own, today):
    """All replied_at needs from the store: when our recent emails and calls went, and who to. No subjects or text."""
    since, out = _days_ago(today, KEEP_SENT), {}
    for mid, m in store.items():
        frm = (m.get("frm") or "").lower()
        if m.get("is_draft") or "@" not in frm or not _our_address(frm, own) or _when(m)[:10] < since: continue
        if mid.startswith(CA.CALL_PREFIX) and "#" in mid: continue
        to, cc = ([a for a in m.get(k) or [] if not _our_address(a.lower(), own)] for k in ("to", "cc"))
        if to or cc: out[mid] = dict(sent=_when(m), frm=frm, to=to, cc=cc)
    return out


def scan(settings, store, links, call_ai, roles, client_emails, own, own_phones, today, out_dir, log, runner=None):
    """The scan's step (daily_scan.py): asks Claude about messages not judged yet (first those never tried that will
    soon be too old to read, then the other new ones, newest first, then those that failed), and leaves the leads and our recent sends in out_dir/enquiries.json for publish_saved. enquiry_ai.json
    keeps each answer, so a message is read once, or else the number of tries that failed. A message that has failed
    becomes a lead to check once it is ASK_A_PERSON days old; one never tried, on its last day in the window. Does
    nothing when the mode is off."""
    if current_mode(settings) == "off": return
    limits = _Limits(float(settings.get("ENQUIRIES_MINUTES") or MINUTES))
    days = 30   # how far back messages are read
    cands = candidates(store, links, call_ai, roles, client_emails, own, today, days)
    cache_file, since = out_dir / "enquiry_ai.json", _days_ago(today, KEEP_ANSWERS)
    cache = {k: v for k, v in _load(cache_file).items() if str(v.get("at"))[:10] >= since}
    def judged(c): return "result" in cache.get(c["cache_key"], {})
    def tries(c): return cache.get(c["cache_key"], {}).get("tries", 0)
    unjudged = [c for c in cands if not judged(c)]   # oldest first
    closing, never = _days_ago(today, CLOSING), [c for c in unjudged if not tries(c)]
    todo = ([c for c in never if c["date"] <= closing] + [c for c in reversed(never) if c["date"] > closing]
            + sorted((c for c in reversed(unjudged) if tries(c)), key=tries))[:int(settings.get("ENQUIRIES_PER_RUN") or PER_RUN)]
    got = _ask_all(todo, {c["id"] for c in todo if tries(c)}, settings, log, runner, limits)
    for c in todo:
        if c["id"] in got: cache[c["cache_key"]] = dict(at=c["at"], result=got[c["id"]])
        elif c["id"] in limits.sent: cache[c["cache_key"]] = dict(at=c["at"], tries=tries(c) + 1)
    _save(cache_file, cache)

    found, failed = {}, Counter()
    late, last_day = _days_ago(today, ASK_A_PERSON), _days_ago(today, days)
    for c in cands:
        if not judged(c) and c["date"] > (late if tries(c) else last_day): continue
        try: found[c["id"]] = to_lead(c, cache[c["cache_key"]]["result"] if judged(c) else _for_a_person(c), own, own_phones)
        except Exception as e:   # its text could quote a message, so only its kind is logged
            failed[type(e).__name__] += 1
    _save(out_dir / "enquiries.json", dict(leads=[l for l in found.values() if l], store=_our_sends(store, own, today)))
    if failed:
        log(f"  enquiries: {sum(failed.values())} not made into a lead ("
            + ", ".join(f"{kind} x{n}" for kind, n in sorted(failed.items())) + ")")
    new = [found[c["id"]] for c in todo if c["id"] in got and found.get(c["id"])]
    waiting = [c for c in cands if not judged(c)]
    log(f"  enquiries: {len(got)} read, {len(new)} leads, {sum(l['check'] for l in new)} to check, "
        f"{len(waiting)} waiting, {sum(tries(c) >= 3 for c in waiting)} tried 3 times or more")


def publish_saved(lst, settings, out_dir, log=print):
    """The board step (register/tasks.publish_board): publishes what the last scan left in out_dir. When the mode is
    off, or no scan has left anything, the List is not touched."""
    mode, path = current_mode(settings), out_dir / "enquiries.json"
    if mode == "off" or not path.exists(): return
    data = json.loads(path.read_text(encoding="utf-8"))
    n = publish(lst, data["leads"], data["store"], settings.get("OWN_DOMAIN") or "banks-surveyors.co.uk", mode, log)
    log(f"  Leads: {n['new']} new, {n['merged']} merged, {n['replied']} replied")

"""enquiries.py - new leads in the mail and calls the morning scan already holds (docs/agents/02-enquiries.md).

Rules first (candidates), then Claude for the rest (ask), headless with no tools and the prompt in
config/enquiry_prompt.md; its answer becomes a lead (to_lead). Nothing here reads or writes SharePoint or sends
anything. Log lines hold no name, number, address or message: the workflow's run page is public.
"""
import datetime as dt
import hashlib
import json
import re

import calls as CA
import calls_match as CM
import mail_layer as ML
from register.services import SERVICES
from register.tasks import PEOPLE_NOISE

PROMPT_FILE = CM.HERE / "config" / "enquiry_prompt.md"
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


def _way(addr):
    dom = addr.split("@")[-1]
    return next((w for w, doms in PASSED_ON.items() if any(dom == d or dom.endswith("." + d) for d in doms)), "email")


def _when(m):
    return m.get("sent") or m.get("received") or ""


def _candidate(mid, m, key, **extra):
    lead_id = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]
    subject, text = m.get("subject") or "", m.get("body") or ""
    said = hashlib.sha256(f"{subject}\n{text[:TEXT_SENT]}".encode("utf-8")).hexdigest()[:16]
    # cache_key changes when the text does (a call read before its summary was written is asked about again)
    return dict(id=mid, lead_id=lead_id, cache_key=f"{lead_id}:{said}", at=_when(m), date=_when(m)[:10],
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


def ask(batch, cfg, log, runner=None):
    """batch: [candidate] -> {id: result}. The same contract as calls_match.ask: None when Claude was not reached, {}
    when the reply could not be read. A message with no readable verdict is left out, so it is asked again next run.
    When a batch's reply cannot be read, each of its messages is asked once more on its own, so that one message
    cannot hold up the rest."""
    prompt = PROMPT_FILE.read_text(encoding="utf-8").replace("{SERVICES}", "\n".join(SERVICE_NAMES))
    if runner is None:
        runner = CM.headless_runner(cfg, prompt, "enquiry_prompt.md")
        if not runner:
            log("  enquiries: skipped (Claude Code not found)"); return None
    got = _ask_once(batch, prompt, log, runner)
    if got is not False: return got
    out = {}
    for c in batch:
        got = _ask_once([c], prompt, log, runner)
        if got is None: return out or None
        out.update(got or {})
    return out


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
    verdict cannot be read. own: our email domain; own_phones: our staff's numbers (the OWN_PHONES setting). Neither
    those nor the office numbers are ever given to a lead."""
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

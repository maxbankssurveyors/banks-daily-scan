"""Who sent an email to whom, in words: "Jane Tucker (client) → Luke". Built from the email's own headers, never by
the AI. Our staff by first name; everyone else by the name they send under, with what they are (client, council,
solicitor... from config/domain_roles.csv) when that is known. Phone numbers are never shown."""
import re

ARROW = " → "
NO_TYPE = ("", "other", "internal")
SHARED = ("info", "office", "admin", "accounts", "enquiries", "hello", "mail", "reception", "scan", "noreply", "no-reply")


def _clean(name):
    """'"Tucker, Jane"' -> 'Jane Tucker'; an address used as a name -> ''."""
    s = re.sub(r"\s+", " ", str(name or "")).strip().strip("'\"").strip()
    if not s or "@" in s: return ""
    m = re.fullmatch(r"([A-Za-z'\-]+), ([A-Za-z'\-]+(?: [A-Z]\.?)?)", s)
    return f"{m.group(2)} {m.group(1)}" if m else s


def name_book(messages):
    """{address: the name that person sends under}, so a recipient can be named too."""
    book = {}
    for m in messages:
        a, n = str(m.get("frm") or "").lower(), _clean(m.get("frm_name"))
        if a and n: book[a] = n
    return book


def _type(role):
    role = str(role or "").strip()
    if role.lower() in NO_TYPE: return ""
    if role.lower() == "client?": return "client"
    m = re.fullmatch(r"(.+?) \((.+)\)", role)
    return f"{m.group(1)}, {m.group(2)}" if m else role


def _staff(addr, own, staff):
    local, _, domain = addr.partition("@")
    if domain != own: return None
    if local in SHARED: return "Our office"
    # someone not on the staff list (left the firm, or new) is still a person: their first name from the address
    return next((s for s in staff if local == s.lower()), local.split(".")[0].title())


def _person(addr, name, role_of, book, own, staff):
    addr = str(addr or "").lower()
    ours = _staff(addr, own, staff)
    if ours: return ours
    kind = _type(role_of(addr))
    if addr.startswith("tel:"): return f"the {kind}" if kind else "phone caller"
    who = _clean(name) or book.get(addr) or addr
    return f"{who} ({kind})" if who and kind else who


def label(msg, role_of, book, own, staff):
    """-> "sender → recipients", or "" with no sender. Outsiders are listed ahead of colleagues copied in."""
    frm = str(msg.get("frm") or "").lower()
    if not frm: return ""
    sender = _person(frm, msg.get("frm_name"), role_of, book, own, staff)
    to = [str(a).lower() for a in (msg.get("to") or []) if a]
    outside = [a for a in to if not _staff(a, own, staff)]
    picked = outside if outside and _staff(frm, own, staff) else to
    names = list(dict.fromkeys(_person(a, "", role_of, book, own, staff) for a in picked))
    if not names:
        box = _staff(str(msg.get("mailbox") or "").lower(), own, staff)
        return sender + (ARROW + box if box else "")
    more = len(names) - 2
    tail = f" and {more} other{'s' if more > 1 else ''}" if more > 0 else ""
    return sender + ARROW + ", ".join(names[:2]) + tail

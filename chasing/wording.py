"""Chase email text from the Chase wording and Chase senders tabs. Fixed wording only: no AI writes to third parties."""
import html, re, datetime as dt
from config import WORDING, SENDERS

def uk_date(iso):
    d = dt.date.fromisoformat(iso[:10])
    return f"{d.day} {d:%B %Y}"

def template(wording_rows, role, n):
    """Most specific first: full role, role before " (", default. Falls back to the built-in default wording."""
    rows = [(r.get("role", "").strip(), str(r.get("chase_no", "")).strip(), r.get("text", "")) for r in wording_rows] + list(WORDING)
    for want in (role, role.split(" (")[0], "default"):
        for rr, nn, t in rows:
            if rr == want and nn == str(n) and t.strip(): return t
    last = WORDING[-1][2]
    for rr, nn, t in rows:   # more chases than wording rows: reuse the last one written for this role or default
        if rr in (role.split(" (")[0], "default") and t.strip(): last = t
    return last

def signature(sender_rows, mailbox):
    for r in list(sender_rows) + [dict(mailbox=m, signature=s) for m, s in SENDERS]:
        if (r.get("mailbox") or "").strip().lower() == mailbox.lower() and (r.get("signature") or "").strip():
            return r["signature"].replace("\\n", "\n")
    return mailbox.split("@")[0].capitalize() + "\nBanks Chartered Surveyors"

class _Safe(dict):
    def __missing__(self, k): return "{" + k + "}"

def render(d, wording_rows, sender_rows):
    """d: one due chase from candidates.find(). -> (plain text, html)"""
    fields = _Safe(greeting=f"Dear {d['first_name']}," if d.get("first_name") else "Hello,", first_name=d.get("first_name", ""),
                   date_sent=uk_date(d["first_unanswered"]), subject=d.get("subject", ""), job_ref=d.get("job_ref", ""),
                   phone_by=uk_date(d["phone_by"]), chase_no=d.get("chase_no", ""))
    body = template(wording_rows, d.get("role", ""), d["chase_no"]).replace("\\n", "\n").format_map(fields)
    text = body.rstrip() + "\n\n" + signature(sender_rows, d["mailbox"])
    paras = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    h = "".join(f'<p style="font-family:Arial,sans-serif;font-size:11pt;margin:0 0 12px 0">{html.escape(p).replace(chr(10), "<br>")}</p>' for p in paras)
    return text, f'<div class="banks-chase">{h}</div>'

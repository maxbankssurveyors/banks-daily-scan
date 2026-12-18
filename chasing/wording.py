"""Chase email text from the Chase wording and Chase senders tabs. Fixed wording only: no AI writes to third parties.

The email looks like one the sender wrote by hand (their Sent Items, 14 Dec 2026): their font and size, their sign-off,
a line above the name if they use one, their name in bold, their signature lines, the website link and the firm's logo
(chasing/banks-logo.png, attached inline as cid:banks-logo by send.py)."""
import html, re, datetime as dt
from pathlib import Path
from config import WORDING, SENDERS, ROLE_ASKS, TERMS_WORDING

LOGO = Path(__file__).resolve().parent / "banks-logo.png"
LOGO_CID = "banks-logo"
LOGO_WIDTH = 200          # px; the logo file is 592 x 299
WEBSITE = "http://www.banks-surveyors.co.uk/"
FALLBACK = {"Calibri": "Calibri,Helvetica,sans-serif", "Calibri Light": '"Calibri Light","Helvetica Light",sans-serif',
            "Aptos": "Aptos,Aptos_EmbeddedFont,Aptos_MSFontService,Calibri,Helvetica,sans-serif"}

def _nth(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"

def uk_date(iso, today=None, weekday=False):
    """'2026-11-18' -> '18th November' (the year only when it is not this year), as the team write dates.
    weekday=True -> 'Monday 21st December'."""
    d = dt.date.fromisoformat(iso[:10]); today = today or dt.date.today()
    out = f"{_nth(d.day)} {d:%B}" + ("" if d.year == today.year else f" {d.year}")
    return f"{d:%A} {out}" if weekday else out

def template(wording_rows, role, n, mailbox=""):
    """Most specific first: the full role, the role before " (", then default; at each, this sender's wording before
    the wording for any sender (blank mailbox). The Chase wording tab first, then the built-in wording."""
    mb = (mailbox or "").strip().lower()
    rows = [((r.get("mailbox") or "").strip().lower(), (r.get("role") or "").strip(), str(r.get("chase_no") or "").strip(), r.get("text") or "")
            for r in wording_rows] + list(WORDING)
    for want in (role, role.split(" (")[0], "default"):
        for who in (mb, ""):
            for m, rr, nn, t in rows:
                if m == who and rr == want and nn == str(n) and nn != "ask" and t.strip(): return t
    for who in (mb, ""):   # more chases than wording rows: the last one written for this sender, else for anyone
        last = [t for m, rr, nn, t in rows if m == who and rr in (role.split(" (")[0], "default") and nn != "ask" and t.strip()]
        if last: return last[-1]
    return next(t for m, rr, nn, t in reversed(WORDING) if rr == "default")

def terms_template(wording_rows, n, mailbox=""):
    """Unsigned terms wording: a Chase wording row with role "terms" for this chase number (this sender's, then any
    sender's), else its chase 1 row, else the built-in TERMS_WORDING. Never a third-party wording."""
    mb = (mailbox or "").strip().lower()
    rows = [((r.get("mailbox") or "").strip().lower(), (r.get("role") or "").strip(), str(r.get("chase_no") or "").strip(), r.get("text") or "")
            for r in wording_rows]
    for want in (str(n), "1"):
        for who in (mb, ""):
            for m, rr, nn, t in rows:
                if m == who and rr == "terms" and nn == want and t.strip(): return t
    return TERMS_WORDING

def sender(sender_rows, mailbox):
    """The Chase senders row for this mailbox, any blank cell filled from the built-in row for it."""
    base = next((d for d in SENDERS if d["mailbox"] == mailbox.lower()), None) or dict(
        mailbox=mailbox.lower(), greeting="Dear {first_name},", greeting_no_name="Dear Sir/Madam,", font="Calibri", font_size="12",
        sign_off="Kind Regards", line="no",
        signature=mailbox.split("@")[0].capitalize() + "\\nBanks Chartered Surveyors")
    out = dict(base)
    for r in sender_rows:
        if (r.get("mailbox") or "").strip().lower() == mailbox.lower():
            out.update({k: v for k, v in r.items() if k and str(v or "").strip()})
    return out

def signature(sender_rows, mailbox):
    """Plain-text sign-off and signature."""
    s = sender(sender_rows, mailbox)
    return s["sign_off"] + "\n\n" + s["signature"].replace("\\n", "\n") + "\nwww.banks-surveyors.co.uk"

class _Safe(dict):
    def __missing__(self, k): return "{" + k + "}"

ASK_MARK = "\x00ASK\x00"
_ASK = re.compile(r"\?|\b(could you|can you|would you|are you able|please (confirm|advise|let|send|provide|could|can|update|forward|return|sign)|"
                  r"kindly|let (me|us) know|grateful if|appreciate if|look forward to (receiving|hearing)|await(ing)? your)\b", re.I)
_NOT_ASK = re.compile(r"please (find|see) (attached|below|enclosed)|do not hesitate|if you (require|need|have) any|any (further )?questions|"
                      r"hope you (are|had)|let me know if you (require|need)|should you (require|need)|if you (would like|wish)", re.I)
_END = re.compile(r"^\s*(from:|sent:|-{3,}|_{5,}|kind regards|best regards|many thanks|thanks,?$|regards,?$|on .+ wrote:)", re.I)

def topic(subject):
    """The email's subject as the team would say it: no RE:/FW:, no job reference in front."""
    t = (subject or "").strip()
    while True:
        u = re.sub(r"^(re|fw|fwd)\s*:\s*", "", t, flags=re.I)
        u = re.sub(r"^C\d+(-\d+)?(\s*/\s*C\d+(-\d+)?)*\s*[-–:]?\s*", "", u)
        if u == t: break
        t = u
    return t.strip(" -–:")

def asks(text, limit=4):
    """What we asked for, in our own words: the sentences of our email that ask a question or make a request.
    text: the plain text of just our email (no quoted history). Nothing is reworded."""
    lines = []
    for ln in (text or "").replace("\r", "").split("\n"):
        if _END.match(ln): break
        lines.append(ln.strip())
    while lines and (not lines[0] or re.match(r"^(dear|hi|hello|good (morning|afternoon|evening)|morning|afternoon)\b", lines[0], re.I) and len(lines[0]) < 60):
        lines.pop(0)
    out = []
    for para in re.split(r"\n\s*\n", "\n".join(lines)):
        for ln in para.split("\n"):
            item = re.match(r"^\s*(\d+[.)]|[-•*])\s+", ln)
            parts = [ln] if item else re.split(r"(?<=[.?!])\s+", ln)
            for sent in parts:
                sent = re.sub(r"^\s*(\d+[.)]|[-•*])\s+", "", sent).strip()
                if len(sent) > 8 and _ASK.search(sent) and not _NOT_ASK.search(sent) and sent not in out:
                    out.append(sent if len(sent) <= 300 else sent[:297].rsplit(" ", 1)[0] + "…")
    return out[:limit]

def role_ask(wording_rows, role, mailbox=""):
    """The fixed line for this kind of party when our email asked nothing: Chase wording rows with chase_no "ask"
    (this sender's first, then anyone's), else the built-in ROLE_ASKS."""
    mb = (mailbox or "").strip().lower()
    for want in (role, role.split(" (")[0]):
        for who in (mb, ""):
            for r in wording_rows:
                if (str(r.get("chase_no") or "").strip() == "ask" and (r.get("role") or "").strip() == want
                        and (r.get("mailbox") or "").strip().lower() == who and (r.get("text") or "").strip()):
                    return r["text"].strip()
    return ROLE_ASKS.get(role) or ROLE_ASKS.get(role.split(" (")[0], "")

def _ask_block(d, s):
    if d.get("kind") == "terms": return "", []   # fixed wording only: nothing quoted from the signing email
    items = asks(d.get("our_text", ""))
    if not items: return "", ""
    intro = s.get("ask_intro") or "For reference, my email said:"
    text = intro + "\n" + "\n".join(f"  {x}" for x in items)
    return text, items

def render(d, wording_rows, sender_rows):
    """d: one due chase from candidates.find(). -> (plain text, html)"""
    s = sender(sender_rows, d["mailbox"])
    today = dt.date.fromisoformat(d["today"]) if d.get("today") else None
    name = (d.get("first_name") or "").strip()
    greeting = (s.get("greeting") or "Dear {first_name},").replace("{first_name}", name) if name else (s.get("greeting_no_name") or "Hello,")
    tp = topic(d.get("subject", ""))
    ask_text, ask_items = _ask_block(d, s)
    fields = _Safe(greeting=greeting, first_name=name, date_sent=uk_date(d["first_unanswered"], today), subject=d.get("subject", ""),
                   topic=tp, ask=ASK_MARK, job_ref=d.get("job_ref", ""), phone_by=uk_date(d["phone_by"], today, weekday=True),
                   chase_no=d.get("chase_no", ""), title=d.get("title", ""), link=d.get("link", ""))
    terms = d.get("kind") == "terms"
    tpl = (terms_template(wording_rows, d["chase_no"], d["mailbox"]) if terms else
           template(wording_rows, d.get("role", ""), d["chase_no"], d["mailbox"])).replace("\\n", "\n")
    if terms and not d.get("link"):   # no link known: the quoted signing email below still has it
        tpl = re.sub(r"\s*\{link\}\s*", "\n\n", tpl).replace("using your personal link below", "using the link in my email below")
    if not tp: tpl = tpl.replace(" regarding {topic}", "").replace("{topic}", "")
    if "{ask}" not in tpl:   # our questions go straight after the paragraph that says which email we are following up
        paras = tpl.split("\n\n"); at = next((i for i, p in enumerate(paras) if "{date_sent}" in p), len(paras) - 1)
        tpl = "\n\n".join(paras[:at + 1] + ["{ask}"] + paras[at + 1:])
    body = tpl.format_map(fields).strip()
    fixed = "" if ask_items or terms else role_ask(wording_rows, d.get("role", ""), d["mailbox"])
    if fixed: body = body.replace(ASK_MARK, fixed)
    elif not ask_items: body = re.sub(r"\s*" + ASK_MARK, "", body)
    text = body.replace(ASK_MARK, ask_text) + "\n\n" + signature(sender_rows, d["mailbox"])
    font = FALLBACK.get(s["font"].strip(), f'"{s["font"].strip()}",Calibri,Helvetica,sans-serif')
    try: size = f"{float(s['font_size']):g}pt"
    except ValueError: size = "12pt"
    st = f"font-family:{html.escape(font, quote=True)}; font-size:{size}; color:rgb(0,0,0)"
    div = lambda inner, extra="": f'<div style="{st}; margin:0{extra}">{inner}</div>'
    blank = div("<br>")
    out = []
    for i, para in enumerate(p for p in re.split(r"\n\s*\n", body) if p.strip()):
        if i: out.append(blank)
        if para.strip() == ASK_MARK:   # our own questions, quoted back word for word
            out.append(div(html.escape(s.get("ask_intro") or "For reference, my email said:")))
            out.append(div("".join(f'<div style="margin:2px 0">{html.escape(x)}</div>' for x in ask_items),
                           "; padding-left:10px; border-left:3px solid rgb(200,200,200); font-style:italic"))
            continue
        h = html.escape(para).replace("\n", "<br>")
        if d.get("link") and html.escape(d["link"]) in h:   # the signing link, clickable
            u = html.escape(d["link"], quote=True); h = h.replace(html.escape(d["link"]), f'<a href="{u}" style="color:rgb(5,99,193)">{u}</a>')
        out.append(div(h))
    out += [blank, div(html.escape(s["sign_off"])), blank]
    if s.get("line", "").strip().lower().startswith("y"):
        out.append('<hr style="text-align:left; margin:0; width:350px">')
    for i, line in enumerate(s["signature"].replace("\\n", "\n").split("\n")):
        line = html.escape(line.strip())
        out.append(div(f"<b>{line}</b>" if i == 0 else (line or "<br>")))
    out.append(div(f'<a href="{WEBSITE}" style="color:rgb(5,99,193)">www.banks-surveyors.co.uk</a>'))
    out.append(div(f'<img src="cid:{LOGO_CID}" width="{LOGO_WIDTH}" alt="Banks Chartered Surveyors" style="width:{LOGO_WIDTH}px; height:auto">',
                   "; padding-top:8px"))
    return text, f'<div class="banks-chase">{"".join(out)}</div>{blank}'

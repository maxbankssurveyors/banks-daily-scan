"""
record_answers.py - report pack questions that a record on file settles, answered by code (no AI), so staff are never
asked something the system can look up.

answer(pack, sources, today) is pure: it takes rows already loaded (load_sources) and returns
[{id, answer, source, quote, sure}]. RULES is the whole list of questions it may answer: (report type, question id).

The rules are careful on purpose:
- A record proves "yes". No record does not prove "no", so then nothing is returned - except where the question only
  asks what is on file, which gets "None found on file" with sure False (the page shows it as [check]).
- Nothing is said about a source that could not be read (a missing CSV is None, not an empty list).
- Judgement questions, fees, values, prices and opinions are never answered; money is blanked out of quoted names.
- Monday.com data is never read.
Nothing here writes a file, sends anything or touches email.
"""
import csv
import datetime as dt
import re
from pathlib import Path

NONE_ON_FILE = "None found on file"
S_FILES = "the job folder file list"
S_MAIL = "the firm's email and call index"
S_GRANT = "grant agreement documents on file"
S_JOB = "the master spreadsheet (Jobs tab)"

NEVER = re.compile(r"^\s*surveyor to decide", re.I)
MONEY = re.compile(r"£\s?\d[\d,]*(?:\.\d+)?\s?[km]?\b", re.I)
EMAIL = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")
DOC = re.compile(r"\.(pdf|docx?|jpe?g|png|msg|eml)$", re.I)
TERMS = re.compile(r"(?i)(?<![a-z])(tob|terms of business|terms of engagement|conditions of engagement|coe|terms)(?![a-z])")
SIGNED = re.compile(r"(?i)(?<![a-z])signed(?![a-z])")
NOT_SIGNED = re.compile(r"(?i)un[- ]?signed|not[- ]signed|to be signed|to[- ]sign\b|for sign|draft|template|blank")
FEE_LETTER = re.compile(r"(?i)(?<![a-z])fee[ _-]+(proposal|quote|quotation|letter|estimate)(?![a-z])")
CSF = re.compile(r"(?i)(?<![a-z])(csf|catchment sensitive)")
CSF_SUPPORT = re.compile(r"(?i)(support[ _-]+letter|letter[ _-]+of[ _-]+support|(csf|catchment sensitive farming)[ _-]+(support|approval))")
CSF_NOT_LETTER = re.compile(r"(?i)request|form|draft|template|blank")


# ---------------------------------------------------------------- small helpers
def _txt(v):
    if v is None: return ""
    if isinstance(v, (dt.date, dt.datetime)): return v.isoformat()[:10]
    return str(v).strip()


def _clean(s):
    return MONEY.sub("£…", re.sub(r"\s+", " ", _txt(s)))


def _ref(s):
    m = re.match(r"\s*C\s?(\d{1,3})(?:\s?-\s?(\d{1,3}))?(?!\d)", _txt(s), re.I)
    if not m: return ""
    return f"C{int(m.group(1))}" + (f"-{int(m.group(2))}" if m.group(2) else "")


def _date(s):
    try: return dt.date.fromisoformat(_txt(s)[:10])
    except ValueError: return None


def _say(d):
    return f"{d.day} {d.strftime('%B')} {d.year}" if d else "date not recorded"


def _emails_in(s):
    return {e.lower() for e in EMAIL.findall(_txt(s))}


def _got(answer, source, quote, sure=True):
    return {"answer": _clean(answer)[:1000], "source": source, "quote": _clean(quote)[:600], "sure": sure}


class _Ctx:
    def __init__(self, sources, today):
        self.today = today
        self.files = sources.get("files")           # None: the list could not be read
        self.messages = sources.get("messages")
        self.drafts = sources.get("drafts") or []
        self.grants = sources.get("grants")
        self.job = sources.get("job") or {}
        self.client = sources.get("client") or {}
        self.job_ref = _ref(sources.get("job_ref") or self.job.get("Job ref"))
        self.client_ref = _ref(sources.get("client_ref") or self.job.get("Client ref") or self.job_ref.split("-")[0])
        self.client_emails = _emails_in(self.client.get("Email"))

    def mine(self, r, job_only=False):
        """True if the row belongs to this job (job_only) or to this client."""
        jr = _ref(r.get("job_ref"))
        if job_only: return bool(self.job_ref) and jr == self.job_ref
        cr = _ref(r.get("client_ref") or r.get("ref")) or jr
        c = self.client_ref
        return bool(c) and (cr.split("-")[0] == c or jr.split("-")[0] == c)

    def docs(self, job_only=False):
        """The client's (or job's) files, newest first. None if the list was not read or holds nothing of the
        client's at all (so "none found" would mean nothing)."""
        if self.files is None or not any(self.mine(f) for f in self.files): return None
        got = [f for f in self.files if self.mine(f, job_only) and _txt(f.get("name"))]
        return sorted(got, key=lambda f: (_txt(f.get("modified")), _txt(f.get("name"))), reverse=True)

    def mail(self, job_only=False):
        """Sent and received emails and calls (never drafts, never weak links), newest first."""
        got = []
        for m in self.messages or []:
            d = _date(m.get("date"))
            if not d or d > self.today or _txt(m.get("is_draft")) == "True" or m.get("direction") == "draft": continue
            if m.get("link_confidence") not in ("high", "medium") or not self.mine(m, job_only): continue
            got.append(m)
        return sorted(got, key=lambda m: _txt(m.get("date")), reverse=True)

    def to_client(self, m):
        return m.get("direction") == "out" and bool(self.client_emails & _emails_in(m.get("to")))


def _mail_quote(m):
    return f"{_say(_date(m.get('date')))}: {_txt(m.get('subject')) or '(no subject)'}"


def _file_list(files, n=5):
    seen = []
    for f in files:
        if _txt(f.get("name")) not in seen: seen.append(_txt(f.get("name")))
    return "; ".join(seen[:n]) + (f" (and {len(seen) - n} more)" if len(seen) > n else "")


# ---------------------------------------------------------------- rules
def job_ref(c):
    ref = _ref(c.job.get("Job ref"))
    if "-" not in ref or ref != c.job_ref: return None
    return _got(ref, S_JOB, ref)


def signed_terms(c):
    """Signed terms for this client on file."""
    docs = c.docs()
    if docs is None: return None
    hits = [f for f in docs if DOC.search(f["name"]) and TERMS.search(f["name"]) and SIGNED.search(f["name"])
            and not NOT_SIGNED.search(f["name"])]
    if not hits: return _got(NONE_ON_FILE, S_FILES, "", False)
    listed = "; ".join(f"{_txt(f['name'])} (file saved {_say(_date(f.get('modified')))})" for f in hits[:5])
    return _got(f"On file: {listed}", S_FILES, _file_list(hits))


def fee_letter(c):
    """A quote email or letter on file for this job: yes or no."""
    docs = c.docs(job_only=True)
    hits = [f for f in docs or [] if DOC.search(f["name"]) and FEE_LETTER.search(f["name"]) and not re.search(r"(?i)draft|template", f["name"])]
    if hits: return _got(f"Yes: {_file_list(hits, 3)}", S_FILES, _file_list(hits, 3))
    sent = next((m for m in c.mail(job_only=True) if c.to_client(m) and FEE_LETTER.search(_txt(m.get("subject")))), None)
    if sent: return _got(f"Yes: emailed to the client on {_mail_quote(sent)}", S_MAIL, _mail_quote(sent))
    if docs is None or c.messages is None: return None
    draft = next((d for d in c.drafts if c.mine(d, True) and FEE_LETTER.search(_txt(d.get("subject")))), None)
    extra = f" (an unsent draft is in Drafts: {_txt(draft.get('subject'))})" if draft else ""
    return _got(NONE_ON_FILE + extra, S_FILES + " and " + S_MAIL, "", False)


def last_contact(c):
    """The latest email with the client, or phone call, recorded for this job."""
    for m in c.mail(job_only=True):
        d = _date(m.get("date"))
        if m.get("mailbox") == "calls": how = "phone call"
        elif c.to_client(m): how = "email to the client"
        elif m.get("direction") == "in" and c.client_emails & _emails_in(m.get("frm")): how = "email from the client"
        else: continue
        return _got(f"Latest on record: {how} on {_say(d)}: {_txt(m.get('subject')) or '(no subject)'}", S_MAIL, _mail_quote(m))
    return None


def emailed_today(c):
    for m in c.mail(job_only=True):
        if c.to_client(m) and _date(m.get("date")) == c.today:
            return _got(f"Yes, an email went to the client today: {_txt(m.get('subject')) or '(no subject)'}", S_MAIL, _mail_quote(m))
    return None


def sender(c):
    """Who the firm's latest email to the client on this job came from."""
    for m in c.mail(job_only=True):
        if c.to_client(m) and _emails_in(m.get("frm")):
            return _got(f"{_txt(m.get('frm'))} (sent the latest email to the client on this job)", S_MAIL, _mail_quote(m))
    return None


def _agreements(c):
    """The client's grant agreements from documents on file, one per agreement number (drafts left out)."""
    best = {}
    for g in c.grants or []:
        no = _txt(g.get("agreement_no"))
        if not no or _txt(g.get("draft")) or not c.mine(g): continue
        if not (_date(g.get("start")) or _date(g.get("end"))): continue
        if no not in best or _txt(g.get("doc_date")) > _txt(best[no].get("doc_date")): best[no] = g
    return sorted(best.values(), key=lambda g: _txt(g.get("start")), reverse=True)


def _agreement_line(g, today):
    name = _txt(g.get("agreement_type")) or _txt(g.get("agreement_name")) or "Agreement"
    end = _date(g.get("end"))
    span = f"{_say(_date(g.get('start')))} to {_say(end)}" + (" (ended)" if end and end < today else "")
    return f"{name} {_txt(g.get('agreement_no'))}, {span}"


def agreements(c):
    got = _agreements(c)
    if not got: return None
    return _got("On file for this client: " + "; ".join(_agreement_line(g, c.today) for g in got[:6]), S_GRANT,
                "; ".join(dict.fromkeys(_txt(g.get("file")) for g in got[:6])))


def one_agreement(c):
    """The agreement a grant letter is about: only when this job's documents hold exactly one."""
    got = [g for g in _agreements(c) if c.mine(g, True)]
    if len(got) != 1: return None
    return _got(_agreement_line(got[0], c.today), S_GRANT, _txt(got[0].get("file")))


def csf_support(c):
    """A CSF support letter or approval on file, saved in the last 2 years. Never says there is none."""
    since = c.today - dt.timedelta(days=730)
    hits = [f for f in c.docs() or [] if DOC.search(f["name"]) and CSF.search(f["name"]) and CSF_SUPPORT.search(f["name"])
            and not CSF_NOT_LETTER.search(f["name"]) and (_date(f.get("modified")) or dt.date.min) >= since]
    if not hits: return None
    return _got(f"On file: {_file_list(hits, 3)} (check which items it covers)", S_FILES, _file_list(hits, 3))


def csf_history(c):
    """Every earlier CSF contact on file: files, emails and unsent drafts."""
    docs = c.docs()
    files = [f for f in docs or [] if CSF.search(f["name"])]
    mail = [m for m in c.mail() if CSF.search(_txt(m.get("subject")))]
    drafts = [d for d in c.drafts if c.mine(d) and CSF.search(_txt(d.get("subject")))]
    parts = []
    if files: parts.append("files: " + _file_list(files))
    if mail: parts.append("emails: " + "; ".join(_mail_quote(m) for m in mail[:4]) + (f" (and {len(mail) - 4} more)" if len(mail) > 4 else ""))
    if drafts: parts.append("unsent drafts: " + "; ".join(_txt(d.get("subject")) for d in drafts[:3]))
    if parts:
        text = "On file: " + ". ".join(parts)
        return _got(text, S_FILES + " and " + S_MAIL, text[len("On file: "):])
    if docs is None or c.messages is None: return None
    return _got(NONE_ON_FILE, S_FILES + " and " + S_MAIL, "", False)


RULES = {
    ("sfi_advice_letter", "existing_agreements"): agreements,
    ("sfi_advice_letter", "csf_visit"): csf_support,
    ("sales_particulars", "agreements"): agreements,
    ("valuation_redbook", "grant_schemes"): agreements,
    ("cs_advice_letter", "csf_letter"): csf_support,
    ("csf_support_request", "earlier_csf"): csf_history,
    ("terms_of_business", "earlier_terms"): signed_terms,
    ("terms_of_business", "fee_letter"): fee_letter,
    ("fee_proposal", "last_contact"): last_contact,
    ("fee_proposal", "same_day_email"): emailed_today,
    ("accountants_letter", "sender"): sender,
    ("accountants_letter", "job_ref"): job_ref,
    ("fetf_claim_pack", "job_ref"): job_ref,
    ("grant_award_letter", "job_ref"): job_ref,
    ("grant_award_letter", "scheme_agreement_no"): one_agreement,
    ("form_of_appointment", "footer_ref"): job_ref,
}


def answer(pack, sources, today):
    """-> [{id, answer, source, quote, sure}] for the pack's questions a record settles. Pure."""
    ctx = _Ctx(sources or {}, today)
    want = _ref(pack.get("job_ref"))
    if want and ctx.job_ref and want != ctx.job_ref: return []     # sources for another job
    out = []
    for q in pack.get("questions", []):
        rule = RULES.get((pack.get("type"), q.get("id")))
        if not rule or q.get("judgement") or NEVER.match(q.get("q") or ""): continue
        got = rule(ctx)
        if got: out.append({"id": q["id"], **got})
    return out


def fill(pack, answers):
    """Put record answers into the pack. The master spreadsheet's and the firm's standard answers stay; a sure record
    replaces anything else; an unsure one ("None found on file") only fills a blank. -> the pack."""
    found = {a["id"]: a for a in answers or []}
    for q in pack.get("questions", []):
        a = found.get(q.get("id"))
        if not a: continue
        src = str(q.get("source") or "")
        if q.get("answer") and (not a["sure"] or "master spreadsheet" in src or src.startswith("Firm standard")): continue
        q["answer"] = a["answer"] if a["sure"] else f"[check] {a['answer']}"
        q["source"] = f"{a['source']}: {a['quote']}"[:300] if a["quote"] and a["quote"] != a["answer"] else a["source"]
    return pack


# ---------------------------------------------------------------- loading
_cache = {}


def _csv(path):
    """A CSV's rows, or None if it is missing or cannot be read. Read once per file version."""
    try:
        st = path.stat()
        key = (str(path), st.st_mtime_ns, st.st_size)
        if key not in _cache:
            with open(path, encoding="utf-8-sig", newline="", errors="replace") as f: _cache[key] = list(csv.DictReader(f))
        return _cache[key]
    except (OSError, csv.Error):
        return None


def load_sources(job_ref, client_ref, out_dir, job_row, client_row):
    """The scan's CSVs in out_dir, cut down to this client's rows -> the dict answer() takes. A missing file is None."""
    out_dir = Path(out_dir)
    sources = {"job_ref": job_ref, "client_ref": client_ref, "job": dict(job_row or {}), "client": dict(client_row or {})}
    ctx = _Ctx(sources, dt.date.min)
    for key, name in (("messages", "messages_index.csv"), ("drafts", "drafts.csv"), ("files", "files_index.csv"),
                      ("invoices", "invoices.csv"), ("grants", "grant_docs.csv")):
        rows = _csv(out_dir / name)
        sources[key] = None if rows is None else [r for r in rows if ctx.mine(r)]
    return sources

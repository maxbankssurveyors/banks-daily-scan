"""
mail_layer.py - deterministic evidence layer for the Banks Client Register.
No network, no API keys. daily_scan.py collects messages/files and calls process().

Inputs (all plain data):
  messages : {id: msg}  msg = dict(id, conversation_id, mailbox, folder, sent, received, frm, frm_name, to, cc, subject,
                                   body, is_draft, is_read, has_attachments, attachments, importance, categories, flag)
  jobs     : {job_ref: dict(client, service, names, words, files=[{path,name,modified,modified_by}], stage, status, ...)}
  clients  : {client_ref: dict(emails=set(), names=[...], postcode, other_names)}
  config   : dict(aliases, keywords, roles, cadence, own_domain, deep_check_per_run, rules)
Outputs: dict of tables (lists of dicts) + per-job fields, see process().
"""
import re, json, collections, functools, datetime as dt
from shared import senders
OWN_NUMBERS = set()   # the firm's own phone numbers (OWN_PHONES setting): never a client's; set by daily_scan.py

# ---------------------------------------------------------------- references
DATEISH = lambda a, b: 1 <= int(a) <= 31 and 1 <= int(b) <= 12
REF_PATTERNS = [  # (type, regex, validator) - longest / most specific first
    ("planning", re.compile(r"\b\d{2}/\d{4}/\d{5}/[A-Z]{3}\b"), None),            # 07/2026/00794/FUL
    ("planning", re.compile(r"\b\d{2}/\d{5}/[A-Z]{2,5}\b"), None),                # 26/00049/ENF
    ("planning", re.compile(r"\b\d{4}/\d{4,5}/[A-Z]{3}\b"), None),                # 2026/01319/FUL
    ("planning", re.compile(r"\b\d{1,2}/\d{4}/\d{4,5}\b"), None),                 # 3/2025/0588
    ("planning", re.compile(r"\b\d{5}/\d{2}\b"), None),                           # 01776/26
    ("planning", re.compile(r"\b(\d{2})/(\d{2})/(\d{4})\b"),                      # 11/25/0497 (not a date)
        lambda m: not (DATEISH(m.group(1), m.group(2)) and 1990 <= int(m.group(3)) <= 2099)),
    ("planning", re.compile(r"\b(\d{2})/(\d{4})\b"),                               # 26/0556 Fylde-style
        lambda m: 15 <= int(m.group(1)) <= 30 and not (1990 <= int(m.group(2)) <= 2099)),
    ("planning portal", re.compile(r"\bPP-\d{7,8}\b"), None),
    ("wayleave", re.compile(r"\bWL\d{6}\b"), None),
    ("CRM", re.compile(r"\bCRM:\s?\d+\b"), None),
    ("utility claim", re.compile(r"\b(?:PR\d{5}|N-\d{4})\b"), None),
    ("invoice", re.compile(r"\bINV-?\d{3,4}\b", re.I), None),
    ("mast site", re.compile(r"\b[A-Z]{3}\d{3}\b(?=.{0,40}(?:mast|site|telecom|EE|H3G|Cornerstone|MBNL))", re.I), None),
    ("title", re.compile(r"\b(?:LAN?|WA|CH|MAN|GM|CU)\d{5,7}\b"), None),
]
SBI_RX = re.compile(r"\bSBI\b[^0-9]{0,40}?([12]\d{8})\b", re.I)
AGREE_RX = re.compile(r"\b(?:agreement|application)\s*(?:number|no\.?|ref(?:erence)?)?[:\s]*(\d{6,8})\b", re.I)

def extract_refs(text):
    """[(type, value)] with no duplicates."""
    out, seen, taken = [], set(), []
    for typ, rx, ok in REF_PATTERNS:
        for m in rx.finditer(text or ""):
            if ok and not ok(m): continue
            if any(a <= m.start() and m.end() <= b for a, b in taken): continue   # part of a longer reference already found
            taken.append((m.start(), m.end()))
            v = re.sub(r"\s", "", m.group(0)).upper()
            if (typ, v) not in seen: seen.add((typ, v)); out.append((typ, v))
    for m in SBI_RX.finditer(text or ""):
        if ("SBI", m.group(1)) not in seen: seen.add(("SBI", m.group(1))); out.append(("SBI", m.group(1)))
    for m in AGREE_RX.finditer(text or ""):
        if ("RPA agreement/application", m.group(1)) not in seen: seen.add(("RPA agreement/application", m.group(1))); out.append(("RPA agreement/application", m.group(1)))
    return out

# ---------------------------------------------------------------- dates and deadlines
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
DATE_RX = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?(?:\s+(\d{4}))?\b|\b(\d{1,2})[/.](\d{1,2})[/.](\d{2,4})\b", re.I)
TRIGGER_RX = re.compile(r"\b(by|before|deadline|expires?|expiry|no later than|extension of time|extended to|determination date|final reminder|must be received|due on|due by|until)\b", re.I)
def parse_date(m, ref_date):
    try:
        if m.group(2):
            d, mon = int(m.group(1)), MONTHS[m.group(2).lower()[:3]]
            y = int(m.group(3)) if m.group(3) else ref_date.year
            out = dt.date(y, mon, d)
            if not m.group(3) and out < ref_date - dt.timedelta(days=60): out = dt.date(y + 1, mon, d)
            return out
        d, mon, y = int(m.group(4)), int(m.group(5)), int(m.group(6))
        y = y + 2000 if y < 100 else y
        return dt.date(y, mon, d)
    except Exception:
        return None
def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text or "") if s.strip()]
def extract_deadlines(text, ref_date):
    """[(iso_date, trigger, sentence)] for dates within ~60 chars after a deadline word."""
    out = []
    for s in sentences(text):
        for t in TRIGGER_RX.finditer(s):
            window = s[t.start(): t.end() + 60]
            m = DATE_RX.search(window)
            if m:
                d = parse_date(m, ref_date)
                if d and dt.date(2015, 1, 1) <= d <= dt.date(2035, 1, 1): out.append((d.isoformat(), t.group(1).lower(), s[:300]))
    seen, res = set(), []
    for d, t, s in out:
        if d not in seen: seen.add(d); res.append((d, t, s))
    return res

# ---------------------------------------------------------------- keywords
def match_keywords(text, keywords):
    """keywords: [(category, phrase)] -> [(category, phrase, sentence)]"""
    out, low = [], (text or "").lower()
    for cat, ph in keywords:
        p = ph.lower()
        if p and p in low:
            sent = next((s for s in sentences(text) if p in s.lower()), "")
            out.append((cat, ph, sent[:300]))
    return out

# ---------------------------------------------------------------- body trimming
QUOTE_RX = re.compile(r"(\n\s*-{2,}\s*Original Message|\nFrom:\s.*\nSent:\s|\nOn .{5,80} wrote:|\n_{5,})", re.I)
SIGN_RX = re.compile(r"\n\s*(kind regards|best regards|regards|many thanks|thanks|cheers|yours sincerely|yours faithfully)[,.!]?\s*\n", re.I)
def trim_body(body, cap=6000):
    b = body or ""
    m = QUOTE_RX.search(b)
    if m: b = b[:m.start()]
    m = SIGN_RX.search(b)
    if m: b = b[:m.end() + 400]   # keep the name/role/phone just under the sign-off
    return re.sub(r"\n{3,}", "\n\n", b).strip()[:cap]
def compact_body(body, keyhits, cap=3000):
    """for evidence packs: start of body + any lines with keywords or dates."""
    b = body or ""
    if len(b) <= cap: return b
    head = b[:cap // 2]
    keys = [k[1].lower() for k in keyhits]
    extra = [l for l in b[cap // 2:].split("\n") if any(k in l.lower() for k in keys) or DATE_RX.search(l)]
    return (head + "\n...\n" + "\n".join(extra))[:cap]

# ---------------------------------------------------------------- roles
FREEMAIL = {"gmail.com", "googlemail.com", "hotmail.com", "hotmail.co.uk", "outlook.com", "outlook.co.uk", "live.co.uk", "live.com", "yahoo.co.uk",
            "yahoo.com", "icloud.com", "me.com", "aol.com", "btinternet.com", "btconnect.com", "sky.com", "talktalk.net", "msn.com", "gmx.co.uk", "virginmedia.com"}
@functools.lru_cache(maxsize=None)
def _role_pattern(pat):
    """(compiled domain regex, text for a '*word*' pattern or None): built once per pattern, not on every call."""
    p = pat.lower().strip()
    return re.compile("^" + re.escape(p).replace(r"\*", ".*") + "$"), (p.strip("*") if p.startswith("*") and p.endswith("*") else None)
def role_of(addr, roles, client_emails, own):
    """roles: [(pattern, role)] pattern is a domain or '*.gov.uk' or '*solicitors*' style."""
    a = (addr or "").lower(); dom = a.split("@")[-1]
    if dom == own: return "internal"
    if a in client_emails: return "client"
    for pat, role in roles:
        rx, inner = _role_pattern(pat)
        if rx.match(dom) or (inner is not None and inner in dom): return role
    if dom in FREEMAIL: return "client?"   # private address, probably the client or family
    return "other"

_ADDR_RX = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
NOISE_ADDR = re.compile(r"^(no-?reply|noreply|donotreply|do-not-reply|notifications?|newsletter|mailer|orders?|news)[\w.+-]*@", re.I)

def tab_client_emails(client_rows, own, taken=()):
    """Clients tab rows ("Client ref", "Email") -> {address: client ref}. An address on two clients, one of ours, a
    no-reply sender or one already mapped to a client (taken) is left out: existing entries win."""
    seen = collections.defaultdict(set)
    for r in client_rows:
        ref = str(r.get("Client ref") or "").strip()
        for a in _ADDR_RX.findall(str(r.get("Email") or "")):
            a = a.lower()
            if ref and not a.endswith("@" + own) and not NOISE_ADDR.search(a) and a not in taken: seen[a].add(ref)
    return {a: next(iter(cs)) for a, cs in seen.items() if len(cs) == 1}

# ---------------------------------------------------------------- linking
JOBREF_RX = re.compile(r"\bC\s?(\d{1,3})\s?-\s?(\d{1,3})\b", re.I)
CLIREF_RX = re.compile(r"\bC(\d{1,3})\b")
def apply_alias(ref, text, aliases):
    """aliases: [(from, to, only_if_text_contains)] - job- or client-level."""
    for frm, to, cond in aliases:
        if cond and cond.lower() not in (text or "").lower(): continue
        if ref == frm: return to
        if "-" not in frm and ref.split("-")[0] == frm:   # client-level alias keeps the job number
            return to + ("-" + ref.split("-")[1] if "-" in ref else "")
    return ref
LIVE_COMPLETE_DAYS = 90   # a Complete job with a file or email this recent still takes new email
ORG_WORDS = re.compile(r"\b(council|county|borough|agency|authority|government|department|ltd|limited|llp|plc|"
                       r"solicitors?|bank|trust|association|partnership)\b", re.I)   # folder words that name an organisation
CLOSE_QUIET_DAYS = 60     # a job that reached its last task is only Complete after this long with no file or email
def live(j, today=None):
    """True for a job new email may be matched to: Active, Quiet or no status yet, or Complete with activity in the last 90 days."""
    s = j.get("status")
    if s in ("Active", "Quiet (3-12 months)", "", None): return True
    # a job waiting only for its invoice to be raised or paid (shared/paid.py) is treated like Complete here
    if s in ("Complete", "To invoice", "Awaiting payment", "Payment not confirmed") and today and j.get("last_activity"):
        try: return (today - dt.date.fromisoformat(str(j["last_activity"])[:10])).days <= LIVE_COMPLETE_DAYS
        except ValueError: return False
    return False

def may_close(last_activity, today, unsent_drafts=False, unread_important=False, deadline=""):
    """A job whose last task looks done is Complete only once it has gone quiet: no file or email in the last 60 days,
    no unsent draft, no unread important mail and no deadline still to come (the NOT_READY_TO_CLOSE conditions)."""
    if unsent_drafts or unread_important: return False
    if deadline and str(deadline).strip()[:10] >= today.isoformat(): return False
    if last_activity:
        try:
            if (today - dt.date.fromisoformat(str(last_activity)[:10])).days <= CLOSE_QUIET_DAYS: return False
        except ValueError: pass
    return True

# a label that tells two jobs on one farm apart: "Building B", "Unit 3", "Plot 2", "Phase 1"
LABEL_RX = re.compile(r"\b(?:building|unit|plot|phase|barn|shed|block|lot|field|parcel)\s+(?:[a-z]|\d{1,3})\b", re.I)
FILEREF_RX = re.compile(r"(?<![A-Za-z0-9])C\s?(\d{1,3})\s?-\s?(\d{1,3})(?!\d)", re.I)   # also finds the ref in "C125x__C125-7 - ..." copies
def job_tokens(j, d, jobs):
    """Words that can name job j in an email: labels from its folder and file names (a file named after another
    job is skipped) and the property words of its folder name."""
    out = {w.lower() for w in d.get("words", ()) if len(w) >= 5}
    names = list(d.get("names", ())) + [f.get("name", "") for f in d.get("files", [])
                                         if not any(f"C{int(a)}-{int(b)}" != j and f"C{int(a)}-{int(b)}" in jobs for a, b in FILEREF_RX.findall(f.get("name", "")))]
    for nm in names:
        for m in LABEL_RX.finditer(nm): out.add(re.sub(r"\s+", " ", m.group(0).lower()))
    return out

def named_jobs(text, js, ctx):
    """The jobs of js (one client's) that the text names by a word or label no other job in js has, or by a
    reference held by that job alone among all the client's jobs."""
    js = list(js)
    if len(js) < 2: return set()
    toks = {j: ctx["tokens"](j) for j in js}
    count = collections.Counter(t for j in js for t in toks[j])
    low = (text or "").lower(); out = set()
    for j in js:
        for t in toks[j]:
            if count[t] == 1 and t in low and re.search(r"\b" + re.escape(t) + r"\b", low): out.add(j); break
    cl = ctx["jobs"][js[0]]["client"]
    for typ, v in extract_refs(text):
        on = {k for k in ctx["ref_index"].get(v, ()) if ctx["jobs"].get(k, {}).get("client") == cl}
        if len(on) == 1 and next(iter(on)) in js: out |= on   # a ref on two of the client's jobs never picks one
    return out

def body_refs(raw_body):
    """Job refs in the whole body before trim_body cuts it (a forward keeps the ref below its "From: ... Sent:" header):
    a space-separated string, kept on the message because only the trimmed body is stored."""
    seen = []
    for a, b in JOBREF_RX.findall((raw_body or "")[:20000]):
        r = f"C{int(a)}-{int(b)}"
        if r not in seen: seen.append(r)
    return " ".join(seen)

def ref_sources(msg):
    """[(where found, text)] a job ref may be read from, in the order rule 1 tries them."""
    return [("subject", msg.get("subject") or ""), ("body", (msg.get("body") or "")[:4000]),
            ("attachment name", " ".join(msg.get("attachments") or [])), ("forwarded text", msg.get("body_refs") or "")]

def explicit_job(msg, ctx):
    """Rule 1: the first job ref in the subject, the body, the attachment names, then the forwarded text, that is a known
    job -> (job, alias used) or ("", False)."""
    jobs, al = ctx["jobs"], ctx["aliases"]
    subj, body = msg.get("subject") or "", msg.get("body") or ""
    text = subj + "\n" + body
    fwd = {apply_alias(f"C{int(a)}-{int(b)}", text, al) for a, b in JOBREF_RX.findall(msg.get("body_refs") or "")} & set(jobs)
    for where, src in ref_sources(msg):
        if where == "forwarded text" and len(fwd) > 1: continue   # the whole body names two or more jobs: a digest or chain, no one job
        for a, b in JOBREF_RX.findall(src):
            r = apply_alias(f"C{int(a)}-{int(b)}", text, al)
            if r in jobs: return r, r != f"C{int(a)}-{int(b)}"
    return "", False

def attachment_ref_job(msg, ctx):
    """Rule 1a: the first job ref found in the text of an attachment (msg["att_refs"], set by the scan on unmatched mail) that is a known job."""
    for a, b in JOBREF_RX.findall(msg.get("att_refs") or ""):
        r = apply_alias(f"C{int(a)}-{int(b)}", "", ctx["aliases"])
        if r in ctx["jobs"]: return r
    return ""

def unknown_refs(messages, links, jobs, aliases, today=None, days=90):
    """Job refs that name no job on the master, never linked: [dict(message_id, ref, where_found)] for the Missed tab.
    Mail already placed by a person or a job ref (rule 0, 1 or 1a) is skipped, and mail older than `days` days
    (when `today` is given, as the attachment plan does)."""
    out, seen = [], set()
    cutoff = (today - dt.timedelta(days=days)).isoformat() if today else ""
    for mid, m in messages.items():
        if str(links.get(mid, ("", "", "", ""))[2]).startswith(("0", "1")): continue
        if cutoff and (m.get("received") or m.get("sent") or "")[:10] < cutoff: continue
        text = (m.get("subject") or "") + "\n" + (m.get("body") or "")
        srcs = ref_sources(m) + [("attachment text", m.get("att_refs") or "")]
        for where, src in srcs:
            for a, b in JOBREF_RX.findall(src):
                r = apply_alias(f"C{int(a)}-{int(b)}", text, aliases)
                if r not in jobs and (mid, r, where) not in seen:
                    seen.add((mid, r, where)); out.append(dict(message_id=mid, ref=r, where_found=where))
    return out

def attachments_done(mid, names, attachments, cache):
    """True when a job email's attachments need no pass: each has its rows in attachments, or was cached by the normal path.
    Text the unmatched path cached (an "unm:" marker) has no rows yet, so mail linked by rule 1a later still gets them (no download)."""
    return bool(names) and all(f"att:{mid}/{n}" in attachments or (f"att:{mid}/{n}" in cache and f"unm:att:{mid}/{n}" not in cache) for n in names)

ATT_TYPES = (".pdf", ".docx", ".xlsx", ".xlsm")
AUTO = re.compile(r"^(automatic reply|auto(matic)?[- ]?reply|out of (the )?office|undeliverable|delivery (status|has failed)|mail delivery|read:)", re.I)
def unmatched_attachment_plan(store, links, cache, today, cap, days=90):
    """Unmatched mail (no high/medium job link) from the last `days` days, with readable attachments, not a draft, not from a
    no-reply/bulk sender and not in Junk. -> ({message id: refs} for mail whose attachments are all cached, [ids to download],
    newest first, at most `cap`). The caller reads the ids and keeps the refs on the message as att_refs."""
    cutoff = (today - dt.timedelta(days=days)).isoformat()
    cached, to_read = {}, []
    for mid, lk in sorted(links.items(), key=lambda kv: (store.get(kv[0]) or {}).get("received") or "", reverse=True):
        m = store.get(mid)
        if not m or (lk[0] and lk[3] in ("high", "medium")) or not m.get("has_attachments") or m.get("is_draft"): continue
        if (m.get("received") or m.get("sent") or "")[:10] < cutoff: continue
        if NOISE_ADDR.search(m.get("frm") or "") or re.search(r"junk", m.get("folder") or "", re.I) or AUTO.search(m.get("subject") or ""): continue
        names = [n for n in (m.get("attachments") or []) if n.lower().endswith(ATT_TYPES)]
        if not names: continue
        if all(f"att:{mid}/{n}" in cache for n in names):
            cached[mid] = body_refs("\n".join(cache[f"att:{mid}/{n}"] or "" for n in names))
        elif len(to_read) < cap: to_read.append(mid)
    return cached, to_read

def same_work(j, ctx):
    """Job j plus the client's other live jobs of the same service: the jobs an email could mean."""
    jobs = ctx["jobs"]; d = jobs[j]
    return {j} | {k for k, e in jobs.items() if e["client"] == d["client"] and d.get("service") and e.get("service") == d.get("service") and live(e, ctx.get("today"))}

# Newsletters, marketing and statements: never about a job unless they carry its ref (printer
# statements, a farming newsletter and property alerts had become jobs' latest updates; Luke, 28 Dec 2026). Councils and the Planning Portal also
# send from no-reply addresses, and those do matter, so a no-reply sender alone is not enough.
BULK_FROM = re.compile(r"^(newsletters?|news|marketing|offers|promotions?|mailer(?!-daemon))([\d.+_-][\w.+-]*)?@|"
                       r"@([\w-]+\.)*(hp|hpsmart|instantink|hpinstantink|searchland|farmcarbontoolkit|mailchimp|mcsv|monday)\.[a-z.]+$", re.I)
BULK_BODY = re.compile(r"\bunsubscribe\b|view (this|the) (email|message|newsletter) (in|online)|manage (your )?(email )?preferences", re.I)
OFFICIAL = re.compile(r"\.gov\.uk$|planningportal", re.I)
# our own automatic summaries name many jobs and belong to none
OWN_DIGEST = re.compile(r"^(?!re:|fwd?:).*\b(planning tracker|daily (summary|brief|digest)|weekly (summary|digest))\b", re.I)

def bulk_mail(msg, known=()):
    """True for a newsletter, alert or statement. Never for a council or the Planning Portal, or a phone call. Someone
    we know (known: client and job contact addresses) may well have "unsubscribe" in a footer, so only their address counts."""
    frm = str(msg.get("frm") or "").strip().lower()
    if not frm or frm.startswith("tel:") or OFFICIAL.search(frm.split("@")[-1]): return False
    return bool(BULK_FROM.search(frm) or (frm not in known and BULK_BODY.search(msg.get("body") or "")))

def own_digest(msg, own):
    frm = str(msg.get("frm") or "").lower()
    return bool(own) and frm.endswith("@" + own) and bool(OWN_DIGEST.search(msg.get("subject") or ""))

# ---------------------------------------------------------------- what an email says about a client (guards the weak rules)
NOT_SURNAMES = {"farm", "farms", "estate", "estates", "house", "cottage", "barn", "lane", "road", "hall", "sons", "family", "company"}

def addresses_of(msg):
    return [(a or "").lower() for a in [msg.get("frm", "")] + list(msg.get("to") or []) + list(msg.get("cc") or [])]

def ref_clients(text, ctx):
    """The clients holding any known reference (council, planning, utility ...) the text quotes."""
    return {ctx["jobs"][j]["client"] for _, v in extract_refs(text) for j in ctx["ref_index"].get(v, ()) if j in ctx["jobs"]}

def says(text, words):
    low = text.lower()
    return any(w in low and re.search(r"\b" + re.escape(w) + r"\b", low) for w in words)

def about(msg, c, ctx):
    """True when the email points at client c: their address, reference, property, postcode or surname."""
    text = (msg.get("subject") or "") + "\n" + (msg.get("body") or "") + "\n" + " ".join(msg.get("attachments") or [])
    if any(ctx["addr_client"].get(a) == c for a in addresses_of(msg)) or c in ref_clients(text, ctx): return True
    if says(text, [c.lower()]): return True
    d = ctx["clients"].get(c) or {}
    if d.get("postcode") and d["postcode"].upper() in text.upper(): return True
    words = {w.lower() for k, j in ctx["jobs"].items() if j["client"] == c for w in j.get("words", ())}
    for part in re.split(r"[;|,&]", (d.get("row") or {}).get("names") or ""):
        last = (part.split() or [""])[-1].lower()
        if len(last) >= 4 and last.isalpha() and last not in NOT_SURNAMES and not ORG_WORDS.search(last): words.add(last)
    return says(text, words)

def elsewhere(msg, c, ctx):
    """True when the email says nothing of client c but does point at another client: their address, a known
    reference, their property or postcode."""
    if about(msg, c, ctx): return False
    text = (msg.get("subject") or "") + "\n" + (msg.get("body") or "")
    if any(ctx["addr_client"].get(a, c) != c for a in addresses_of(msg)) or ref_clients(text, ctx): return True
    if says(text, [w for w, j in ctx["word_job"].items() if ctx["jobs"][j]["client"] != c]): return True
    return any(pc in text.upper() and k != c for pc, k in ctx["postcode_client"].items())

def third_party(addr, ctx):
    """A contact who may serve many clients (council officer, utility, agent): not a client, family or phone number."""
    return not addr.startswith("tel:") and role_of(addr, ctx.get("roles") or [], ctx["addr_client"], ctx.get("own")) not in ("client", "client?", "internal")

def link_message(msg, ctx):
    """-> (job_ref or '', client_ref or '', rule, confidence)"""
    if msg.get("match_by") != "staff" and own_digest(msg, ctx.get("own")): return "", "", "0 our own summary", "none"
    jobs = ctx["jobs"]
    subj, body = msg.get("subject") or "", msg.get("body") or ""
    text = subj + "\n" + body
    # 0 a person said which job (or client) this is: phone calls answered on the "Calls to check" tab (calls_match.py)
    if msg.get("match_by") == "staff":
        mj, mc = msg.get("match_job") or "", msg.get("match_client") or ""
        if mj in jobs: return mj, jobs[mj]["client"], "0 staff", "high"
        if mc in ctx["clients"]: return "", mc, "0 staff (client-level)", "low"
    # 1 explicit job ref (subject first, then body)
    r, aliased = explicit_job(msg, ctx)
    if r: return r, r.split("-")[0], "1 job ref" + (" (alias)" if aliased else ""), "high"
    # 1a a job ref only in the text of an attachment (read on unmatched recent mail): medium, the file is not the email's own words
    r = attachment_ref_job(msg, ctx)
    if r: return (r, r.split("-")[0], "1a attachment ref", "medium") if live(jobs[r], ctx.get("today")) else (r, r.split("-")[0], "1a attachment ref (quiet job)", "low")
    # 2 known external refs (a ref on two or more jobs picks none: it falls through to the address rules)
    hits = collections.Counter()
    for typ, v in extract_refs(text):
        for j in ctx["ref_index"].get(v, ()): hits[j] += 1
    if len(hits) == 1:
        j = next(iter(hits)); return j, jobs[j]["client"], "2 external ref", "high"
    # 6 two or more separate signals point at one client (calls_match.signals: number, name, property, postcode, email,
    # email that week, the AI); the job from the AI, what was said, the job's timeline or the only live job
    if msg.get("match_by") == "split": return "", "", "split: a staff call placed client by client (its copies)", "none"
    if msg.get("match_by") == "signals":
        mj, mc = msg.get("match_job") or "", msg.get("match_client") or ""
        if mj in jobs: return mj, jobs[mj]["client"], "6 signals", msg.get("match_conf") or "medium"
        if mc in ctx["clients"]: return "", mc, "6 signals (client-level, job unclear)", "low"
    # 6 the AI read the call and picked a job from a short list, saying why (calls_match.py); a low guess is not used
    if msg.get("match_by") == "AI" and msg.get("match_conf") in ("high", "medium"):
        mj = msg.get("match_job") or ""
        if mj in jobs: return mj, jobs[mj]["client"], "6 AI", msg["match_conf"]
    if bulk_mail(msg, ctx["addr_client"].keys() | ctx["contact_job"].keys()):
        # an "unsubscribe" footer alone does not take a message out of a job's own thread (link_all); a bulk address does
        return "", "", "0 newsletter or alert" if BULK_FROM.search(str(msg.get("frm") or "")) else "0 newsletter footer", "none"
    # 3 addresses (client emails, per-job contacts)
    addrs = addresses_of(msg)
    theirs = {ctx["addr_client"][a] for a in addrs if a in ctx["addr_client"]}   # clients whose own address is on it
    cl = None
    for a in addrs:
        if a in ctx["contact_job"]:
            j = ctx["contact_job"][a]
            # a client's own address, or evidence for another client, beats a contact seen on one job
            if j in jobs and (not theirs or jobs[j]["client"] in theirs) and not elsewhere(msg, jobs[j]["client"], ctx):
                grp = same_work(j, ctx)
                if len(grp) == 1:
                    if third_party(a, ctx) and not about(msg, jobs[j]["client"], ctx) and not says(text, ctx["tokens"](j)):
                        return j, jobs[j]["client"], "3 job contact (nothing about this job)", "low"
                    if not live(jobs[j], ctx.get("today")): return j, jobs[j]["client"], "3 job contact (quiet job)", "low"   # weak link: never reopens it
                    return j, jobs[j]["client"], "3 job contact", "medium"
                nm = named_jobs(text, grp, ctx)   # the contact also works on a sibling job: only a job the email names
                if len(nm) == 1:
                    k = nm.pop()
                    return (k, jobs[j]["client"], "3 job contact + named", "medium") if live(jobs[k], ctx.get("today")) else (k, jobs[j]["client"], "3 job contact + named (quiet job)", "low")
                return "", jobs[j]["client"], "3 job contact (client-level, job unclear)", "low"
        if a in ctx["addr_client"]: cl = ctx["addr_client"][a]; break
    rule = "3 client address" if cl else None
    # 4 property words / postcode
    if not cl:
        low = text.lower()
        wh = {j for w, j in ctx["word_job"].items() if w in low and re.search(r"\b" + re.escape(w) + r"\b", low)}   # whole words only
        quoted = ref_clients(text, ctx)   # a known reference rules out every other client's property name or postcode
        if quoted: wh = {j for j in wh if jobs[j]["client"] in quoted}
        if len(wh) == 1:
            j = wh.pop(); return (j, jobs[j]["client"], "4 property name", "medium") if live(jobs[j], ctx.get("today")) else (j, jobs[j]["client"], "4 property name (quiet job)", "low")
        up = text.upper()   # once, not once per postcode
        for pc, c in ctx["postcode_client"].items():
            if pc in up and (not quoted or c in quoted): cl = c; rule = "4 postcode"; break
    # 5 client ref only
    if not cl:
        m = CLIREF_RX.search(subj)
        if m and f"C{int(m.group(1))}" in ctx["clients"]: cl = f"C{int(m.group(1))}"; rule = "5 client ref"
    if not cl: return "", "", "unmatched", "none"
    cands = [j for j, d in jobs.items() if d["client"] == cl and live(d, ctx.get("today"))]
    svc = ctx["classify"](subj + " " + body[:500]) if ctx.get("classify") else None
    pick = [j for j in cands if svc and jobs[j].get("service") == svc]
    if len(pick) == 1: return pick[0], cl, rule + " + service", "medium"
    if len(pick) > 1:   # two live jobs of this service (Building A / Building B): only one the email names, never a guess
        nm = named_jobs(text, pick, ctx)
        if len(nm) == 1: return nm.pop(), cl, rule + " + service + named", "medium"
        return "", cl, rule + " (client-level, job unclear)", "low"
    # no live job of this service: a quiet one (Dormant, or Complete and older) may still take the mail, as a weak link (low)
    # that never changes its status, days since activity or task timing
    quiet = [j for j, d in jobs.items() if d["client"] == cl and not live(d, ctx.get("today"))]
    qpick = [j for j in quiet if svc and jobs[j].get("service") == svc]
    if len(cands) == 1: return cands[0], cl, rule + " + only live job", "medium"   # live jobs win over a quiet one
    if len(qpick) == 1: return qpick[0], cl, rule + " + service (quiet job)", "low"
    if not cands and len(quiet) == 1: return quiet[0], cl, rule + " + only job (quiet)", "low"
    return "", cl, rule + " (client-level, job unclear)", "low"

def link_all(messages, ctx):
    links = {mid: link_message(m, ctx) for mid, m in messages.items()}
    # a person corrected this link on the "Email links to check" tab: it stands at high. A ref that is not a job on the
    # master is ignored (the normal link stays) and listed in ctx["override_rejects"] for the Missed tab.
    for mid, ref in (ctx.get("overrides") or {}).items():
        if mid not in links: continue
        if ref in ctx["jobs"]: links[mid] = (ref, ctx["jobs"][ref]["client"], "0 staff correction", "high")
        else: ctx.setdefault("override_rejects", []).append(dict(message_id=mid, job_ref=ref, reason="not a job on the master"))
    # thread inheritance: best link in a conversation applies to weaker / unmatched messages in it
    best = {}
    rank = {"high": 3, "medium": 2, "low": 1, "none": 0}
    for mid, m in messages.items():
        cid = m.get("conversation_id"); j, c, r, conf = links[mid]
        if cid and j and rank[conf] >= 2 and (cid not in best or rank[conf] > rank[best[cid][3]]): best[cid] = links[mid]
    for mid, m in messages.items():
        cid = m.get("conversation_id"); j, c, r, conf = links[mid]
        if cid in best and rank[conf] < 2 and (r == "0 newsletter footer" or not r.startswith("0 ")):
            bj, bc, br, bconf = best[cid]
            if elsewhere(m, bc, ctx): continue   # it is about another client
            sib = {k for k, d in ctx["jobs"].items() if d["client"] == bc}
            if named_jobs((m.get("subject") or "") + "\n" + (m.get("body") or ""), sib, ctx) - {bj}: continue   # it names another job itself
            links[mid] = (bj, bc, "thread (" + br + ")", "medium")
    return links

def learn_from(msg, ctx):
    """The job whose references this message may teach (rule 1 only, and only when it names one job), else ''."""
    j, _ = explicit_job(msg, ctx)
    if not j: return ""
    text = (msg.get("subject") or "") + "\n" + (msg.get("body") or "")[:4000]
    named = {apply_alias(f"C{int(a)}-{int(b)}", text, ctx["aliases"]) for a, b in JOBREF_RX.findall(text)} & set(ctx["jobs"])
    return j if named == {j} else ""   # a digest or "C125-7 / C125-8" email names several jobs: its refs belong to none

# ---------------------------------------------------------------- signatures / contacts
PHONE_RX = re.compile(r"(?<!\d)(?:\+44\s?\(?0?\)?\s?|0)(?:7\d{3}|1\d{3}|2\d|3\d{2})[\s-]?\d{3}[\s-]?\d{3,4}(?!\d)")
def phones(body):
    tail = "\n".join((body or "").splitlines()[-25:]); out = []
    for p in PHONE_RX.findall(tail):
        d = re.sub(r"\D", "", p); d = "0" + d[2:] if d.startswith("44") else d
        if d not in out and d not in OWN_NUMBERS: out.append(d)
    return out[:2]

# ---------------------------------------------------------------- main
CHASE_MAX_AGE_DAYS = 60
PLACEHOLDER_RX = re.compile(r"\[CONFIRM|\[gap|\[NEEDS LUKE|\[Luke to|delete before sending|\bXX\b|£\[", re.I)
IMPORTANT_ROLES = {"client", "client?", "council", "RPA", "RPW", "solicitor", "electricity (ENWL)", "electricity (NPg)", "gas", "transmission", "telecoms", "agent/surveyor", "developer"}

def process(messages, jobs, clients, config, today, prev_queue=None, run_changes=None):
    own = config["own_domain"]; roles = config["roles"]; keywords = config["keywords"]
    client_emails = set()
    addr_client = {}
    for c, d in clients.items():
        for e in d.get("emails", ()): client_emails.add(e.lower()); addr_client[e.lower()] = c
    # ref index from files and from previously learned refs
    ref_index = collections.defaultdict(set); ref_rows = []
    for j, d in jobs.items():
        for f in d.get("files", []):
            for typ, v in extract_refs(f["name"]):
                ref_index[v].add(j); ref_rows.append(dict(job_ref=j, type=typ, value=v, source="file: " + f["name"], date=f.get("modified", "")))
        for typ, v in d.get("known_refs", []):
            ref_index[v].add(j)
    word_job = {}
    wc = collections.defaultdict(set)
    for j, d in jobs.items():
        for w in d.get("words", ()): wc[w].add(j)
    for w, js in wc.items():
        # a single word from a folder name ("issues", "photos", "workshop") matches far too many emails: names need two words or more
        # nor an organisation's name used as a folder name ("C18-1 - Lancashire County Council"): every letter or call
        # from that council would land on that one job
        if len(js) == 1 and len(w) >= 6 and len(w.split()) >= 2 and not ORG_WORDS.search(w): word_job[w] = next(iter(js))
    postcode_client = {d["postcode"].upper(): c for c, d in clients.items() if d.get("postcode")}
    ctx = dict(roles=roles, jobs=jobs, clients=clients, aliases=config["aliases"], ref_index=ref_index, contact_job=config.get("contact_job", {}),
               addr_client=addr_client, word_job=word_job, postcode_client=postcode_client, classify=config.get("classify"), today=today, own=own,
               overrides=config.get("link_overrides", {}), override_rejects=[])
    ctx["tokens"] = functools.lru_cache(maxsize=None)(lambda j: frozenset(job_tokens(j, jobs[j], jobs)))
    # learn refs only from emails that name one job by its job ref (rule 1), never from address, postcode or thread links,
    # then link (rule 1 does not use the ref index, so one linking pass sees everything learned)
    learn = {}
    for mid, m in messages.items():
        j = learn_from(m, ctx)
        if j:
            learn[mid] = j
            for typ, v in extract_refs(m["subject"] + "\n" + (m.get("body") or "")[:4000] + "\n" + " ".join(m.get("attachments") or [])):
                ref_index[v].add(j)
    links = link_all(messages, ctx)
    # tables
    msg_rows, findings, drafts, unread, contacts, curated, kw_rows, dl_rows = [], [], [], [], {}, [], [], []
    book, staff = senders.name_book(messages.values()), config.get("staff") or []
    who_is = lambda a: role_of(a, roles, client_emails, own)
    per = collections.defaultdict(lambda: dict(msgs=[], refs=set(), deadlines=[], kws=[], drafts=[], unread=[]))
    for mid, m in messages.items():
        j, c, rule, conf = links[mid]
        text = (m.get("subject") or "") + "\n" + (m.get("body") or "")
        out = (m.get("frm") or "").lower().endswith("@" + own)
        recv = (m.get("received") or m.get("sent") or "")[:10]
        role_other = role_of(((m.get("to") or [""])[0] if out else m.get("frm")), roles, client_emails, own)
        kws = match_keywords(text, keywords)
        refs = extract_refs(text + "\n" + " ".join(m.get("attachments") or []))
        dls = extract_deadlines(m.get("body") or "", dt.date.fromisoformat(recv) if recv else today)
        msg_rows.append(dict(message_id=mid, conversation_id=m.get("conversation_id", ""), mailbox=m.get("mailbox"), folder=m.get("folder"), date=recv,
                             direction="draft" if m.get("is_draft") else ("out" if out else "in"), frm=m.get("frm"), to=";".join(m.get("to") or []), cc=";".join(m.get("cc") or []),
                             subject=(m.get("subject") or "")[:200], is_draft=m.get("is_draft"), is_read=m.get("is_read"), job_ref=j, client_ref=c,
                             link_rule=rule, link_confidence=conf, keywords=";".join(k[1] for k in kws), refs=";".join(v for _, v in refs), role=role_other,
                             from_to=senders.label(m, who_is, book, own, staff)))
        if conf == "low" or (not j and c):
            findings.append(dict(message_id=mid, date=recv, subject=m.get("subject", "")[:150], frm=m.get("frm"), client_ref=c, link_rule=rule, link_confidence=conf))
        # drafts (from isDraft, never the sender field)
        if m.get("is_draft"):
            age = (today - dt.date.fromisoformat(recv)).days if recv else ""
            ph = bool(PLACEHOLDER_RX.search(text))
            drafts.append(dict(mailbox=m.get("mailbox"), modified=recv, age_days=age, subject=(m.get("subject") or "")[:150], to=";".join(m.get("to") or []),
                               has_recipient=bool(m.get("to")), tags=";".join(m.get("categories") or []), job_ref=j, client_ref=c, link_rule=rule,
                               contains_placeholder=ph, lead=("yes" if not c else ""), preview=(m.get("body") or "")[:200]))
        if not j or conf == "low": continue   # a weak link (quiet job) is recorded in the index only: it must not move the job's last in/out, court, drafts or deadlines
        p = per[j]; p["msgs"].append((mid, kws, refs, dls))
        for t, v in refs: p["refs"].add(v); kw_rows.append(None) if False else None
        for d, trig, s in dls: p["deadlines"].append((d, trig, s, mid))
        for k in kws: kw_rows.append(dict(job_ref=j, message_id=mid, date=recv, category=k[0], phrase=k[1], sentence=k[2]))
        for d, trig, s in dls: dl_rows.append(dict(job_ref=j, deadline=d, trigger=trig, sentence=s, message_id=mid, date=recv))
        if m.get("is_draft"): p["drafts"].append((recv, bool(PLACEHOLDER_RX.search(text)), m.get("subject", "")))
        # unread important
        received_by_owner = (m.get("frm") or "").lower() != (m.get("mailbox") or "").lower()   # inbound from the mailbox owner's point of view
        if received_by_owner and not m.get("is_draft") and m.get("is_read") is False and recv:
            r_ = role_of(m.get("frm"), roles, client_emails, own)
            urgent = (m.get("importance") == "high") or bool(re.search(r"\burgent\b", m.get("subject") or "", re.I))
            if (today - dt.date.fromisoformat(recv)).days > 2 and ((r_ != "internal" and (r_.split(" (")[0] in IMPORTANT_ROLES or r_ in IMPORTANT_ROLES)) or urgent):
                p["unread"].append((recv, m.get("frm"), m.get("subject")))
                unread.append(dict(job_ref=j, mailbox=m.get("mailbox"), date=recv, frm=m.get("frm"), role=r_, subject=(m.get("subject") or "")[:150]))
        # contacts (people outside Banks)
        if not m.get("is_draft"):
            for a, nm in ([(m.get("frm"), m.get("frm_name"))] if not out else [(x, "") for x in (m.get("to") or [])]):
                a = (a or "").lower()
                if not a or a.endswith("@" + own): continue
                k = (j, a); r_ = role_of(a, roles, client_emails, own)
                cur = contacts.get(k) or dict(job_ref=j, name=nm or "", email=a, phone="", organisation=a.split("@")[-1], role=r_, first_seen=recv, last_seen=recv, source=m.get("mailbox"))
                cur["first_seen"] = min(cur["first_seen"], recv); cur["last_seen"] = max(cur["last_seen"], recv)
                if not out and not cur["phone"]: cur["phone"] = ";".join(phones(m.get("body")))
                if nm and not cur["name"]: cur["name"] = nm
                contacts[k] = cur
        # Luke's curated self-emails
        subj = m.get("subject") or ""
        if re.match(r"\s*(week ahead|planning monitor)", subj, re.I) and (m.get("frm") or "").lower() == (m.get("to") or [""])[0].lower():
            for line in (m.get("body") or "").splitlines():
                for a, b in JOBREF_RX.findall(line):
                    curated.append(dict(job_ref=f"C{int(a)}-{int(b)}", date=recv, source=subj[:80], line=line.strip()[:300]))
    # curated notes from self-emails not linked to a single job
    for mid, m in messages.items():
        subj = m.get("subject") or ""
        if re.match(r"\s*(week ahead|planning monitor)", subj, re.I) and (m.get("frm") or "").lower() in [t.lower() for t in (m.get("to") or [])]:
            recv = (m.get("received") or m.get("sent") or "")[:10]
            for line in (m.get("body") or "").splitlines():
                lu = line.upper()   # once per line, not once per reference
                js = {f"C{int(a)}-{int(b)}" for a, b in JOBREF_RX.findall(line)} | {j for v, js_ in ref_index.items() if v in lu for j in js_}
                for jr in js:
                    row = dict(job_ref=jr, date=recv, source=subj[:80], line=line.strip()[:300])
                    if row not in curated: curated.append(row)
    # cross references: a ref seen against two jobs
    ref_jobs = collections.defaultdict(set)
    for j, p in per.items():
        for v in p["refs"]: ref_jobs[v].add(j)
    for r in ref_rows: ref_jobs[r["value"]].add(r["job_ref"])
    # files whose name carries another job's ref
    file_flags = collections.defaultdict(list)
    for j, d in jobs.items():
        for f in d.get("files", []):
            for a, b in JOBREF_RX.findall(f["name"]):
                o = f"C{int(a)}-{int(b)}"
                if o != j and o in jobs: file_flags[j].append(f"file '{f['name'][:60]}' carries {o}")
    # per-job fields + flags
    fields, last_client = {}, {}
    for j, d in jobs.items():
        p = per.get(j, dict(msgs=[], refs=set(), deadlines=[], kws=[], drafts=[], unread=[]))
        ms = [messages[mid] for mid, *_ in p["msgs"] if not messages[mid].get("is_draft")]
        def is_out(m): return (m.get("frm") or "").lower().endswith("@" + own)
        ext = [m for m in ms if not (is_out(m) and all((t or "").lower().endswith("@" + own) for t in (m.get("to") or [""])))]   # drop internal-only
        ins = sorted([m for m in ext if not is_out(m)], key=lambda m: m.get("received") or "")
        outs = sorted([m for m in ext if is_out(m)], key=lambda m: m.get("sent") or m.get("received") or "")
        li, lo = (ins[-1] if ins else None), (outs[-1] if outs else None)
        lit = (li.get("received") or "") if li else ""; lot = ((lo.get("sent") or lo.get("received")) or "") if lo else ""
        lid, lod = lit[:10], lot[:10]
        lir = role_of(li.get("frm"), roles, client_emails, own) if li else ""
        lor = role_of((lo.get("to") or [""])[0], roles, client_emails, own) if lo else ""
        if lit and lit >= lot: ball = f"us (reply owed to {lir}: {li.get('frm_name') or li.get('frm')})"
        elif lod: ball = f"them ({lor}: {(lo.get('to') or [''])[0]})"
        else: ball = ""
        client_msgs = [m for m in ext if role_of(m.get("frm") if not is_out(m) else (m.get("to") or [""])[0], roles, client_emails, own) in ("client", "client?")]
        lc = max(((m.get("received") or m.get("sent") or "")[:10] for m in client_msgs), default="")
        dsc = (today - dt.date.fromisoformat(lc)).days if lc else ""
        last_client[j] = lc
        cad = config["cadence"].get(lor, config["cadence"].get(lor.split(" (")[0], config["cadence"].get("default", 14)))
        # no chase date from an email more than CHASE_MAX_AGE_DAYS old: a 2024 chase is history, not a task
        chase = (dt.date.fromisoformat(lod) + dt.timedelta(days=cad)).isoformat() if lod and not (lit and lit >= lot) and (today - dt.date.fromisoformat(lod)).days <= CHASE_MAX_AGE_DAYS else ""
        future = sorted([x for x in p["deadlines"] if x[0] >= (today - dt.timedelta(days=60)).isoformat()])
        ext_dl = next((x for x in future if x[0] >= today.isoformat()), future[-1] if future else None)
        flags = []
        kwset = {k[1].lower() for mid, kws, *_ in p["msgs"] for k in kws}
        stage = (d.get("stage") or "").lower()
        rules = [s["stage"] for s in config.get("rules", {}).get(d.get("service") or "", [])]
        sub_i = next((i for i, s in enumerate(rules) if re.search(r"submit", s, re.I)), None)
        st_i = rules.index(d.get("stage")) if d.get("stage") in rules else -1
        if sub_i is not None and st_i < sub_i and (kwset & {"validated", "acknowledgement", "recommended for approval", "approved", "granted", "refused", "decision notice"} or any(t == "planning" for mid, kws, refs, dls in p["msgs"] for t, v in refs)):
            flags.append("SUBMITTED_PER_EMAIL")
        stale = [x for x in p["drafts"] if x[0] and (today - dt.date.fromisoformat(x[0])).days > 2]
        if stale: flags.append("UNSENT_DRAFT")
        if any(x[1] for x in p["drafts"]): flags.append("DRAFT_PLACEHOLDER")
        if d.get("status") == "Complete" and (p["drafts"] or p["unread"] or (ext_dl and ext_dl[0] >= today.isoformat())): flags.append("NOT_READY_TO_CLOSE")
        rem = [(messages[mid].get("received") or "")[:10] for mid, kws, *_ in p["msgs"] if any(k[1].lower() in ("remittance", "payment made", "paid") for k in kws)]
        due = [(messages[mid].get("received") or messages[mid].get("sent") or "")[:10] for mid, kws, *_ in p["msgs"] if any(k[1].lower() in ("overdue", "re-issue the invoice") for k in kws)]
        if rem and due and max(due) > min(rem): flags.append("FEE_MAY_BE_UNPAID")
        if any(len(ref_jobs[v]) > 1 for v in p["refs"]) or any(len(ref_jobs[r["value"]]) > 1 for r in ref_rows if r["job_ref"] == j) or file_flags.get(j): flags.append("CROSS_REFERENCE")
        if ext_dl and today.isoformat() <= ext_dl[0] <= (today + dt.timedelta(days=14)).isoformat(): flags.append("DEADLINE_14D")
        if ext_dl and ext_dl[0] < today.isoformat() and not any(((m.get("sent") or m.get("received") or "")[:10] >= ext_dl[0]) for m in outs): flags.append("DEADLINE_MISSED")
        if p["unread"]: flags.append("UNREAD_IMPORTANT")
        cemails = clients.get(d["client"], {}).get("emails", set())
        diff = sorted({(m.get("frm") or "").lower() for m in ins if role_of(m.get("frm"), roles, client_emails, own) == "client?"} - set(cemails))
        if diff and cemails: flags.append("CLIENT_EMAIL_DIFFERS")
        fields[j] = dict(last_inbound=f"{lid} | {li.get('frm_name') or li.get('frm')} | {lir}" if li else "",
                         last_outbound=f"{lod} | {(lo.get('to') or [''])[0]} | {lor}" if lo else "",
                         ball_in_court=ball, days_since_client_contact=dsc, next_chase_due=chase,
                         external_deadline=f"{ext_dl[0]} | {ext_dl[2][:200]}" if ext_dl else "",
                         linked_refs=";".join(sorted(p["refs"] | {r["value"] for r in ref_rows if r["job_ref"] == j})),
                         unsent_drafts=f"{len(p['drafts'])} | oldest {min(x[0] for x in p['drafts'])}" if p["drafts"] else "",
                         unread_important=len(p["unread"]) or "", script_flags=";".join(dict.fromkeys(flags)),
                         cross_reference_detail="; ".join(file_flags.get(j, []) + [f"{v} also on {','.join(sorted(ref_jobs[v] - {j}))}" for v in sorted(p["refs"]) if len(ref_jobs[v]) > 1])[:400],
                         client_email_differs=";".join(diff))
    ref_out = list(ref_rows)
    for j, p in per.items():
        for mid, kws, refs, dls in p["msgs"]:
            m = messages[mid]
            for t, v in refs: ref_out.append(dict(job_ref=j, type=t, value=v, source="email: " + (m.get("subject") or "")[:80], date=(m.get("received") or m.get("sent") or "")[:10]))
    if callable(run_changes):   # the caller works out this run's changes from these links and flags (one pass, not two)
        run_changes = run_changes(dict(links=links, fields=fields))
    # change queue + evidence packs
    queue = list(prev_queue or [])
    done = {r["job_ref"] for r in queue if r.get("status") == "done"}
    queued_now = []
    open_rows = {r["job_ref"]: r for r in queue if r.get("status") == "queued"}
    for j, what in (run_changes or {}).items():
        if j not in jobs: continue
        if j in open_rows:   # still waiting for a deep check: add today's changes to the waiting row rather than queue it twice
            r = open_rows[j]; r["what_changed"] = ";".join(sorted(set(r["what_changed"].split(";")) | {f"{today.isoformat()}: {w}" for w in what}))[:1000]
        else:
            queued_now.append(dict(run_date=today.isoformat(), job_ref=j, what_changed=";".join(sorted(what)), status="queued", processed_date=""))
    already = {r["job_ref"] for r in queued_now} | {r["job_ref"] for r in queue if r.get("status") == "queued"}
    never = [j for j in jobs if j not in done and j not in already]
    never.sort(key=lambda j: (0 if jobs[j].get("status") == "Active" else 1 if jobs[j].get("status", "").startswith("Quiet") else 2, -len(fields[j]["script_flags"].split(";")) if fields[j]["script_flags"] else 0))
    for j in never[: int(config.get("deep_check_per_run", 15))]:
        queued_now.append(dict(run_date=today.isoformat(), job_ref=j, what_changed="never deep-checked", status="queued", processed_date=""))
    packs = {}
    for q in queued_now + [r for r in queue if r.get("status") == "queued" and r["job_ref"] in (run_changes or {})]:
        j = q["job_ref"]; d = jobs[j]; p = per.get(j, dict(msgs=[]))
        ms = sorted(p["msgs"], key=lambda x: messages[x[0]].get("received") or messages[x[0]].get("sent") or "")
        firsts = {}
        for mid, *_ in ms: firsts.setdefault(messages[mid].get("conversation_id"), mid)
        keep = [x for x in ms if x[0] in set(firsts.values())] + ms[-60:]
        seen = set(); msgs_out = []
        for mid, kws, refs, dls in keep:
            if mid in seen: continue
            seen.add(mid); m = messages[mid]
            msgs_out.append(dict(date=(m.get("received") or m.get("sent") or "")[:16], mailbox=m.get("mailbox"), folder=m.get("folder"), frm=m.get("frm"),
                                 to=m.get("to"), subject=m.get("subject"), is_draft=m.get("is_draft"), is_read=m.get("is_read"), link_rule=links[mid][2],
                                 keywords=[k[1] for k in kws], refs=[v for _, v in refs], deadlines=[x[0] for x in dls], body=compact_body(m.get("body"), kws)))
        # day counts and run dates move every day: the pack carries dates instead, so a job with no news keeps the same pack
        sf = {("last_client_contact" if k == "days_since_client_contact" else k): (last_client.get(j, "") if k == "days_since_client_contact" else v) for k, v in fields[j].items()}
        packs[j] = dict(job_ref=j, generated=today.isoformat(), reason=q["what_changed"], job={k: v for k, v in d.get("row", {}).items() if k not in PACK_MOVING},
                        client=clients.get(d["client"], {}).get("row", {}),
                        timeline=d.get("timeline", []), messages=msgs_out, curated_notes=[c for c in curated if c["job_ref"] == j],
                        references=[r for r in ref_out if r["job_ref"] == j], contacts=[c for c in contacts.values() if c["job_ref"] == j],
                        monday_updates=sorted(d.get("monday_updates", []), key=lambda u: u["date"])[-40:],
                        script_fields=sf, previous_deep_check=d.get("claude_fields", {}))
    return dict(learn_from=learn, messages=msg_rows, links=links, findings=findings, drafts=drafts, unread=unread, contacts=list(contacts.values()), curated=curated,
                keywords=kw_rows, deadlines=dl_rows, references=ref_out, fields=fields, queue=queue + queued_now, packs=packs, override_rejects=ctx["override_rejects"])

# columns of the job's register row that change every day without news (counts of days, run dates): left out of packs
PACK_MOVING = ("days_since_activity", "days_since_client_contact", "last_refreshed", "last_evidence_update")

def pack_json(pack, old_text=None):
    """Text to write for an evidence pack, or None when the file already holds the same pack apart from its
    'generated' date: rewriting it would only change the date, and a changed file uploads to SharePoint again."""
    new = json.dumps(pack, indent=1, default=str)
    if old_text:
        try:
            old = json.loads(old_text)
            cur = json.loads(new)
            if isinstance(old, dict) and {k: v for k, v in old.items() if k != "generated"} == {k: v for k, v in cur.items() if k != "generated"}:
                return None
        except ValueError:
            pass
    return new

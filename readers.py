"""Readers used by daily_scan.py: turn a document or email into facts. Pure functions, no network."""
import re, io, os, zipfile, html, shutil, subprocess, tempfile, datetime as dt, logging, warnings
OWN_NUMBERS = set()   # the firm's own phone numbers (OWN_PHONES setting): never a client's; set by daily_scan.py
logging.getLogger("pypdf").setLevel(logging.ERROR); warnings.filterwarnings("ignore")
try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None
try:
    import openpyxl
except ImportError:
    openpyxl = None

OCR_MIN_CHARS = 40   # a PDF with less text than this (spaces aside) is treated as a scan and read with OCR
def ocr_available():
    """True when the OCR tools (poppler's pdftoppm and tesseract) are installed; they are not on a normal office PC."""
    return bool(shutil.which("pdftoppm") and shutil.which("tesseract"))

def ocr_pdf(b, maxpages=None, timeout=120):
    """Text of a scanned PDF via pdftoppm + tesseract. maxpages None reads every page; timeout is per page. "" if the tools are missing or anything fails."""
    if not b or not ocr_available(): return ""
    try:
        env = dict(os.environ, OMP_THREAD_LIMIT="1")   # several attachments are read at once: one core each
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "in.pdf")
            with open(src, "wb") as f: f.write(b)
            last = ["-l", str(maxpages)] if maxpages else []
            subprocess.run(["pdftoppm", "-r", "200", "-gray", "-png", "-f", "1", *last, src, os.path.join(d, "page")],
                           check=True, capture_output=True, timeout=timeout * (maxpages or max(1, _pdf_pages(b))))
            imgs = sorted((x for x in os.listdir(d) if x.startswith("page") and x.endswith(".png")), key=lambda x: int(re.sub(r"\D", "", x) or 0))
            out = []
            for img in imgs[:maxpages]:   # [:None] is every page
                r = subprocess.run(["tesseract", os.path.join(d, img), "stdout", "-l", "eng"], capture_output=True, timeout=timeout, env=env)
                if r.returncode == 0: out.append(r.stdout.decode("utf-8", "replace"))
            return "\n".join(out).strip()
    except Exception:
        return ""

def _pdf_pages(b):
    try: return len(PdfReader(io.BytesIO(b)).pages) if PdfReader else 1
    except Exception: return 1

def _chars(t): return len(re.sub(r"\s", "", t or ""))

def text_from_bytes(name, b, maxpages=None):
    """Text of a PDF, Word or Excel file. maxpages None (the default) reads every page; every sheet and row of a workbook."""
    n = name.lower()
    try:
        if n.endswith(".pdf") and PdfReader:
            try:
                t = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(b)).pages[:maxpages])
            except Exception:
                t = ""
            if _chars(t) < OCR_MIN_CHARS:   # little or no text layer: probably a scan, so try OCR (returns "" without the tools)
                o = ocr_pdf(b, maxpages)
                if _chars(o) > _chars(t): return o
            return t
        if n.endswith(".docx"):
            x = zipfile.ZipFile(io.BytesIO(b)).read("word/document.xml").decode("utf-8", "replace")
            x = re.sub(r"<w:tab/>", " ", x); x = re.sub(r"</w:p>|<w:br/>", "\n", x)
            return html.unescape(re.sub(r"<[^>]+>", "", x))
        if n.endswith((".xlsx", ".xlsm")) and openpyxl:
            wb = openpyxl.load_workbook(io.BytesIO(b), read_only=True, data_only=True); rows = []
            for ws in wb.worksheets:
                for row in ws.iter_rows(values_only=True):
                    vals = [str(v) for v in row if v not in (None, "")]
                    if vals: rows.append(" | ".join(vals))
            return "\n".join(rows)
    except Exception:
        return ""
    return ""

# ---------- scan helpers (pure, so tests can run them without Microsoft) ----------
CLIENT_FOLDER = re.compile(r"\bC\s?(\d{1,3})(?:\s?-\s?(\d{1,3}))?", re.I)   # the same pattern as daily_scan's REF
def is_client_path(path):
    """True when a path under the Clients folder sits in a client folder ("C12 - Smith/..."). The pipeline's own files
    (master register, evidence packs, scan reports, state) live in "Banks Client Records List/...", which is not one."""
    return bool(path) and bool(CLIENT_FOLDER.match(path.split("/")[0]))

READABLE = (".pdf", ".docx", ".xlsx", ".xlsm")
def attachment_markers(mid, names, listed, cache, listing_ok=True):
    """Cache keys ("att:{mid}/{name}") for a message's readable attachments that were not read this run and never will be:
    over 15 MB, or no longer in the mailbox (the message 404s or the file is gone). An empty text is cached for them so
    the message is not listed again every run. listed: names read or reused this run. listing_ok False (Microsoft gave up)
    means nothing is marked, so a passing fault is retried next run."""
    if not listing_ok: return []
    keys = []
    for n in names or ():
        k = f"att:{mid}/{n}"
        if n.lower().endswith(READABLE) and n not in listed and k not in cache and k not in keys: keys.append(k)
    return keys

def ocr_retry_candidates(messages, links, cache, limit):
    """[(mid, job_ref, {names})]: job emails with PDF attachments cached as unreadable ("") and not yet tried with OCR
    (no "ocr:att:..." key). At most `limit` attachments, so the one-off catch-up is spread over several runs."""
    out, n = [], 0
    for mid, (j, c, r, conf) in sorted(links.items()):
        if n >= limit: break
        mm = messages.get(mid)
        if not mm or not (j and conf in ("high", "medium")): continue
        names = set()
        for nm in mm.get("attachments") or ():
            k = f"att:{mid}/{nm}"
            if n < limit and nm.lower().endswith(".pdf") and cache.get(k) == "" and "ocr:" + k not in cache and nm not in names:
                names.add(nm); n += 1
        if names: out.append((mid, j, names))
    return out

DATE = r"(\d{2}/\d{2}/\d{4})"
PC = re.compile(r"\b([A-Z]{1,2}\d[A-Z\d]?)\s?(\d[A-Z]{2})\b")
MONEY = re.compile(r"£\s?([\d,]+\.\d{2})")
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
OWN_PC = {"PR4 5JE", "BB7 1QD"}
SKIP = re.compile(r"(invoice|our ref|your ref|full name|fee account|banks chartered|grange lane, hutton|pr4 5je|vat|tel|mobile|email|www\.)", re.I)
DATEL = re.compile(r"\b\d{1,2}(st|nd|rd|th)?\s+[A-Z][a-z]+\s+\d{4}\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b")
def iso(d):
    for f in ("%d/%m/%Y", "%d %B %Y", "%d %b %Y"):
        try: return dt.datetime.strptime(re.sub(r"(?<=\d)(st|nd|rd|th)", "", d), f).date().isoformat()
        except Exception: pass
    return ""
def lines(t): return [re.sub(r"\s+", " ", l).strip() for l in t.splitlines() if l.strip()]

def address_block(t, marker=None):
    """(name, address, postcode) from the top of a letter / fee account, or None."""
    L = lines(t)[:60]; start = 0
    if marker:
        for i, l in enumerate(L):
            if marker.lower() in l.lower(): start = i; break
    for i in range(start, min(len(L), start + 15)):
        m = PC.search(L[i].upper())
        if not m: continue
        pc = f"{m.group(1)} {m.group(2)}"
        if pc in OWN_PC: continue
        L[i] = L[i][:m.end()]; block = []
        for j in range(i, max(start - 1, i - 7), -1):
            l = L[j]
            if j != i and (SKIP.search(l) or DATEL.search(l)): break
            if marker and marker.lower() in l.lower():
                l = re.split(re.escape(marker), l, flags=re.I)[-1].strip()
                if l: block.insert(0, l)
                break
            block.insert(0, l)
        if not block: continue
        return (block[0] if len(block) > 1 else "", ", ".join(block[1:]) if len(block) > 1 else block[0], pc)
    return None

def parse_invoice(t):
    """Fee Account -> dict or None."""
    if "FEE ACCOUNT" not in t.upper() or not re.search(r"Invoice (Number|Ref)", t): return None
    L = lines(t)
    inv = re.search(r"Invoice (?:Number|Ref):\s*([\w/.\-]+)", t); job = re.search(r"Our ref:\s*(C\s?\d+(?:\s?-\s?\d+)?)", t)
    d = re.search(r"\b(\d{2}/\d{2}/\d{4})\b", t)
    ab = address_block(t, "FEE ACCOUNT")
    i = next((n for n, x in enumerate(L) if x.upper().startswith("FEE ACCOUNT")), 0)
    svc = next((x for x in L[i + 1:i + 12] if x.isupper() and len(x) > 6 and not x.startswith("TO")), "")
    fee = vat = tot = ""
    vi = t.find("VAT @")
    if vi > 0:
        am = MONEY.findall(t[vi:])
        if len(am) >= 2: fee, vat = am[0], am[1]
    ti = t.rfind("TOTAL")
    if ti > 0:
        am = MONEY.findall(t[ti:]); tot = am[0] if am else ""
    f = lambda s: float(s.replace(",", "")) if s else ""
    return dict(invoice_no=inv.group(1) if inv else "", job_ref=re.sub(r"\s", "", job.group(1)) if job else "", date=iso(d.group(1)) if d else "",
                billed_to=ab[0] if ab else "", address=ab[1] if ab else "", postcode=ab[2] if ab else "", service=svc, fee=f(fee), vat=f(vat), total=f(tot))

def invoices_to_reread(invoices: dict, limit: int) -> list:
    """Fee accounts saved by the first pass ("total_gbp", no service, fee or VAT) that have not been re-read yet.
    Re-read a batch a run so the Invoices tab gets its service and VAT; "reread" marks a row already tried."""
    old = [p for p, r in sorted(invoices.items()) if r.get("total_gbp") and not r.get("service") and not r.get("reread")]
    return old[:max(0, limit)]

def merge_reread(old: dict, new: dict) -> dict:
    """A first-pass row re-read in full: keep its job ref, invoice number and payer (the first pass may have corrected them),
    take everything else from the new read, and fall back to the old values where the new read found nothing."""
    out = dict(new)
    for k in ("invoice_no", "job_ref", "billed_to", "client_ref"):
        if old.get(k): out[k] = old[k]
    for k, v in old.items():
        if k not in ("total_gbp", "reread") and v and not out.get(k): out[k] = v
    if not out.get("total") and old.get("total_gbp"): out["total"] = old["total_gbp"]
    return out

CODE = re.compile(r"\b(RP\d{1,2}|FG\d{1,2}|BN\d{1,2}|SW\d{1,2}|WN\d{1,2}|TE\d{1,2}|AC\d{1,2}|LV\d{1,2}|PA\d{1,2}|WT\d{1,2}|PS\d{1,2}|SB\d{1,2}|"
                  r"CSAM\d|SAM\d|AHL\d|IPM\d|NUM\d|CHRW\d|CLIG\d|CIPM\d|CAHL\d|CNUM\d|HRW\d|OFC\d|UPL\d{1,2}|GRH\d{1,2}|CMOR\d|PRF\d|BFS\d|WBD\d|SCR\d|SOH\d|CAGH\d|AGF\d|HEF\d|LIG\d|BND\d|ICQ\d|IGL\d|CPAC\d|PAC\d)\b")
GRANT_DOC = re.compile(r"agreement document|application summary|claim|annual declaration|sustainable farming|\bsfi\b|capital grant|grant (plan|table)|rural payments|\bsbi\b|mid ?tier|fetf|countryside stewardship", re.I)
def grant_fields(t):
    """RPA document -> fields (empty strings where absent)."""
    flat = re.sub(r"\s+", " ", t); f = {}
    m = re.search(r"Agreement Number:?\s*(\d{6,8})", flat); f["agreement_no"] = m.group(1) if m else ""
    m = re.search(r"Application (?:Number|Reference):?(.{0,220})", flat); sev = re.findall(r"(?<!\d)(\d{7})(?!\d)", m.group(1)) if m else []
    f["application_no"] = sev[0] if sev else ""
    m = re.search(r"Agreement Name:\s*(.+?)\s+(?:Agreement End Date|Agreement Start|SBI|Agreement Holder)", flat); f["agreement_name"] = m.group(1)[:120] if m else ""
    m = re.search(r"Agreement Document Type:\s*(.+?)\s+Agreement Name", flat); f["agreement_type"] = m.group(1)[:60] if m else ""
    near = re.search(r"SBI[^0-9]{0,120}?([12]\d{8})\b", flat); sbis = set(re.findall(r"\b([12]\d{8})\b", flat))
    f["sbi"] = near.group(1) if near else (sbis.pop() if len(sbis) == 1 else "")
    m = re.search(r"Agreement (?:Start|End) Date[^/]{0,80}?" + DATE + r"[^/]{0,80}?" + DATE, flat)
    f["start"], f["end"] = (sorted([iso(m.group(1)), iso(m.group(2))]) if m else ["", ""])
    m = re.search(r"Agreement Total\s*£\s?([\d,]+\.\d{2})", flat); f["agreement_total"] = m.group(1).replace(",", "") if m else ""
    sec = flat; i = re.search(r"Summary of Capital Items|Schedule of Completion|Action code", flat, re.I)
    if i: sec = flat[i.start():i.start() + 6000]
    f["items"] = ",".join(sorted(set(CODE.findall(sec))))[:200]
    comp = re.findall(r"(?:Completion Date|complete(?:d)? by|must be completed by)[^0-9]{0,40}" + DATE, flat, re.I); f["completion_by"] = max((iso(d) for d in comp), default="")
    cl = re.findall(r"(?:claim (?:by|deadline|must be (?:made|submitted) by)|submit (?:your|a) claim by)[^0-9]{0,40}" + DATE, flat, re.I); f["claim_by"] = max((iso(d) for d in cl), default="")
    f["draft"] = "yes" if re.match(r"\s*DRAFT", t) else ""
    m = re.search(r"Date Agreement Document Generated:?\s*" + DATE, flat); f["doc_date"] = iso(m.group(1)) if m else ""
    return f

PHONE = re.compile(r"(?<!\d)(?:\+44\s?\(?0?\)?\s?|0)(?:7\d{3}|1\d{3}|2\d|3\d{2})[\s-]?\d{3}[\s-]?\d{3,4}(?!\d)")
def signature(body):
    """phones and postcodes from the last 25 lines of an email body."""
    tail = "\n".join(body.splitlines()[-25:]); phones = []
    for ph in PHONE.findall(tail):
        d = re.sub(r"\D", "", ph); d = "0" + d[2:] if d.startswith("44") else d
        if d not in OWN_NUMBERS and d not in phones: phones.append(d)
    pcs = [f"{a} {b}" for a, b in PC.findall(tail.upper()) if f"{a} {b}" not in OWN_PC]
    return phones[:2], (pcs[0] if pcs else "")

def deadlines(text):
    """dates the sender asks for something 'by' / 'before' / 'deadline'."""
    out = set()
    for d in re.findall(r"(?:by|before|deadline|no later than)\s+(\d{1,2}(?:st|nd|rd|th)? (?:" + MONTHS + r") \d{4}|\d{2}/\d{2}/\d{4})", text, re.I):
        v = iso(d)
        if v: out.add(v)
    return sorted(out)

def letter_opening(t):
    """the first two sentences after 'Dear ...' in a letter, for a job card's background."""
    flat = re.sub(r"\s+", " ", t)
    m = re.search(r"Dear [^\n,]{2,40}[,\n]\s*(.{40,400}?[.!?])(\s+[^.!?]{20,300}[.!?])?", flat)
    return (m.group(1) + (m.group(2) or "")).strip() if m else ""

# ---------- hard facts about the farm / property / client, with the sentence they came from ----------
FACTS = [
 ("area", re.compile(r"\b(\d{1,4}(?:\.\d{1,2})?)\s?(acres?|hectares?|ha)\b", re.I)),
 ("field parcel", re.compile(r"\b([A-Z]{2}\d{4}\s?\d{4})\b")),
 ("SBI", re.compile(r"\bSBI[:\s]*([12]\d{8})\b", re.I)),
 ("CPH", re.compile(r"\b(\d{2}/\d{3}/\d{4})\b")),
 ("title number", re.compile(r"\b((?:LA|LAN|WA|CH|MAN|GM|CU|LAN)\d{5,7})\b")),
 ("livestock", re.compile(r"\b(\d{1,5})\s+(dairy cows|cows|cattle|ewes|sheep|lambs|heifers|beef cattle|calves|pigs|horses|hens|poultry|goats)\b", re.I)),
 ("enterprise", re.compile(r"\b(dairy|beef|sheep|arable|equestrian|livery|poultry|pig|contracting|market garden|nursery|holiday let|glamping|caravan site|solar|battery storage|wind turbine|anaerobic digest\w*|quarry|haulage|storage yard|car wash)\b", re.I)),
 ("tenure", re.compile(r"\b(owner[- ]occupied|freehold|leasehold|farm business tenancy|FBT|AHA tenancy|agricultural holdings act|grazing licence|contract farming|share farming)\b", re.I)),
 ("planning ref", re.compile(r"\b(\d{2}/\d{4}/\d{4,5}/[A-Z]{2,6}|\d{4}/\d{4,5}/[A-Z]{2,6}|PP-\d{7,8})\b")),
 ("money", re.compile(r"\b(rent|fee|valuation|market value|price|offer|compensation|claim)\b[^£\n]{0,40}£\s?([\d,]{3,}(?:\.\d{2})?)", re.I)),
 ("date deadline", re.compile(r"\b(?:by|before|deadline|no later than|expires? on|ends? on|term date)\s+(\d{1,2}(?:st|nd|rd|th)? (?:" + MONTHS + r") \d{4}|\d{2}/\d{2}/\d{4})", re.I)),
]
def facts(text, limit=40):
    """[(kind, value, sentence)] - deduplicated, with the sentence it appeared in."""
    flat = re.sub(r"\s+", " ", text or "")
    out, seen = [], set()
    for kind, rx in FACTS:
        for m in rx.finditer(flat):
            val = " ".join(g for g in m.groups() if g) if m.groups() else m.group(0)
            k = (kind, val.lower())
            if k in seen: continue
            seen.add(k)
            a = flat.rfind(". ", 0, m.start()); b = flat.find(". ", m.end())
            sent = flat[(a + 2 if a >= 0 else max(0, m.start() - 120)):(b + 1 if b >= 0 else m.end() + 120)].strip()
            out.append((kind, val, sent[:220]))
            if len(out) >= limit: return out
    return out

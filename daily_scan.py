"""
Banks Client Register - daily scan (read-only, incremental)
Reads only what changed since the last successful scan, then rebuilds the job records and timeline.
State lives in output/state.json (last scan time + SharePoint delta link). First run starts from the
existing output/files_index.csv and job_timeline.csv as the baseline.

Fixes built in:
  1. each job learns its own references (council / portal / RPA / RPW numbers, property names) and
     later emails quoting them are placed on that job;
  2. unsent drafts (Luke's Drafts folder, tagged 'Needs Luke') are read and tied to jobs;
  3. a job number used by two folders is flagged.

Writes: output/files_index.csv (updated), output/job_timeline.csv, output/jobs_progress.csv,
        output/job_refs.csv, output/drafts.csv, output/duplicates.csv, output/scan_log.txt
Usage:  python daily_scan.py            (incremental)
        python daily_scan.py --full     (re-walk everything, then continue as incremental)
"""
import csv, json, re, sys, time, collections, threading, datetime as dt
from concurrent.futures import ThreadPoolExecutor, as_completed
CACHE_LOCK = threading.Lock()   # documents, fee accounts and call notes are downloaded several at once
READ_PARALLEL = 8               # at once per kind (Microsoft allows about 4 per mailbox; files in SharePoint take more)
from pathlib import Path
from urllib.parse import quote
import msal, requests, base64
from readers import text_from_bytes, address_block, parse_invoice, invoices_to_reread, merge_reread, grant_fields, GRANT_DOC, signature, deadlines, letter_opening, facts
from readers import is_client_path, attachment_markers, ocr_retry_candidates, ocr_available
from register.rules import is_submission_file, submitted_stage_index
from register import rules as RR   # the step chains and the one check of whether a step is done
import calls as CA   # phone calls as evidence
import calls_match as CM   # which job a call is about; which numbers are whose
from shared import paid as PAID   # Complete only once every invoice is fully paid in Xero

HERE = Path(__file__).parent; OUT = HERE / "output"; OUT.mkdir(exist_ok=True)
cfg = {}
for line in (HERE / "settings.env").read_text(encoding="utf-8", errors="replace").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1); cfg[k.strip()] = v.strip()
DRIVE = cfg.get("DRIVE_ID", "b!RIw07MbkoECGamabF3Vo-LDGBpcESVFFjEDNApbmj3wt_aQn7XsCQbjt0QBC3hoV")
CLIENTS_PATH = cfg.get("CLIENTS_PATH", "Banks Chartered surveyors/Clients")
FEES_PATH = cfg.get("FEES_PATH", "Banks Chartered surveyors/Fee Accounts")
SETTINGS_FOR_AI = dict(cfg)   # main() has its own cfg() for config tables, which hides this dict there
CALL_MATCH_PER_RUN = int(cfg.get("CALL_MATCH_PER_RUN") or 200)   # calls the AI reads per run (each is read once)
CALLS_PATH = cfg.get("CALLS_PATH", "Banks Chartered surveyors/Call Transcripts")   # recorded call notes (calls.py)
OWN_PHONES = CA.own_phone_map(cfg.get("OWN_PHONES", ""), cfg.get("OWN_DOMAIN", "banks-surveyors.co.uk"))   # our own mobiles: calls to them are internal
import readers as _readers, mail_layer as _ml   # signatures never give one of our own numbers to a client
_readers.OWN_NUMBERS.update(OWN_PHONES); _ml.OWN_NUMBERS.update(OWN_PHONES)
OWN = cfg.get("OWN_DOMAIN", "banks-surveyors.co.uk")
MAILBOXES = [m.strip() for m in cfg.get("MAILBOXES", "").split(",") if m.strip()]
# Read here, not inside main(): main() has its own cfg() for the config tables, which hides this dict there.
INVOICE_BACKFILL_PER_RUN = int(cfg.get("INVOICE_BACKFILL_PER_RUN") or 300)
# One-off catch-up, also read here: PDF attachments cached as unreadable before OCR existed are read again with OCR, this many a run.
ATTACHMENT_OCR_PER_RUN = int(cfg.get("ATTACHMENT_OCR_PER_RUN") or 150)
# Unmatched mail from the last 90 days: its attachments are read for job refs, at most this many emails needing a download a run.
UNMATCHED_ATTACHMENT_DAYS = 90
ATTACHMENT_UNMATCHED_PER_RUN = int(cfg.get("ATTACHMENT_UNMATCHED_PER_RUN") or 200)
G = "https://graph.microsoft.com/v1.0"
CARD_PDF = re.compile(r"^(00 Job card - |(00 )?C\d{1,3}-\d{1,3} Context File)", re.I)   # job cards saved by cards/run_cards.py
NOW = dt.datetime.now(dt.timezone.utc).replace(microsecond=0, tzinfo=None)
TODAY = NOW.date()
LOG = open(OUT / "scan_log.txt", "a", encoding="utf-8")
def log(s):
    try: print(s, flush=True)
    except UnicodeEncodeError: print(s.encode("ascii", "replace").decode(), flush=True)
    LOG.write(f"{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} {s}\n"); LOG.flush()

app = msal.ConfidentialClientApplication(cfg["CLIENT_ID"], authority=f"https://login.microsoftonline.com/{cfg['TENANT_ID']}",
                                         client_credential=cfg["CLIENT_SECRET"])
tok = {"t": None, "e": 0}
def fresh_token(force=False):
    if force: app.remove_tokens_for_client() if hasattr(app, "remove_tokens_for_client") else None
    r = app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])
    if "access_token" not in r: sys.exit("Sign-in failed: " + r.get("error_description", ""))
    tok.update(t=r["access_token"], e=time.time() + int(r.get("expires_in", 600)))   # use the real expiry Microsoft gives us
GAVE_UP, LAST_STATUS, SCAN_NOTES = [0], [0], []   # requests that never got an answer; status of the last refused one; notes for the run report
def get(url, params=None, raw=False):
    LAST_STATUS[0] = 0
    for a in range(6):
        if time.time() > tok["e"] - 120: fresh_token()
        try:
            r = requests.get(url, params=params, headers={"Authorization": "Bearer " + tok["t"], "Prefer": 'outlook.body-content-type="text"'}, timeout=120)
        except Exception:
            time.sleep(2 ** a + 1); continue
        if r.status_code == 401: fresh_token(force=True); time.sleep(1); continue   # token expired or rejected: get a new one and retry
        if r.status_code in (429, 500, 502, 503, 504): time.sleep(int(r.headers.get("Retry-After", 2 ** a))); continue
        if r.status_code in (404, 410): LAST_STATUS[0] = r.status_code; return None
        r.raise_for_status(); return r.content if raw else r.json()
    GAVE_UP[0] += 1; log(f"  gave up after 6 tries: {url[:100]}")
    return None
def pages(url, params=None):
    d = get(url, params)
    while d:
        yield from d.get("value", [])
        nxt = d.get("@odata.nextLink"); d = get(nxt) if nxt else None

# ---------------- state ----------------
SF = OUT / "state.json"
state = json.loads(SF.read_text()) if SF.exists() else {}
FULL = "--full" in sys.argv or not state.get("delta_link")
last_scan = state.get("last_scan", "2026-11-26T00:00:00Z")
email_since = last_scan
if "--emails-since" in sys.argv:
    email_since = sys.argv[sys.argv.index("--emails-since") + 1] + "T00:00:00Z"
log(f"scan start; mode={'full' if FULL else 'incremental'}; last_scan={last_scan}")

def run():
    global save_partials, FULL
    REF = re.compile(r"\bC\s?(\d{1,3})(?:\s?-\s?(\d{1,3}))?", re.I)
    RULES = json.load(open(HERE / "job_rules.json", encoding="utf-8"))
    SERVICES = [(n, re.compile(p, re.I)) for n, p in RULES["services"]]
    def classify(folder, *more):
        for t in [folder] + list(more):
            if not t: continue
            for n, p in SERVICES:
                if p.search(t): return n.replace(" (early)", "")
        return None

    # ---------------- 1. files: baseline + delta ----------------
    files = {}   # path -> row
    fi = OUT / "files_index.csv"
    if fi.exists() and not FULL:
        for r in csv.DictReader(open(fi, encoding="utf-8")): files[r["path"]] = r
    def row_from_item(it, path):
        ref = ""; m = REF.match(path.split("/")[0])
        if m: ref = f"C{int(m.group(1))}"
        job = ""
        for p in path.split("/")[1:-1]:
            mm = REF.match(p)
            if mm and mm.group(2): job = f"C{int(mm.group(1))}-{int(mm.group(2))}"; break
        if not job:
            mm = REF.search(it["name"])
            if mm and mm.group(2): job = f"C{int(mm.group(1))}-{int(mm.group(2))}"
        by = ((it.get("lastModifiedBy") or {}).get("user") or {}).get("displayName", "")
        return dict(ref=ref, job_ref=job if job.split("-")[0] == ref else "", path=path, name=it["name"], size=it.get("size", ""),
                    modified=(it.get("lastModifiedDateTime") or "")[:10], modified_by=by, created=(it.get("createdDateTime") or "")[:10], id=it.get("id", ""))

    root = get(f"{G}/drives/{DRIVE}/root:/{CLIENTS_PATH}")
    fees_root = get(f"{G}/drives/{DRIVE}/root:/{FEES_PATH}")
    if not root: sys.exit("Clients folder not found")
    changed_paths = set(); changed_fees = {}   # fee account path -> item
    first_delta = None
    if not FULL:   # the saved "changes since" marker can expire; SharePoint then refuses it, so every folder is listed again once
        first_delta = get(state.get("delta_link") or f"{G}/drives/{DRIVE}/root/delta")
        if first_delta is None and LAST_STATUS[0] in (404, 410):
            log("SharePoint no longer accepts the saved change marker (it expired): listing every client folder again once")
            SCAN_NOTES.append("SharePoint's file-change marker had expired, so every client folder was listed again this run")
            FULL = True
        elif first_delta is None:
            SCAN_NOTES.append("SharePoint file changes could not be read this run; they will be picked up next run")
    if FULL:
        log("full walk of client folders ...")
        def walk(url, path=""):
            for it in pages(url + "/children", {"$top": "999", "$select": "id,name,size,folder,file,lastModifiedDateTime,lastModifiedBy,createdDateTime"}):
                p = f"{path}/{it['name']}" if path else it["name"]
                if "folder" in it: yield from walk(f"{G}/drives/{DRIVE}/items/{it['id']}", p)
                else: yield it, p
        files = {}; walk_gave_up = GAVE_UP[0]
        for it, p in walk(f"{G}/drives/{DRIVE}/items/{root['id']}"):
            if CARD_PDF.match(it["name"]): continue   # our own job card: not job activity
            files[p] = row_from_item(it, p); changed_paths.add(p)
            if len(files) % 1000 == 0: log(f"  {len(files)} files listed ...")
        if fees_root:
            for it, p in walk(f"{G}/drives/{DRIVE}/items/{fees_root['id']}"):
                if it["name"].lower().endswith(".docx"): changed_fees[p] = it
        if GAVE_UP[0] > walk_gave_up:   # a half-finished listing would make jobs vanish: stop here, keep yesterday's files, try again next run
            raise RuntimeError("SharePoint stopped answering while listing the client folders; nothing was changed and the next run tries again")
        delta = get(f"{G}/drives/{DRIVE}/root/delta", {"token": "latest"})
        while delta and delta.get("@odata.nextLink"): delta = get(delta["@odata.nextLink"])
        state["delta_link"] = (delta or {}).get("@odata.deltaLink"); state.setdefault("last_scan", last_scan)
        SF.write_text(json.dumps(state))
    else:
        log("reading file changes since last scan ...")
        url = state.get("delta_link") or f"{G}/drives/{DRIVE}/root/delta"
        d = first_delta; n = 0
        while d:
            for it in d.get("value", []):
                n += 1
                from urllib.parse import unquote
                pr = unquote((it.get("parentReference") or {}).get("path") or "")   # /drives/x/root:/Banks.../Clients/C12 - .../C12-1
                if "folder" in it and "deleted" not in it: continue
                if FEES_PATH in pr and "file" in it and it["name"].lower().endswith(".docx"):
                    changed_fees[pr.split(FEES_PATH + "/", 1)[-1] + "/" + it["name"]] = it; continue
                if CLIENTS_PATH + "/" not in pr and not (pr.endswith(CLIENTS_PATH) and "deleted" in it): continue
                rel = pr.split(CLIENTS_PATH + "/", 1)[1] if CLIENTS_PATH + "/" in pr else ""
                path = (rel + "/" if rel else "") + it["name"]
                if not is_client_path(path): continue   # the pipeline's own files (register, evidence packs, reports, state) are not client work
                if "deleted" in it:
                    for p in [p for p in files if p == path or files[p].get("id") == it.get("id")]: files.pop(p, None); changed_paths.add(p)
                elif "file" in it and rel and not CARD_PDF.match(it["name"]):   # our own job card is not job activity
                    files[path] = row_from_item(it, path); changed_paths.add(path)
            if d.get("@odata.deltaLink"): state["delta_link"] = d["@odata.deltaLink"]; break
            d = get(d.get("@odata.nextLink")) if d.get("@odata.nextLink") else None
        log(f"  {n} change records, {len(changed_paths)} client files changed")
    with open(fi, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["ref", "job_ref", "path", "name", "size", "modified", "modified_by", "created", "id"]); w.writeheader()
        for r in files.values(): w.writerow({k: r.get(k, "") for k in w.fieldnames})

    # ---------------- 2. jobs from folders (+ duplicate job numbers) ----------------
    jobs = {}; dupes = collections.defaultdict(set)
    for r in files.values():
        if not r["ref"]: continue
        parts = r["path"].split("/")
        for p in parts[1:-1]:
            m = REF.match(p)
            if m and m.group(2):
                jr = f"C{int(m.group(1))}-{int(m.group(2))}"
                if jr.split("-")[0] != r["ref"]: break
                j = jobs.setdefault(jr, dict(job=jr, client=r["ref"], names=set(), files=[], emails=[], refs=set(), words=set()))
                j["names"].add(p); dupes[jr].add(p); j["files"].append(r); break
        else:
            if r["job_ref"]:
                jobs.setdefault(r["job_ref"], dict(job=r["job_ref"], client=r["ref"], names=set(), files=[], emails=[], refs=set(), words=set()))["files"].append(r)
    with open(OUT / "duplicates.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["job_ref", "folders"])
        for jr, fs in sorted(dupes.items()):
            if len(fs) > 1: w.writerow([jr, " | ".join(sorted(fs))])
    STOP = {"planning", "licence", "agreement", "valuation", "grant", "capital", "the", "and", "land", "farm", "lane", "road", "application", "commercial", "lease", "tenancy", "letting", "residential", "claim", "compensation"}
    for j in jobs.values():
        j["service"] = classify(" ".join(j["names"]), " ".join(f["name"] for f in j["files"][:40]))
        for nm in j["names"]:   # property / subject words from the folder name, e.g. "Bull Brook Cottage"
            tail = re.sub(r"^C\d+\s?-\s?\d+\s?-?\s?", "", nm).lower()
            tail = re.sub(r"\b(19|20)\d{2}\b", " ", tail)
            tail = re.sub(r"\b(planning|application|licen[cs]e|agreement|commercial|residential|lease|letting|lettings|tenancy|valuation|capital|grants?|sfi|fetf|"
                          r"countryside|stewardship|mid ?tier|claim|compensation|utilities|survey|report|advice|prior approval|class [a-z]|retrospective|"
                          r"cleud|appeal|sale|agency|management|property|works|rpa|offer|annual|declaration|and|the|of|to|for)\b", " ", tail)
            tail = re.sub(r"[^a-z ]", " ", tail); tail = re.sub(r"\s+", " ", tail).strip()
            if len(tail) >= 6 and len(tail.split()) <= 6: j["words"].add(tail)
    word_clients = collections.defaultdict(set)
    for j in jobs.values():
        for wd in j["words"]: word_clients[wd].add(j["client"])
    for j in jobs.values():
        j["words"] = {wd for wd in j["words"] if len(word_clients[wd]) == 1}   # a word two clients share can't identify a job

    path_job = {}
    for j in jobs.values():
        for fr in j["files"]: path_job[fr["path"]] = j["job"]

    # ---------------- 2b. read every changed document in full ----------------
    CF = OUT / "read_cache.jsonl"; cache = {}
    if CF.exists():
        for l in open(CF, encoding="utf-8"):
            try: k, v = json.loads(l); cache[k] = v
            except Exception: pass
    cw = open(CF, "a", encoding="utf-8")
    def doc_text(base, path, name, modified):
        for k in (f"{path}@{modified}", path, "grant:" + path):   # new key, then the keys older scans used
            if k in cache:
                cache[f"{path}@{modified}"] = cache[k]; return cache[k]
        b = get(f"{G}/drives/{DRIVE}/root:/{quote(base + '/' + path)}:/content", raw=True)
        t = text_from_bytes(name, b) if b else ""
        with CACHE_LOCK: cache[f"{path}@{modified}"] = t; cw.write(json.dumps([f"{path}@{modified}", t]) + "\n"); cw.flush()
        return t
    def load_csv(p, keyf):
        d = {}
        if p.exists():
            for i, r in enumerate(csv.DictReader(open(p, encoding="utf-8"))):
                r.setdefault("file", r.get("source_file", "")); r.setdefault("client_ref", r.get("ref", "")); r.setdefault("modified", r.get("doc_date", ""))
                try: k = keyf(r) or str(i)
                except Exception: k = str(i)
                d[k] = r
        return d
    invoices = load_csv(OUT / "invoices.csv", lambda r: r["file"])
    grant_docs = load_csv(OUT / "grant_docs.csv", lambda r: r["file"])
    addresses = load_csv(OUT / "addresses.csv", lambda r: r["file"])
    backgrounds = load_csv(OUT / "job_background.csv", lambda r: r["job_ref"])
    fact_rows = load_csv(OUT / "facts.csv", lambda r: r["file"] + "|" + r["kind"] + "|" + r["value"].lower())
    unreadable = load_csv(OUT / "unreadable.csv", lambda r: r["file"])
    attachments = load_csv(OUT / "attachments.csv", lambda r: r["key"])
    docrefs = collections.defaultdict(set)
    READ = (".pdf", ".docx", ".xlsx", ".xlsm")
    for p, r in files.items():   # anything never read yet is read now (resumes an interrupted first pass)
        if r["ref"] and r["name"].lower().endswith(READ) and not any(k in cache for k in (f"{p}@{r['modified']}", p, "grant:" + p)):
            changed_paths.add(p)
    if not FULL and fees_root and not (OUT / "invoices.csv").exists():
        for it in pages(f"{G}/drives/{DRIVE}/items/{fees_root['id']}/children", {"$top": "999", "$select": "id,name,folder"}):
            if "folder" in it:
                for f2 in pages(f"{G}/drives/{DRIVE}/items/{it['id']}/children", {"$top": "999", "$select": "id,name,lastModifiedDateTime,file"}):
                    if f2["name"].lower().endswith(".docx"): changed_fees[it["name"] + "/" + f2["name"]] = f2
    # One-off backfill: fee accounts saved by the first pass have a total but no service, fee or VAT. Re-read a batch a run.
    # Their jobs are not marked changed, so no AI card is rewritten for them.
    backfill = set()
    if not FULL and fees_root:
        for p_ in invoices_to_reread(invoices, INVOICE_BACKFILL_PER_RUN):
            invoices[p_]["reread"] = dt.date.today().isoformat()   # tried once; a file that is gone or unreadable is not tried again
            if p_ in changed_fees: continue
            it = get(f"{G}/drives/{DRIVE}/root:/{quote(FEES_PATH + '/' + p_)}")
            if it and "file" in it: changed_fees[p_] = it; backfill.add(p_)
        if backfill: log(f"  {len(backfill)} older fee accounts queued to re-read for their service and VAT")
    LETTER = re.compile(r"letter|terms|engagement|report|statement|advice|notice|heads of terms|licence|lease|tenancy|agreement", re.I)
    def save_csv(p, rows):
        rows = [r for r in rows if r]
        if not rows: return
        cols = []
        for r in rows:
            for k in r: cols.append(k) if k not in cols else None
        with open(p, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows({k: r.get(k, "") for k in cols} for r in rows)
    def save_partials():
        save_csv(OUT / "invoices.csv", list(invoices.values())); save_csv(OUT / "grant_docs.csv", list(grant_docs.values()))
        save_csv(OUT / "addresses.csv", list(addresses.values())); save_csv(OUT / "job_background.csv", list(backgrounds.values()))
        save_csv(OUT / "facts.csv", list(fact_rows.values())); save_csv(OUT / "unreadable.csv", list(unreadable.values()))
        save_csv(OUT / "attachments.csv", list(attachments.values()))
    to_read = [p for p in sorted(changed_paths) if files.get(p) and files[p]["ref"] and files[p]["name"].lower().endswith(READ) and int(files[p].get("size") or 0) <= 15_000_000]
    log(f"  {len(to_read)} documents to read ({sum(1 for p in to_read if any(k in cache for k in (f'{p}@{files[p]['modified']}', p, 'grant:' + p)))} already cached)")
    n_read = 0; n_fail = 0; t0 = time.time()
    def read_doc(p):   # several at once (the downloads are the slow part); the texts are used in order below
        try: return p, doc_text(CLIENTS_PATH, p, files[p]["name"], files[p]["modified"]), None
        except Exception as e: return p, None, e
    with ThreadPoolExecutor(max_workers=READ_PARALLEL) as pool_: doc_res = {p: (t, e) for p, t, e in pool_.map(read_doc, to_read)}
    for p in to_read:
        r = files[p]
        t, e = doc_res[p]
        if e is not None:
            n_fail += 1; log(f"  skipped {r['name']}: {str(e)[:80]}"); continue
        n_read += 1
        if n_read % 100 == 0:
            rate = n_read / max(1, time.time() - t0); left = int((len(to_read) - n_read) / max(rate, 0.01) / 60)
            log(f"  {n_read}/{len(to_read)} documents read, about {left} min left"); save_partials()
        if not t: continue
        jr = path_job.get(p, "")
        docrefs[jr or r["ref"]].add("TEXT:" + p)
        if GRANT_DOC.search(r["name"]) or GRANT_DOC.search(t[:300]):
            gf = grant_fields(t)
            if any(gf[k] for k in ("agreement_no", "application_no", "sbi", "agreement_total", "start")):
                grant_docs[p] = dict(client_ref=r["ref"], job_ref=jr, file=p, modified=r["modified"], **gf)
        for kind, val, sent in facts(t):
            fact_rows[p + "|" + kind + "|" + val.lower()] = dict(client_ref=r["ref"], job_ref=jr, kind=kind, value=val, evidence=sent, file=p, modified=r["modified"])
        if LETTER.search(r["name"]):
            ab = address_block(t)
            if ab and ab[2]: addresses[p] = dict(client_ref=r["ref"], job_ref=jr, name_on_document=ab[0], address=ab[1], postcode=ab[2], file=p, modified=r["modified"], kind="letter")
            op = letter_opening(t)
            if op and jr and (jr not in backgrounds or r["modified"] >= backgrounds[jr]["date"]):
                backgrounds[jr] = dict(job_ref=jr, date=r["modified"], source=r["name"], opening=op[:400])
    log(f"  {len(changed_fees)} fee accounts to read")
    def read_fee(p_it):   # several at once, as for the documents above
        p, it = p_it; key_ = f"fee:{p}@{(it.get('lastModifiedDateTime') or '')[:10]}"
        if key_ in cache: return p, cache[key_], None
        try:
            b = get(f"{G}/drives/{DRIVE}/items/{it['id']}/content", raw=True) if "id" in it else None
            t = text_from_bytes(it["name"], b) if b else ""
            with CACHE_LOCK: cache[key_] = t; cw.write(json.dumps([key_, t]) + "\n"); cw.flush()
            return p, t, None
        except Exception as e: return p, None, e
    with ThreadPoolExecutor(max_workers=READ_PARALLEL) as pool_: fee_res = {p: (t, e) for p, t, e in pool_.map(read_fee, sorted(changed_fees.items()))}
    for n, (p, it) in enumerate(sorted(changed_fees.items()), 1):
        try:
            t, e = fee_res[p]
            if e is not None: raise e
            inv = parse_invoice(t) if t else None
            if inv:
                row = dict(file=p, modified=(it.get("lastModifiedDateTime") or "")[:10], **{k: ("" if v is None else v) for k, v in inv.items()})
                invoices[p] = merge_reread(invoices[p], row) if p in backfill and p in invoices else row
        except Exception as e:
            n_fail += 1; log(f"  skipped fee account {it.get('name', p)}: {str(e)[:80]}")
        if n % 100 == 0: log(f"  {n}/{len(changed_fees)} fee accounts read"); save_partials()
    log(f"  read {n_read} documents and {len(changed_fees)} fee accounts in full; {n_fail} skipped")
    save_partials()

    # ---------------- 3. references a job has learned (fix 1) ----------------
    REFPAT = [re.compile(r"\b\d{2}/\d{4,5}/[A-Z]{2,6}\b"), re.compile(r"\b\d{4}/\d{4,5}/[A-Z]{2,6}\b"), re.compile(r"\bPP-\d{7,8}\b"),
              re.compile(r"\b[A-Z]{2,4}:?[A-Z]{2,4}\d{4}\.\d{4}\b"), re.compile(r"\b(?:agreement|application)\s*(?:number|no\.?|ref(?:erence)?)?[:\s]*(\d{7})\b", re.I),
              re.compile(r"\bWA\d{6}\b"), re.compile(r"\bLAN?\d{5,6}\b")]
    def find_refs(text):
        out = set()
        for p in REFPAT:
            for m in p.finditer(text or ""):
                out.add((m.group(1) if m.groups() else m.group(0)).upper())
        return out
    rf = OUT / "job_refs.csv"
    if rf.exists():   # an old, never-rewritten list: a ref it gives to more than one job was learned from a wrong link
        old_refs = [r for r in csv.DictReader(open(rf, encoding="utf-8")) if not r["reference"].startswith("WORD:")]
        on_jobs = collections.Counter(ref_ for ref_, _ in {(r["reference"], r["job_ref"]) for r in old_refs})
        for r in old_refs:
            if r["job_ref"] in jobs and on_jobs[r["reference"]] == 1: jobs[r["job_ref"]]["refs"].add(r["reference"])
    for j in jobs.values():
        for fr in j["files"]: j["refs"] |= find_refs(fr["name"])
        for marker in docrefs.get(j["job"], set()):
            p = marker[5:]; r = files.get(p)
            if r: j["refs"] |= find_refs(cache.get(f"{p}@{r['modified']}", "")[:3000])

    # ---------------- 4. emails since last scan, incl. drafts (fix 2) ----------------
    known = {}
    for row in csv.DictReader(open(HERE / "clients.csv", encoding="utf-8")):
        for e in (row.get("emails") or "").split(";"):
            if e: known[e.lower()] = row["ref"]
    enr = OUT / "enrichment.csv"
    if enr.exists():
        for row in csv.DictReader(open(enr, encoding="utf-8")):
            m = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", row["value"])
            if m and row["confidence"] in ("high", "medium") and "third party" not in row["value"]: known.setdefault(m.group(0).lower(), row["ref"])
    tl = OUT / "job_timeline.csv"
    old_tl = list(csv.DictReader(open(tl, encoding="utf-8"))) if tl.exists() else []
    import mail_layer as ML
    AUTO = ML.AUTO   # one copy of the auto-reply subject test, in mail_layer
    # ---- config tables (yellow tables; edit the CSVs in config/) ----
    def cfg(name):
        p = HERE / "config" / f"{name}.csv"
        return list(csv.DictReader(open(p, encoding="utf-8"))) if p.exists() else []
    SET = {r["setting"]: r["value"] for r in cfg("settings")}
    CONF = dict(own_domain=OWN, aliases=[(r["from_ref"], r["to_ref"], r.get("only_if_text_contains", "")) for r in cfg("ref_aliases")],
                keywords=[(r["category"], r["phrase"]) for r in cfg("keywords")], roles=[(r["domain_pattern"], r["role"]) for r in cfg("domain_roles")],
                cadence={r["role"]: int(r["days"]) for r in cfg("chase_cadence")}, deep_check_per_run=int(SET.get("deep_check_per_run", 15)),
                rules=RULES["rules"], classify=lambda t: classify(t),
                link_overrides={r["message_id"]: r["job_ref"] for r in cfg("link_overrides") if r.get("message_id") and r.get("job_ref")},
                staff=[r["name"].strip() for r in cfg("staff") if (r.get("name") or "").strip()])
    # ---- mail store: every message in every folder of each mailbox, full history, updated incrementally ----
    MS = OUT / "messages.jsonl"; store = {}
    if MS.exists():
        for l in open(MS, encoding="utf-8"):
            try: mm = json.loads(l); store[mm["id"]] = mm
            except Exception: pass
    def save_store():
        tmp = OUT / "messages.jsonl.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            for mm in store.values(): f.write(json.dumps(mm) + "\n")
        tmp.replace(MS)
    mail_from = email_since
    if not state.get("mail_history_done"):   # until one full history pass has finished, keep collecting from the start date
        store_has_history = False
    else:
        store_has_history = True
    if not store or not store_has_history:
        mail_from = SET.get("mail_history_from", "2024-01-01") + "T00:00:00Z"
        log(f"mail store empty: collecting all mail since {mail_from[:10]} (one-off, may take a while)")
    SKIPF = re.compile(r"deleted items|junk|clutter|conversation history|sync issues|outbox|rss", re.I)
    SEL = ("id,internetMessageId,conversationId,parentFolderId,sentDateTime,receivedDateTime,from,toRecipients,ccRecipients,subject,"
           "isDraft,isRead,hasAttachments,importance,categories,flag,uniqueBody")
    fetched_now, per_mailbox, run_errors = set(), {}, []
    mail_ok, inc_from = set(), {}   # mailboxes read all the way through this run; where each one's recent-mail read started
    def addrs(lst): return [((r.get("emailAddress") or {}).get("address") or "").lower() for r in (lst or []) if (r.get("emailAddress") or {}).get("address")]
    for mb in MAILBOXES:
        folders = {}
        try:
            def walkf(url, prefix=""):
                for f in pages(url, {"$top": "100", "$select": "id,displayName,childFolderCount"}):
                    nm = (prefix + "/" if prefix else "") + f["displayName"]; folders[f["id"]] = nm
                    if f.get("childFolderCount"): walkf(f"{G}/users/{mb}/mailFolders/{f['id']}/childFolders", nm)
            walkf(f"{G}/users/{mb}/mailFolders")
        except Exception as e:
            log(f"  could not list folders in {mb}: {str(e)[:80]}")
        mb_since = min(email_since, state.get("mail_since", {}).get(mb, email_since))   # a mailbox not fully read last time starts where it stopped
        hist = state.setdefault("mail_history", {})   # per mailbox: {"done": bool, "resume": nextLink}
        if mail_from != email_since and hist.get(mb, {}).get("done"):
            log(f"  {mb}: history already collected, skipping to recent mail"); mb_from = mb_since
        else:
            mb_from = mail_from if mail_from != email_since else mb_since
        if mb_from == mb_since: inc_from[mb] = mb_from
        log(f"mail in {mb} changed since {mb_from[:10]} ({len(folders)} folders) ...")
        n = 0; mb_ok, gave_before = True, GAVE_UP[0]
        try:
            params = {"$select": SEL, "$top": "100", "$filter": f"lastModifiedDateTime ge {mb_from}", "$expand": "attachments($select=name,size)"}
            resume = hist.get(mb, {}).get("resume") if mb_from == mail_from and mail_from != email_since else None
            first = get(resume) if resume else None
            if resume and first: log(f"  {mb}: resuming where the last run stopped")
            if not first:
                try:
                    first = get(f"{G}/users/{mb}/messages", params)
                except Exception:
                    params.pop("$expand"); first = get(f"{G}/users/{mb}/messages", params)   # older servers: no attachment names in the list
            d0 = first
            while d0:
                for m in d0.get("value", []):
                    n += 1
                    fold = folders.get(m.get("parentFolderId"), "")
                    if SKIPF.search(fold):
                        old_m = store.get(m["id"])   # a message we hold has moved to Deleted Items / Junk (nothing is written to the mailbox)
                        if old_m and old_m.get("is_draft"): store.pop(m["id"], None)   # a deleted draft was never sent: no UNSENT_DRAFT for it
                        elif old_m: old_m["folder"] = fold
                        continue
                    subj = m.get("subject") or ""
                    if AUTO.search(subj): continue
                    frm = (((m.get("from") or {}).get("emailAddress") or {}).get("address") or "").lower()
                    store[m["id"]] = dict(id=m["id"], internet_id=m.get("internetMessageId", ""), conversation_id=m.get("conversationId", ""), mailbox=mb, folder=fold,
                                          sent=m.get("sentDateTime") or "", received=m.get("receivedDateTime") or "", frm=frm,
                                          frm_name=(((m.get("from") or {}).get("emailAddress") or {}).get("name") or ""), to=addrs(m.get("toRecipients")),
                                          cc=addrs(m.get("ccRecipients")), subject=subj, body=ML.trim_body(((m.get("uniqueBody") or {}).get("content") or "")),
                                          body_refs=ML.body_refs(((m.get("uniqueBody") or {}).get("content") or "")),
                                          is_draft=bool(m.get("isDraft")), is_read=m.get("isRead"), has_attachments=bool(m.get("hasAttachments")),
                                          attachments=[a.get("name", "") for a in (m.get("attachments") or [])], importance=m.get("importance", ""),
                                          categories=m.get("categories") or [], flag=(m.get("flag") or {}).get("flagStatus", ""))
                    fetched_now.add(m["id"])
                nxt = d0.get("@odata.nextLink")
                if n % 500 < 100:   # roughly every 500 messages: save mail and the page to resume from
                    save_store()
                    if mb_from == mail_from and mail_from != email_since: hist[mb] = dict(done=False, resume=nxt); SF.write_text(json.dumps(state))
                    log(f"  {mb}: {n} messages ...")
                d0 = get(nxt) if nxt else None
            if mb_from == mail_from and mail_from != email_since: hist[mb] = dict(done=True, resume=None); SF.write_text(json.dumps(state))
        except Exception as e:
            mb_ok = False
            log(f"  problem reading {mb}, carrying on: {str(e)[:100]}"); run_errors.append(f"{mb}: {str(e)[:80]}")
        per_mailbox[mb] = n; log(f"  {mb}: {n} messages changed")
        if mb_ok and GAVE_UP[0] == gave_before: mail_ok.add(mb)
        else: SCAN_NOTES.append(f"{mb}: mail not fully read this run; the next run reads it again from {mb_from[:16].replace('T', ' ')}")
    save_store()
    if all(state.get("mail_history", {}).get(mb, {}).get("done") for mb in MAILBOXES): state["mail_history_done"] = True; SF.write_text(json.dumps(state))
    # ---- phone calls (calls.py): call notes in SharePoint, read only. Only a note that is new or changed since the
    # last run (its eTag) is downloaded; each becomes one entry in the mail store, linked like an email ----
    calls_seen = state.setdefault("calls_seen", {})   # SharePoint item id -> eTag of the note last read
    try:
        gave_calls = GAVE_UP[0]
        croot = get(f"{G}/drives/{DRIVE}/root:/{CALLS_PATH}")
        found, n_new, calls_ok = {}, 0, croot is not None
        def walk_calls(item_id):
            for it in pages(f"{G}/drives/{DRIVE}/items/{item_id}/children", {"$top": 200, "$select": "id,name,eTag,folder,file"}):
                if "folder" in it: walk_calls(it["id"])
                elif it["name"].lower().endswith(".md"): found[it["id"]] = it
        if croot: walk_calls(croot["id"])
        need_ = [iid for iid, it in found.items() if not (calls_seen.get(iid) == it.get("eTag") and (CA.CALL_PREFIX + iid in store or not CA.NAME_RX.match(it["name"])))]
        with ThreadPoolExecutor(max_workers=READ_PARALLEL) as pool_:   # new or changed notes, several at once
            got_ = dict(zip(need_, pool_.map(lambda i: get(f"{G}/drives/{DRIVE}/items/{i}/content", raw=True), need_)))
        for iid in need_:
            it = found[iid]
            raw_ = got_[iid]
            if raw_ is None: calls_ok = False; continue   # tried again next run
            m_ = CA.to_message(iid, it["name"], raw_.decode("utf-8", "replace"), OWN, OWN_PHONES)
            if m_: store[m_["id"]] = m_; fetched_now.add(m_["id"]); n_new += 1
            calls_seen[iid] = it.get("eTag")
        if croot and GAVE_UP[0] == gave_calls:   # a note deleted in SharePoint leaves the store (only after a full listing)
            for k in [k for k in store if k.startswith(CA.CALL_PREFIX) and k[len(CA.CALL_PREFIX):] not in found]: store.pop(k, None)
            for k in [k for k in calls_seen if k not in found]: calls_seen.pop(k, None)
        save_store(); SF.write_text(json.dumps(state))
        log(f"  calls: {len(found)} call notes, {n_new} new or changed read" + ("" if calls_ok else " (some not read: tried again next run)"))
        if not croot: SCAN_NOTES.append(f"calls: folder '{CALLS_PATH}' not found, no calls read")
    except Exception as e:
        log(f"  problem reading call notes, carrying on: {str(e)[:100]}"); run_errors.append(f"calls: {str(e)[:80]}")
    # ---- inputs for the evidence layer ----
    clients_ml = {}
    for row in csv.DictReader(open(HERE / "clients.csv", encoding="utf-8")):
        clients_ml[row["ref"]] = dict(emails={e.lower() for e in (row.get("emails") or "").split(";") if e}, postcode="", row=row)
    for ad in addresses.values():
        c = ad.get("client_ref") or ""
        if c in clients_ml and ad.get("postcode") and not clients_ml[c]["postcode"]: clients_ml[c]["postcode"] = ad["postcode"]
    prev_rows = load_csv(OUT / "jobs_progress.csv", lambda r: r["job_ref"])
    prev_contacts = list(csv.DictReader(open(OUT / "job_contacts.csv", encoding="utf-8"))) if (OUT / "job_contacts.csv").exists() else []
    # a client's phone number works like its email address ("tel:07700900461"): from the register's Clients tab and
    # the job contacts whose role is client (calls.phone_book). Council and other third-party numbers are not used.
    client_rows = []
    try:
        import openpyxl
        lx = OUT / "register" / "live.xlsx"
        if lx.exists():
            wb_ = openpyxl.load_workbook(lx, read_only=True)
            if "Clients" in wb_.sheetnames:
                it_ = wb_["Clients"].iter_rows(values_only=True); h_ = next(it_, ())
                client_rows = [dict(zip(h_, r_)) for r_ in it_]
            wb_.close()
    except Exception as e:
        log(f"  could not read client phone numbers from the register, carrying on: {str(e)[:100]}")
    # plus what staff answered on the "Calls to check" tab and the numbers learned from calls placed for certain
    # (calls_match.py: staff answers win; a number learned on two clients is nobody's)
    call_answers, answer_nums = CM.load_answers(OUT / "call_answers.csv")
    learned_numbers = CM.load_book(OUT / "phone_book.csv")
    book = CM.tel_map(CA.phone_book(client_rows, prev_contacts, set(OWN_PHONES)), learned_numbers, answer_nums, set(OWN_PHONES))
    for t_, c_ in book.items():
        if c_ in clients_ml: clients_ml[c_]["emails"].add(t_)
    # Clients-tab email addresses are client addresses too (rule 3, client level); existing addresses win
    try:
        taken_ = {e_ for d_ in clients_ml.values() for e_ in d_["emails"]}
        tab_ = ML.tab_client_emails(client_rows, OWN, taken_)
        n_tab = 0
        for e_, c_ in tab_.items():
            if c_ in clients_ml: clients_ml[c_]["emails"].add(e_); n_tab += 1
        log(f"  mail: {n_tab} client addresses from the register's Clients tab")
    except Exception as e:
        log(f"  could not use Clients-tab addresses, carrying on: {str(e)[:100]}")
    log(f"  calls: {len(book)} client phone numbers known ({len(answer_nums)} from staff answers, {len(learned_numbers)} learned from calls)")
    cj = collections.defaultdict(set)
    for c in prev_contacts:
        if c["email"].startswith(CA.TEL) and c.get("role") != "client": continue   # a switchboard serves many jobs
        if not c["email"].endswith("@" + OWN): cj[c["email"]].add(c["job_ref"])
    CONF["contact_job"] = {e: next(iter(js)) for e, js in cj.items() if len(js) == 1}
    def file_stage(svc, name, path=""):
        """The furthest step this file proves (register/rules.py step_for), as its job_rules.json entry."""
        rules_ = RULES["rules"].get(svc or "", [])
        i = RR.step_for(svc or "", "file", name)
        hit = rules_[i] if i is not None and i < len(rules_) else None
        if hit and is_submission_file(path, name):   # a paper in the submission set ("10 Appeal Decision ...") shows only that it was submitted
            cap = submitted_stage_index([st["stage"] for st in rules_])
            if hit["order"] > cap: hit = rules_[cap]
        return hit
    prior = collections.defaultdict(lambda: dict(last="", draft=False))   # last run's email events, before this run's mail is linked
    for t in old_tl:
        if t.get("event", "").startswith("email"): prior[t["job_ref"]]["last"] = max(prior[t["job_ref"]]["last"], t.get("date", ""))
        elif t.get("event") == "draft": prior[t["job_ref"]]["draft"] = True
    jobs_ml = {}
    xero_paid = PAID.load()   # Complete needs every invoice fully paid in Xero (shared/paid.py)
    old_inv = collections.defaultdict(list)
    for v in invoices.values():
        if v.get("job_ref"): old_inv[v["job_ref"].replace(" ", "")].append((v.get("invoice_no") or "", v.get("date") or ""))
    for jr, j in jobs.items():
        rules_ = RULES["rules"].get(j["service"] or "", [])
        top = max((st["order"] for st in (file_stage(j["service"], f["name"], f["path"]) for f in j["files"]) if st), default=None)
        last_f = max((f["modified"] for f in j["files"]), default="")
        days_f = (TODAY - dt.date.fromisoformat(last_f)).days if last_f else 9999
        pr_ = prev_rows.get(jr, {})
        last_act = max(last_f, prior[jr]["last"], (pr_.get("last_email_in") or "")[:10], (pr_.get("last_email_out") or "")[:10])
        final = bool(rules_) and top == len(rules_) - 1
        # last task done is not enough: a job with a file or email in the last 60 days, an unsent draft, unread important
        # mail or a deadline to come is not Complete; it then takes its status from its last file or email
        closed = final and ML.may_close(last_act, TODAY, prior[jr]["draft"] or bool(pr_.get("unsent_drafts")), bool(pr_.get("unread_important")),
                                        (pr_.get("external_deadline") or "").split("|")[0])
        if final and not closed and last_act: days_f = (TODAY - dt.date.fromisoformat(last_act)).days
        jobs_ml[jr] = dict(client=j["client"], service=j["service"], stage=rules_[top]["stage"] if top is not None and rules_ else "",
                           status=(PAID.payment_state(jr, xero_paid, old_inv.get(jr, []))[0] if closed else "Active" if days_f <= 90 else "Quiet (3-12 months)" if days_f <= 365 else "Dormant"),
                           last_activity=last_act, names=sorted(j["names"]), files=j["files"], words=j["words"], known_refs=[("learned", r_) for r_ in j["refs"]], row=prev_rows.get(jr, {}),
                           timeline=sorted([dict(date=f["modified"], event="file", detail=f["name"]) for f in j["files"]], key=lambda e: e["date"])[-80:]
                                    + [dict(date=v.get("date", ""), event="invoice", detail=f"Invoice {v.get('invoice_no', '')} £{v.get('total', '')} to {v.get('billed_to', '')}")
                                       for v in invoices.values() if (v.get("job_ref") or "").replace(" ", "") == jr])
    mu_p = OUT / "monday_updates.csv"
    mon_up = list(csv.DictReader(open(mu_p, encoding="utf-8"))) if mu_p.exists() else []
    for u in mon_up:
        if u["job_ref"] in jobs_ml: jobs_ml[u["job_ref"]].setdefault("monday_updates", []).append(dict(date=u["date"], author=u["author"], text=u["text"], reply_to=u["reply_to"]))
    # ---- link, extract, flag (pass 1 to learn links, pass 2 with this run's changes queued) ----
    log(f"matching {len(store)} messages to {len(jobs_ml)} jobs (a few minutes; no progress lines during this step) ...")
    changes = collections.defaultdict(set)
    def run_changes(r0):   # ML.process calls this once links and flags are known, before it builds the queue and packs (one pass, not two)
        log(f"  matched: {sum(1 for v in r0['links'].values() if v[0] and v[3] in ('high', 'medium'))} messages linked to jobs")
        for mid in fetched_now:
            if mid not in store: continue   # a deleted draft dropped from the store above
            j_, c_, r_, conf_ = r0["links"].get(mid, ("", "", "", ""))
            if j_ and conf_ in ("high", "medium"):
                mm = store[mid]; changes[j_].add("new draft" if mm["is_draft"] else ("new email out" if mm["frm"].endswith("@" + OWN) else "new email in"))
        for p_ in changed_paths:
            if p_ in path_job: changes[path_job[p_]].add("new file")
        for u in mon_up:
            if u["job_ref"] in jobs and u["date"] >= last_scan[:19]: changes[u["job_ref"]].add("Monday update")
        for p_ in changed_fees:
            if p_ in backfill: continue   # a re-read for service and VAT is not new work on the job
            v = invoices.get(p_) or {}
            if (v.get("job_ref") or "") in jobs: changes[v["job_ref"]].add("invoice")
        for jr, fld in r0["fields"].items():
            before = set((prev_rows.get(jr, {}).get("script_flags") or "").split(";")) - {""}
            new = set(fld["script_flags"].split(";")) - {""} - before
            if new: changes[jr].add("flag raised: " + ",".join(sorted(new)))
        log("  building flags, queue and evidence packs ...")
        return changes
    QF = OUT / "change_queue.csv"
    prev_q = list(csv.DictReader(open(QF, encoding="utf-8"))) if QF.exists() else []
    # ---- which job each phone call is about (calls_match.py): staff answers first, then the AI for calls it has not
    # read yet (once per call, cached), then the usual rules inside ML.process ----
    tel_client = {t_: c_ for c_, d_ in clients_ml.items() for t_ in d_["emails"] if t_.startswith(CA.TEL)}
    cindex = CM.client_index(client_rows, jobs_ml)
    CMF = OUT / "call_matches.json"
    try: call_ai = json.loads(CMF.read_text(encoding="utf-8")) if CMF.exists() else {}
    except Exception: call_ai = {}
    ask_q, ai_now = [], {}
    tlp_ = OUT / "job_timeline.csv"   # the master's timeline (last run): which live job a call fits at the time
    sig_idx = CM.signal_index(client_rows, clients_ml, jobs_ml, store, OWN, list(csv.DictReader(open(tlp_, encoding="utf-8"))) if tlp_.exists() else [])
    for mid, mm in store.items():
        if not mid.startswith(CA.CALL_PREFIX): continue
        for k_ in ("match_by", "match_job", "match_client", "match_conf", "match_why"): mm.pop(k_, None)
        ans = call_answers.get(mid)
        if ans and (ans.get("job_ref") or (ans.get("client_ref") or "") not in ("", "NONE")):
            mm.update(match_by="staff", match_job=ans.get("job_ref") or "", match_client=ans.get("client_ref") or ""); continue
        num = next((a_ for a_ in [mm.get("frm", "")] + list(mm.get("to") or []) if a_.startswith(CA.TEL)), "")
        cands = CM.candidates(mm, tel_client.get(num), jobs_ml, cindex, extra=list(CM.signals(mm, tel_client.get(num, ""), sig_idx)))
        key_ = CM.key_of(mm, cands)
        hit = call_ai.get(mid)
        if hit and hit.get("key") == key_: ai_now[mid] = hit["result"]
        else: ask_q.append(dict(id=mid, date=(mm.get("sent") or "")[:10], staff=mm.get("frm") if not mm.get("frm", "").startswith(CA.TEL) else (mm.get("to") or [""])[0],
                                                number=num[len(CA.TEL):], direction="in" if mm.get("frm", "").startswith(CA.TEL) else "out",
                                                known_client=tel_client.get(num, ""), text=(mm.get("body") or "")[:3000], candidates=cands, _key=key_))
    ask_q = ask_q[:CALL_MATCH_PER_RUN]
    if ask_q:
        log(f"  calls: asking the AI about {len(ask_q)} calls not read before")
        # batches of 8 calls, 6 batches at once (like the cards): 60 calls take a few minutes, not half an hour
        parts_ = [ask_q[i_:i_ + 8] for i_ in range(0, len(ask_q), 8)]
        def ask_part(part):
            return part, CM.ask([{k_: v_ for k_, v_ in q_.items() if k_ != "_key"} for q_ in part], SETTINGS_FOR_AI, log)
        first_ = ask_part(parts_[0])   # one batch first: if the AI is not signed in, the rest are not sent
        results_ = [first_] + (list(ThreadPoolExecutor(max_workers=6).map(ask_part, parts_[1:])) if first_[1] is not None else [])
        for part, got in results_:   # a failed batch is asked again next run
            got = got or {}
            for q_ in part:
                if q_["id"] in got:
                    call_ai[q_["id"]] = dict(key=q_["_key"], result=got[q_["id"]]); ai_now[q_["id"]] = got[q_["id"]]
        tmp_ = Path(str(CMF) + ".tmp"); tmp_.write_text(json.dumps(call_ai), encoding="utf-8"); tmp_.replace(CMF)
    n_sig = 0
    # a call between our own staff (Luke's mobile and the office, say) often covers several clients: each client named
    # in it, with a job the same passage points at, gets its own copy "call:<id>#<client>" (made fresh every run)
    for k_ in [k_ for k_ in store if k_.startswith(CA.CALL_PREFIX) and "#" in k_]: store.pop(k_)
    n_split = 0
    for mid, mm in list(store.items()):
        if not mid.startswith(CA.CALL_PREFIX) or "match_by" in mm or not CM.is_internal(mm): continue
        parts_ = CM.split_internal(dict(mm, id=mid), sig_idx, jobs_ml)
        if parts_:
            for p_ in parts_: store[p_["id"]] = p_
            mm["match_by"] = "split"; n_split += 1   # the whole call stays in the store; its copies carry the links
    if n_split: log(f"  calls: {n_split} calls between staff placed on the clients they discuss")
    for mid, mm in store.items():   # two or more signals on one client place the call (calls_match.decide); else the AI alone
        if not mid.startswith(CA.CALL_PREFIX) or "match_by" in mm: continue
        a_ = ai_now.get(mid) or {}
        if a_.get("party") == "wrong_number": continue   # calls between staff are placed too: they discuss clients' jobs
        num = next((x_ for x_ in [mm.get("frm", "")] + list(mm.get("to") or []) if x_.startswith(CA.TEL)), "")
        d_ = CM.decide(CM.signals(mm, tel_client.get(num, ""), sig_idx, a_), jobs_ml, sig_idx, mm, a_)
        if d_:
            mm.update(match_by="signals", match_job=d_[0], match_client=d_[1], match_conf=d_[2], match_why=d_[3][:300]); n_sig += 1
    for mid, a_ in ai_now.items():
        if mid in store and "match_by" not in store[mid]:
            store[mid].update(match_by="AI", match_job=a_.get("job_ref") or "", match_client=a_.get("client_ref") or "", match_conf=a_.get("confidence") or "low")
    log(f"  calls: {n_sig} placed by two or more signals")
    res = ML.process(store, jobs_ml, clients_ml, CONF, TODAY, prev_queue=prev_q, run_changes=run_changes)
    # what the calls taught: numbers of clients heard on calls placed for certain; calls still to check by a person
    learned_numbers = CM.learn(store, res["links"], ai_now, learned_numbers, TODAY.isoformat())
    CM.save_csv(OUT / "phone_book.csv", learned_numbers, ["number", "client_ref", "source", "call_id", "date"])
    to_chk = CM.to_check(store, res["links"], ai_now, call_answers)
    CM.save_csv(OUT / "calls_to_check.csv", to_chk, ["call_id", "date", "staff", "number", "direction", "summary", "suggested_job", "suggested_client", "why", "confidence"])
    n_calls = sum(1 for k_ in store if k_.startswith(CA.CALL_PREFIX))
    log(f"  calls: {n_calls} calls, {sum(1 for k_, v_ in res['links'].items() if k_.startswith(CA.CALL_PREFIX) and v_[0])} placed on a job, {len(to_chk)} to check on the register")
    # ---- new enquiries in the mail and calls, for the Job board's Leads page (register/enquiries.py). Nothing happens
    # while the enquiries agent is off; a problem here never stops the scan ----
    try:
        from register import enquiries as EQ
        EQ.scan(SETTINGS_FOR_AI, store, res["links"], ai_now, CONF["roles"], {e_ for d_ in clients_ml.values() for e_ in d_["emails"]},
                OWN, OWN_PHONES, TODAY, OUT, log)
    except Exception as e:   # its text could quote a message, so only its kind is logged
        log(f"  enquiries: not done, tried again next run ({type(e).__name__})")
    # ---- read the attachments of every job email not read yet (resumes across runs; progress shown) ----
    todo = []
    for mid, (j_, c_, r_, conf_) in res["links"].items():
        mm = store.get(mid)
        if not mm or not (j_ and conf_ in ("high", "medium") and mm.get("has_attachments")): continue
        names = [n_ for n_ in (mm.get("attachments") or []) if n_.lower().endswith((".pdf", ".docx", ".xlsx", ".xlsm"))]
        if mm.get("attachments") and not names: continue                       # only images / other files: nothing to read
        # already done in an earlier run: rows exist, or cached by the normal path. Text the unmatched path cached ("unm:" marker) has no rows yet.
        if ML.attachments_done(mid, names, attachments, cache): continue
        todo.append((mid, j_))
    # unmatched recent mail: read its attachments for a job ref (rule 1a). Cached texts cost no download; downloads are capped a run.
    unm_ids, att_refs_new = set(), [False]   # att_refs_new: some message got att_refs this run
    try:
        cached_refs, to_read_unm = ML.unmatched_attachment_plan(store, res["links"], cache, TODAY, ATTACHMENT_UNMATCHED_PER_RUN, UNMATCHED_ATTACHMENT_DAYS)
        for mid, refs_ in cached_refs.items():   # already read: no download
            if refs_ and store[mid].get("att_refs") != refs_: store[mid]["att_refs"] = refs_; att_refs_new[0] = True
        unm_ids = set(to_read_unm)
        for mid in to_read_unm: todo.append((mid, ""))
        log(f"  unmatched mail: {len(to_read_unm)} emails' attachments to read for job refs (cap {ATTACHMENT_UNMATCHED_PER_RUN} a run), {len(cached_refs)} read from the cache")
    except Exception as e:
        log(f"  unmatched mail attachments skipped: {str(e)[:100]}")
    # one-off: PDFs cached as unreadable before OCR existed are read again with OCR (a batch a run; each is tried once)
    retry = {}
    if ocr_available():
        in_todo = {mid for mid, _ in todo}
        for mid, j_, names_ in ocr_retry_candidates(store, res["links"], cache, ATTACHMENT_OCR_PER_RUN):
            retry[mid] = names_
            if mid not in in_todo: todo.append((mid, j_))
        if retry: log(f"  {sum(len(v) for v in retry.values())} older unreadable PDF attachments queued to read again with OCR")
    log(f"  reading attachments on {len(todo)} job emails" + (" (first run: this is the long part)" if len(todo) > 300 else "") + " - 4 at a time per mailbox")
    import threading

    mb_slots = collections.defaultdict(lambda: threading.Semaphore(4))   # Microsoft allows ~4 concurrent requests per mailbox
    by_sig = {}                                                          # (name, size) -> text already read: same file re-attached in a thread
    sig_lock = threading.Lock()
    def raw(url):   # attachment bytes directly ($value), with the same retries/token handling as get()
        for a in range(6):
            if time.time() > tok["e"] - 120:
                with sig_lock:
                    if time.time() > tok["e"] - 120: fresh_token()
            try:
                r = requests.get(url, headers={"Authorization": "Bearer " + tok["t"]}, timeout=120)
            except Exception:
                time.sleep(2 ** a + 1); continue
            if r.status_code == 401:
                with sig_lock: fresh_token(force=True)
                continue
            if r.status_code in (429, 500, 502, 503, 504): time.sleep(int(r.headers.get("Retry-After", 2 ** a))); continue
            if r.status_code in (404, 410): return b""   # gone for good: read as empty, never asked for again
            r.raise_for_status(); return r.content
        return None   # Microsoft kept failing: not cached and not marked, so it is tried again next run
    def work(mid, j_):
        mm = store[mid]; out = []; again = retry.get(mid, set()); failed = set()
        with mb_slots[mm["mailbox"]]:
            gave_before = GAVE_UP[0]
            for att in pages(f"{G}/users/{mm['mailbox']}/messages/{mid}/attachments", {"$select": "id,name,size"}):
                nm = att.get("name", ""); akey = f"att:{mid}/{nm}"; sig = (nm.lower(), int(att.get("size") or 0))
                if not nm.lower().endswith((".pdf", ".docx", ".xlsx", ".xlsm")) or sig[1] > 15_000_000: continue
                if akey in cache and nm not in again: out.append((akey, nm, cache[akey], False)); continue
                with sig_lock: seen = by_sig.get(sig)
                if seen is not None: out.append((akey, nm, seen, True)); continue
                b_ = raw(f"{G}/users/{mm['mailbox']}/messages/{mid}/attachments/{att['id']}/$value")
                if b_ is None: failed.add(nm); continue
                at = text_from_bytes(nm, b_) if b_ else ""
                with sig_lock: by_sig[sig] = at
                out.append((akey, nm, at, True))
            # over 15 MB, or gone from the mailbox (404): an empty text is cached so the message is not listed again every run.
            # Not when Microsoft stopped answering (GAVE_UP moved, maybe in another thread): that is tried again next run.
            marks = attachment_markers(mid, mm.get("attachments"), {x[1] for x in out} | failed, cache, listing_ok=GAVE_UP[0] == gave_before)
            if GAVE_UP[0] != gave_before: failed |= again   # the listing broke off: OCR catch-up files not reached are tried next run
        return mid, j_, out, marks, failed
    t0 = time.time(); done_n = 0; reused = 0
    with ThreadPoolExecutor(max_workers=4 * max(1, len(MAILBOXES))) as pool:
        futs = [pool.submit(work, mid, j_) for mid, j_ in todo]
        for fu in as_completed(futs):
            done_n += 1
            try:
                mid, j_, out, marks, failed = fu.result()
            except Exception as e:
                log(f"  attachment problem: {str(e)[:80]}"); continue
            mm = store[mid]; d_ = (mm["received"] or mm["sent"])[:10]; cr = j_.split("-")[0]
            for akey in marks:   # never readable here: an empty text, plus an "ocr:" key so the OCR catch-up skips it too
                for k_, v_ in ((akey, ""), ("ocr:" + akey, TODAY.isoformat())):
                    if k_ not in cache: cache[k_] = v_; cw.write(json.dumps([k_, v_]) + "\n")
            # "ocr:" key = this file has had its OCR read, so the catch-up never picks it again: the old ones tried this run
            # (whatever the result, unless the download failed), and new PDFs that came out empty with OCR available.
            ocr_done = {nm for nm in retry.get(mid, ()) if nm not in failed}
            if ocr_available(): ocr_done |= {nm for akey, nm, at, new_read in out if new_read and not at and nm.lower().endswith(".pdf")}
            for nm in ocr_done:
                k_ = f"ocr:att:{mid}/{nm}"
                if k_ not in cache: cache[k_] = TODAY.isoformat(); cw.write(json.dumps([k_, TODAY.isoformat()]) + "\n")
            if mid in unm_ids:   # unmatched mail: only the refs in its attachments are kept (rule 1a), no facts or rows yet
                try:
                    for akey, nm, at, new_read in out:
                        if new_read and akey not in cache: cache[akey] = at; cw.write(json.dumps([akey, at]) + "\n")
                        if "unm:" + akey not in cache: cache["unm:" + akey] = TODAY.isoformat(); cw.write(json.dumps(["unm:" + akey, TODAY.isoformat()]) + "\n")
                    refs_ = ML.body_refs("\n".join(at for _, _, at, _ in out if at))
                    if refs_: mm["att_refs"] = refs_; att_refs_new[0] = True
                except Exception as e:
                    log(f"  unmatched attachment refs skipped: {str(e)[:80]}")
                out = []   # nothing more for unmatched mail: fall through to the progress checkpoint
            for akey, nm, at, new_read in out:
                if new_read and (akey not in cache or (at and not cache[akey])):   # new, or an OCR re-read that found text
                    cache[akey] = at; cw.write(json.dumps([akey, at]) + "\n")
                attachments[akey] = dict(key=akey, job_ref=j_, client_ref=cr, email_subject=mm["subject"][:100], date=d_, name=nm, readable="yes" if at else "no")
                if not at: continue
                for kind, val, sent in facts(at):
                    fact_rows[akey + "|" + kind + "|" + val.lower()] = dict(client_ref=cr, job_ref=j_, kind=kind, value=val, evidence=sent, file="attachment: " + nm, modified=d_)
                if GRANT_DOC.search(nm) or GRANT_DOC.search(at[:300]):
                    gf = grant_fields(at)
                    if any(gf[k] for k in ("agreement_no", "application_no", "sbi", "agreement_total", "start")): grant_docs[akey] = dict(client_ref=cr, job_ref=j_, file="attachment: " + nm, modified=d_, **gf)
            if done_n % 50 == 0:
                cw.flush(); left = int((len(todo) - done_n) * (time.time() - t0) / done_n / 60)
                log(f"  {done_n}/{len(todo)} job emails' attachments read, about {left} min left"); save_partials()
    cw.flush(); save_partials()
    if todo: log(f"  attachments done in {int((time.time() - t0) / 60)} min")
    try:
        if att_refs_new[0]: save_store()   # attachment refs found on unmatched mail link it from the next run
    except Exception as e:
        log(f"  could not save attachment refs: {str(e)[:100]}")
    # job refs that name no job on the master: never linked, listed for the Missed tab (message_id, ref, where_found)
    try:
        CM.save_csv(OUT / "unknown_refs.csv", ML.unknown_refs(store, res["links"], jobs_ml, CONF["aliases"], TODAY, UNMATCHED_ATTACHMENT_DAYS), ["message_id", "ref", "where_found"])
    except Exception as e:
        log(f"  unknown_refs.csv not written: {str(e)[:100]}")
    # ---- facts from the body of every job email (cheap, so all of them every run) ----
    log("  extracting facts from job email bodies ...")
    for mid, (j_, c_, r_, conf_) in res["links"].items():
        if j_ and conf_ in ("high", "medium") and mid in store and not store[mid].get("is_draft"):
            mm = store[mid]
            for kind, val, sent in facts(mm.get("body") or "", limit=15):
                fact_rows[f"email:{mid}|{kind}|{val.lower()}"] = dict(client_ref=j_.split("-")[0], job_ref=j_, kind=kind, value=val, evidence=sent, file="email: " + (mm.get("subject") or "")[:80], modified=(mm.get("received") or mm.get("sent") or "")[:10])
    # ---- email events for the timeline: rebuilt from the store each run (deduplicated across mailboxes) ----
    store_start = min(((mm["received"] or mm["sent"])[:10] for mm in store.values() if (mm["received"] or mm["sent"])), default="9999")
    timeline = [t for t in old_tl if t["event"].startswith("email") and t["date"] < store_start] + [t for t in old_tl if t["event"] == "invoice"]
    for t in timeline:
        for k in ("mailbox", "folder", "is_draft", "is_read", "message_id", "matched_keywords", "from_to"): t.setdefault(k, "")
    seen_int = set()
    for row in sorted(res["messages"], key=lambda r: (r["mailbox"] != "luke@" + OWN, r["date"])):
        if not row["job_ref"] or row["link_confidence"] not in ("high", "medium"): continue
        mm = store[row["message_id"]]
        k = (mm.get("internet_id") or row["message_id"], row["direction"])
        if k in seen_int: continue
        seen_int.add(k)
        timeline.append({"job_ref": row["job_ref"], "date": row["date"], "event": {"in": "email in", "out": "email out", "draft": "draft"}[row["direction"]],
                         "stage_marked": "", "detail": ("UNSENT DRAFT: " if row["direction"] == "draft" else "") + row["subject"][:150],
                         "who / party": row["role"] if row["direction"] != "draft" else ("needs review" if "Needs Luke" in (mm.get("categories") or []) else "draft"),
                         "mailbox": row["mailbox"], "folder": row["folder"], "is_draft": row["is_draft"], "is_read": row["is_read"],
                         "message_id": row["message_id"], "matched_keywords": row["keywords"], "from_to": row["from_to"]})
    for jr in jobs: jobs[jr]["emails"] = []
    for row in res["messages"]:
        if row["job_ref"] in jobs and row["link_confidence"] in ("high", "medium") and row["direction"] != "draft":
            mm = store[row["message_id"]]
            jobs[row["job_ref"]]["emails"].append(dict(date=row["date"], out=row["direction"] == "out", party=row["role"], subject=row["subject"], text=re.sub(r"\s+", " ", mm["body"])[:300]))
            if res["learn_from"].get(row["message_id"]) == row["job_ref"]:   # refs are learned only from an email naming this one job by its job ref
                for t_, v_ in ML.extract_refs(mm["subject"] + "\n" + mm["body"][:3000]): jobs[row["job_ref"]]["refs"].add(v_)
    # ---- write the evidence-layer tables ----
    def wcsv(name, rows_, cols=None):
        if not rows_ and not cols: return
        cols = cols or list(dict.fromkeys(k for r_ in rows_ for k in r_))
        with open(OUT / name, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows_)
    wcsv("link_override_rejects.csv", res["override_rejects"], ["message_id", "job_ref", "reason"])   # staff corrections naming no job on the master
    wcsv("messages_index.csv", res["messages"]); wcsv("email_findings.csv", res["findings"]); wcsv("drafts.csv", res["drafts"])
    wcsv("unread_important.csv", res["unread"], ["job_ref", "mailbox", "date", "frm", "role", "subject"]); wcsv("job_contacts.csv", res["contacts"])
    wcsv("curated_notes.csv", res["curated"], ["job_ref", "date", "source", "line"]); wcsv("keyword_hits.csv", res["keywords"])
    wcsv("email_deadlines.csv", res["deadlines"]); wcsv("job_references.csv", res["references"])
    wcsv("change_queue.csv", res["queue"], ["run_date", "job_ref", "what_changed", "status", "processed_date"])
    EV = OUT / "evidence"; EV.mkdir(exist_ok=True)
    for jr, pack in res["packs"].items():   # a pack that differs only in its "generated" date is left as it is, so it does not upload again
        pf = EV / f"{jr}.json"
        txt = ML.pack_json(pack, pf.read_text(encoding="utf-8") if pf.exists() else None)
        if txt is not None: pf.write_text(txt, encoding="utf-8")
    log(f"  {len(res['packs'])} evidence packs written; {sum(1 for r_ in res['queue'] if r_['status'] == 'queued')} jobs queued for a deep check")
    new_events = len(fetched_now); drafts = res["drafts"]
    log(f"  {new_events} messages changed this run, {len(drafts)} drafts in total")
    save_partials()

    def email_stage(svc, event, subj, party):
        """The furthest step an email proves: each step names the exact email (who to or from, subject) in rules.py."""
        rules_ = RULES["rules"].get(svc or "", [])
        i = RR.step_for(svc or "", "out" if event == "email out" else "in", re.sub(r"^UNSENT DRAFT: ", "", subj or ""), party)
        return rules_[i] if i is not None and i < len(rules_) else None
    def photo_stage(svc):
        rules_ = RULES["rules"].get(svc or "", [])
        i = RR.step_for(svc or "", "photo")
        return rules_[i] if i is not None and i < len(rules_) else None
    # ---------------- 5. file events (rebuilt from the index every run) ----------------
    photo_days = collections.Counter()
    for jr, j in jobs.items():
        for r in j["files"]:
            if re.search(r"\.(jpe?g|png|heic)$", r["name"].lower()):
                photo_days[(jr, r["modified"])] += 1; continue
            st = file_stage(j["service"], r["name"], r["path"])
            timeline.append(dict(job_ref=jr, date=r["modified"], event="file", stage_marked=st["stage"] if st else "", detail=r["name"], path=r["path"], **{"who / party": r["modified_by"] if r["modified_by"] != "System Account" else ""}))
    for (jr, d), c in photo_days.items():
        st = photo_stage(jobs[jr]["service"])
        timeline.append(dict(job_ref=jr, date=d, event="photos", stage_marked=st["stage"] if st else "", detail=f"{c} photo(s)", **{"who / party": ""}))

    # ---------------- 6. write timeline, refs, progress ----------------
    def key(j):
        a, b = j[1:].split("-"); return (int(a), int(b))
    timeline.sort(key=lambda t: (key(t["job_ref"]) if re.fullmatch(r"C\d+-\d+", t["job_ref"]) else (9999, 0), t["date"]))
    # stage marks are always recomputed from the current rules, so a rule change applies to history too
    n_inv = collections.Counter()   # the job's nth invoice proves its nth fee account step
    for t in timeline:
        j = jobs.get(t["job_ref"])
        if not j: continue
        if t["event"] == "file":
            st = file_stage(j["service"], t["detail"], t.get("path", "")); t["stage_marked"] = st["stage"] if st else ""
        elif t["event"] == "photos":
            st = photo_stage(j["service"]); t["stage_marked"] = st["stage"] if st else ""
        elif t["event"] in ("email in", "email out"):
            st = email_stage(j["service"], t["event"], t["detail"], t["who / party"]); t["stage_marked"] = st["stage"] if st else ""
        elif t["event"] == "invoice":
            rules_ = RULES["rules"].get(j["service"] or "", [])
            i = RR.step_for(j["service"] or "", "invoice", nth=n_inv[t["job_ref"]]); n_inv[t["job_ref"]] += 1
            t["stage_marked"] = rules_[i]["stage"] if i is not None and i < len(rules_) else ""
    with open(tl, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["job_ref", "date", "event", "stage_marked", "detail", "who / party", "mailbox", "folder", "is_draft", "is_read", "message_id", "matched_keywords", "from_to"], extrasaction="ignore")
        w.writeheader(); w.writerows(timeline)
    with open(rf, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["job_ref", "reference"])
        for j in jobs.values():
            for r_ in sorted(j["refs"]): w.writerow([j["job"], r_])
            for wd in sorted(j["words"]): w.writerow([j["job"], "WORD:" + wd])
    by_job_tl = collections.defaultdict(list)
    for t in timeline: by_job_tl[t["job_ref"]].append(t)
    rows = []
    for jr, j in sorted(jobs.items(), key=lambda kv: key(kv[0])):
        ev = by_job_tl.get(jr, []); rules = RULES["rules"].get(j["service"] or "", [])
        reached = {}
        for t in ev:
            if t["stage_marked"]:
                o = next((s["order"] for s in rules if s["stage"] == t["stage_marked"]), None)
                if o is not None and (o not in reached or t["date"] < reached[o]): reached[o] = t["date"]
        reached = {o: d for o, d in reached.items() if o in RR.gated(j["service"] or "", set(reached))}   # part-way invoices
        top = max(reached) if reached else None
        cur = rules[top] if top is not None and rules else None
        last = max((t["date"] for t in ev if t["event"] != "draft"), default=max((f["modified"] for f in j["files"]), default=""))
        ins = [t for t in ev if t["event"] == "email in"]; outs = [t for t in ev if t["event"] == "email out"]
        li = max((t["date"] for t in ins), default=""); lo = max((t["date"] for t in outs), default="")
        court = (f"us (reply owed to {max(ins, key=lambda t: t['date'])['who / party']})" if li and li >= lo else (f"them ({max(outs, key=lambda t: t['date'])['who / party']})" if lo else ""))
        days = (TODAY - dt.date.fromisoformat(last)).days if last else ""
        fl_ = res["fields"].get(jr, {})   # Complete only once quiet: not with recent activity, drafts, unread mail or a deadline to come
        closed = bool(cur and cur is rules[-1]) and "NOT_READY_TO_CLOSE" not in (fl_.get("script_flags") or "") and ML.may_close(
            last, TODAY, any(t["event"] == "draft" for t in ev) or bool(fl_.get("unsent_drafts")), bool(fl_.get("unread_important")), (fl_.get("external_deadline") or "").split("|")[0])
        pay_status, pay_action = PAID.payment_state(jr, xero_paid, old_inv.get(jr, [])) if closed else ("", "")   # paid in full, or what the money waits on
        status = (pay_status if closed else "Dormant (no activity 12 months+)" if days != "" and days > 365 else "Active" if days != "" and days <= 90 else "Quiet (3-12 months)" if days != "" else "Unknown")
        open_drafts = [t for t in ev if t["event"] == "draft"]
        rows.append(dict(job_ref=jr, client_ref=j["client"], folder_name=" | ".join(sorted(j["names"])), service=j["service"] or "", file_count=len(j["files"]),
                         last_file=max((f["modified"] for f in j["files"]), default=""), last_email_in=li, last_email_out=lo, whose_court=court, days_since_activity=days,
                         status=status, stage=cur["stage"] if cur else "", next_action=pay_action,   # the money step only; register/merge_progress.py sets the rest (one chain, shared/next_step.py)
                         stages_reached=" > ".join(f"{rules[o]['stage']} ({d})" for o, d in sorted(reached.items(), key=lambda kv: kv[1])),
                         references=";".join(sorted(j["refs"])), unsent_draft_subjects=" | ".join(t["detail"] for t in open_drafts)[:500], duplicate_folders="yes" if len(dupes.get(jr, [])) > 1 else "",
                         last_refreshed=TODAY.isoformat(), **{k: v for k, v in res["fields"].get(jr, {}).items()},
                         evidence_pack=(f"evidence/{jr}.json" if jr in res["packs"] else (prev_rows.get(jr, {}).get("evidence_pack") or "")),
                         last_evidence_update=(TODAY.isoformat() if jr in res["packs"] else (prev_rows.get(jr, {}).get("last_evidence_update") or ""))))
    if rows:
        with open(OUT / "jobs_progress.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    else:
        log("WARNING: no job folders found - check CLIENTS_PATH")

    for j in jobs.values():
        ems = sorted(j["emails"], key=lambda e: e["date"])
        if ems and (j["job"] not in backgrounds or ems[-1]["date"] >= backgrounds[j["job"]]["date"]):
            e = ems[-1]; backgrounds[j["job"]] = dict(job_ref=j["job"], date=e["date"], source=("email out: " if e["out"] else "email in: ") + e["subject"][:80], opening=e["text"][:400])
    save_partials()
    flags_by_type = collections.Counter(f_ for r_ in rows for f_ in (r_.get("script_flags") or "").split(";") if f_)
    RL = OUT / "run_log.csv"; new_rl = not RL.exists()
    with open(RL, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new_rl: w.writerow(["start", "end", "messages_per_mailbox", "jobs_changed", "jobs_queued", "packs_written", "flags_by_type", "errors"])
        w.writerow([NOW.isoformat(), dt.datetime.now().isoformat(timespec="seconds"), json.dumps(per_mailbox), len(changes),
                    sum(1 for q in res["queue"] if q["status"] == "queued" and q["run_date"] == TODAY.isoformat()), len(res["packs"]), json.dumps(dict(flags_by_type)), "; ".join(run_errors)])
    state["last_scan"] = NOW.strftime("%Y-%m-%dT%H:%M:%SZ")
    ms = state.setdefault("mail_since", {})
    for mb in MAILBOXES:   # a mailbox moves on only once it has been read all the way through
        if mb in mail_ok: ms[mb] = state["last_scan"]
        elif mb in inc_from: ms[mb] = inc_from[mb]
    SF.write_text(json.dumps(state))
    (OUT / "scan_notes.json").write_text(json.dumps(SCAN_NOTES), encoding="utf-8")   # shown in the run report
    log(f"scan done: {len(jobs)} jobs, {len(timeline)} events, {sum(1 for d in dupes.values() if len(d) > 1)} duplicate job numbers")
    print("Done. Upload everything in output/ except read_cache.jsonl and state.json (or just zip the output folder).")


try:
    run()
except SystemExit:
    raise
except Exception as e:
    import traceback
    log("RUN FAILED: " + str(e)[:200]); LOG.write(traceback.format_exc()); LOG.flush()
    try:
        for fn in ("save_partials", "save_timeline"):
            if callable(globals().get(fn)): globals()[fn]()
        log("partial results saved; run again to continue")
    except Exception as e2:
        log("could not save partial results: " + str(e2)[:100])
    sys.exit(1)

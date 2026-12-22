"""Job copy: a full-text copy of one client's job folder, emails and records, built on the runner for the report
pack research. Read only (Graph GET). Nothing is cut: no page, character, sheet or row limit on what is written.

  <root>/<job_ref>/files/<name>.txt       full text of each document
  <root>/<job_ref>/files/<name>           the original, only for images and for PDFs with no text
  <root>/<job_ref>/emails/<date>_<in|out>_<subject>.txt   headers, full body, then each attachment's full text
  <root>/<job_ref>/records/<name>.jsonl   the register's rows for the client (no monday.com tables or columns)
  <root>/<job_ref>/questions.json         written by the research step (an empty list until then)
  <root>/<job_ref>/index.md               one line per file and email, written by code

Text is cached beside the copy, in <root>/../text_cache/<item id>_<modified>.txt, so a document is read once."""
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "output"
MAX_BYTES = 25_000_000      # a file larger than this is not downloaded (logged by name)
THREADS = 8
TEXT_EXT = (".pdf", ".docx", ".xlsx", ".xlsm")
IMAGE_EXT = (".jpg", ".jpeg", ".png", ".heic", ".gif", ".bmp", ".tif", ".tiff")
CARD_FILE = re.compile(r"^(00 Job card - |(00 )?C\d{1,3}-\d{1,3} Context File)", re.I)   # our own Context File, not evidence
# register tables copied as records (attribute of the digest sources, keyed by job ref)
RECORD_TABLES = ("jobs", "progress", "background", "invoices", "contacts", "refs", "deadlines", "drafts", "notes")
# master columns research never reads: anything from monday.com, and money (fees, values and prices are the surveyor's)
LEFT_OUT = re.compile(r"(?i)monday|£|\bfees?\b|\bvalue\b|price")
# jobs are copied side by side: the digest sources are shared by all of them, and so is the text cache
_LOAD_LOCK, _GUARD, _FILE_LOCKS = threading.Lock(), threading.Lock(), {}


def master_row(row):
    """A master spreadsheet row's non-empty cells, without monday.com columns or money columns."""
    return {k: v for k, v in (row or {}).items() if k and not LEFT_OUT.search(str(k)) and v is not None and str(v).strip()}


def _safe(s, n=80):
    s = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", s or "").strip(" .")
    s = re.sub(r"\s+", " ", s)
    return (s[:n].strip(" .")) or "untitled"


def _unique(name, taken, tag):
    """name, or name with the id tag added before the extension if already taken (case-insensitively)."""
    if name.lower() in taken:
        stem, dot, ext = name.rpartition(".")
        name = f"{stem} [{tag[:8]}].{ext}" if dot else f"{name} [{tag[:8]}]"
    taken.add(name.lower())
    return name


def _belongs(ref, client_ref):
    ref = (ref or "").strip().upper(); c = client_ref.strip().upper()
    return ref == c or ref.startswith(c + "-")


def _get(url, token_fn, requests, tries=3):
    r = None
    for i in range(tries):
        r = requests.get(url, headers={"Authorization": "Bearer " + token_fn()}, timeout=120)
        if r.status_code not in (429, 500, 502, 503, 504): break
        time.sleep(2 * (i + 1))
    return r


def _read_file(f, token_fn, drive, cache, orig_cache, requests, log):
    """One document at a time per file id, so no copy reads a cache file another is still writing."""
    with _GUARD: lock = _FILE_LOCKS.setdefault(str(f["id"]), threading.Lock())
    with lock: return _read_one(f, token_fn, drive, cache, orig_cache, requests, log)


def _read_one(f, token_fn, drive, cache, orig_cache, requests, log):
    """-> (text, original bytes or None, note). Text is cached by item id + modified date, and only after a read that
    worked and found text (an image has none to find). Originals of images and text-less PDFs are cached apart, in
    orig_cache, which state_sync does not push; a text-less PDF is read again from that copy, with no download."""
    from readers import text_from_bytes
    stem = f"{f['id']}_{(f.get('modified') or '')[:10]}"
    txt_p, orig_p = cache / (stem + ".txt"), orig_cache / (stem + ".orig")
    n = f["name"].lower()
    if txt_p.exists() and (orig_p.exists() or not n.endswith(IMAGE_EXT)):     # an image is no use without its original
        return txt_p.read_text(encoding="utf-8"), (orig_p.read_bytes() if orig_p.exists() else None), ""
    b = orig_p.read_bytes() if orig_p.exists() else None
    if b is None:
        try: size = int(float(f.get("size") or 0))
        except ValueError: size = 0
        if size > MAX_BYTES:
            log(f"Job copy: skipped {f['name']} ({size // 1_000_000} MB, over 25 MB)")
            return "", None, "skipped: over 25 MB"
        try:
            r = _get(f"https://graph.microsoft.com/v1.0/drives/{drive}/items/{f['id']}/content", token_fn, requests)
        except Exception as e:  # noqa: BLE001
            log(f"Job copy: {f['name']} not downloaded ({type(e).__name__})"); return "", None, "not downloaded"
        if r.status_code != 200:
            log(f"Job copy: {f['name']} not downloaded (HTTP {r.status_code})"); return "", None, "not downloaded"
        b = r.content
        if len(b) > MAX_BYTES:
            log(f"Job copy: skipped {f['name']} ({len(b) // 1_000_000} MB, over 25 MB)")
            return "", None, "skipped: over 25 MB"
    text, failed = "", False
    if n.endswith(TEXT_EXT):
        try: text = text_from_bytes(f["name"], b, maxpages=None) or ""
        except Exception as e:  # noqa: BLE001
            failed = True; log(f"Job copy: {f['name']} not read ({type(e).__name__})")
    is_image = n.endswith(IMAGE_EXT)
    keep = b if (is_image or (n.endswith(".pdf") and not text.strip())) else None
    if keep is not None:
        orig_cache.mkdir(parents=True, exist_ok=True); orig_p.write_bytes(keep)
    elif orig_p.exists():
        orig_p.unlink()                       # text found at last: the original is no longer needed
    if not failed and (text.strip() or is_image):
        cache.mkdir(parents=True, exist_ok=True); txt_p.write_text(text, encoding="utf-8")
    return text, keep, ("" if text.strip() or keep is not None else "no text")


def _client_level(client_ref, digest_src):
    """Index rows with no job ref that belong to the client: its client ref, or one of its contacts' addresses on the
    message. Includes phone calls. digest_src.all_msgs (every messages_index row) or output/messages_index.csv."""
    import csv
    rows = getattr(digest_src, "all_msgs", None)
    if rows is None:
        p = OUT / "messages_index.csv"
        rows = list(csv.DictReader(open(p, encoding="utf-8"))) if p.exists() else []
    addrs = {a.lower() for a in (getattr(digest_src, "client_emails", None) or {}).get(client_ref, ())
             if not a.lower().endswith("@banks-surveyors.co.uk")}      # our own addresses are on everyone's email
    out = []
    for m in rows:
        if (m.get("job_ref") or "").strip() or m.get("is_draft") == "True": continue
        if (m.get("client_ref") or "").strip().upper() == client_ref.upper(): out.append(m); continue
        if (m.get("client_ref") or "").strip(): continue      # filed to another client, even if an agent or solicitor is shared
        ends = {(m.get("frm") or "").strip().lower()} | {a.strip().lower() for a in re.split(r"[;,]", m.get("to") or "")}
        if addrs & ends: out.append(m)
    return out


def _emails(job_refs, digest_src, client_rows=()):
    """Index rows of the client's emails (not drafts, link high or medium), oldest first, one per message."""
    seen, out = set(), []
    for ref in job_refs:
        for m in digest_src.msgs.get(ref, []):
            mid = m.get("message_id")
            if not mid or mid in seen or m.get("is_draft") == "True": continue
            if m.get("link_confidence") not in ("high", "medium"): continue
            seen.add(mid); out.append(m)
    for m in client_rows:
        mid = m.get("message_id")
        if mid and mid not in seen: seen.add(mid); out.append(m)
    out.sort(key=lambda m: (m.get("date") or "", m.get("message_id") or ""))
    return out


def build(job_ref, client_ref, files, digest_src, token_fn, drive, root=OUT / "job_copy", log=print, scan=None):
    """Build the copy for job_ref (client client_ref) and return its folder. files: the client's files_index rows
    (Scan.client_files). scan (optional): the Scan, for its facts and grant_docs tables. Existing copy is replaced; the text cache is kept."""
    import requests
    root = Path(root); base = root / job_ref
    cache, orig_cache = root.parent / "text_cache", root.parent / "job_copy_orig"
    for sub in ("files", "emails", "records"): (base / sub).mkdir(parents=True, exist_ok=True)
    for p in list(base.glob("files/*")) + list(base.glob("emails/*")) + list(base.glob("records/*")): p.unlink()
    index = []

    # ---- documents ----
    docs = [f for f in files if f.get("id") and f.get("name") and not CARD_FILE.match(f["name"])]
    with ThreadPoolExecutor(THREADS) as ex:
        results = list(ex.map(lambda f: _read_file(f, token_fn, drive, cache, orig_cache, requests, log)
                              if f["name"].lower().endswith(TEXT_EXT + IMAGE_EXT) else ("", None, "not copied: type not readable"), docs))
    taken = set()
    for f, (text, orig, note) in zip(docs, results):
        name = _unique(_safe(f["name"], 120), taken, f["id"])
        if text.strip() or f["name"].lower().endswith(TEXT_EXT):
            (base / "files" / (name + ".txt")).write_text(text, encoding="utf-8")
        if orig is not None: (base / "files" / name).write_bytes(orig)
        extra = ", original kept" if orig is not None else ""
        index.append((str(f.get("modified") or "")[:10], f"- file | {(f.get('modified') or '')[:10]} | {f.get('path') or f['name']} | "
                      f"{len(text)} chars{extra}{' | ' + note if note else ''}"))

    # ---- emails ----
    job_refs = sorted({r for r in digest_src.msgs if _belongs(r, client_ref)} | {job_ref})
    ems = _emails(job_refs, digest_src, _client_level(client_ref, digest_src))
    atts = {}
    for ref in job_refs:
        for a in digest_src.attachments.get(ref, []):
            k = a.get("key") or ""
            if k.startswith("att:") and "/" in k: atts.setdefault(k[4:].split("/", 1)[0], {})[k] = a
    with _LOAD_LOCK:      # it marks a text as tried before reading it: another job must wait, not find it missing
        digest_src.load_bodies([m["message_id"] for m in ems])
        digest_src.load_attachment_texts([k for d in atts.values() for k in d])
    taken = set()
    for m in ems:
        body = (digest_src._bodies.get(m["message_id"]) or {}).get("body") or ""
        head = [f"From: {m.get('frm') or ''}", f"To: {m.get('to') or ''}", f"Date: {m.get('date') or ''}",
                f"Subject: {m.get('subject') or ''}", f"Mailbox: {m.get('mailbox') or ''}", f"Job: {m.get('job_ref') or ''}"]
        parts = ["\n".join(head), "", body]
        for k, a in sorted(atts.get(m["message_id"], {}).items()):
            parts += ["", f"=== Attachment: {a.get('name') or k} ===", digest_src._att_text.get(k) or "(no text read)"]
        text = "\n".join(parts)
        d = "out" if (m.get("direction") or "").lower().startswith("out") else "in"
        name = _unique(f"{m.get('date') or 'undated'}_{d}_{_safe(m.get('subject'), 60)}.txt", taken, m["message_id"][-8:])
        (base / "emails" / name).write_text(text, encoding="utf-8")
        index.append((m.get("date") or "", f"- email | {m.get('date') or ''} | {d} | {m.get('frm') or ''} | {m.get('subject') or ''} | {len(text)} chars"))

    # ---- records ----
    for t in RECORD_TABLES:
        tab = getattr(digest_src, t, None)
        if not isinstance(tab, dict): continue
        rows = [r for k in sorted(tab) if _belongs(k, client_ref) for r in (tab[k] if isinstance(tab[k], list) else [tab[k]])]
        if t == "jobs": rows = [master_row(r) for r in rows]
        if rows:
            (base / "records" / f"{t}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False, default=str) for r in rows) + "\n", encoding="utf-8")

    for t, tab in (("grant_docs", getattr(scan, "grant", None)), ("facts", getattr(scan, "facts", None))):
        rows = [r for k in sorted(tab or {}) if _belongs(k, client_ref) for r in tab[k]]
        if rows:
            (base / "records" / f"{t}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False, default=str) for r in rows) + "\n", encoding="utf-8")

    qp = base / "questions.json"
    if not qp.exists(): qp.write_text("[]", encoding="utf-8")
    head = [f"# Job copy for {job_ref} (client {client_ref})", "",
            f"{sum(1 for _, l in index if l.startswith('- file'))} files, {len(ems)} emails. Records are in records/.", ""]
    (base / "index.md").write_text("\n".join(head + [l for _, l in sorted(index, key=lambda x: x[0])]) + "\n", encoding="utf-8")
    return base

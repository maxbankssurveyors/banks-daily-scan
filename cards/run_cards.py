"""
run_cards.py - job cards: digest -> AI (changed jobs only) -> checks -> Job cards tab -> PDFs.

Daily (called by register/run_all.py):  cards_step(new_xlsx, live_xlsx, cfg, log)  then  publish_pdfs(...)
On demand:
    python cards/run_cards.py C18-7 C197-1            refresh those cards now and update the master register in place
    python cards/run_cards.py C18-7 C197-1 --pack     ...and make a grouped PDF pack of them
    python cards/run_cards.py --pack-all-live         pack of every job with a card (no AI calls)
    add --offline to work from output/register/live.xlsx without touching SharePoint (for testing)
"""
import sys, csv, json, re, time, shutil, hashlib, datetime as dt
from pathlib import Path
from urllib.parse import quote
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # shared/ lives at the repo root
from common import OUT, CFG, WORK, HERE, CARD_FILE, OLD_CARD_FILES, settings, read_sheet, norm_ref, d, uk, save_json, load_json
import digest, ai_step, validate, to_register, render

def glossary():
    p = CFG / "glossary.csv"
    return [dict(term=r.get("term", "").strip(), meaning=r.get("meaning", "").strip(), also=r.get("also") or "")
            for r in csv.DictReader(open(p, encoding="utf-8"))] if p.exists() else []

# How much each kind of new evidence counts when deciding which changed jobs the AI rewrites first:
# deadlines, emails, unsent drafts, invoices and planning tracker moves matter more than a file save or a photo upload.
CHANGE_WEIGHT = {"X": 4, "E": 3, "D": 3, "I": 3, "P": 3, "A": 2, "N": 2, "M": 2, "F": 1}

def change_size(dg, prev, today):
    """Size of the change since the job's last AI card (Maxwell, 3 Dec 2026: bigger changes first).
    Weighted count of events dated since that card; a job that never had an AI card counts its last 30 days.
    A staff override or note on the Job cards tab puts the job near the front."""
    had_ai = bool(prev.get("Evidence hash"))
    since = str(prev.get("Card updated") or "")[:10] if had_ai else ""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", since): since = (today - dt.timedelta(days=30)).isoformat()
    size = sum(CHANGE_WEIGHT.get(e["id"][:1], 1) for e in dg["events"] if e["date"] != "undated" and e["date"] >= since)
    h = dg["human"]
    if h["override_waiting_on"] or h["override_next_action"] or h["human_note"]: size += 20
    return size

def current_format(row):
    """True when this Job cards row holds an AI card in today's format (its evidence hash starts 'v2-')."""
    return str((row or {}).get("Evidence hash") or "").startswith(f"v{digest.CARD_FORMAT}-")

RULES_DATE = dt.date(2026, 12, 11)   # files written before this (to 10 Dec 2026) predate the tighter wording rules (no codes or initials, no staff named in the next step)

def wording_redo(row):
    """True for a Context File written before RULES_DATE whose checks flagged its wording: it is rewritten once under
    the tighter rules. One written on or after that date is never forced again (no daily loop)."""
    row = row or {}
    when = d(row.get("Card updated"))
    return bool(when and when < RULES_DATE and current_format(row) and "wording:" in str(row.get("Checks") or ""))

def old_hash(row):
    """True for an AI card in today's format whose evidence hash was taken the old way (whole facts dict, before 8 Dec
    2026: "v2-" + hex, no "k"). Such a hash can never match again, so without the switch below every card is rewritten."""
    h = str((row or {}).get("Evidence hash") or "")
    return current_format(row) and not h.startswith(digest.HASH_PREFIX) and h != digest.REFUSED_HASH   # a refused card is re-asked, never restamped

def prune_cache(cache, digests):
    """Drop cached AI cards of the jobs processed today whose evidence hash is not today's: they can never be used
    again. Jobs not processed today keep theirs. File dates are not used (restoring the state resets them all)."""
    n = 0
    for r, dg in digests.items():
        keep = f"{r}-{dg['hash']}.json"
        for f in cache.glob(f"{r}-*.json"):
            if f.name != keep: f.unlink(); n += 1
    return n

def card_folder(dg):
    """The one job folder the card belongs in, or (None, reason)."""
    fs = dg["facts"]["job_folders"]
    if len(fs) == 1: return fs[0], ""
    if not fs:   # files kept loose in the client folder: the Context File goes there, named for the job
        cf = dg["facts"].get("client_folder") or ""
        return (cf, "") if cf else (None, "no job or client folder in SharePoint – card kept on the register only")
    name = (dg["facts"]["job_name"] or "").lower()
    hit = [f for f in fs if f.split("/")[-1].lower().split(" - ", 1)[-1] in name]
    return (hit[0], "") if len(hit) == 1 else (None, "two folders use this job number (" + " | ".join(fs) + ") – card kept on the register only")

def sp_base(wb):
    """https://<tenant>.sharepoint.com/sites/<site>/Shared Documents, from the Clients tab's SharePoint folder links."""
    _, cl = read_sheet(wb, "Clients")
    for r in cl:
        u = str(r.get("SharePoint folder") or "")
        if "/Shared Documents/" in u: return u.split("/Shared Documents/")[0] + "/Shared Documents"
    return ""

def cards_step(new_xlsx, live_xlsx, cfg, log, only_refs=None, force=False, today=None):
    """Update the Job cards tab inside new_xlsx (saved in place). Returns a summary dict incl. the refs whose card changed."""
    from openpyxl import load_workbook
    today = today or dt.date.today()
    t0 = time.time()
    wb = load_workbook(new_xlsx)
    wl = load_workbook(live_xlsx, read_only=True) if live_xlsx and Path(live_xlsx).exists() else None
    src = digest.Sources(wb, wl)
    _, prev = read_sheet(wl, "Job cards") if wl is not None else ([], [])
    if not prev: _, prev = read_sheet(wb, "Job cards")
    live_cards = {norm_ref(str(r.get("Job ref") or "")): r for r in prev}
    refs = sorted(set(only_refs)) if only_refs else src.card_candidates()
    refs = [r for r in refs if r in src.jobs or r in src.files or r in live_cards]   # a job folder with no register row still gets a card
    src.preload(refs)
    digests = {r: digest.build(src, r, today) for r in refs}
    try:   # what the trim left out, for the Missed tab; never stops the cards. A partial run (only_refs) must not overwrite the full list
        if only_refs: raise StopIteration
        import csv as _csv
        with open(OUT / "digest_trimmed.csv", "w", newline="", encoding="utf-8") as f_:
            w_ = _csv.writer(f_); w_.writerow(["job_ref", "events_dropped", "emails_cut"])
            for r_ in refs:
                t_ = digests[r_].get("trimmed") or {}
                if t_.get("events_dropped") or t_.get("emails_cut"): w_.writerow([r_, t_.get("events_dropped", 0), t_.get("emails_cut", 0)])
    except StopIteration: pass
    except Exception as e_: log(f"  digest_trimmed.csv not written: {e_}")
    dirty = [r for r in refs if force or str((live_cards.get(r) or {}).get("Evidence hash") or "") != digests[r]["hash"]]
    redo = {r for r in refs if wording_redo(live_cards.get(r))}   # flagged before the tighter rules: rewrite once
    dirty += [r for r in sorted(redo) if r not in dirty]
    # One-off switch to the evidence-only hash (8 Dec 2026): a current-format AI card with an old-style hash and no
    # evidence dated since it was written keeps its text and just takes the new hash, instead of every card being
    # rewritten once. Any card with new evidence (or a staff override or note) is rewritten as usual.
    restamp = set() if force else {r for r in dirty if old_hash(live_cards.get(r)) and change_size(digests[r], live_cards[r], today) == 0}
    dirty = [r for r in dirty if r not in restamp]
    raw_limit = str(cfg.get("cards_ai_per_run") or "0").strip()   # 0 or blank: every job that changed gets a new card today
    limit = int(raw_limit) if raw_limit.isdigit() and int(raw_limit) > 0 else len(refs)   # a number: at most that many AI cards this run
    card_day = {r: str((live_cards.get(r) or {}).get("Card updated") or "")[:10] for r in dirty}   # never carded = blank = first
    dirty.sort(key=lambda r: (r not in (only_refs or ()), card_day[r], -src.priority(r)))   # oldest card first, then priority
    # cache: a card already made for exactly this evidence (an earlier run that could not save, or a retry after someone
    # saved the register) costs nothing, so every cached card is used and does not count towards the daily limit
    cache = WORK / "ai_cache"; cache.mkdir(exist_ok=True)
    cards = {r: load_json(cache / f"{r}-{digests[r]['hash']}.json") for r in dirty if r not in redo and (cache / f"{r}-{digests[r]['hash']}.json").exists()}
    uncached = [r for r in dirty if r not in cards]
    todo, waiting = uncached[:limit], uncached[limit:]
    (WORK / "digest").mkdir(exist_ok=True)
    for r in todo: save_json(WORK / "digest" / f"{r}.json", digests[r])   # scratch copy of what the AI saw
    log(f"  job cards: {len(refs)} jobs, {len(dirty)} changed since their last card, {len(cards)} from the cache (free), {len(todo)} sent to the AI"
        + (f", {len(restamp)} unchanged cards moved to the evidence-only hash (no AI)" if restamp else "")
        + (f", {len(waiting)} wait for the next run (daily limit {limit})" if waiting else ""))
    if todo: log("  oldest cards first: " + ", ".join(f"{r} (card {card_day[r] or 'none'})" for r in todo[:10]) + (f" ... last sent card {card_day[todo[-1]] or 'none'}" if len(todo) > 10 else ""))
    new, usage = ai_step.run([digests[r] for r in todo], cfg, log) if todo else ({}, {"calls": 0})
    for r, c in new.items(): save_json(cache / f"{r}-{digests[r]['hash']}.json", c)
    cards.update(new)
    prune_cache(cache, digests)
    write_cards = cfg.get("WRITE_CARDS_TO_SHAREPOINT", "no").lower() == "yes"
    base = sp_base(wb); clients_path = cfg.get("CLIENTS_PATH", "Banks Chartered surveyors/Clients")
    gl = glossary(); entries, changed, checks = {}, [], 0
    for r in refs:
        dg = digests[r]; cells = None
        folder, why_no_folder = card_folder(dg)
        if r in cards:
            card, problems = validate.check(cards[r], dg, gl)
            for p in [p for p in problems if p.startswith("wording:")]: log(f"  {r} {p}")   # for prompt tuning, not for staff
            problems = [p for p in problems if not p.startswith("wording:")]
            if why_no_folder: problems.append(why_no_folder)
            cells = to_register.ai_cells(dg, card, problems, gl, today); changed.append(r); checks += bool(problems)
            if any(p.startswith(validate.REFUSED) for p in problems):   # refused: no cached copy, so the next run asks the AI again
                try: (cache / f"{r}-{dg['hash']}.json").unlink()
                except OSError: pass
        elif r in restamp:   # same card, new-style hash; the fact cells still refresh from the digest
            cells = {"Evidence hash": dg["hash"]}
        elif r in dirty:
            had_ai = current_format(live_cards.get(r))   # an older-format card is not kept: it reads as confusing
            note = ("not signed in to Claude" if usage.get("skipped") == "not signed in" else
                    f"over today's limit of {limit} cards" if r in waiting else "the AI step failed")
            if had_ai:   # keep the last good card, say it is out of date; its old hash means it is retried next run
                cells = {"Checks": f"New evidence since this card ({note}); it will be updated on the next run."}
            else:
                cells = to_register.fallback_cells(dg, today, f"Basic card only ({note}): from the register, not checked against the emails.")
                changed.append(r)
        new_link = base + "/" + quote(f"{clients_path}/{folder}/{CARD_FILE.format(ref=r)}") if (write_cards and folder and base) else ""
        if r in cards and new_link:   # only a written (AI) card gets a PDF in the job folder
            cells["Card PDF"] = new_link
        elif new_link and current_format(live_cards.get(r)) and str((live_cards.get(r) or {}).get("Card PDF") or "") not in ("", new_link):
            # same card, but its file has a new name or place (e.g. "00 " added, 10 Dec 2026): saved again, no AI
            cells = dict(cells or {}, **{"Card PDF": new_link}); changed.append(r)
        entries[r] = dict(dg=dg, cells=cells)
    # Only cards in the current format stay in job folders. A basic card, or an AI card in an older format, comes out
    # (SharePoint recycle bin) until the job's new card is written; a new card in another folder also clears the old file.
    # The row stays on the Job cards tab.
    remove = {}
    for r, prev in live_cards.items():
        link = str(prev.get("Card PDF") or "")
        if not link or current_format(prev): continue
        if r in cards:
            if (entries.get(r) or {}).get("cells", {}).get("Card PDF") != link: remove[r] = link   # replaced in place otherwise
            continue
        remove[r] = link
        if entries.get(r) and entries[r].get("cells") is not None: entries[r]["cells"]["Card PDF"] = None
        else: prev["Card PDF"] = None
    note = (f"{today:%d/%m/%Y} – {len(refs)} jobs checked, {len(dirty)} changed, {len(cards)} cards rewritten by AI "
            f"({usage.get('calls', 0)} calls, ~{(usage.get('input_tokens', 0) + usage.get('output_tokens', 0)) // 1000}k tokens), {checks} with checks"
            + (f"; AI skipped: {usage['skipped']}" if usage.get("skipped") else ""))
    to_register.write(wb, entries, live_cards, gl, today, note)
    wb.save(new_xlsx)
    save_json(WORK / "last_run.json", dict(date=today.isoformat(), changed=changed, note=note, usage=usage, seconds=round(time.time() - t0)))
    log("  " + note)
    return dict(changed=changed, note=note, usage=usage, remove=remove)

def card_rows(xlsx):
    from openpyxl import load_workbook
    wb = load_workbook(xlsx, read_only=True)
    _, rows = read_sheet(wb, "Job cards"); _, cl = read_sheet(wb, "Clients")
    return {norm_ref(str(r.get("Job ref") or "")): r for r in rows}, {str(c.get("Client ref") or ""): c for c in cl}

def step_inputs(xlsx):
    """-> ({job ref: Jobs row}, Rules chain): what the shared next-step resolver needs beside the Job cards row.
    Fails soft: a missing tab or a bad Rules tab gives empty inputs and the PDF falls back to the card row alone."""
    try:
        from openpyxl import load_workbook
        from shared.next_step import rules_chain
        wb = load_workbook(xlsx, read_only=True)
        _, jobs = read_sheet(wb, "Jobs")
        jobs = {norm_ref(str(r.get("Job ref") or "")): r for r in jobs}
        return jobs, rules_chain(wb)
    except Exception as e:
        print(f"  next-step inputs unavailable, Context File uses the card alone: {str(e)[:120]}", flush=True)
        return {}, {}

# Columns of a Job cards row that change every run without the card's text changing: not part of the PDF fingerprint.
NOT_READER = {"Card updated", "Evidence hash", "Days late", "Days since activity", "Checks", "Confidence"}
PDF_MANIFEST = WORK / "pdf_manifest.json"   # {ref: fingerprint of the card text last saved to SharePoint}; kept by the state

def reader_hash(row, link):
    """Fingerprint of what a reader sees on the card, plus where it is saved."""
    txt = {k: v for k, v in row.items() if k not in NOT_READER}
    return hashlib.sha1(json.dumps([txt, link], sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()

def publish_pdfs(xlsx, refs, cfg, sp, log, manifest_path=None):
    """Render the changed cards and (if WRITE_CARDS_TO_SHAREPOINT=yes) save each into its job folder.
    A card whose text is the same as the copy last saved to SharePoint is not uploaded again (manifest in output/)."""
    rows, clients = card_rows(xlsx)
    jobs, chain = step_inputs(xlsx)
    pdir = WORK / "pdf"; pdir.mkdir(exist_ok=True)
    write = cfg.get("WRITE_CARDS_TO_SHAREPOINT", "no").lower() == "yes" and sp is not None
    clients_path = cfg.get("CLIENTS_PATH", "Banks Chartered surveyors/Clients")
    mpath = Path(manifest_path) if manifest_path else PDF_MANIFEST
    try: done = json.loads(mpath.read_text(encoding="utf-8")) if mpath.exists() else {}
    except (ValueError, OSError): done = {}
    n_up = n_made = n_same = 0
    for r in refs:
        row = rows.get(r)
        if not row or not row.get("Evidence hash"): continue   # no PDF until the job's card has been written
        n_made += 1
        p = pdir / CARD_FILE.format(ref=r)
        render.card_pdf(row, clients.get(r.split("-")[0], {}), p, jobs.get(r), chain)
        link = str(row.get("Card PDF") or "")
        if write and link:
            h = reader_hash(row, link)
            if done.get(r) == h: n_same += 1; continue   # the copy in the job folder already says this
            from urllib.parse import unquote
            path = unquote(link.split("/Shared Documents/", 1)[1])
            try: sp.upload_small(path, p.read_bytes()); n_up += 1; done[r] = h
            except Exception as e: log(f"  card upload failed for {r}: {str(e)[:120]}"); continue
            # the file's earlier names in this folder: to the recycle bin once the current one is saved
            for old in OLD_CARD_FILES:
                _recycle_app_file(sp, path.rsplit("/", 1)[0] + "/" + old.format(ref=r), log)
    if write: mpath.write_text(json.dumps(done, sort_keys=True), encoding="utf-8")
    log(f"  {n_made} card PDFs made in {pdir}" + (f", {n_up} saved to job folders, {n_same} unchanged (not uploaded)" if write else " (saving to job folders is off: WRITE_CARDS_TO_SHAREPOINT)"))

def _recycle_app_file(sp, path, log):
    """Move one file to the SharePoint recycle bin, only if this app created it (never a person's file)."""
    import requests
    try:
        it = sp.item(path)
        if not it or "application" not in (it.get("createdBy") or {}): return False
        x = requests.delete(f"https://graph.microsoft.com/v1.0/drives/{sp.drive}/items/{it['id']}", headers=sp._h(), timeout=60)
        return x.status_code in (204, 404)
    except Exception as e:
        log(f"  could not remove {path.rsplit('/', 1)[-1]}: {str(e)[:120]}"); return False

def remove_basic_pdfs(remove, cfg, sp, log):
    """Move basic and older-format card PDFs ({ref: Card PDF link}) to the SharePoint recycle bin. Only a file named
    '00 Job card - <ref>.pdf' that was created by this app (not by a person) is touched."""
    if not remove or sp is None or cfg.get("WRITE_CARDS_TO_SHAREPOINT", "no").lower() != "yes": return
    import requests
    from urllib.parse import unquote
    gone = []
    for r, link in sorted(remove.items()):
        try:
            path = unquote(link.split("/Shared Documents/", 1)[1])
            if not any(path.endswith("/" + n.format(ref=r)) for n in (CARD_FILE,) + OLD_CARD_FILES): continue
            it = sp.item(path)
            if not it or "application" not in (it.get("createdBy") or {}): continue
            x = requests.delete(f"https://graph.microsoft.com/v1.0/drives/{sp.drive}/items/{it['id']}", headers=sp._h(), timeout=60)
            if x.status_code in (204, 404): gone.append(r)
            else: log(f"  could not remove the old card for {r}: {x.status_code}")
        except Exception as e:
            log(f"  could not remove the old card for {r}: {str(e)[:120]}")
    log(f"  {len(gone)} basic or older-format card PDFs moved to the SharePoint recycle bin" + (": " + ", ".join(gone) if gone else ""))

def make_pack(xlsx, refs, title=None, today=None):
    rows, clients = card_rows(xlsx)
    jobs, chain = step_inputs(xlsx)
    sel = [rows[r] for r in refs if r in rows]
    (WORK / "packs").mkdir(exist_ok=True)
    today = today or dt.date.today()
    out = WORK / "packs" / f"Job cards {today:%Y-%m-%d} ({len(sel)} jobs).pdf"
    render.pack_pdf(sel, clients, out, title=title, today=today, jobs=jobs, chain=chain)
    return out

def make_sp(cfg, log):
    import msal, time as _t
    sys.path.insert(0, str(HERE / "register"))
    from sp_sync import SP
    app = msal.ConfidentialClientApplication(cfg["CLIENT_ID"], authority=f"https://login.microsoftonline.com/{cfg['TENANT_ID']}", client_credential=cfg["CLIENT_SECRET"])
    st = {"t": None, "e": 0}
    def token():
        if _t.time() > st["e"] - 120:
            r = app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"]); st.update(t=r["access_token"], e=_t.time() + int(r.get("expires_in", 600)))
        return st["t"]
    return SP(token, cfg.get("DRIVE_ID", "b!RIw07MbkoECGamabF3Vo-LDGBpcESVFFjEDNApbmj3wt_aQn7XsCQbjt0QBC3hoV"), log)

def main(argv):
    cfg = settings(); log = lambda s: print(s, flush=True)
    offline = "--offline" in argv; pack = "--pack" in argv; pack_all = "--pack-all-live" in argv
    refs = sorted({norm_ref(a) for a in argv if norm_ref(a)})
    reg_path = cfg.get("REGISTER_PATH", "Banks Chartered surveyors/Clients/Banks Client Records List/BANKS CLIENT MASTER SPREADSHEET/Banks Client Register - (MASTER SPREADSHEET).xlsx")
    live = OUT / "register" / "live.xlsx"; work = WORK / "ondemand.xlsx"
    sp = None if offline else make_sp(cfg, log)
    for attempt in range(3):
        etag = None
        if sp:
            etag = sp.download(reg_path, live)
            if not etag: sys.exit("could not download the master register")
        shutil.copy(live, work)
        if refs: cards_step(work, live, cfg, log, only_refs=refs, force=True)
        if offline or not refs: break
        if cfg.get("WRITE_TO_SHAREPOINT", "no").lower() != "yes":
            log(f"  WRITE_TO_SHAREPOINT is not 'yes': the master register was not updated (result in {work})"); break
        r = sp.upload(reg_path, work, if_match=etag)
        if r == "ok": log("  master register updated in place"); break
        log("  someone saved the register meanwhile: downloading again and redoing the cards")
    else:
        sys.exit("the register kept changing; not updated")
    if refs: publish_pdfs(work, refs, cfg, sp, log)
    if pack or pack_all:
        sel = refs or sorted(card_rows(work)[0])
        out = make_pack(work, sel)
        log(f"  pack: {out}")
        if sp and cfg.get("WRITE_CARDS_TO_SHAREPOINT", "no").lower() == "yes":
            folder = reg_path.rsplit("/", 1)[0] + "/Job card packs"
            sp.upload_small(f"{folder}/{out.name}", out.read_bytes()); log(f"  pack saved to SharePoint: {folder}/{out.name}")
    if work.exists() and not offline and refs and cfg.get("WRITE_TO_SHAREPOINT", "no").lower() == "yes": work.unlink()

if __name__ == "__main__":
    main(sys.argv[1:])

"""
run_all.py - the whole daily run, in order. Read and record only.
  1. download the live register (with its version tag)
  2. bring the yellow config tables and Change Queue statuses back from it
  3. fetch monday (if MONDAY_TOKEN is set)
  4. daily scan (files, mail, evidence layer, evidence packs), then automatic chasing of third parties (chasing/)
  5. build the register from the scan, finalise it (protected columns carried across), then the job cards
     (Job cards tab; AI only for jobs whose evidence changed)
  6. validate, and the run report (what changed, what needs a person)
  7. upload (only if WRITE_TO_SHAREPOINT=yes) in place over the master, with a version check and a re-merge if someone
     saved meanwhile; then the changed job card PDFs into their job folders (only if WRITE_CARDS_TO_SHAREPOINT=yes)
Usage: python run_all.py            (dry run unless settings say otherwise)
       python run_all.py --emails-since 2026-11-26   (passed through to the scan)
"""
import os, sys, csv, json, shutil, subprocess, time, datetime as dt, traceback
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent          # the emailsync folder
REG = HERE / "register"; OUT = HERE / "output"; CFG = HERE / "config"; WORK = OUT / "register"
sys.path.insert(0, str(REG)); sys.path.insert(0, str(HERE))
from prepare_inputs import prepare
from finalise_register import finalise, export_live_tables, rebaseline
WORK.mkdir(parents=True, exist_ok=True)
LOGF = open(OUT / "scan_log.txt", "a", encoding="utf-8")
def log(s):
    print(s, flush=True); LOGF.write(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} [run_all] {s}\n"); LOGF.flush()
cfg = {}
for line in (HERE / "settings.env").read_text(encoding="utf-8", errors="replace").splitlines():
    if "=" in line and not line.strip().startswith("#"):
        k, v = line.split("=", 1); cfg[k.strip()] = v.strip()
REGISTER_PATH = cfg.get("REGISTER_PATH", "Banks Chartered surveyors/Clients/Banks Client Records List/BANKS CLIENT MASTER SPREADSHEET/Banks Client Register - (MASTER SPREADSHEET).xlsx")
EVIDENCE_PATH = cfg.get("EVIDENCE_PATH", "Banks Chartered surveyors/Clients/Banks Client Records List/BANKS CLIENT MASTER SPREADSHEET/Evidence packs")
WRITE = cfg.get("WRITE_TO_SHAREPOINT", "no").lower() == "yes" and not os.environ.get("RUN_ALL_OFFLINE")   # never write from an offline/test run
DRIVE = cfg.get("DRIVE_ID", "b!RIw07MbkoECGamabF3Vo-LDGBpcESVFFjEDNApbmj3wt_aQn7XsCQbjt0QBC3hoV")
notes = []
def token():
    import msal, time
    if not hasattr(token, "app"):
        token.app = msal.ConfidentialClientApplication(cfg["CLIENT_ID"], authority=f"https://login.microsoftonline.com/{cfg['TENANT_ID']}", client_credential=cfg["CLIENT_SECRET"])
        token.t, token.e = None, 0
    if time.time() > token.e - 120:
        r = token.app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"]); token.t, token.e = r["access_token"], time.time() + int(r.get("expires_in", 600))
    return token.t
from sp_sync import SP
sp = SP(token, DRIVE, log)

def step(name, fn, *a, critical=False):
    try:
        log(f"--- {name}"); return fn(*a)
    except Exception as e:
        log(f"{name} FAILED: {str(e)[:200]}"); LOGF.write(traceback.format_exc()); notes.append(f"{name} failed: {str(e)[:120]}")
        if critical: raise
        return None

live = WORK / "live.xlsx"
etag = None if os.environ.get("RUN_ALL_OFFLINE") else step("download live register", sp.download, REGISTER_PATH, live)
if os.environ.get("RUN_ALL_LIVE_FILE"): shutil.copy(os.environ["RUN_ALL_LIVE_FILE"], live); etag = "test"
if not etag and live.exists(): live.unlink()
done = step("read config tables and queue statuses from the live register", export_live_tables, live if etag else None, CFG, OUT) or []
if done: log("  from live file: " + ", ".join(done))
if cfg.get("MONDAY_TOKEN"):
    def monday():
        import monday_fetch; return monday_fetch.run(cfg, OUT, log)
    step("monday", monday)
if not os.environ.get("RUN_ALL_OFFLINE"):
    def tracker():
        sys.path.insert(0, str(HERE / "cards")); import tracker as T
        return T.fetch(sp, cfg, log)
    step("planning tracker (only if changed)", tracker)
def scan():
    (OUT / "scan_notes.json").unlink(missing_ok=True)
    r = subprocess.run([sys.executable, str(HERE / "daily_scan.py")] + sys.argv[1:], cwd=HERE)
    if r.returncode != 0: raise RuntimeError("daily_scan.py ended with an error - building from the last good outputs")
if not os.environ.get("RUN_ALL_SKIP_SCAN"): step("daily scan", scan)
if (OUT / "scan_notes.json").exists():   # what the scan had to work around (a mailbox not fully read, a SharePoint re-list): goes in the run report
    try: notes += [str(n) for n in json.loads((OUT / "scan_notes.json").read_text(encoding="utf-8"))]
    except Exception: pass
def chase():   # automatic chasing of third parties (chasing/README.md); before the build so its log goes on this register
    sys.path.insert(0, str(HERE / "chasing")); import run_chase
    return run_chase.chase_step(OUT, CFG, live if etag else None, cfg, token, log)
chase_res = step("automatic chasing", chase)
if chase_res and chase_res.get("failed"): notes.append(f"automatic chasing failed: {chase_res['failed']} chase(s) not sent (see the Chase log tab)")
def build():
    w = WORK / "work"
    if w.exists(): shutil.rmtree(w)
    prepare(OUT, w, REG / "data")
    for f in ("build.py", "enrich.py", "merge_progress.py", "jobcalc.py", "rules.py", "services.py"): shutil.copy(REG / f, w / f)
    env = dict(os.environ, REGISTER_OUT=str(WORK / "built.xlsx"), EMAILSYNC_ROOT=str(HERE), REGISTER_LIVE_RULES=str(live) if etag else "", REGISTER_GENERATED=str(OUT / "register_generated.json"))   # merge_progress imports shared/paid.py
    # finalise replaces the Timeline tab with the scan's timeline when there is one: build then writes only its header
    tl = OUT / "job_timeline.csv"
    if tl.exists():
        with open(tl, encoding="utf-8") as f:
            if next(csv.DictReader(f), None) is not None: env["REGISTER_TIMELINE_LATER"] = "1"   # same test as finalise's "if tl"
    for script in ("merge_progress.py", "build.py"):
        r = subprocess.run([sys.executable, script], cwd=w, env=env, capture_output=True, text=True)
        if r.returncode != 0: raise RuntimeError(f"{script}: {r.stderr[-400:]}")
    return WORK / "built.xlsx"
built = step("build register", build, critical=True)
res = step("finalise (carry human and Claude edits)", finalise, built, live if etag else None, OUT, CFG, OUT / "register_generated.json", WORK / "new.xlsx", critical=True)
if res:
    log(f"  carried {res['carried']} protected cells; {len(res['orphans'])} orphaned" + ("  (first automated run: the live file is the baseline, edits are tracked from now on)" if res.get("first_run") else ""))
    notes += [f"orphaned: {o}" for o in res["orphans"][:30]]
def board_notes():   # notes on each job's page and on its tasks, and done ticks, from the job board: job card evidence
    import json
    sys.path.insert(0, str(HERE))
    from shared import board_list as BL
    ids = {}
    for line in (CFG / "board_list.env").read_text(encoding="utf-8").splitlines() if (CFG / "board_list.env").exists() else []:
        if "=" in line and not line.lstrip().startswith("#"): k, v = line.split("=", 1); ids[k.strip()] = v.strip()
    site, lst_id = cfg.get("BOARD_SITE_ID") or ids.get("BOARD_SITE_ID"), cfg.get("BOARD_LIST_ID") or ids.get("BOARD_LIST_ID")
    if not (site and lst_id): log("  no job board List set up: no notes read"); return
    notes = BL.JobBoardList(token, site, lst_id).job_notes()
    (OUT / "cards").mkdir(parents=True, exist_ok=True)
    (OUT / "cards" / "board_notes.json").write_text(json.dumps(notes, ensure_ascii=False), encoding="utf-8")
    log(f"  {sum(len(v) for v in notes.values())} notes on {len(notes)} jobs")
if res: step("notes from the job board", board_notes)
def cards():
    sys.path.insert(0, str(HERE / "cards")); import run_cards
    return run_cards.cards_step(WORK / "new.xlsx", live if etag else None, cfg, log)
card_res = step("job cards (changed jobs only)", cards) if res else None
def baseline_after_cards():   # the cards wrote the Claude columns after finalise saved its baseline: record them too,
    n = rebaseline(WORK / "new.xlsx", CFG, OUT / "register_generated.json")   # so tomorrow they are not counted as hand edits
    log(f"  baseline updated for {n} job-card cells")
if card_res is not None: step("baseline after job cards", baseline_after_cards)
if card_res and card_res.get("usage", {}).get("skipped"):   # e.g. the Claude token is wrong or expired: make the run fail so someone is told
    notes.append(f"job cards AI step failed: {card_res['usage']['skipped']} (check CLAUDE_CODE_OAUTH_TOKEN)")
def validate(new, old):
    from openpyxl import load_workbook
    n = load_workbook(new, read_only=True); problems = []
    for t in ("Clients", "Jobs", "Timeline", "Job cards"):
        if t not in n.sheetnames: problems.append(f"missing tab {t}")
    if old and Path(old).exists():
        o = load_workbook(old, read_only=True)
        for t in ("Clients", "Jobs"):
            if t in o.sheetnames and t in n.sheetnames and n[t].max_row < 0.9 * o[t].max_row: problems.append(f"{t} shrank from {o[t].max_row} to {n[t].max_row} rows")
            if t in o.sheetnames and t in n.sheetnames:
                oh = [c.value for c in next(o[t].iter_rows(max_row=1))]; nh = [c.value for c in next(n[t].iter_rows(max_row=1))]
                lost = [c for c in oh if c and c not in nh]
                if lost: problems.append(f"{t} lost columns: {lost}")
    return problems
problems = step("validate", validate, WORK / "new.xlsx", live if etag else None) or []
for p in problems: log("  VALIDATION: " + p)
published = None
if WRITE and not problems:
    def publish():
        tag = etag
        if not tag or tag == "test": raise RuntimeError("the live register was not downloaded this run: the master is not overwritten blind")
        # Someone with the master open in Excel (desktop or browser) holds a SharePoint lock (423) and changes its eTag
        # without saving. Wait for them to close it (5 min at a time, up to LOCK_WAIT_MIN), re-merging if they saved.
        merges, waited, lock_wait = 0, 0, int(cfg.get("LOCK_WAIT_MIN") or 60)
        while True:
            r = sp.upload(REGISTER_PATH, WORK / "new.xlsx", if_match=tag)
            if r == "ok":
                pend = Path(str(OUT / "register_generated.json") + ".pending")
                if pend.exists(): pend.replace(OUT / "register_generated.json")   # baseline = what is now really in SharePoint
                log("  register uploaded"); break
            if r == "locked":
                if waited >= lock_wait: raise RuntimeError(f"the master was open in Excel (SharePoint lock) for over {lock_wait} min; not overwritten")
                log(f"  the master is open in Excel somewhere (SharePoint lock): waiting 5 min ({waited} of {lock_wait} min so far)")
                time.sleep(300); waited += 5; continue
            merges += 1
            if merges > 3: raise RuntimeError("live file kept changing; not overwritten")
            log("  the live file changed during the run: re-downloading and re-merging")
            tag = sp.download(REGISTER_PATH, live)
            finalise(WORK / "built.xlsx", live, OUT, CFG, OUT / "register_generated.json", WORK / "new.xlsx")
            if card_res is not None: cards(); baseline_after_cards()   # cards already written this run come from the AI cache: no new AI calls
        # Only packs whose content changed since their last upload, 8 at a time (the state unzip re-dates every file,
        # so a file date can't tell what changed: 7 Dec 2026, 683 packs re-uploaded, ~8 min).
        from evidence_upload import upload_changed
        upload_changed(sp.upload_small, OUT / "evidence", OUT / "evidence_uploaded.json", EVIDENCE_PATH, log,
                       workers=int(cfg.get("EVIDENCE_UPLOAD_PARALLEL") or 8))
        return True
    published = step("publish to SharePoint", publish)
    if card_res:   # the job folders get today's cards even if the master could not be saved (e.g. left open in Excel)
        def pdfs():
            sys.path.insert(0, str(HERE / "cards")); import run_cards
            run_cards.publish_pdfs(WORK / "new.xlsx", card_res["changed"], cfg, sp, log)
            if published: run_cards.remove_basic_pdfs(card_res.get("remove") or {}, cfg, sp, log)   # only once the master no longer links them
        step("job card PDFs", pdfs)
elif WRITE:
    log("  NOT uploaded: validation problems (see above)")
else:
    log(f"  dry run: new register at {WORK / 'new.xlsx'} (set WRITE_TO_SHAREPOINT=yes in settings.env to publish)")
def refresh_clients():   # the scan's client list follows the register, so new emails and names feed the next run
    from openpyxl import load_workbook
    ws = load_workbook(WORK / "new.xlsx", read_only=True)["Clients"]; rows = list(ws.iter_rows(values_only=True)); h = list(rows[0])
    import re
    with open(HERE / "clients.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["ref", "names", "emails", "active"])
        for r in rows[1:]:
            g = lambda c: str(r[h.index(c)] or "") if c in h else ""
            em = sorted(set(x.lower() for x in re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+", g("Email") + " " + g("Other names (business, property, trading name, nickname)"))))
            names = " | ".join(x for x in (g("Folder name (SharePoint)"), g("Monday name"), g("Company"), g("Other names (business, property, trading name, nickname)"), g("Contact people")) if x)
            w.writerow([g("Client ref"), names, ";".join(em), "1" if (str(g("Live jobs")) not in ("", "0", "None")) else "0"])
step("refresh clients.csv for the next scan", refresh_clients)
def run_report_step():  # the report after each run (register/run_report.py); a problem here never fails the run
    try:
        import run_report
        if WRITE and not problems: status = "Master register updated in SharePoint" if published else "Master register NOT updated this run (see run problems)"
        elif WRITE: status = "Master register NOT updated: validation problems (see run problems)"
        else: status = "Dry run: nothing was written to SharePoint"
        run_report.run(live if etag else None, WORK / "new.xlsx", WORK, cfg, log, sp=sp, token_fn=token, write=WRITE, status=status,
                       notes=notes, problems=problems, cards=len(card_res.get("changed") or []) if card_res else None,
                       kept_edits=(res or {}).get("kept"))
    except Exception as e:
        log(f"run report FAILED (the run itself is unaffected): {str(e)[:200]}"); LOGF.write(traceback.format_exc())
run_report_step()
# The Job board step (daily.yml, after this script) builds today's board from the master this run built. new.xlsx is
# removed just below, so it gets its own copy; output/register/ is never saved in the state (state_sync.py SKIP),
# and the board step deletes the copy when it is done.
if (WORK / "new.xlsx").exists():
    try: shutil.copyfile(WORK / "new.xlsx", WORK / "board_master.xlsx")
    except OSError as e: log(f"copy of the master for the Job board FAILED (the board step will say so): {e}")
if WRITE and not problems and (OUT / "register_generated.json").exists() and not Path(str(OUT / "register_generated.json") + ".pending").exists():
    (WORK / "new.xlsx").unlink(missing_ok=True)   # the master in SharePoint is the only copy; nothing local to swap in
log("run_all done" + (" with notes: " + "; ".join(notes[:5]) if notes else ""))
if any("failed" in n for n in notes) or problems:
    sys.exit(1)   # a failed step or a validation problem marks the run failed (GitHub emails the owner)

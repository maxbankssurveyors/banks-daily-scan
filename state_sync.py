"""
state_sync.py - keeps the run's memory in SharePoint so the daily run can happen on a fresh cloud machine
(GitHub Actions) with nothing kept between runs.

  python state_sync.py pull     download and unpack the state (scan position, mail store, read cache, Monday cache,
                                job-card cache, first-pass data, config) before the run
  python state_sync.py due      exit 0 if today's run should happen now (06:00 GMT or later, not done today), else 1
  python state_sync.py early    before the pull: exit 3 only if a state saved by a good run today is already in
                                SharePoint (its name ends _ok.zip), so the 07:30 safety net stops before the 66 MB download;
                                any other exit (0, or an error) means carry on to the pull and the usual "due" check
  python state_sync.py push     pack and upload the state after a good run (marks today as done)
  python state_sync.py seed     first time only: upload this PC's state as the starting point

The state lives next to the master register, as dated zips (the newest 3 are kept; older ones go to the recycle bin):
  .../BANKS CLIENT MASTER SPREADSHEET/_automation state (do not edit)/emailsync_state_YYYY-MM-DD_HHMM.zip
Client data in it never goes to GitHub; it stays in SharePoint.
"""
import sys, io, os, json, zipfile, datetime as dt
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "cards")); sys.path.insert(0, str(HERE / "register"))
from common import settings
from run_cards import make_sp

# what is kept between runs (everything else is rebuilt each run)
KEEP_DIRS = ["output", "register/data", "config"]
KEEP_FILES = ["clients.csv"]
SKIP = ("output/register/", "output/cards/pdf/", "output/cards/packs/", "output/cards/ai_cwd/", "output/cards/digest/", "output/job_copy/", "output/job_copy_orig/", "__pycache__")

def state_folder(cfg):
    reg = cfg.get("REGISTER_PATH", "Banks Chartered surveyors/Clients/Banks Client Records List/BANKS CLIENT MASTER SPREADSHEET/Banks Client Register - (MASTER SPREADSHEET).xlsx")
    return cfg.get("STATE_FOLDER") or reg.rsplit("/", 1)[0] + "/_automation state (do not edit)"

def saved_states(sp, folder):
    """-> [(name, item id)] of saved states, newest first."""
    import requests
    from urllib.parse import quote
    r = requests.get(f"https://graph.microsoft.com/v1.0/drives/{sp.drive}/root:/{quote(folder)}:/children", headers=sp._h(), params={"$top": "200", "$select": "id,name"}, timeout=60)
    if r.status_code == 404: return []
    r.raise_for_status()
    return sorted(((i["name"], i["id"]) for i in r.json().get("value", []) if i["name"].startswith("emailsync_state_") and i["name"].endswith(".zip")), reverse=True)

DONE = 3   # "early": today is already done (not 1, which an error would also give)

def done_today(names, today):
    """True if one of these saved state names is from a good run (push with RUN_OK) on this GMT date."""
    return any(n.startswith(f"emailsync_state_{today}_") and n.endswith("_ok.zip") for n in names)

def gmt_now():
    """The firm works in GMT all year (Maxwell, 3 Dec 2026): GMT (= UTC), no summer-time shift."""
    return dt.datetime.now(dt.timezone.utc)

def code_config(name):
    """True for a config file the code already has (from git): the state never overwrites it. Only config files that
    exist nowhere but the state are restored. Without this, a change to config/staff.csv or a how-to was undone
    by the next run's restore (7 Dec 2026)."""
    return name.startswith("config/") and (HERE / name).is_file()

def pack():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for d in KEEP_DIRS:
            for p in (HERE / d).rglob("*"):
                rel = p.relative_to(HERE).as_posix()
                if p.is_file() and not any(s in rel for s in SKIP): z.write(p, rel)
        for f in KEEP_FILES:
            if (HERE / f).exists(): z.write(HERE / f, f)
    return buf.getvalue()

def main(cmd):
    cfg = settings(); log = lambda s: print(s, flush=True)
    marker = HERE / "output" / "last_good_run.json"
    if cmd == "due":
        now = gmt_now(); last = json.loads(marker.read_text()).get("date") if marker.exists() else ""
        due = now.hour >= 6 and last != now.date().isoformat()
        log(f"GMT {now:%Y-%m-%d %H:%M}; last good run {last or 'never'}; run now: {'yes' if due else 'no'}")
        sys.exit(0 if due else 1)
    sp = make_sp(cfg, log); folder = state_folder(cfg)
    if cmd == "early":   # any doubt (no listing, a network error): carry on to the pull and the usual "due" check
        now = gmt_now()
        if now.hour < 6: log(f"GMT {now:%Y-%m-%d %H:%M}: before 06:00; run now: no"); sys.exit(DONE)
        try: names = [n for n, _ in saved_states(sp, folder)]
        except Exception as e: log(f"could not list saved states ({str(e)[:120]}): the usual check runs after the restore"); sys.exit(0)
        if done_today(names, now.date().isoformat()):
            log(f"GMT {now:%Y-%m-%d %H:%M}: today's good run is already saved; run now: no"); sys.exit(DONE)
        log(f"GMT {now:%Y-%m-%d %H:%M}: no good run saved today yet; restoring the state"); sys.exit(0)
    if cmd == "pull":
        tmp = HERE / "state.zip"; have = saved_states(sp, folder)
        if not have or not sp.download(f"{folder}/{have[0][0]}", tmp): sys.exit(f"no state found in {folder}: run 'python state_sync.py seed' once from the office PC")
        log(f"restoring {have[0][0]}")
        with zipfile.ZipFile(tmp) as z:   # a config file in the code wins over the state's older copy (staff, how-tos)
            z.extractall(HERE, members=[m for m in z.namelist() if not code_config(m)])
        tmp.unlink(); log(f"state restored ({sum(1 for _ in (HERE / 'output').rglob('*'))} files)")
    elif cmd in ("push", "seed"):
        good = cmd == "push" and os.environ.get("RUN_OK", "true") == "true"   # only a good run counts as today's run
        if good:
            marker.write_text(json.dumps({"date": gmt_now().date().isoformat(), "at": gmt_now().isoformat(timespec="seconds")}))
        data = pack(); tmp = HERE / "state.zip"; tmp.write_bytes(data)
        name = f"emailsync_state_{gmt_now():%Y-%m-%d_%H%M}{'_ok' if good else ''}.zip"   # _ok: "early" can see today is done
        r = sp.upload(f"{folder}/{name}", tmp); tmp.unlink()
        if r != "ok": sys.exit("state upload failed: " + str(r))
        log(f"state saved to SharePoint as {name} ({len(data) // 1_000_000} MB)")
        import requests
        for old, iid in saved_states(sp, folder)[3:]:   # keep the newest 3; older ones go to the SharePoint recycle bin
            requests.delete(f"https://graph.microsoft.com/v1.0/drives/{sp.drive}/items/{iid}", headers=sp._h(), timeout=60); log(f"  removed old state {old}")
    else:
        sys.exit(__doc__)

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")

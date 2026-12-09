"""Before the daily scan: wait for today's call transcripts run (repo banks-call-transcripts, 05:41) to finish,
however long it takes, so the scan reads and places this morning's new transcripts. Only reads GitHub's public run
list; never fails the scan. It goes ahead without them only if no transcripts run has started by 09:00, a run is
still going after WAIT_MAX minutes (stuck), or GitHub cannot be reached."""
import datetime as dt, json, os, sys, time, urllib.request

REPO = os.environ.get("TRANSCRIPTS_REPO", "maxbankssurveyors/banks-call-transcripts")
WAIT_MAX = int(os.environ.get("WAIT_MAX", "240"))   # minutes: a safety limit for a stuck run only
START_BY = 9    # no transcripts run even started by 09:00 GMT (GitHub dropped it): go ahead


def runs_today():
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/actions/runs?per_page=10",
                                 headers={"Accept": "application/vnd.github+json"})
    if os.environ.get("GITHUB_TOKEN"): req.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    with urllib.request.urlopen(req, timeout=30) as r:
        today = dt.datetime.now(dt.timezone.utc).date().isoformat()
        return [x for x in json.load(r)["workflow_runs"] if x["created_at"][:10] == today]


t0 = time.time()
while True:
    try:
        rs = runs_today()
    except Exception as e:
        print(f"transcripts: GitHub not reached ({str(e)[:80]}), scanning anyway"); sys.exit(0)
    busy = [x for x in rs if x["status"] != "completed"]
    done = [x for x in rs if x["status"] == "completed"]
    mins = (time.time() - t0) / 60
    if not busy and done:
        print(f"transcripts: today's run finished ({done[0]['conclusion']}) after {mins:.0f} min wait"); break
    if not busy and os.environ.get("GITHUB_EVENT_NAME", "schedule") != "schedule":
        print("transcripts: none running, scanning now"); break   # a run by hand does not wait for one to start
    if not busy and dt.datetime.now(dt.timezone.utc).hour >= START_BY:
        print("transcripts: no run today, scanning anyway"); break
    if mins >= WAIT_MAX:
        print(f"transcripts: still running after {WAIT_MAX} min, scanning anyway (the rest are placed tomorrow)"); break
    time.sleep(60)

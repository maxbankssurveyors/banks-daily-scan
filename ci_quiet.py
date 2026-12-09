"""ci_quiet.py - runs one GitHub Actions step without showing its output, because a public repository's run logs can
be read by anyone and the daily run's output names clients, jobs and emails.

Used as the workflows' shell (defaults: run: shell: python3 ci_quiet.py {0}): GitHub writes each step's script to a
file and calls this with its path. The script runs under bash -e as usual; everything it prints goes to
output/ci_logs/<date>/<time>-<step>.log, which the state saves to SharePoint with the rest of output/. The public
log shows only "done" or "failed (exit N)".

To read a run's full log: open the newest state zip in SharePoint (_automation state) and look in output/ci_logs/.
"""
import os, sys, subprocess, datetime as dt
from pathlib import Path

def main(script):
    now = dt.datetime.now(dt.timezone.utc)
    step = os.environ.get("GITHUB_ACTION") or Path(script).stem
    d = Path(__file__).resolve().parent / "output" / "ci_logs" / f"{now:%Y-%m-%d}"
    d.mkdir(parents=True, exist_ok=True)
    for old in d.parent.iterdir():   # keep two weeks of logs
        if old.is_dir() and old.name < f"{now - dt.timedelta(days=14):%Y-%m-%d}":
            for p in old.iterdir(): p.unlink(missing_ok=True)
            old.rmdir()
    log = d / f"{now:%H%M%S}-{step}.log"
    with open(log, "w", encoding="utf-8", errors="replace") as f:
        rc = subprocess.run(["bash", "-e", script], stdout=f, stderr=subprocess.STDOUT).returncode
    print("done" if rc == 0 else f"failed (exit {rc}): full log in the SharePoint state, output/ci_logs/{now:%Y-%m-%d}/{log.name}")
    return rc

if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))

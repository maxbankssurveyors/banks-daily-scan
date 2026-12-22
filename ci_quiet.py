"""ci_quiet.py - runs one GitHub Actions step without showing its output, because a public repository's run logs can
be read by anyone and the daily run's output names clients, jobs and emails.

Used as the workflows' shell (defaults: run: shell: python3 ci_quiet.py {0}): GitHub writes each step's script to a
file and calls this with its path. The script runs under bash -e as usual; everything it prints goes to
output/ci_logs/<date>/<time>-<step>.log, which the state saves to SharePoint with the rest of output/. The public
log shows only "done" or "failed (exit N)".

To read a run's full log: open the newest state zip in SharePoint (_automation state) and look in output/ci_logs/.
"""
import os, re, sys, subprocess, datetime as dt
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
    t0 = dt.datetime.now(dt.timezone.utc)
    env = {k: v for k, v in os.environ.items() if k != "GITHUB_STEP_SUMMARY"}   # the run page is public too
    with open(log, "w", encoding="utf-8", errors="replace") as f:
        p = subprocess.Popen(["bash", "-e", script], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                             encoding="utf-8", errors="replace")
        for line in p.stdout:
            if line.startswith("::add-mask::"):      # GitHub must see this to hide the secret; the log must not keep it
                print(line, end="", flush=True)
            else:
                f.write(line); f.flush()
        rc = p.wait()
    secs = int((dt.datetime.now(dt.timezone.utc) - t0).total_seconds()); took = f"{secs // 60}m {secs % 60}s"
    if rc == 0:
        print(f"done ({took})")
    else:   # only the kind of error: its message can name a client, a file or a cell's value
        last = next((l for l in reversed(log.read_text(encoding="utf-8", errors="replace").splitlines()) if l.strip()), "")
        kind = re.match(r"(?:[A-Za-z_]\w*\.)*([A-Z]\w*(?:Error|Exception))(?=:|\s*$)", last)
        print(f"failed (exit {rc}, {took})" + (f": {kind.group(1)}" if kind else ""))
        print(f"Full log (if the state was saved): SharePoint state, output/ci_logs/{now:%Y-%m-%d}/{log.name}")
    return rc

if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))

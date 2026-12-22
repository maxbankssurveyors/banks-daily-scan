"""python tests/test_ci_quiet.py - nothing a step prints, and no run summary, reaches the public log."""
import os, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
bad = 0
def check(name, ok):
    global bad
    print(("PASS " if ok else "FAIL ") + name); bad += not ok
def step(body):
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "ci_quiet.py").write_bytes((ROOT / "ci_quiet.py").read_bytes())
        (Path(d) / "s.sh").write_text(body, encoding="utf-8", newline="\n")
        env = dict(os.environ, GITHUB_STEP_SUMMARY=(Path(d) / "sum.md").as_posix(), GITHUB_ACTION="t")
        r = subprocess.run([sys.executable, "ci_quiet.py", "s.sh"], cwd=d, env=env, capture_output=True, text=True, encoding="utf-8")
        log = "".join(p.read_text(encoding="utf-8") for p in Path(d).glob("output/ci_logs/*/*.log"))
        return r.returncode, r.stdout + r.stderr, log, (Path(d) / "sum.md").exists()
rc, out, log, _ = step('echo "Example Farm C900-1"\n')
check("a good step shows only done", rc == 0 and out.startswith("done (") and "Example" not in out and "Example Farm" in log)
rc, out, log, _ = step('echo "::add-mask::made-up-secret"\necho after\n')
check("a mask reaches GitHub and is not kept in the log", "::add-mask::made-up-secret" in out and "made-up-secret" not in log and "after" in log)
rc, out, log, _ = step('echo "KeyError: \'Example Farm C900-1\'"\nexit 3\n')
check("a failed step names the kind of error only", rc == 3 and "KeyError" in out and "Example" not in out and "C900" not in out)
rc, out, log, _ = step('echo "run_all done with notes: Example Farm C900-1"\nexit 1\n')
check("a failed step's own message stays private", rc == 1 and "Example" not in out and "Example" in log)
rc, out, log, summ = step('[ -z "$GITHUB_STEP_SUMMARY" ] || echo "Example Farm" >> "$GITHUB_STEP_SUMMARY"\n')
check("a step cannot write to the public run page", rc == 0 and not summ)
print("ALL PASS" if not bad else f"{bad} FAILED"); sys.exit(bool(bad))

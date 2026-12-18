"""
alert.py - post one short Teams message when a workflow fails, using runlog's teams_alert poster.

The webhook is TEAMS_WEBHOOK_URL: from the environment, else from the SETTINGS_ENV secret's text (passed in the
environment), else from settings.env. With no webhook it prints a clear warning and still exits 0: a missing alert
must never turn a run red on its own.

Used by the last step of daily.yml and board.yml (if: failure()):

    python -m shared.alert --workflow "Daily register and job cards" --url <run url> --steps-json '<toJSON(steps)>'

--steps-json is GitHub's steps context: the ids of steps whose outcome was "failure" are named in the message.
Only standard-library imports here (plus runlog), so it works even when "pip install" was the step that failed.
"""
import argparse, json, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _parse_env(text):
    cfg = {}
    for line in (text or "").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1); cfg[k.strip()] = v.strip()
    return cfg


def webhook_url(environ=None, settings_file=ROOT / "settings.env"):
    env = os.environ if environ is None else environ
    if env.get("TEAMS_WEBHOOK_URL"): return env["TEAMS_WEBHOOK_URL"]
    url = _parse_env(env.get("SETTINGS_ENV", "")).get("TEAMS_WEBHOOK_URL")
    if url: return url
    try: return _parse_env(Path(settings_file).read_text(encoding="utf-8", errors="replace")).get("TEAMS_WEBHOOK_URL") or ""
    except OSError: return ""


def _urllib_post(url, data=None, headers=None, timeout=20):
    """requests.post stand-in, for when the package install failed."""
    import urllib.request
    req = urllib.request.Request(url, data=(data or "").encode("utf-8"), headers=headers or {}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        class R: status_code = r.status
        return R()


def send(text, url=None, post=None):
    """-> True if posted. Prints a warning (never raises) when no webhook is set."""
    url = webhook_url() if url is None else url
    if not url:
        print("WARNING: TEAMS_WEBHOOK_URL is not set (environment, SETTINGS_ENV or settings.env): no Teams alert sent. "
              "Message was: " + text)
        return False
    from .runlog import teams_alert
    if post is None:
        try:
            import requests; post = requests.post
        except ImportError:
            post = _urllib_post
    ok = teams_alert(url, text, post=post)
    print("Teams alert sent" if ok else "WARNING: the Teams alert could not be posted")
    return ok


def failed_steps(steps_json):
    try: steps = json.loads(steps_json or "{}")
    except ValueError: return []
    return [k for k, v in steps.items() if isinstance(v, dict) and v.get("outcome") == "failure"]


def failure_text(workflow, url, steps_json=""):
    failed = failed_steps(steps_json)
    where = ("Failed step: " + ", ".join(failed)) if failed else "Failed step: see the run (not one of the named steps)"
    return f"Banks: workflow '{workflow}' failed. {where}. {url}".strip()


def main(argv=None):
    ap = argparse.ArgumentParser(description="Post a short Teams alert")
    ap.add_argument("--workflow", default=os.environ.get("GITHUB_WORKFLOW", "workflow"))
    ap.add_argument("--url", default="")
    ap.add_argument("--steps-json", default="")
    ap.add_argument("--text", default="", help="send this text instead of a workflow-failure message")
    a = ap.parse_args(argv)
    send(a.text or failure_text(a.workflow, a.url, a.steps_json))
    return 0


if __name__ == "__main__":
    sys.exit(main())

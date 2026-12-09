"""
runlog.py - every agent run posts one "agent.run" event saying what it did, so the noticeboard (and later
Banks HQ) always shows each agent's last run. A failed run also sends an alert if a Teams webhook is set
(TEAMS_WEBHOOK_URL). Usage:

    with agent_run(board, "planning", settings) as run:
        run["done"] += 1
        run["notes"].append("C16-4 pack drafted")
"""
import json, time, traceback
from contextlib import contextmanager
from .events import Event
from .agents import mode as agent_mode

def teams_alert(webhook_url, text, post=None):
    """Post a short message to a Teams channel's incoming webhook. Never raises: an alert must not break a run."""
    if not webhook_url: return False
    try:
        if post is None:
            import requests; post = requests.post
        r = post(webhook_url, data=json.dumps({"text": text}), headers={"Content-Type": "application/json"}, timeout=20)
        return getattr(r, "status_code", 200) < 300
    except Exception:
        return False

@contextmanager
def agent_run(board, agent, settings=None, alert=None, clock=time.time):
    settings = settings or {}
    run = {"done": 0, "skipped": 0, "failed": 0, "notes": [], "mode": agent_mode(agent, settings)}
    start, status = clock(), "done"
    try:
        yield run
        if run["failed"]: status = "failed"
    except Exception as e:
        status = "failed"; run["notes"].append(f"{e.__class__.__name__}: {str(e)[:200]}")
        run["trace"] = traceback.format_exc()[-1500:]
        raise
    finally:
        data = {k: run[k] for k in ("done", "skipped", "failed", "mode")}
        data["notes"] = run["notes"][:20]; data["seconds"] = round(clock() - start, 1)
        try:
            board.post(Event(type="agent.run", agent=agent, status=status, data=data,
                             note="; ".join(run["notes"])[:500] if status == "failed" else ""))
        except Exception:
            pass   # the noticeboard being down must not hide the run's own result
        if status == "failed":
            (alert or (lambda t: teams_alert(settings.get("TEAMS_WEBHOOK_URL"), t)))(
                f"Banks agents: {agent} failed. " + "; ".join(run["notes"])[:400])

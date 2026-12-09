"""
agents.py - the list of agents (config/agents.csv) and the send-mode ladder every agent climbs:

  off      the agent does nothing
  dry-run  it does the work and logs what it would do; nothing is saved or delivered
  draft    it saves drafts for a person to approve (the Approval Desk); nothing reaches anyone outside
  live     its deliveries go out

Each agent moves up one step at a time, and only when Maxwell says so. A setting
"agent_<name>_mode" (settings.env or the yellow Settings tab) overrides agents.csv. The chaser keeps its own
setting, auto_chase (dry-run / on), so nothing about chasing changes here.
"""
import csv
from pathlib import Path

CFG = Path(__file__).resolve().parent.parent / "config"
MODES = ("off", "dry-run", "draft", "live")

def load(cfg_dir=CFG):
    """-> {agent: row} from config/agents.csv, with listens_for and posts as lists."""
    out = {}
    with open(Path(cfg_dir) / "agents.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            r["listens_for"] = [x for x in (r.get("listens_for") or "").split(";") if x]
            r["posts"] = [x for x in (r.get("posts") or "").split(";") if x]
            out[r["agent"]] = r
    return out

def mode(agent, settings=None, cfg_dir=CFG):
    """The agent's send mode now. Unknown or mistyped values count as 'off', so a typo can never send."""
    settings = settings or {}
    if agent == "chaser":
        v = (settings.get("auto_chase") or "dry-run").strip().lower()
        return {"on": "live", "dry-run": "dry-run", "off": "off"}.get(v, "off")
    v = (settings.get(f"agent_{agent}_mode") or load(cfg_dir).get(agent, {}).get("send_mode") or "off").strip().lower()
    return v if v in MODES else "off"

def allowed(agent, action, settings=None, cfg_dir=CFG):
    """action: 'work' (do anything at all), 'save' (save drafts / post events that change things),
    'deliver' (anything that leaves the firm). True if the agent's mode permits it."""
    need = {"work": "dry-run", "save": "draft", "deliver": "live"}[action]
    return MODES.index(mode(agent, settings, cfg_dir)) >= MODES.index(need)

def listeners(event_type, cfg_dir=CFG):
    """Agents that act on an event type: the Switchboard wakes these when one is posted."""
    return [a for a, r in load(cfg_dir).items() if event_type in r["listens_for"]]

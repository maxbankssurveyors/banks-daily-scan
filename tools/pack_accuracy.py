"""
pack_accuracy.py - how often the report-pack agent's answers were right, judged by what staff finally confirmed.

Each pack in the "Job board" List holds the agent's answers in Task (the run writes it) and what staff did in Notes
(the desk Worker writes it: {answers: {question id: {answer, ticked, na, agent}}}). When staff tick a question or mark it
not applicable, the page saves agent: {answer, status}, what the agent said at that moment (answer "" if nothing).
Staff are compared with that copy where there is one. Per report type this counts:

  confirmed     staff ticked the agent's words (ignoring "[check]", capitals, spacing and end punctuation)
  changed       staff ticked different words
  sure+changed  changed, though the agent marked it sure (status "found"): the most serious kind
  n/a           staff marked it not applicable (not in the percentage)
  unreviewed    neither ticked nor marked not applicable yet (not in the percentage)
  missed        the agent left it blank and staff answered it (judgement questions are not counted)
  unclear       no saved copy, and the pack was researched again after drafting was asked for, so the agent's words
                staff saw may be gone: not compared
  no copy       ticked or marked not applicable before the saved copy existed (or the copy cannot be read): judged
                against the agent's latest answer, so the limit below applies
  copied        answers copied from the master, job card or firm standard answers, scored apart from the agent's

Percent correct = confirmed / (confirmed + changed), "too few to say" under 10.

LIMIT (answers with no saved copy only): Task holds only the agent's LATEST answer. The nightly run can research a pack again after staff ticked it
(new emails or files, a new stage, visit notes, photos), and ticks carry no time, so this cannot always be seen. A
reworded answer then counts as "changed" though staff never saw it; an answer added after staff typed their own
counts against the agent too, and one that picked up staff's own words (from their visit notes) counts for it.

Prints counts and report types only, never clients, job refs, questions or answers: CI logs are public.

    python -m tools.pack_accuracy --file items.json     a saved export of the List
    python -m tools.pack_accuracy --live                reads the List (read only), signing in as the daily run does
"""
import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

from register.pack_research import kept      # the same test research uses for "not the agent's answer"

ROOT = Path(__file__).resolve().parent.parent
PREFIX = "_report|"
MIN_REVIEWED = 10
KEYS = ("packs", "answered", "confirmed", "changed", "sure_changed", "na", "unreviewed", "missed", "unclear", "no_copy",
        "copied_confirmed", "copied_changed")


def _obj(raw):
    """A JSON object from a List column -> dict ({} if blank), or None if it cannot be read."""
    if raw is None or raw == "": return {}
    if isinstance(raw, str):
        try: raw = json.loads(raw)
        except ValueError: return None
    return raw if isinstance(raw, dict) else None


def normal(text):
    """An answer reduced to its words, for "did staff keep it?"."""
    t = re.sub(r"^\s*(\[check\]\s*)+", "", str(text or ""), flags=re.I)
    return " ".join(t.split()).casefold().rstrip(" .,;:!?")


def _when(s):
    try: t = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError: return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def _rewritten(pack, state):
    """True if research ran after staff asked for drafting (by then every answer was ticked)."""
    asked = _when((state.get("draft") or {}).get("at") if isinstance(state.get("draft"), dict) else "")
    researched = _when((pack.get("research") or {}).get("at") if isinstance(pack.get("research"), dict) else "")
    return bool(asked and researched and researched > asked)


def _score_question(q, saved, rewritten, c):
    saved = saved if isinstance(saved, dict) else {}
    said, status = q.get("answer"), q.get("status")
    # as the page reads it (desk/public/pack.js answerOf): the saved words, else the pack's
    words = saved.get("answer")
    final = normal(q.get("answer") if words is None else words)
    na = bool(saved.get("na"))
    ticked = bool(saved.get("ticked")) and bool(final) and not na
    if na or ticked:        # settled: what the agent said then, if the page saved it
        copy = saved.get("agent")
        # no answer in the copy: it was the same as the saved words (pack.js setAnswer)
        if isinstance(copy, dict) and "status" in copy and isinstance(copy.get("answer", words), str):
            said, status, rewritten = copy.get("answer", words), copy.get("status"), False
        else:
            c["no_copy"] += 1
    agent = normal(said)
    if agent and kept(q):
        if ticked and not rewritten: c["copied_confirmed" if final == agent else "copied_changed"] += 1
        return
    if agent: c["answered"] += 1
    if na:
        if agent: c["na"] += 1
    elif not ticked:
        if agent: c["unreviewed"] += 1
    elif rewritten:
        c["unclear"] += 1
    elif not agent:
        if not q.get("judgement"): c["missed"] += 1
    elif final == agent:
        c["confirmed"] += 1
    else:
        c["changed"] += 1
        if not isinstance(status, str) or not status:
            status = "check" if str(said).lstrip().lower().startswith("[check]") else "found"
        if status == "found": c["sure_changed"] += 1


def score(items):
    """List items (dicts with TaskId, Task, Notes) -> {"types": {type: counts}, "total": counts, "unreadable": n}.
    Items that are not report packs are ignored."""
    types, total, unreadable = {}, dict.fromkeys(KEYS, 0), 0
    for it in items:
        if not isinstance(it, dict) or not str(it.get("TaskId") or "").startswith(PREFIX): continue
        pack, state = _obj(it.get("Task")), _obj(it.get("Notes"))
        if not pack or state is None or not isinstance(pack.get("questions"), list):
            unreadable += 1; continue
        ty = str(pack.get("type") or str(it["TaskId"]).rsplit("|", 1)[-1])
        if not re.fullmatch(r"[a-z0-9_]{1,40}", ty): ty = "other"      # printed, so never free text
        c = dict.fromkeys(KEYS, 0); c["packs"] = 1
        answers = state.get("answers") if isinstance(state.get("answers"), dict) else {}
        rewritten = _rewritten(pack, state)
        for q in pack["questions"]:
            if isinstance(q, dict): _score_question(q, answers.get(str(q.get("id"))), rewritten, c)
        t = types.setdefault(ty, dict.fromkeys(KEYS, 0))
        for k in KEYS: t[k] += c[k]; total[k] += c[k]
    return {"types": dict(sorted(types.items())), "total": total, "unreadable": unreadable}


def percent(right, wrong):
    n = right + wrong
    return "too few to say" if n < MIN_REVIEWED else f"{round(100 * right / n)}%"


def report(result):
    """-> the printed text: counts only."""
    out = ["Report pack accuracy (the agent's answers against what staff confirmed)"]
    for name, c in [*result["types"].items(), ("ALL TYPES", result["total"])]:
        out += ["", f"{name}: {c['packs']} packs",
                f"  correct: {percent(c['confirmed'], c['changed'])} ({c['confirmed']} of {c['confirmed'] + c['changed']} reviewed)",
                f"  agent answered {c['answered']}: confirmed {c['confirmed']}, changed {c['changed']}, "
                f"not applicable {c['na']}, not yet reviewed {c['unreviewed']}",
                f"  marked sure but changed (most serious): {c['sure_changed']}",
                f"  left blank, then answered by staff: {c['missed']}",
                f"  not compared (researched again after drafting was asked for): {c['unclear']}",
                f"  ticked before the saved copy existed: {c['no_copy']}",
                f"  copied from the master, job card or firm answers: {c['copied_confirmed']} confirmed, "
                f"{c['copied_changed']} changed"]
    if result["unreadable"]: out += ["", f"Packs that could not be read: {result['unreadable']}"]
    if result["total"]["no_copy"]:
        out += ["", "Limit: for answers ticked before the saved copy existed, only the agent's latest answer is kept, so",
                "a pack researched again after the tick can count a reworded answer as changed."]
    return "\n".join(out)


def from_export(data):
    """A saved export -> items. Takes a list of items, what BoardList.read() returns ({TaskId: fields}), or a Graph
    reply ({"value": [{"fields": {...}}]})."""
    if isinstance(data, dict):
        data = data["value"] if isinstance(data.get("value"), list) else \
            [dict(v, TaskId=v.get("TaskId") or k) for k, v in data.items() if isinstance(v, dict)]
    if not isinstance(data, list): raise ValueError("not a List export")
    return [it.get("fields", it) if isinstance(it, dict) else it for it in data]


def read_live(settings):
    """The List through Graph, as register/tasks.publish_board signs in. Only reads."""
    import msal
    from shared import board_list as BL
    cfg = {}
    for p in (Path(settings), ROOT / "config" / "board_list.env"):
        if not p.exists(): continue
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1); cfg.setdefault(k.strip(), v.strip())
    app = msal.ConfidentialClientApplication(cfg["CLIENT_ID"], authority=f"https://login.microsoftonline.com/{cfg['TENANT_ID']}",
                                             client_credential=cfg["CLIENT_SECRET"])
    token = lambda: app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])["access_token"]
    return list(BL.JobBoardList(token, cfg["BOARD_SITE_ID"], cfg["BOARD_LIST_ID"]).read().values())


def main(argv=None):
    ap = argparse.ArgumentParser(description="How often the report-pack agent's answers were right (counts only).")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--file", help="a saved export of the List (JSON)")
    src.add_argument("--live", action="store_true", help="read the List (read only)")
    ap.add_argument("--settings", default=str(ROOT / "settings.env"), help="sign-in settings for --live")
    a = ap.parse_args(argv)
    try:
        items = read_live(a.settings) if a.live else from_export(json.loads(Path(a.file).read_text(encoding="utf-8-sig")))
    except Exception as e:                  # noqa: BLE001 - the type only: a message could quote data or addresses
        print(f"Pack accuracy: could not read the {'List' if a.live else 'file'} ({type(e).__name__})"); return 1
    print(report(score(items)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

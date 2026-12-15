"""
pack_sources.py - two more places report pack research can find answers.

- firm_answers(kit): questions the firm answers the same way every job (config/firm_answers.json), each with its
  source "Firm standard: ...". Only what a kit states plainly; never a fee, price, value or opinion.
- past_jobs(...): the same client's other jobs on the master, newest first, with the answers staff ticked on those
  jobs' report packs, and the answers ticked on this job's other packs (SBI, CPH, holding size carry across kits).
  past_jobs_text(...) turns that into a short block for the research prompt.

Nothing here writes anything or touches email: it only reads the config file and what the run already has.
Neither function raises.
"""
import datetime as dt
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIRM_ANSWERS = ROOT / "config" / "firm_answers.json"
PREFIX = "_report|"
MAX_CHARS = 8000            # text of all past job answers together
MAX_ANSWER = 300            # characters of any one answer
JOBREF = re.compile(r"\bC?\s?(\d{1,3})\s?-\s?(\d{1,3})\b", re.I)
ISO = re.compile(r"(\d{4}-\d{2}-\d{2})")
NEVER = re.compile(r"^\s*surveyor to decide", re.I)
DATE_COLS = ("Last file date (needs daily run)", "Last updated (monday)", "Created")

_cache = {}


def firm_answers(kit, path=None):
    """-> {question id: {"answer", "source"}} for the kit from config/firm_answers.json ({} if none)."""
    p = Path(path) if path else FIRM_ANSWERS
    key = str(p)
    if key not in _cache:
        try: _cache[key] = json.loads(p.read_text(encoding="utf-8"))
        except Exception:                   # noqa: BLE001 - no file or bad JSON: no firm answers
            _cache[key] = {}
    got = _cache[key].get(kit) if isinstance(_cache[key], dict) else None
    if not isinstance(got, dict): return {}
    out = {}
    for qid, a in got.items():
        if isinstance(a, dict) and str(a.get("answer") or "").strip():
            out[qid] = {"answer": str(a["answer"]).strip(),
                        "source": str(a.get("source") or "").strip() or "Firm standard"}
    return out


def _txt(v):
    if v is None: return ""
    if isinstance(v, (dt.date, dt.datetime)): return v.isoformat()[:10]
    return str(v).strip()


def _ref(s):
    m = JOBREF.search(str(s or ""))
    return f"C{int(m.group(1))}-{int(m.group(2))}" if m else None


def _day(job):
    """The job's latest date on the master (YYYY-MM-DD), or ""."""
    days = [m.group(1) for c in DATE_COLS for m in [ISO.search(_txt(job.get(c)))] if m]
    return max(days, default="")


def _json(text):
    try: v = json.loads(text or "{}")
    except (TypeError, ValueError): return {}
    return v if isinstance(v, dict) else {}


def ticked(item):
    """One List item of a report pack -> {question text (or id): answer} for every answer staff ticked (not N/A,
    not empty). Never fees or opinions (judgement or "Surveyor to decide" questions)."""
    pack, state = _json(item.get("Task")), _json(item.get("Notes"))
    answers = state.get("answers") if isinstance(state.get("answers"), dict) else {}
    out = {}
    for q in pack.get("questions") or []:
        if not isinstance(q, dict) or not q.get("id"): continue
        if q.get("judgement") or NEVER.match(str(q.get("q") or "")): continue
        a = answers.get(q["id"])
        if not isinstance(a, dict) or not a.get("ticked") or a.get("na"): continue
        text = _txt(a.get("answer") if a.get("answer") is not None else q.get("answer"))
        if not text: continue
        key = _txt(q.get("q")) or q["id"]
        out.setdefault(key, text[:MAX_ANSWER])
    return out


def _packs_of(jr, existing, skip=None):
    """-> merged ticked answers from every report pack of job jr in the List (skip = a pack id to leave out)."""
    out = {}
    for tid in sorted(existing or {}):
        if not tid.startswith(PREFIX + jr + "|") or tid[len(PREFIX):] == skip: continue
        try:
            for k, v in ticked(existing[tid] or {}).items(): out.setdefault(k, v)
        except Exception:                   # noqa: BLE001 - one bad item never stops the rest
            continue
    return out


def past_jobs(client_ref, this_ref, jobs_rows, existing, max_jobs=8, this_type=None):
    """The client's other jobs on the master (Jobs rows matched on Client ref), newest first, each with the answers
    ticked on its report packs; first, this job's other packs (leave out this_type's own pack if given).
    -> [{"ref", "job", "service", "stage", "date", "answers": {question: answer}}] within about MAX_CHARS."""
    try:
        this = _ref(this_ref)
        cr = _txt(client_ref).upper()
        by_ref = {}
        for j in jobs_rows or []:
            jr = _ref((j or {}).get("Job ref"))
            if jr: by_ref.setdefault(jr, j)
        out, used = [], 0

        def add(jr, job, answers, **extra):
            nonlocal used
            e = {"ref": jr, "job": _txt(job.get("Instruction name")), "service": _txt(job.get("Service (standard)")),
                 "stage": _txt(job.get("Stage (auto)")) or _txt(job.get("Stage (monday)")), "date": _day(job), "answers": {}}
            e.update(extra)
            used += sum(len(_txt(v)) for k, v in e.items() if k != "answers") + 20
            for k, v in answers.items():
                size = len(k) + len(v) + 4
                if used + size > MAX_CHARS: break
                e["answers"][k] = v; used += size
            out.append(e)

        if this:
            mine = _packs_of(this, existing, skip=f"{this}|{this_type}" if this_type else None)
            if mine: add(this, by_ref.get(this, {}), mine, same_job=True)
        if cr:
            others = [(jr, j) for jr, j in by_ref.items() if jr != this and _txt(j.get("Client ref")).upper() == cr]
            others.sort(key=lambda x: (int(x[0].split("-")[1]), _day(x[1])), reverse=True)
            for jr, j in others[:max_jobs]:
                if used >= MAX_CHARS: break
                add(jr, j, _packs_of(jr, existing))
        return out
    except Exception:                       # noqa: BLE001 - research goes on without past jobs
        return []


def past_jobs_text(jobs):
    """past_jobs() -> a short plain-text block for the research prompt ("" if nothing)."""
    try:
        lines = []
        for e in jobs or []:
            what = " | ".join(x for x in (e.get("job"), e.get("service"), e.get("stage"), e.get("date")) if x)
            tag = " (this job, its other report packs)" if e.get("same_job") else ""
            lines.append(f"- {e.get('ref')}{tag}: {what}".rstrip(": "))
            for k, v in (e.get("answers") or {}).items():
                lines.append(f"    {k}: {v}")
        if not lines: return ""
        return ("The client's earlier jobs on the master, newest first, with answers staff ticked on their report "
                "packs (check they still hold before using one):\n" + "\n".join(lines))
    except Exception:                       # noqa: BLE001
        return ""

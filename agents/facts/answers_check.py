"""
answers_check.py - find every open marker in a draft and say whether the questionnaire already answered it.

Rule it enforces (PROGRAM.md, Live drafting mode): answers are fact. A marker left in the body on a question the
client or surveyor DID answer is a drafting error: fill it from the answer. Markers on questions with no answer are
allowed. Doubts belong on the handover sheet, not in the body.

  python -m agents.facts.answers_check draft.md answers.md
  python -m agents.facts.answers_check draft.md answers.md --out result.json --min-overlap 2 --include-handover

Markers found: [check ...], [surveyor to decide ...], [surveyor to add ...], ___ blanks (3+ underscores),
[ ] empty brackets, and empty table cells (body tables only; header and separator rows ignored).

Answers read from Markdown: table rows whose first cell is a question id (C1, S3, T-C1, Q2a ...) with columns
ID | Question | Answer | Source (extra columns ignored), or lines like "- C4: answer" / "**C4.** answer".
An answer counts as unanswered when empty or it starts with unknown / n/a / not applicable / not known / tbc / -.
"partly unknown" counts as answered (part of it must be filled).

Matching, per marker:
  1. id: a question id written inside the marker, e.g. "[check - C4]".
  2. keywords: content words shared between the marker line (+ its section heading) and the question text.
     Needs at least --min-overlap shared words (default 2) and 20% of the question's content words.
Output JSON on stdout: answered_markers (must be filled), allowed_markers (no answered match), body_blanks,
counts, answers. Exit 0 = no answered marker left, 1 = answered markers remain, 2 = bad input.
Pure functions: parse_answers, find_markers, match, check. No network.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ID_RE = r"(?:[A-Z]{1,3}-)?[A-Z]{1,2}\d{1,3}[a-z]?"
ID_FULL = re.compile(rf"^{ID_RE}$")
ID_IN_TEXT = re.compile(rf"(?<![A-Za-z0-9-])({ID_RE})(?![A-Za-z0-9])")
UNANSWERED = re.compile(r"^\s*(unknown|n/?a\b|not applicable|not known|not answered|tbc|to be confirmed|none given|-+$|—$|–$)",
                        re.I)
MARKER_RE = re.compile(r"\[(?:check|surveyor to (?:decide|add))\b[^\]]*\]", re.I)
BLANK_RE = re.compile(r"_{3,}|\[\s\]")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
SEP_ROW = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
STOP = set("""a an the and or of to in on at by for from with is are was were be been being it its this that these those
as if any all each per who what which when where why how do does did has have had not no yes you your our we us they
their them there here than then so such into over under about other only also may can will would should could must
please send give list mark etc any one two use used using new existing check surveyor decide add client""".split())


def norm_id(s):
    return (s or "").strip().strip("*").strip().rstrip(".:)").strip()


def stem(w):
    for suf in ("ings", "ing", "ies", "ied", "es", "ed", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)] + ("y" if suf in ("ies", "ied") else "")
    return w


def words(text):
    out = []
    for w in re.findall(r"[a-z0-9]+", (text or "").lower()):
        if len(w) < 3 or w in STOP or w.isdigit():
            continue
        out.append(stem(w))
    return out


def status_of(answer):
    a = (answer or "").strip()
    if not a or UNANSWERED.match(a):
        return "unanswered"
    if re.search(r"\b(partly|partially) unknown\b|\bunknown\b", a, re.I):
        return "partial"
    return "answered"


def split_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


# ---------------------------------------------------------------- answers
def parse_answers(text):
    """Return list of {id, question, answer, source, status, line}. Later duplicates of an id replace earlier ones."""
    found = {}
    header = None
    for n, line in enumerate(text.splitlines(), 1):
        st = line.strip()
        if st.startswith("|"):
            cells = split_row(st)
            if SEP_ROW.match(st):
                continue
            low = [c.lower() for c in cells]
            if low and low[0] in ("id", "q", "no", "no.", "code", "#"):
                header = low
                continue
            qid = norm_id(cells[0]) if cells else ""
            if not ID_FULL.match(qid):
                continue
            col = {k: i for i, k in enumerate(header or [])}
            qi = col.get("question", 1)
            ai = col.get("answer", 2 if len(cells) > 2 else 1)
            si = col.get("source", 3)
            q = cells[qi] if qi < len(cells) and qi != ai else ""
            a = cells[ai] if ai < len(cells) else ""
            src = cells[si] if si < len(cells) else ""
            found[qid] = {"id": qid, "question": q, "answer": a, "source": src, "status": status_of(a), "line": n}
            continue
        header = None if not st else header
        m = re.match(rf"^\s*(?:[-*]\s+)?\**({ID_RE})\**[.:)]\**\s+(.+)$", line)
        if m and ID_FULL.match(m.group(1)):
            qid, rest = m.group(1), m.group(2).strip()
            q, a = "", rest
            if " -> " in rest:
                q, a = [x.strip() for x in rest.split(" -> ", 1)]
            elif "?" in rest:
                q, a = rest.split("?", 1)
                q, a = q.strip() + "?", a.strip(" :-–—")
            found[qid] = {"id": qid, "question": q, "answer": a, "source": "", "status": status_of(a), "line": n}
    return list(found.values())


# ---------------------------------------------------------------- draft
def find_markers(text, include_handover=False):
    """Return list of {line, kind, text, context, heading}. kind: check | surveyor_to_decide | surveyor_to_add |
    blank | empty_cell. Markers under a 'handover' heading are skipped unless include_handover."""
    out = []
    heading, skip_level = "", None
    in_code = False
    for n, line in enumerate(text.splitlines(), 1):
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        h = HEADING_RE.match(line)
        if h:
            level, heading = len(h.group(1)), h.group(2).strip()
            if skip_level is not None and level <= skip_level:
                skip_level = None
            if skip_level is None and re.search(r"handover", heading, re.I) and not include_handover:
                skip_level = level
            continue
        if skip_level is not None:
            continue
        ctx = line.strip()
        for m in MARKER_RE.finditer(line):
            t = m.group(0)
            low = t.lower()
            kind = "check" if low.startswith("[check") else (
                "surveyor_to_decide" if "decide" in low[:22] else "surveyor_to_add")
            out.append({"line": n, "kind": kind, "text": t, "context": ctx, "heading": heading})
        for m in BLANK_RE.finditer(line):
            out.append({"line": n, "kind": "blank", "text": m.group(0), "context": ctx, "heading": heading})
        st = line.strip()
        if st.startswith("|") and not SEP_ROW.match(st):
            cells = split_row(st)
            nxt = text.splitlines()[n] if n < len(text.splitlines()) else ""
            if SEP_ROW.match(nxt.strip()):
                continue  # header row
            if len(cells) > 1 and all(not c for c in cells):
                continue  # spacer row
            for i, c in enumerate(cells):
                if not c:
                    out.append({"line": n, "kind": "empty_cell", "text": f"cell {i + 1}", "context": ctx,
                                "heading": heading})
    return out


# ---------------------------------------------------------------- matching
def match(marker, answers, min_overlap=2, min_ratio=0.2):
    """Return (answer, how, score) or (None, None, 0). how: 'id' or 'keywords'."""
    by_id = {a["id"]: a for a in answers}
    for m in ID_IN_TEXT.finditer(marker["text"]):
        if m.group(1) in by_id:
            return by_id[m.group(1)], "id", 99
    ctx = set(words(marker["context"] + " " + marker.get("heading", "")))
    best, best_score = None, 0
    for a in answers:
        q = set(words(a["question"] or a["answer"]))
        if not q:
            continue
        shared = len(ctx & q)
        if shared >= min_overlap and shared / len(q) >= min_ratio and shared > best_score:
            best, best_score = a, shared
    return (best, "keywords", best_score) if best else (None, None, 0)


def check(draft_text, answers_text, min_overlap=2, include_handover=False):
    answers = parse_answers(answers_text)
    markers = find_markers(draft_text, include_handover=include_handover)
    answered, allowed, blanks = [], [], []
    for mk in markers:
        a, how, score = match(mk, answers, min_overlap=min_overlap)
        item = dict(mk)
        if a:
            item.update({"question_id": a["id"], "question": a["question"], "answer": a["answer"],
                         "answer_status": a["status"], "matched_by": how, "score": score})
        if a and a["status"] != "unanswered":
            answered.append(item)
        else:
            if a:
                item["why_allowed"] = "matched question has no answer"
            else:
                item["why_allowed"] = "no matching question"
            allowed.append(item)
        if mk["kind"] in ("blank", "empty_cell"):
            blanks.append(item)
    return {
        "status": "fill_needed" if answered else "ok",
        "counts": {"markers": len(markers), "answered_markers": len(answered), "allowed_markers": len(allowed),
                   "body_blanks": len(blanks), "answers": len(answers),
                   "answers_answered": sum(a["status"] != "unanswered" for a in answers)},
        "answered_markers": answered,
        "allowed_markers": allowed,
        "body_blanks": blanks,
        "answers": [{k: a[k] for k in ("id", "status", "question")} for a in answers],
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Markers in a draft that the questionnaire answers already settle.")
    ap.add_argument("draft")
    ap.add_argument("answers")
    ap.add_argument("--min-overlap", type=int, default=2, help="shared content words for a keyword match")
    ap.add_argument("--include-handover", action="store_true", help="also check the handover sheet")
    ap.add_argument("--out", help="also write JSON here")
    args = ap.parse_args(argv)
    try:
        d = Path(args.draft).read_text(encoding="utf-8")
        a = Path(args.answers).read_text(encoding="utf-8")
    except OSError as e:
        print(json.dumps({"status": "error", "reason": str(e)}))
        return 2
    res = check(d, a, min_overlap=args.min_overlap, include_handover=args.include_handover)
    s = json.dumps(res, indent=2, ensure_ascii=False)
    if args.out:
        Path(args.out).write_text(s, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(s)
    return 1 if res["answered_markers"] else 0


if __name__ == "__main__":
    sys.exit(main())

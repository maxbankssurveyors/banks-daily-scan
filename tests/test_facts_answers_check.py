"""answers_check checks: answer parsing (tables and lines, answered / partial / unanswered), marker finding
([check], [surveyor to decide/add], ___, [ ], empty cells, handover sheet skipped), id and keyword matching,
the JSON buckets and the CLI exit codes. Invented data only; no network.
Run from the emailsync folder: python tests/test_facts_answers_check.py   (or pytest)"""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from agents.facts import answers_check as A  # noqa: E402

ANSWERS = """# Questionnaire answers (invented)

## Client questionnaire

| ID | Question | Answer | Source |
|---|---|---|---|
| C1 | Who will apply: you, a partnership or a company? | Applicant is Example Farms Ltd. | letter |
| C2 | Total farm area owned and rented? | 120 ha owned, 40 ha rented. | email |
| C3 | Any pipelines or overhead lines crossing the farm? | unknown | - |
| C4 | Any tenancy or grazing licence over the buildings? | No tenancy. Grazing licence: unknown. | email |
| T-C1 | Track length and surface? | n/a | - |

## Surveyor questionnaire
- S1: Structural inspection date and findings? Inspected 3 May, frame sound.
- **S2.** unknown
"""


def by_id():
    return {a["id"]: a for a in A.parse_answers(ANSWERS)}


# ---------------------------------------------------------------- answers
def test_parse_table_answers():
    a = by_id()
    assert a["C1"]["answer"] == "Applicant is Example Farms Ltd."
    assert a["C1"]["question"].startswith("Who will apply")
    assert a["C1"]["status"] == "answered"
    assert a["C3"]["status"] == "unanswered"
    assert a["C4"]["status"] == "partial"
    assert a["T-C1"]["status"] == "unanswered"


def test_parse_line_answers():
    a = by_id()
    assert a["S1"]["status"] == "answered" and "Inspected 3 May" in a["S1"]["answer"]
    assert a["S1"]["question"].startswith("Structural inspection")
    assert a["S2"]["status"] == "unanswered"


def test_status_words():
    assert A.status_of("") == "unanswered"
    assert A.status_of("Unknown. The file says only that it is farmed.") == "unanswered"
    assert A.status_of("Not applicable") == "unanswered"
    assert A.status_of("TBC") == "unanswered"
    assert A.status_of("Yes, mains water.") == "answered"
    assert A.status_of("Mains water; drains partly unknown") == "partial"


def test_prose_line_not_an_answer():
    assert A.parse_answers("C3 dwellinghouses are a use class.\n") == []


# ---------------------------------------------------------------- markers
DRAFT = """# Draft report (invented)

## Handover sheet
- [check] pipelines: ask the client
- Applicant: [check]

## 1. Applicant
The applicant is [check – C1].

## 2. Farm
The farm extends to ___ ha owned and rented in total area [check].

## 3. Services
Overhead lines or pipelines crossing the farm: [check].

## 4. Structure
[surveyor to decide] whether the frame is sound after the structural inspection.
Fee: [surveyor to add fee].

| Item | Area m² | Note |
|---|---|---|
| Barn 1 | 250 | |
|  |  |  |

Signed: [ ]

```
[check] inside code is ignored
```
"""


def test_find_markers_kinds_and_handover_skipped():
    ms = A.find_markers(DRAFT)
    kinds = [m["kind"] for m in ms]
    assert "surveyor_to_decide" in kinds and "surveyor_to_add" in kinds
    assert kinds.count("blank") == 2  # ___ and [ ]
    assert kinds.count("empty_cell") == 1  # header and spacer rows ignored
    assert not any(m["heading"] == "Handover sheet" for m in ms)
    assert not any("inside code" in m["context"] for m in ms)
    with_h = A.find_markers(DRAFT, include_handover=True)
    assert len(with_h) == len(ms) + 2


def test_match_by_id():
    ans = A.parse_answers(ANSWERS)
    mk = {"text": "[check – C1]", "context": "The applicant is [check – C1].", "heading": "1. Applicant"}
    a, how, _ = A.match(mk, ans)
    assert a["id"] == "C1" and how == "id"


def test_match_by_keywords_and_none():
    ans = A.parse_answers(ANSWERS)
    mk = {"text": "[check]", "context": "Overhead lines or pipelines crossing the farm: [check].", "heading": "Services"}
    a, how, score = A.match(mk, ans)
    assert a["id"] == "C3" and how == "keywords" and score >= 2
    mk2 = {"text": "[check]", "context": "The roof is green [check].", "heading": "Design"}
    assert A.match(mk2, ans)[0] is None


def test_check_buckets():
    res = A.check(DRAFT, ANSWERS)
    got = {(m["question_id"], m["kind"]) for m in res["answered_markers"]}
    assert ("C1", "check") in got  # answered: must be filled
    assert ("C2", "blank") in got and ("C2", "check") in got  # farm area answered
    assert ("S1", "surveyor_to_decide") in got  # structural inspection answered
    allowed_ids = {m.get("question_id") for m in res["allowed_markers"]}
    assert "C3" in allowed_ids  # pipelines unknown: marker allowed
    c3 = [m for m in res["allowed_markers"] if m.get("question_id") == "C3"][0]
    assert c3["why_allowed"] == "matched question has no answer"
    assert any(m["why_allowed"] == "no matching question" for m in res["allowed_markers"])
    assert res["counts"]["body_blanks"] == len(res["body_blanks"]) == 3
    assert res["status"] == "fill_needed"


def test_clean_draft_ok():
    draft = "# Report\n\n## Applicant\nThe applicant is Example Farms Ltd.\n\n## Services\nPipelines: [check].\n"
    res = A.check(draft, ANSWERS)
    assert res["status"] == "ok" and res["answered_markers"] == []
    assert res["counts"]["allowed_markers"] == 1


def test_cli_exit_codes():
    with tempfile.TemporaryDirectory() as d:
        dp, ap, op = Path(d, "draft.md"), Path(d, "answers.md"), Path(d, "out.json")
        ap.write_text(ANSWERS, encoding="utf-8")
        dp.write_text(DRAFT, encoding="utf-8")
        assert A.main([str(dp), str(ap), "--out", str(op)]) == 1
        assert json.loads(op.read_text(encoding="utf-8"))["counts"]["answered_markers"] >= 3
        dp.write_text("# Report\nAll done.\n", encoding="utf-8")
        assert A.main([str(dp), str(ap)]) == 0
        assert A.main([str(Path(d, "missing.md")), str(ap)]) == 2


if __name__ == "__main__":
    ok = True
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try: fn(); print("PASS", name)
            except Exception as e:  # noqa: BLE001
                ok = False; print("FAIL", name, repr(e))
    sys.exit(0 if ok else 1)

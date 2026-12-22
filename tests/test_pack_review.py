"""Opus review and dig: how its verdicts are applied, other jobs' files are dropped, the switch turns it off.
No network, no Claude (ask is faked)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from register import pack_research as PR  # noqa: E402

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok = ok and bool(cond)

def qs():
    return [{"id": i, "group": "agent", "q": i} for i in ("a", "b", "c", "d", "e", "f", "g", "h")] + \
           [{"id": "price", "group": "office", "q": "Surveyor to decide: guide price"}]

def ans(i, sure=True, src="emails/e1.txt"):
    return {"id": i, "answer": f"old {i}", "source": src, "quote": "q", "sure": sure}

def test_review_applies_verdicts():
    answers = [ans("a"), ans("b"), ans("c"), ans("d"), ans("e"), ans("f")]
    result = {"review": [
        {"id": "a", "verdict": "right", "wrongly_sure": False},
        {"id": "b", "verdict": "right", "wrongly_sure": True},
        {"id": "c", "verdict": "partly", "corrected": "fixed c", "source": "docs/c.txt", "quote": "qc"},
        {"id": "d", "verdict": "wrong", "corrected": "fixed d", "source": "docs/d.txt", "quote": "qd"},
        {"id": "e", "verdict": "wrong"},
        {"id": "f", "verdict": "unsupported"}],
        "dug": [{"id": "g", "answer": "dug g", "source": "docs/g.txt", "quote": "qg", "sure": True},
                {"id": "h", "answer": "dug h", "source": "docs/h.txt", "quote": "", "sure": True},
                {"id": "price", "answer": "£1", "source": "x", "quote": "y", "sure": True}],
        "unanswerable": [{"id": "e", "reason": "client_only"}, {"id": "f", "reason": "bogus"}]}
    questions = qs()
    out = {a["id"]: a for a in PR.apply_review(questions, answers, result, "C1-1")}
    q = {x["id"]: x for x in questions}
    check("right is kept sure", out["a"]["answer"] == "old a" and out["a"]["sure"] is True)
    check("right but wrongly sure is kept, not sure", out["b"]["answer"] == "old b" and out["b"]["sure"] is False)
    check("partly is replaced by corrected, not sure", out["c"]["answer"] == "fixed c" and out["c"]["sure"] is False and out["c"]["source"] == "docs/c.txt")
    check("wrong with corrected is replaced, not sure", out["d"]["answer"] == "fixed d" and out["d"]["sure"] is False)
    check("wrong or unsupported with no correction is dropped", "e" not in out and "f" not in out)
    check("dug with an exact quote is added sure", out["g"]["answer"] == "dug g" and out["g"]["sure"] is True)
    check("dug with no quote is added not sure", out["h"]["sure"] is False)
    check("a Surveyor-to-decide question is never dug", "price" not in out)
    check("unanswerable reason goes to tried; unknown reason is not_found",
          q["e"]["tried"] == "client_only" and q["f"]["tried"] == "not_found")
    check("an answered question gets no tried", "tried" not in q["g"])

def test_review_drops_other_job_source():
    answers = [ans("a", src="C73/C73-5/emails/e1.txt"), ans("b", src="C74/C74-3/emails/e9.txt"), ans("c", src="client general/title.txt")]
    result = {"review": [{"id": "c", "verdict": "partly", "corrected": "x", "source": "C74/C74-4/docs/z.txt", "quote": "q"}],
              "dug": [{"id": "d", "answer": "dug", "source": "C75/C75-9a/f.txt", "quote": "q", "sure": True},
                      {"id": "e", "answer": "dug", "source": "C73/C73-5/f.txt", "quote": "q", "sure": True}]}
    out = {a["id"] for a in PR.apply_review(qs(), answers, result, "C73-5")}
    check("this job's file stays", "a" in out and "e" in out)
    check("another job's file is dropped (answer, correction and dug)", not ({"b", "c", "d"} & out))

def test_review_keeps_same_client_earlier_job():
    answers = [ans("a", src="C3/C3-4/letter.pdf.txt"), ans("b", src="C4/C4-1/x.txt")]
    out = {a["id"] for a in PR.apply_review(qs(), answers, {}, "C3-7")}
    check("same client's earlier job kept, other client's dropped", out == {"a"})

def test_review_empty_job_ref_drops_nothing():
    answers = [ans("a", src="C3/C3-4/x.txt")]
    check("empty or None job_ref drops nothing", all(len(PR.apply_review(qs(), answers, {}, j)) == 1 for j in ("", None)))

def test_review_off():
    called = []
    fake = lambda payload: called.append(payload) or {"review": [], "dug": [], "unanswerable": []}
    pack = {"job_ref": "C1-1", "questions": qs()}
    check("switch off: no call, None", PR.review(pack, [], "d", {}, {"RESEARCH_REVIEW": "off"}, print, ask=fake) is None and not called)
    res = PR.review(pack, [ans("a")], "d", {}, {}, print, ask=fake)
    check("default on: one call, reply returned", len(called) == 1 and res == {"review": [], "dug": [], "unanswerable": []})
    check("payload holds the researchable questions only", [x["id"] for x in called[0]["questions"]] == list("abcdefgh"))
    check("no reply gives None", PR.review(pack, [], "d", {}, {}, print, ask=lambda p: None) is None)

test_review_applies_verdicts(); test_review_drops_other_job_source(); test_review_off()
test_review_keeps_same_client_earlier_job(); test_review_empty_job_ref_drops_nothing()
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

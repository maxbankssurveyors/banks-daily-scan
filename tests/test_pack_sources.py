"""Report pack sources: firm standard answers load from config, and past jobs give only the same client's other jobs,
newest first, with only the answers staff ticked. No network."""
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from register import pack_sources as PS  # noqa: E402

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok = ok and bool(cond)

# ---------------------------------------------------------------- firm answers
fa = PS.firm_answers("grant_award_letter")
check("firm answers load for a kit", "post_too" in fa and fa["post_too"]["answer"])
check("every firm answer says it is a firm standard",
      all(a["source"].startswith("Firm standard") for k in ("grant_award_letter", "accountants_letter") for a in PS.firm_answers(k).values()))
check("unknown kit -> {}", PS.firm_answers("no_such_kit") == {})
check("the _about note is not a kit", PS.firm_answers("_about") == {})
check("missing file -> {}", PS.firm_answers("grant_award_letter", path=Path(tempfile.gettempdir()) / "no_firm_answers_here.json") == {})
with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
    f.write("{not json")
check("bad file -> {}", PS.firm_answers("grant_award_letter", path=f.name) == {})
Path(f.name).unlink()
cfg = json.loads(PS.FIRM_ANSWERS.read_text(encoding="utf-8"))
money = [f"{k}.{q}" for k, v in cfg.items() if isinstance(v, dict) for q, a in v.items() if re.search(r"£\d", a["answer"].replace("over £50,000", ""))]
check("no firm answer gives a fee or price", not money)

# ---------------------------------------------------------------- past jobs
def item(questions, answers):
    return {"Task": json.dumps({"questions": questions}), "Notes": json.dumps({"answers": answers})}

jobs = [
    {"Job ref": "C12-1", "Client ref": "C12", "Instruction name": "Old SFI", "Service (standard)": "Grants", "Stage (auto)": "Complete", "Created": "2025-01-05"},
    {"Job ref": "C12-3", "Client ref": "C12", "Instruction name": "Barn planning", "Service (standard)": "Planning", "Stage (auto)": "Drafting", "Created": "2026-10-01"},
    {"Job ref": "C12-2", "Client ref": "C12", "Instruction name": "Capital grant", "Service (standard)": "Grants", "Stage (auto)": "Claim", "Created": "2026-03-01"},
    {"Job ref": "C13-1", "Client ref": "C13", "Instruction name": "Someone else", "Service (standard)": "Grants", "Created": "2026-11-01"},
]
existing = {
    "_report|C12-1|sfi_advice_letter": item([{"id": "sbi", "q": "SBI"}, {"id": "area", "q": "Holding size"}],
                                            {"sbi": {"answer": "106000001", "ticked": True}, "area": {"answer": "120 acres", "ticked": False}}),
    "_report|C12-2|fetf_claim_pack": item([{"id": "sbi", "q": "SBI"}, {"id": "cph", "q": "CPH"}, {"id": "fee", "q": "Fee", "judgement": True},
                                           {"id": "val", "q": "Surveyor to decide: value"}, {"id": "na", "q": "Tenancy"}, {"id": "blank", "q": "Blank one"},
                                           {"id": "kept", "q": "Agent answer ticked as is", "answer": "Yes"}],
                                          {"sbi": {"answer": "106000002", "ticked": True}, "cph": {"answer": "12/345/6789", "ticked": True},
                                           "fee": {"answer": "£400", "ticked": True}, "val": {"answer": "£1m", "ticked": True},
                                           "na": {"answer": "x", "ticked": True, "na": True}, "blank": {"answer": " ", "ticked": True},
                                           "kept": {"ticked": True}}),
    "_report|C12-3|class_q": item([{"id": "holding", "q": "Holding size"}], {"holding": {"answer": "130 acres", "ticked": True}}),
    "_report|C12-3|planning_statement": item([{"id": "own", "q": "This pack's own"}], {"own": {"answer": "mine", "ticked": True}}),
    "_report|C13-1|fetf_claim_pack": item([{"id": "sbi", "q": "SBI"}], {"sbi": {"answer": "999", "ticked": True}}),
    "C12-2 something else": {"Task": "{}"},
}
got = PS.past_jobs("C12", "C12-3", jobs, existing, this_type="planning_statement")
refs = [e["ref"] for e in got]
check("this job's other packs come first", refs[0] == "C12-3" and got[0].get("same_job") and got[0]["answers"] == {"Holding size": "130 acres"})
check("this pack's own answers are left out", "This pack's own" not in got[0]["answers"])
check("only the same client's other jobs", "C13-1" not in refs and set(refs[1:]) == {"C12-1", "C12-2"})
check("newest first", refs[1:] == ["C12-2", "C12-1"])
c2 = next(e for e in got if e["ref"] == "C12-2")
check("job details from the master", c2["job"] == "Capital grant" and c2["service"] == "Grants" and c2["stage"] == "Claim" and c2["date"] == "2026-03-01")
check("ticked answers kept", c2["answers"].get("SBI") == "106000002" and c2["answers"].get("CPH") == "12/345/6789")
check("an agent answer ticked as is counts", c2["answers"].get("Agent answer ticked as is") == "Yes")
check("N/A and blank answers skipped", "Tenancy" not in c2["answers"] and "Blank one" not in c2["answers"])
check("fees and opinions never passed on", "Fee" not in c2["answers"] and not any("value" in k for k in c2["answers"]))
c1 = next(e for e in got if e["ref"] == "C12-1")
check("unticked answers skipped", c1["answers"] == {"SBI": "106000001"})
check("max_jobs caps the other jobs", [e["ref"] for e in PS.past_jobs("C12", "C12-3", jobs, existing, max_jobs=1)][1:] == ["C12-2"])
check("no client ref: only this job's packs", [e["ref"] for e in PS.past_jobs("", "C12-3", jobs, existing)] == ["C12-3"])
check("never raises on bad input", PS.past_jobs("C12", "C12-3", [None, 5], {"_report|C12-1|x": None}) == []
      and PS.past_jobs(None, None, None, None) == [])

big = {f"_report|C20-{n}|sfi_advice_letter": item([{"id": f"q{i}", "q": f"Question {i}"} for i in range(40)],
                                                  {f"q{i}": {"answer": "x" * 500, "ticked": True} for i in range(40)}) for n in range(1, 9)}
bigjobs = [{"Job ref": f"C20-{n}", "Client ref": "C20"} for n in range(1, 10)]
gotb = PS.past_jobs("C20", "C20-9", bigjobs, big)
size = sum(len(k) + len(v) for e in gotb for k, v in e["answers"].items())
check("total answer text capped", 0 < size <= PS.MAX_CHARS)
check("long answers clipped", all(len(v) <= PS.MAX_ANSWER for e in gotb for v in e["answers"].values()))
check("newest job keeps its answers under the cap", gotb[0]["ref"] == "C20-8" and gotb[0]["answers"])

text = PS.past_jobs_text(got)
check("text block names jobs and answers", "C12-2" in text and "CPH: 12/345/6789" in text and "this job" in text)
check("text block empty when nothing", PS.past_jobs_text([]) == "")
check("text block stays short", len(PS.past_jobs_text(gotb)) < PS.MAX_CHARS + 2000)

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

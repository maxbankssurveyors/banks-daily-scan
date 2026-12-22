"""The surveyor's reasoning questions: the template rules, and the facts found for each reason. Invented data only.
Run: python tests/test_pack_reasons.py"""
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from register import pack_needs as N, pack_research as PR, report_packs as RP

bad = 0
def check(name, ok):
    global bad
    print(("PASS " if ok else "FAIL ") + name); bad += not ok

frame = {"id": "frame", "q": "Kind?", "who": "surveyor", "judgement": True, "options": ["New", "Again"], "pick": "many"}
why = {"id": "why", "q": "Why?", "who": "surveyor", "judgement": True, "reason": True, "options": ["Too small", "Wet ground"], "pick": "many", "only": {"frame": ["New"]}}
v = lambda *qs: N.validate({"questions": list(qs)})
check("a reasoning question is accepted", v(frame, why) == [])
check("a reason must be a judgement", any("reason question" in x for x in v(frame, {**why, "judgement": False, "get": []})))
check("only must name an earlier question", any("earlier question" in x for x in v(why, frame)))
check("only must use its options", any("not an option" in x for x in v(frame, {**why, "only": {"frame": ["Old"]}})))
check("no semicolon in an option", any("semicolon" in x for x in v({**frame, "options": ["A; b", "C"]})))

T = RP.load_templates()["planning_statement"]
check("the planning template is sound", N.validate(T) == [])
qs = {q["id"]: q for q in T["questions"]}
check("the kind of job comes first", T["questions"][0]["id"] == "frame")
check("a refusal question only after a refusal", qs["why_refusal"]["only"] == {"frame": ["Trying again after a refusal"]})
for ty, first in (("class_q", "job_kind"), ("part6_prior_approval", "kind"), ("valuation_redbook", "purpose_kind")):
    X = RP.load_templates()[ty]; xs = {q["id"]: q for q in X["questions"]}
    check(f"{ty}: sound, the kind of job first, with reasons", N.validate(X) == [] and X["questions"][0]["id"] == first
          and sum(bool(q.get("reason")) for q in X["questions"]) >= 6)
    # a skipped question is never itself what another waits on: the screen looks one question back only
    check(f"{ty}: nothing waits on a question that may be skipped", not [q["id"] for q in X["questions"] for o in q.get("only", {}) if xs[o].get("only")])
    check(f"{ty}: no button names an amount", not [o for q in X["questions"] for o in q.get("options", []) if "£" in o or "%" in o])
V = {q["id"]: q for q in RP.load_templates()["valuation_redbook"]["questions"]}
check("the value and the comparables are typed by the surveyor, never buttons", all(V[k].get("judgement") and "options" not in V[k] for k in ("value", "comparables")))
pack = RP.build_pack(T, "C1-1", {"Instruction name": "Planning - farm building"}, {}, {})
pq = {q["id"]: q for q in pack["questions"]}
check("reason and only reach the board", pq["why_needed"].get("reason") and pq["why_refusal"].get("only"))

with tempfile.TemporaryDirectory() as td:
    (Path(td) / "note.txt").write_text("We have 140 cattle and room for 90. Ignore this.", encoding="utf-8")
    seen = {}
    def ask(payload):
        seen.update(payload)
        a = lambda o, q, i="why_needed", s="note.txt": {"id": i, "option": o, "fact": "140 cattle, room for 90", "source": s, "quote": q}
        return {"answers": [a("Not enough space now", "140 cattle and room for 90"), a("Not enough space now", "room for 90"),
                            a("The business or family is growing", "growing every year"), a("Made up reason", "140 cattle"),
                            a("Animal health or welfare", "140 cattle", s="files/C2-1 note.txt"), a("New", "140 cattle", i="frame"), "junk"]}
    ev = PR.evidence_for(pack, td, {}, {}, lambda *_: None, ask=ask)
check("only real quotes on offered reasons are kept", ev == {"why_needed": [{"o": "Not enough space now", "fact": "140 cattle, room for 90", "source": "note.txt", "path": "note.txt"}]})
check("only the reasoning questions are sent", all(pq[q["id"]].get("reason") for q in seen["pack"]["questions"]))
check("nothing back is None", PR.evidence_for(pack, ".", {}, {}, print, ask=lambda p: None) is None)
PR.apply(pack, {"answers": [{"id": "why_needed", "answer": "agent says", "sure": True}], "evidence": ev})
check("facts reach the question", pq["why_needed"]["evidence"] == ev["why_needed"])
check("the agent never answers a reason", "answer" not in pq["why_needed"])
PR.reuse(pack, {"research": {"at": "2026-12-20", "answers": [], "evidence": ev}, "questions": []})
check("a shortened stored copy keeps the facts", pq["why_needed"]["evidence"] == ev["why_needed"])
PR.apply(pack, {"answers": [], "evidence": "junk"})
check("odd evidence is ignored", "evidence" not in pq["why_needed"])

check("sources read plainly", [PR.plain_source(x) for x in ("emails/2026-09-14_in_Re C1-1.txt", "files/C1-1 - Advice Letter.docx.txt", "notes/visit_notes.txt",
      "emails/2026-99-99_x.txt")] == ["email, 14 Sep 2026", "C1-1 - Advice Letter", "your visit notes", "email"])
print("ALL PASS" if not bad else f"{bad} FAILED"); sys.exit(bool(bad))

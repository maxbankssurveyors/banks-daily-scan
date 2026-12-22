"""Report pack accuracy: agent answers against what staff confirmed. Invented packs only. No network."""
import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools import pack_accuracy as PA  # noqa: E402

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok = ok and bool(cond)

def q(qid, answer=None, status="found", source="Email (E1)", **kw):
    d = {"id": qid, "q": "Invented question", "status": status, **kw}
    if answer is not None: d.update(answer=answer, source=source)
    return d

def item(questions, answers=None, ty="demo_letter", ref="C999-1", **extra):
    pack = {"type": ty, "job_ref": ref, "client": "Invented Farms", "questions": questions, **extra.pop("pack", {})}
    return {"TaskId": f"_report|{ref}|{ty}", "Task": json.dumps(pack), "Notes": json.dumps({"answers": answers or {}, **extra})}

def yes(text): return {"answer": text, "ticked": True, "na": False}

def one(question, saved=None, **kw):
    return PA.score([item([question], {question["id"]: saved} if saved else {}, **kw)])["total"]

def only(c, **want):
    return all(c[k] == want.get(k, 0) for k in PA.KEYS if k not in ("packs", "no_copy"))

check("confirmed, ignoring [check], case, spacing and end punctuation",
      only(one(q("a", "[check] The  Old Barn.", "check"), yes("the old barn")), answered=1, confirmed=1))
check("changed, marked unsure: not the serious kind",
      only(one(q("a", "[check] Freehold", "check"), yes("Leasehold")), answered=1, changed=1))
check("changed, marked sure", only(one(q("a", "Freehold"), yes("Leasehold")), answered=1, changed=1, sure_changed=1))
check("a changed number is a change", only(one(q("a", "12.5 ha"), yes("125 ha")), answered=1, changed=1, sure_changed=1))
check("not applicable", only(one(q("a", "Freehold"), {"answer": "Freehold", "ticked": False, "na": True}), answered=1, na=1))
check("nothing saved: not reviewed", only(one(q("a", "Freehold")), answered=1, unreviewed=1))
check("edited but not ticked: not reviewed",
      only(one(q("a", "Freehold"), {"answer": "Leasehold", "ticked": False}), answered=1, unreviewed=1))
check("blank then answered", only(one(q("a", status="ask"), yes("Two")), missed=1))
check("blank judgement question is not a miss", only(one(q("a", status="ask", judgement=True), yes("£1")),))
check("blank and unanswered counts nothing", only(one(q("a", status="ask")),))
check("master answer is scored apart",
      only(one(q("a", "Invented Lane", source="the master spreadsheet (Clients tab)"), yes("Other Lane")), copied_changed=1))

late = {"research": {"at": "2026-12-20T06:00:00+00:00"}}
early = {"research": {"at": "2026-12-10T06:00:00+00:00"}}
draft = {"at": "2026-12-15T10:00:00.000Z"}
check("researched after the draft request: not compared",
      only(one(q("a", "Freehold"), yes("Leasehold"), pack=late, draft=draft), answered=1, unclear=1))
check("researched before the draft request: compared",
      only(one(q("a", "Freehold"), yes("Freehold"), pack=early, draft=draft), answered=1, confirmed=1))

def kept_copy(text, said, status="found", **kw):
    return {"answer": text, "ticked": True, "na": False, "agent": {"answer": said, "status": status}, **kw}

c = one(q("a", "Freehold, per the new deed"), kept_copy("Freehold", "Freehold"))
check("nightly rewrite after the tick: still confirmed", only(c, answered=1, confirmed=1) and c["no_copy"] == 0)
c = one(q("a", "Leasehold", "check"), kept_copy("Leasehold", "Freehold", "found"))
check("rewrite to staff's words after the tick: still sure but changed", only(c, answered=1, changed=1, sure_changed=1))
check("saved unsure status beats the current one",
      only(one(q("a", "Freehold"), kept_copy("Leasehold", "[check] Freehold", "check")), answered=1, changed=1))
check("agent was blank at the tick, filled later: a miss",
      only(one(q("a", "Two"), kept_copy("Two", "", "ask")), missed=1))
check("saved answer compared though the current one has gone",
      only(one(q("a", status="ask"), kept_copy("Two", "Two")), answered=1, confirmed=1))
check("not applicable uses the saved copy",
      only(one(q("a", status="ask"), {"answer": "", "na": True, "agent": {"answer": "Two", "status": "found"}}), answered=1, na=1))
check("saved copy is compared even when researched after the draft request",
      only(one(q("a", "Other"), kept_copy("Freehold", "Freehold"), pack=late, draft=draft), answered=1, confirmed=1))
check("an unticked entry ignores a saved copy",
      only(one(q("a", "Freehold"), kept_copy("Leasehold", "Leasehold", ticked=False)), answered=1, unreviewed=1))
c = one(q("a", "Freehold"), yes("Freehold"))
check("no saved copy is counted", c["no_copy"] == 1 and c["confirmed"] == 1)
for bad in (None, "Freehold", [], 7, {}, {"answer": None}, {"answer": 3, "status": "found"}):
    c = one(q("a", "Freehold"), {**yes("Freehold"), "agent": bad})
    check(f"malformed saved copy {bad!r} falls back", only(c, answered=1, confirmed=1) and c["no_copy"] == 1)
check("a malformed saved status falls back to [check]",
      only(one(q("a", "x"), kept_copy("Leasehold", "[check] Freehold", ["found"])), answered=1, changed=1))
check("the output shows the no-copy count and limit",
      "ticked before the saved copy existed: 1" in PA.report(PA.score([item([q("a", "Yes")], {"a": yes("Yes")})]))
      and "Limit:" not in PA.report(PA.score([item([q("a", "Yes")], {"a": kept_copy("Yes", "Yes")})])))

nine = item([q(f"q{i}", "Yes") for i in range(9)], {f"q{i}": yes("Yes") for i in range(9)})
r = PA.score([nine])
check("under 10 reviewed: too few to say", "too few to say (9 of 9 reviewed)" in PA.report(r))
ten = item([q("x", "Yes")], {"x": yes("No")}, ref="C998-1")
r = PA.score([nine, ten, item([q("y", "Yes")], {"y": yes("Yes")}, ty="other_report"),
              {"TaskId": "C999-1|call|x", "Task": "{}"}, {"TaskId": "_report|C997-1|demo_letter", "Task": "not json"}])
check("per type and total, other items ignored, bad pack counted",
      r["types"]["demo_letter"]["packs"] == 2 and r["types"]["demo_letter"]["confirmed"] == 9
      and r["types"]["other_report"]["confirmed"] == 1 and r["total"]["confirmed"] == 10 and r["unreadable"] == 1)
check("percentage at 10 reviewed", "correct: 90% (9 of 10 reviewed)" in PA.report(r))

secret = item([q("secretid", "SECRETANSWER", source="SECRETSOURCE")], {"secretid": yes("SECRETSTAFF")}, ref="C555-5")
text = PA.report(PA.score([secret]))
check("report holds no client, ref, id or answer text",
      not any(s in text for s in ("SECRET", "secretid", "C555", "Invented")))
odd = item([], ty="Invented Person")
check("an odd type name is never printed", list(PA.score([odd])["types"]) == ["other"])

fields = item([q("a", "Yes")], {"a": yes("Yes")})
shapes = ([fields], {fields["TaskId"]: {k: v for k, v in fields.items() if k != "TaskId"}}, {"value": [{"fields": fields}]})
check("reads all three export shapes", all(PA.score(PA.from_export(s))["total"]["confirmed"] == 1 for s in shapes))

with tempfile.TemporaryDirectory() as d:
    f = Path(d) / "items.json"; f.write_text(json.dumps([secret]), encoding="utf-8")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf): code = PA.main(["--file", str(f)])
    check("command line with --file", code == 0 and "ALL TYPES: 1 packs" in buf.getvalue() and "SECRET" not in buf.getvalue())
    f.write_text("{SECRET", encoding="utf-8")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf): code = PA.main(["--file", str(f)])
    check("a bad file gives its error type only", code == 1 and "SECRET" not in buf.getvalue())

sys.exit(0 if ok else 1)

"""Planning Statement module checks: section order, the constraints appendix, [check] on invented numbers,
[surveyor to decide] on compliance claims in the conclusion, the skeleton on bad JSON, with and without a playbook.
No network, no real Claude call, made-up data (the fixtures are the planning site check's invented C900 example).
Run from the emailsync folder: python tests/test_planning_statement.py"""
import sys, json, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from agents.planning import planning_statement as P

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

FIX = HERE / "tests" / "fixtures" / "planning"
SITE = json.loads((FIX / "site.json").read_text(encoding="utf-8"))
RULES = json.loads((FIX / "rules.json").read_text(encoding="utf-8"))
F = P.Fact
FACTS = {"job_ref": F("C900-3", "master:Jobs"), "client": F("Example Developments Ltd", "master:Jobs"),
         "owner": F("Test Surveyor", "master:Jobs"), "today": F("2026-12-09", "run date"),
         "service": F("Planning", "master:Jobs"), "site_address": F("Riverside, Exampletown", "job card"),
         "fee": F(1200, "master:Jobs"), "orphan": F("no source", "")}
EXTRA = {"site": SITE, "rules": RULES, "proposal": "Erection of one dwelling, 120 m² floor area"}
NO_PLAYBOOK = str(Path(tempfile.mkdtemp()) / "missing.md")

REPLY = {"sections": [
    {"heading": "Introduction", "paragraphs": ["Banks Chartered Surveyors are instructed by Example Developments Ltd (the Applicant)."]},
    {"heading": "The Application Site", "paragraphs": ["The Site lies in Flood Zone 3 within a conservation area, about 450 metres from the station."]},
    {"heading": "Planning History", "paragraphs": ["Application 99/01234 was refused [check]."]},
    {"heading": "The Proposal", "paragraphs": ["Erection of one dwelling of 120 m²."]},
    {"heading": "Planning Policy", "paragraphs": ["Policy XY7 of the local plan applies.", "The NPPF (August 2026) applies."]},
    {"heading": "Planning Assessment", "paragraphs": ["The main issues are below."], "subsections": [
        {"heading": "Principle of Development", "paragraphs": ["The Applicant considers the principle acceptable [surveyor to decide]."]},
        {"heading": "Flood Risk and Drainage", "paragraphs": ["A Flood Risk Assessment is submitted."]}]},
    {"heading": "Planning Balance and Conclusion", "paragraphs": [
        "The proposal complies with the development plan. Benefits are modest.",
        "The scheme is acceptable [surveyor to decide]. The Council is respectfully invited to grant planning permission."]}]}

prompts = []
def stub(reply):
    def run(prompt):
        prompts.append(prompt); return reply
    return run

def heads(blocks, level=1):
    return [b["text"] for b in blocks if b["type"] == "heading" and b["level"] == level]
def paras(blocks):
    return [b["text"] for b in blocks if b["type"] == "para"]
def section(blocks, start):
    i = next(i for i, b in enumerate(blocks) if b["type"] == "heading" and b["text"].startswith(start))
    j = next((k for k in range(i + 1, len(blocks)) if blocks[k]["type"] == "heading" and blocks[k]["level"] == 1), len(blocks))
    return [b["text"] for b in blocks[i + 1:j] if b["type"] == "para"]

# --- without a playbook: the default order, fenced JSON parsed
b = P.draft(FACTS, dict(EXTRA, playbook=NO_PLAYBOOK), stub("```json\n" + json.dumps(REPLY) + "\n```"))
h = heads(b)
check("title first", b[0]["type"] == "title" and b[0]["text"] == "Planning Statement")
check("module's own blocks fixed, Claude's paragraphs not",
      all(x.get("fixed") for x in b if x["type"] in ("title", "heading", "table", "bullets"))
      and not next(x for x in b if x["type"] == "para" and x["text"].startswith("1.1 ")).get("fixed")
      and next(x for x in b if x["type"] == "para" and x["text"].startswith("Applicant:")).get("fixed"))
check("sections in order, not agricultural, no empty conditions",
      h[:7] == ["1.0 INTRODUCTION", "2.0 THE APPLICATION SITE", "3.0 PLANNING HISTORY", "4.0 THE PROPOSAL",
                "5.0 PLANNING POLICY", "6.0 PLANNING ASSESSMENT", "7.0 PLANNING BALANCE AND CONCLUSION"])
check("appendices after the conclusion", h[7:] == ["APPENDIX 1 – CONSTRAINTS AND CHECKS", "APPENDIX 2 – DOCUMENTS SUBMITTED"])
check("cover lines", {"Applicant: Example Developments Ltd", "Local planning authority: York", "Date: 9 December 2026",
                      "Site: Riverside, Exampletown"} <= set(paras(b)) and any(p.startswith("Prepared by: Test Surveyor") for p in paras(b)))
check("no playbook text in the prompt", "FIRM PLAYBOOK" not in prompts[-1] and "Flood zone: 3" in prompts[-1])
check("research rules and sources in the prompt", "s38(6)" in prompts[-1] and '"source": "master:Jobs"' in prompts[-1])
sub = heads(b, 2)
check("assessment sub-sections from the site check", sub == ["6.2 Principle of Development", "6.3 Heritage", "6.4 Design and Visual Impact",
      "6.5 Residential Amenity", "6.6 Highways and Access", "6.7 Flood Risk and Drainage"])
check("no landscape or ecology sub-section (not flagged)", not any("Landscape" in s or "Ecology" in s for s in sub))
check("missing sub-section gets [check] and [surveyor to decide]",
      any(p.startswith("6.3.1 [check]") and "[surveyor to decide]" in p for p in paras(b)))
check("numbered paragraphs", "1.1 Banks Chartered Surveyors are instructed by Example Developments Ltd (the Applicant)." in paras(b))
site_p = section(b, "2.0")[0]
check("invented distance gets [check], known flood zone does not", "450 [check] metres" in site_p and "Zone 3 [check]" not in site_p)
check("invented policy code gets [check]", "XY7 [check]" in section(b, "5.0")[0])
check("existing [check] not doubled", "[check] [check]" not in section(b, "3.0")[0] and "99/01234" in section(b, "3.0")[0])
concl = section(b, "7.0")
check("compliance claim in conclusion marked", "complies with the development plan [surveyor to decide]." in concl[0])
check("sentence without a claim left alone", concl[0].endswith("Benefits are modest."))
check("already marked not doubled", concl[1].count("[surveyor to decide]") == 1)
tbl = next(x for x in b if x["type"] == "table")
names = [r[0] for r in tbl["rows"]]
check("appendix table has constraints", {"Local planning authority", "Flood zone", "Conservation area", "Article 4 direction area"} <= set(names))
check("rule check row marked", any(r[0] == "fee" and r[1].startswith("CHECK:") and "[check]" in r[1] for r in tbl["rows"]))
docs = next(x for x in b if x["type"] == "bullets")["items"]
check("documents submitted list", "Flood Risk Assessment" in docs and "Heritage Statement" in docs)

# --- bad JSON: skeleton
b2 = P.draft(FACTS, dict(EXTRA, playbook=NO_PLAYBOOK), stub("sorry, no JSON here"))
check("skeleton keeps headings", heads(b2)[:2] == ["1.0 INTRODUCTION", "2.0 THE APPLICATION SITE"]
      and "7.0 PLANNING BALANCE AND CONCLUSION" in heads(b2))
check("skeleton paragraphs are [check]", all("[check]" in p for p in section(b2, "1.0") + section(b2, "6.0")))
check("skeleton says Claude did not draft", any("Claude did not draft" in p for p in paras(b2)))
check("skeleton still has the appendix", any(x["type"] == "table" for x in b2))
b3 = P.draft(FACTS, dict(EXTRA, playbook=NO_PLAYBOOK), lambda p: (_ for _ in ()).throw(RuntimeError("claude down")))
check("Claude error: skeleton", any("Claude did not draft" in p for p in paras(b3)))

# --- with a playbook: its order and text used; agricultural section when the job is agricultural
pb = Path(tempfile.mkdtemp()) / "playbook.md"
pb.write_text("# Playbook\n\n### 1.1 Full planning application (Planning Statement)\n\n| # | Heading | Content |\n|---|---|---|\n"
              "| 1.0 | INTRODUCTION | x |\n| 2.0 | THE APPLICATION SITE | x |\n| 3.0 | THE AGRICULTURAL NEED | x |\n"
              "| 4.0 | THE PROPOSAL | x |\n| 5.0 | PLANNING ASSESSMENT | x |\n| 6.0 | CONCLUSION | x |\n\n## 2. House style\nUSE-THIS-MARKER\n",
              encoding="utf-8")
b4 = P.draft(FACTS, dict(EXTRA, playbook=str(pb), proposal="Erection of a livestock building"), stub(json.dumps(REPLY)))
check("playbook order used", heads(b4)[:6] == ["1.0 INTRODUCTION", "2.0 THE APPLICATION SITE", "3.0 THE AGRICULTURAL NEED",
                                               "4.0 THE PROPOSAL", "5.0 PLANNING ASSESSMENT", "6.0 CONCLUSION"])
check("playbook text in the prompt", "USE-THIS-MARKER" in prompts[-1])
check("conclusion matched by kind", "complies with the development plan [surveyor to decide]." in section(b4, "6.0")[0])
check("missing source -> [check]", P._val(FACTS, "orphan") == "[check]")
real = HERE / "agents" / "planning" / "playbook.md"
if real.exists():
    check("real playbook parses to the full-application order", P.playbook_sections(real.read_text(encoding="utf-8"))[:3]
          == ["Introduction", "The Application Site", "Planning History"])

# --- end to end through the engine's run.py (dry-run, stub Claude, invented facts, temp output)
from agents.drafting import run as R
out = Path(tempfile.mkdtemp())
res = R.main(["--ref", "C900-1", "--doc", "planning_statement", "--site", str(FIX / "site.json")],
             run_claude=stub(json.dumps(REPLY)), gather=lambda r, t: dict(FACTS, job_ref=F(r, "master:Jobs")),
             cfg={}, out_root=out, log=lambda *a: None)
check("run.py loads the module and saves the draft and record", len(list(out.rglob("*.docx"))) == 2)
check("run.py keeps the appendix and the conclusion mark", any(x["type"] == "table" for x in res["blocks"])
      and any("[surveyor to decide]" in x.get("text", "") for x in res["blocks"]))
nb = P.numbered(["Intro.", "- Plan A;", "- Plan B.", "Next."], "1.")
check("dash lines become one bullet list; paragraphs numbered around it",
      [b["type"] for b in nb] == ["para", "bullets", "para"] and nb[1]["items"] == ["Plan A;", "Plan B."]
      and nb[2]["text"] == "1.2 Next.")
check("Claude's own paragraph numbers stripped", P._paras(["3.1 The Site.", "7.2.1 Text."]) == ["The Site.", "Text."])

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

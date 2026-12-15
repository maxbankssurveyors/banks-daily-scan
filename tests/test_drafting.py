"""Drafting engine checks: blocks -> Word round trip with highlighted markers, the [check] guard, the reliability record,
versioning in dry-run, draft-mode refusal, and run.py end to end with a stub service module and a stub Claude.
No network, no real Claude call, invented data only.
Run from the emailsync folder: python tests/test_drafting.py"""
import sys, types, tempfile, datetime as dt
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from docx import Document
from docx.enum.text import WD_COLOR_INDEX
from agents.drafting import blocks as B, facts as F, record, render, store, run

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

TMP = Path(tempfile.mkdtemp(prefix="test_drafting_"))
TODAY = dt.date(2027, 3, 4)
FACTS = {   # invented
    "job_ref": F.Fact("C901-2", "master:Jobs"), "client": F.Fact("Testfold Farm", "master:Jobs"),
    "service": F.Fact("Planning", "master:Jobs"), "owner": F.Fact("Ann Example", "master:Jobs"),
    "fee": F.Fact(1250, "master:Jobs"), "deadline": F.Fact("2027-04-30", "master:Jobs"),
    "client_address": F.Fact("1 Nowhere Lane, Testshire", "master:Clients"),
    "site_note": F.Fact("Barn of 240 sq m near Policy HO11 area, see para 84", "site check"),
    "job_folder": F.Fact("Testfold Farm/C901-2 - Barn conversion", "scan"),
    "today": F.Fact(TODAY.isoformat(), "run date"),
}

# ---------------------------------------------------------------- [check] guard
g = lambda s: F.guard(s, FACTS)
check("known £ amount left alone", g("The fee is £1,250.") == "The fee is £1,250.")
check("unknown £ amount flagged", g("The fee is £9,999.") == "The fee is £9,999 [check].")
check("known job ref left alone, unknown flagged", g("Job C901-2 and C55-1.") == "Job C901-2 and C55-1 [check].")
check("known ISO date left alone", g("Due 2027-04-30.") == "Due 2027-04-30.")
check("unknown long date flagged", g("Due 3 May 2027.") == "Due 3 May 2027 [check].")
check("known long date (same day as ISO fact) left alone", g("Due 30 April 2027.") == "Due 30 April 2027.")
check("known policy code left alone", g("See Policy HO11.") == "See Policy HO11.")
check("unknown policy code flagged", g("See Policy DMG1.") == "See Policy DMG1 [check].")
check("unknown bare code flagged", g("Under EN2 the site") == "Under EN2 [check] the site")
check("known paragraph left alone", g("NPPF para 84 applies.") == "NPPF para 84 applies.")
check("unknown paragraph flagged", g("NPPF para 85 applies.") == "NPPF para 85 [check] applies.")
check("known number left alone", g("A barn of 240 sq m.") == "A barn of 240 sq m.")
check("unknown number flagged", g("A barn of 300 sq m.") == "A barn of 300 [check] sq m.")
check("existing [check] not doubled", g("A barn of 300 [check] sq m.") == "A barn of 300 [check] sq m.")
check("date not also flagged as numbers", g("Due 3 May 2027.").count("[check]") == 1)
check("words-only text unchanged", g("The barn is a stone building.") == "The barn is a stone building.")
check("missing fact gives [check]", F.value(FACTS, "nope") == "[check]" and F.value(FACTS, "owner") == "Ann Example")
check("fact with no source gives [check]", F.value({"x": F.Fact("y", "")}, "x") == "[check]")

guarded = B.guard_blocks([B.para("Built in 1990.", fixed=True), B.para("Built in 1991."),
                          B.table(["A"], [["£5"]]), B.bullets(["C77-7"])], FACTS)
check("fixed blocks are not guarded", guarded[0]["text"] == "Built in 1990.")
check("AI blocks are guarded", guarded[1]["text"] == "Built in 1991 [check].")
check("table cells and bullets guarded", guarded[2]["rows"][0][0] == "£5 [check]" and guarded[3]["items"][0] == "C77-7 [check]")

# ---------------------------------------------------------------- render round trip
blocks = [B.title("Planning Statement"), B.heading("1. Site", 1, fixed=True),
          B.para("The site is a barn of 300 [check] sq m."), B.heading("Use", 2),
          B.bullets(["Stone walls", "Value: [surveyor to decide]"]),
          B.table(["Item", "Detail"], [["Area", "240 sq m"], ["Fee", "£9 [check]"]]),
          B.page_break(), B.para("Opinion: [surveyor to decide] and date [check].")]
out = render.render(blocks, None, TMP / "plain.docx")
paras, tables = render.read_back(TMP / "plain.docx")
texts = [t for _, t in paras if t]
check("plain render reports no template", out["template"] is False)
check("title, headings and paras read back in order",
      texts[:4] == ["Planning Statement", "1. Site", "The site is a barn of 300 [check] sq m.", "Use"])
styles = dict((t, s) for s, t in paras if t)
check("heading styles used", styles["1. Site"] == "Heading 1" and styles["Use"] == "Heading 2")
check("bullets use List Bullet", styles.get("Stone walls") == "List Bullet")
check("table read back", tables == [[["Item", "Detail"], ["Area", "240 sq m"], ["Fee", "£9 [check]"]]])
doc = Document(str(TMP / "plain.docx"))
runs = [r for p in doc.paragraphs for r in p.runs] + [r for t in doc.tables for row in t.rows for c in row.cells for p in c.paragraphs for r in p.runs]
yellow = [r.text for r in runs if r.font.highlight_color == WD_COLOR_INDEX.YELLOW]
grey = [r.text for r in runs if r.font.highlight_color == WD_COLOR_INDEX.GRAY_25]
check("every [check] is its own yellow run", yellow == ["[check]"] * 3 and all("[check]" not in r.text for r in runs if r.text not in yellow))
check("every [surveyor to decide] is its own grey run", grey == ["[surveyor to decide]"] * 2)
check("plain render is Arial", doc.styles["Normal"].font.name == "Arial")
check("table has Table Grid style", doc.tables[0].style.name == "Table Grid")

# a made-up house template: own header, a body to be cleared, a styled table
tpl = Document()
tpl.sections[0].header.paragraphs[0].text = "TEST LETTERHEAD"
tpl.sections[0].footer.paragraphs[0].text = "Test footer"
tpl.add_paragraph("Old template body text")
t = tpl.add_table(rows=1, cols=1); t.style = tpl.styles["Light Grid Accent 1"]
tpl.save(str(TMP / "tpl.docx"))
out = render.render(blocks, TMP / "tpl.docx", TMP / "templated.docx")
d2 = Document(str(TMP / "templated.docx"))
check("template render reports template", out["template"] is True)
check("template header and footer kept", d2.sections[0].header.paragraphs[0].text == "TEST LETTERHEAD"
      and d2.sections[0].footer.paragraphs[0].text == "Test footer")
check("template body cleared", all("Old template body" not in p.text for p in d2.paragraphs) and len(d2.tables) == 1)
check("tables take the template's table style", d2.tables[0].style.name == "Light Grid Accent 1")

# ---------------------------------------------------------------- reliability record
rec = record.reliability_record("C901-2", "Planning Statement", "Ann Example", {k: v for k, v in FACTS.items() if k != "today"},
                                ["Site", "Use"], ["Site: The site is a barn of 300 [check] sq m."], drafted=TODAY,
                                notes=[run.NO_TEMPLATE])
render.render(rec, None, TMP / "record.docx")
rp, rt = render.read_back(TMP / "record.docx")
alltext = "\n".join(t for _, t in rp) + "\n" + "\n".join(c for tb in rt for r in tb for c in r)
check("record names job ref, document, date and model", all(x in alltext for x in
      ("C901-2", "Planning Statement", "4 March 2027", "Claude (Sonnet) via Claude Code")))
check("record lists AI-drafted sections", "Site" in [t for _, t in rp] and "Use" in [t for _, t in rp])
check("record lists facts with sources", any(r == ["client address", "1 Nowhere Lane, Testshire", "master:Clients"] for r in rt[1]))
check("record lists the [check] items and the no-template note", "barn of 300 [check]" in alltext and "No house template" in alltext)
check("record names the job's surveyor", "Ann Example" in alltext)
blank = [t for _, t in rp if t.startswith(("Reviewed by:", "Signature:", "Date:"))]
check("review lines are blank, never filled in", len(blank) == 3 and all(t.endswith(record.BLANK) for t in blank))

# ---------------------------------------------------------------- store: versions and modes
drafts = TMP / "drafts"
s1 = store.save("C901-2", [("Planning Statement", TMP / "plain.docx"), ("Planning Statement - AI reliability record", TMP / "record.docx")],
                out_root=drafts, log=lambda s: None)
s2 = store.save("C901-2", [("Planning Statement", TMP / "plain.docx"), ("Planning Statement - AI reliability record", TMP / "record.docx")],
                out_root=drafts, log=lambda s: None)
check("dry-run saves v1 then v2, draft and record together",
      [p.name for p in s1] == ["C901-2 - Planning Statement (draft v1).docx", "C901-2 - Planning Statement - AI reliability record (draft v1).docx"]
      and [p.name for p in s2] == ["C901-2 - Planning Statement (draft v2).docx", "C901-2 - Planning Statement - AI reliability record (draft v2).docx"])
check("nothing overwritten", len(list((drafts / "C901-2").glob("*.docx"))) == 4)

class FakeSP:
    def __init__(self): self.files = {"Clients/F/Drafts for review/C901-2 - Planning Statement (draft v1).docx": b"x"}; self.up = []
    def item(self, path): return {"id": 1} if path in self.files else None
    def upload_small(self, path, data): self.files[path] = data; self.up.append(path)
    def download(self, path, dest): return None

for m in ("off", "dry-run", "live", "Draft-ish"):
    sp = FakeSP()
    try: store.save("C901-2", [("Planning Statement", TMP / "plain.docx")], mode="draft", sp=sp, job_folder="Clients/F",
                    settings={"agent_planning_mode": m}, log=lambda s: None); refused = False
    except store.Refused: refused = True
    check(f"draft mode refused when planning mode is {m!r}", refused and not sp.up)
sp = FakeSP()
up = store.save("C901-2", [("Planning Statement", TMP / "plain.docx")], mode="draft", sp=sp, job_folder="Clients/F",
                settings={"agent_planning_mode": "draft"}, log=lambda s: None)
check("draft mode uploads to Drafts for review as the next version", up == ["Clients/F/Drafts for review/C901-2 - Planning Statement (draft v2).docx"])

# ---------------------------------------------------------------- run.py end to end, stub module and stub Claude
stub = types.ModuleType("agents.stubsvc.stub_doc")
seen = {}
def draft(facts, extra, run_claude):
    seen["extra"] = extra
    reply = run_claude("Describe the site from FACTS: " + str(F.plain(facts)))
    return [B.title("Stub Statement", fixed=True), B.heading("Site", 1, fixed=True), B.para(reply),
            B.heading("Planning history", 1, fixed=True), B.para("Town and Country Planning Act 1990.", fixed=True),
            B.para("Value: " + B.DECIDE, fixed=True)]
stub.draft = draft
sys.modules["agents.stubsvc"] = types.ModuleType("agents.stubsvc")
sys.modules["agents.stubsvc.stub_doc"] = stub
cat = TMP / "catalogue.csv"
cat.write_text("doc_type,service,title,template_path,trigger,review_level\n"
               "stub_doc,stubsvc,Stub Statement,Nowhere/Stub.docx,test,surveyor\n", encoding="utf-8")
site = TMP / "site.json"; site.write_text('{"area_sqm": 240}', encoding="utf-8")
prompts = []
def fake_claude(p): prompts.append(p); return "A barn of 240 sq m for C901-2, extended in 1987 under Policy ZZ9."
quiet = []
res = run.main(["--ref", "c901-2", "--doc", "stub_doc", "--site", str(site), "--template", str(TMP / "tpl.docx")],
               run_claude=fake_claude, gather=lambda r, t: FACTS, cfg={}, catalogue_path=cat, out_root=TMP / "e2e",
               today=TODAY, log=quiet.append)
names = sorted(p.name for p in res["saved"])
check("end to end: draft and record saved in dry-run", names == ["C901-2 - Stub Statement (draft v1).docx",
                                                                 "C901-2 - Stub Statement - AI reliability record (draft v1).docx"])
check("end to end: Claude called once, with the facts", len(prompts) == 1 and "Testfold Farm" in prompts[0])
check("end to end: site.json passed as extra", seen["extra"].get("site") == {"area_sqm": 240})
body = [t for _, t in render.read_back(TMP / "e2e" / "C901-2" / names[0])[0]]
check("end to end: invented year and code flagged, known facts not",
      "A barn of 240 sq m for C901-2, extended in 1987 [check] under Policy ZZ9 [check]." in body)
check("end to end: fixed text not flagged", "Town and Country Planning Act 1990." in body)
check("end to end: [check] list printed", any("1987 [check]" in l for l in quiet) and len(res["checks"]) == 1)
check("end to end: house template used", res["template"] is True)
rec_text = " ".join(t for _, t in render.read_back(TMP / "e2e" / "C901-2" / names[1])[0])
check("end to end: record lists only the AI section", "Site" in rec_text and "Reviewed by:" in rec_text)
res2 = run.main(["--ref", "C901-2", "--doc", "stub_doc"], run_claude=fake_claude, gather=lambda r, t: FACTS, cfg={},
                catalogue_path=cat, out_root=TMP / "e2e", today=TODAY, log=quiet.append)
check("end to end: second run is v2, plain, and says no template",
      "(draft v2)" in res2["saved"][0].name and res2["template"] is False and run.NO_TEMPLATE in res2["checks"])
try:
    run.main(["--ref", "C901-2", "--doc", "stub_doc", "--draft"], run_claude=fake_claude,
             gather=lambda r, t: (_ for _ in ()).throw(AssertionError("gathered before refusing")),
             cfg={"agent_stubsvc_mode": "dry-run"}, catalogue_path=cat, out_root=TMP / "e2e", today=TODAY, log=quiet.append)
    refused = False
except store.Refused: refused = True
check("end to end: --draft refused before any work when the mode is not draft", refused)
check("catalogue has planning_statement", run.catalogue()["planning_statement"]["template_path"]
      == "Banks Chartered surveyors/Templates/REPORT TEMPLATE.docx")

# ---- job documents (invented files only)
from agents.drafting import jobdocs
names = ["00 Job card - C901-1.pdf", "C901-1 - Planning Report.docx", "C901-1 - Proposed Building - Rev A.pdf",
         "Example Farm Agricultural Needs Assessment.pdf", "Transactions deposit.pdf", "BNG METRIC.xlsx",
         "C901-1 - Planning Statement (draft v1).docx", "Heritage Statement.docx", "photo.jpg"]
picked = jobdocs.pick(names)
check("jobdocs: job card first", picked[0] == "00 Job card - C901-1.pdf")
check("jobdocs: reads drawings and assessments",
      {"C901-1 - Proposed Building - Rev A.pdf", "Example Farm Agricultural Needs Assessment.pdf", "Heritage Statement.docx"} <= set(picked))
check("jobdocs: never an existing report, draft, money file, spreadsheet or photo",
      not set(picked) & {"C901-1 - Planning Report.docx", "Transactions deposit.pdf", "BNG METRIC.xlsx",
                         "C901-1 - Planning Statement (draft v1).docx", "photo.jpg"})
from docx import Document as _D
jd = TMP / "jobdocs"; jd.mkdir(exist_ok=True)
d = _D(); d.add_paragraph("The herd is 120 suckler cows on 85.40 ha."); d.save(jd / "Example Farm Agricultural Needs Assessment.docx")
d = _D(); d.add_paragraph("Fee £999"); d.save(jd / "C901-1 - Planning Report.docx")
docs = jobdocs.read_local(jd)
check("jobdocs: reads local docx text, skips the old report",
      len(docs) == 1 and "120 suckler cows" in docs[0]["text"] and docs[0]["source"].startswith("job folder:"))
gd = B.guard_blocks([{"type": "para", "text": "The herd is 120 cows on 85.40 ha and 40 calves."}], {}, {"documents": docs})
check("guard accepts numbers from job documents, flags the rest",
      gd[0]["text"] == "The herd is 120 cows on 85.40 ha and 40 [check] calves.")

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

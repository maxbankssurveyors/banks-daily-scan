"""title_reader checks: register parsing (proprietors, joint ownership, price paid, charges, restrictions,
easements both ways, restrictive covenants, pre-emption, wayleaves, notices), title plan notes, file classification,
several titles in one job, cutoff exclusion, applicant != proprietor, and the not_found / unavailable paths.
Invented data only: no real names, addresses or title numbers. No network. Writes one invented PDF to a temp folder.
Run from the emailsync folder: python tests/test_facts_title_reader.py"""
import sys, json, tempfile, datetime as dt
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from agents.facts import title_reader as T

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

SRC = {"dataset": T.DATASET_REGISTER, "url": "file:///invented.pdf", "file": "invented.pdf", "retrieved": "2027-01-02"}

REGISTER = """The electronic official copy of the register follows this message.
Title number ZZ123456
Edition date 01.02.2020
– This official copy shows the entries on the register of title on
03 MAR 2021 at 10:00:00.
– Issued on 03 Mar 2021.
– This title is dealt with by HM Land Registry, Testshire Office.
A: Property Register
This register describes the land and estate comprised in the title.
TESTSHIRE : EXAMPLE DISTRICT
1
(01.01.1990) The Freehold land shown edged with red on the plan of the
above Title filed at the Registry and being Invented Farm, Nowhere Lane.
2
(05.06.2001) The land has the benefit of the following rights granted
by but is subject to the following rights reserved by a Transfer of the
land in this title dated 1 May 2001:-
"a right of way on foot and with vehicles over the track"
NOTE: The Retained Land is the land in title number ZZ654321.
3
(05.06.2001) The Transfer dated 1 May 2001 referred to above contains a
provision as to light or air.
1 of 2

B: Proprietorship Register
This register specifies the class of title and identifies the owner. It contains
any entries that affect the right of disposal.
Title absolute
1
(05.06.2001) PROPRIETOR: ALICE EXAMPLE and BOB SAMPLE of Invented Farm,
Nowhere Lane, Testville TE1 1ST.
2
(05.06.2001) The price stated to have been paid on 1 May 2001 was
£123,456.
3
(05.06.2001) RESTRICTION: No disposition by a sole proprietor of the
registered estate (except a trust corporation) under which capital money
arises is to be registered unless authorised by an order of the court.
C: Charges Register
This register contains any charges and other matters that affect the land.
1
A Conveyance of the land in this title dated 2 February 1950 made between
(1) Carl Seller and (2) Dora Buyer contains restrictive covenants.
NOTE: Copy filed.
2
(07.07.2005) A Deed of Grant dated 1 July 2005 made between (1) Alice
Example and (2) Imaginary Electricity Board grants rights for an
overhead electric line and a wayleave over the land.
3
(08.08.2010) A Transfer dated 1 August 2010 contains a right of
pre-emption in favour of the Transferor as therein mentioned.
4
(09.09.2015) UNILATERAL NOTICE in respect of an option agreement dated 1
September 2015 in favour of Pretend Developments Limited.
5
(10.10.2018) REGISTERED CHARGE dated 1 October 2018.
6
(10.10.2018) Proprietor: MADE UP BANK PLC (Co. Regn. No. 00000001) of
1 Fake Street, Testville TE2 2ST.
End of register
Title number ZZ123456
2 of 2
"""

PLAN = """These are the notes referred to on the following official copy
The electronic official copy of the title plan follows this message.
This official copy is issued on 3 March 2021 shows the state of this title plan on 3 March 2021 at
10:00:00. It is admissible in evidence to the same extent as the original (s.67 Land Registration Act 2002).
This title is dealt with by the HM Land Registry, Testshire Office .
"""

r = T.parse_register_text(REGISTER, SRC, applicant="Carol Tenant")
check("register parses ok", r["status"] == "ok")
check("title number", r["title_number"]["value"] == "ZZ123456")
check("register as at date", r["register_as_at"]["value"] == "03 MAR 2021 10:00:00")
check("office", r["land_registry_office"]["value"] == "Testshire Office")
check("admin area", r["administrative_area"]["value"] == "TESTSHIRE : EXAMPLE DISTRICT")
check("tenure", r["tenure"]["value"] == "Freehold")
check("class of title", r["class_of_title"]["value"] == "Title absolute")
check("two proprietors", r["proprietors"]["value"] == ["ALICE EXAMPLE", "BOB SAMPLE"])
check("address words not taken as names", all("TE1" not in n for n in r["proprietors"]["value"]))
check("joint ownership flagged", r["joint_proprietors"]["value"] is True and r["joint_proprietors"]["count"] == 2)
check("tenants in common restriction", r["tenants_in_common_restriction"]["value"] is True)
pp = r["price_paid"]["value"][0]
check("price paid and date", pp["amount"] == "£123,456" and pp["date"] == "1 May 2001" and pp["entry"] == "B2")
check("price quote carried", "price stated to have been paid" in pp["quote"])
check("every fact carries source + retrieved date",
      r["proprietors"]["source"]["retrieved"] == "2027-01-02" and pp["source"]["url"] == "file:///invented.pdf")
check("charge with lender", r["charges"]["count"] == 1 and r["charges"]["items"][0]["lender"]["names"] == ["MADE UP BANK PLC"])
check("restriction", r["restrictions"]["count"] == 1)
check("restrictive covenant", r["restrictive_covenants"]["count"] == 1 and r["restrictive_covenants"]["items"][0]["entry"] == "C1")
check("easement granted (benefit)", any(i["entry"] == "A2" for i in r["easements_granted"]["items"]))
check("easement reserved (burden)", {"A2", "C2"} <= {i["entry"] for i in r["easements_reserved"]["items"]})
check("wayleave found", [i["entry"] for i in r["wayleaves_utilities"]["items"]] == ["C2"])
check("pre-emption and option found", {"C3", "C4"} <= {i["entry"] for i in r["pre_emption_option"]["items"]})
check("notice found", [i["entry"] for i in r["notices"]["items"]] == ["C4"])
check("other provisions (light/air)", [i["entry"] for i in r["other_provisions"]["items"]] == ["A3"])
check("referenced other title", r["referenced_titles"] == ["ZZ654321"])
check("page noise removed from quotes", all("of 2" not in e["text"] and "Title number" not in e["text"] for e in r["entries"]))
check("applicant != proprietor caught", r["applicant_check"]["status"] == "mismatch"
      and any("not a registered proprietor" in w for w in r["warnings"]))
check("no overage invented", r["overage"]["status"] == "not_found" and r["overage"]["reason"])

# names: older '%' format, company numbers in names, address initialisms, caution register
check("old % AND % format", T.proprietor_names("Proprietor(s): JOHN DOE% AND %JANE DOE both of Somewhere.")
      == ["JOHN DOE", "JANE DOE"])
check("company with digits", T.proprietor_names("PROPRIETOR: AB12 EXAMPLE SPV LIMITED (Co. Regn. No. 1) of X.")
      == ["AB12 EXAMPLE SPV LIMITED"])
check("upper case words in address skipped",
      T.proprietor_names("PROPRIETOR: ANN ONE of Club XYZRFC, Lane and ROB TWO of Club XYZRFC, Lane.") == ["ANN ONE", "ROB TWO"])
check("comma separated owners", T.proprietor_names("PROPRIETOR: AA BEE, CC DEE and EE EFF of Place.")
      == ["AA BEE", "CC DEE", "EE EFF"])

# applicant matching
check("applicant exact match", T.check_applicant(["ALICE EXAMPLE"], "Mrs Alice Example")["status"] == "match")
check("applicant partial (surname)", T.check_applicant(["ALICE EXAMPLE"], "Zoe Example")["status"] == "partial")
check("applicant none", T.check_applicant(["ALICE EXAMPLE"], "Carol Tenant")["status"] == "mismatch")
check("applicant with no names read", T.check_applicant([], "Anyone")["status"] == "unavailable")

# missing price -> not_found, never invented
r2 = T.parse_register_text(REGISTER.replace("The price stated to have been paid on 1 May 2001 was\n£123,456.", "Nothing here."), SRC)
check("price not_found with reason", r2["price_paid"]["status"] == "not_found" and r2["price_paid"]["value"] is None)

# unreadable / not a register
u = T.parse_register_text("", SRC)
check("empty text -> unavailable", u["status"] == "unavailable" and "scanned" in u["reason"])
g = T.parse_register_text("\x01\x02\x03" * 100 + "abc" * 30, SRC)
check("garbled text -> unavailable", g["status"] == "unavailable" and "garbled" in g["reason"])

# caution register
CAUTION = """Title number ZZ777777
Caution register kept under Section 19 of the Land Registration Act 2002
A: Caution Property Register
Containing a description of the legal estate to which the caution relates.
TESTSHIRE : EXAMPLE DISTRICT
1
(01.01.2013) Caution against first registration of the freehold estate in land.
B: Cautioner's Register
1
(01.01.2013) CAUTIONER: PAT CLAIMANT of Nowhere.
End of caution register
"""
cr = T.parse_register_text(CAUTION, SRC)
check("caution register detected", cr["register_type"] == "caution_against_first_registration"
      and "UNREGISTERED" in cr["warnings"][0] and cr["proprietors"]["value"] == ["PAT CLAIMANT"])

# title plan notes
p = T.parse_title_plan_text(PLAN, SRC, "Official Copy (Title Plan) - ZZ123456.pdf")
check("plan title from file name", p["title_number"]["value"] == "ZZ123456")
check("plan date", p["plan_as_at"]["value"] == "3 March 2021 10:00:00")
check("plan boundary unavailable (image)", p["boundary"]["status"] == "unavailable")

# classification
check("classify register", T.classify(REGISTER, "x.pdf") == "register")
check("classify plan", T.classify(PLAN, "Official Copy (Title Plan) - ZZ123456.pdf") == "title_plan")
check("classify deed", T.classify("", "Official Copy (Transfer) 01.02.2003 - ZZ123456.pdf") == "deed")
check("classify other", T.classify("A letter", "C12 - letter.pdf") == "other")
check("job ref is not a title number", T.title_from_name("C999-3 - Site plan.pdf") is None)
check("hmlr date parse", T.parse_hmlr_date("03 MAR 2021") == dt.date(2021, 3, 3)
      and T.parse_hmlr_date("01.02.2020") == dt.date(2020, 2, 1) and T.parse_hmlr_date("nonsense") is None)

# several titles, duplicate copies, cutoff
def doc(text, name):
    return T.read_file(Path("/invented") / name, "2027-01-02", pages=[text])
second = REGISTER.replace("ZZ123456", "ZZ999999").replace("ALICE EXAMPLE and BOB SAMPLE", "DAN OTHER")
older = REGISTER.replace("03 MAR 2021", "03 MAR 2019")
later = REGISTER.replace("03 MAR 2021", "03 MAR 2026")
docs = [doc(REGISTER, "Official Copy (Register) - ZZ123456.pdf"),
        doc(older, "ZZ123456 copy.pdf"),
        doc(second, "Official Copy (Register) - ZZ999999.pdf"),
        doc(PLAN, "Official Copy (Title Plan) - ZZ123456.pdf"),
        doc("", "Official Copy (Transfer) 01.08.2010 - ZZ123456.pdf")]
rep = T.combine(docs, applicant="Alice Example", retrieved="2027-01-02")
check("several titles listed", rep["multiple_titles"] and rep["title_numbers"] == ["ZZ123456", "ZZ999999"])
t1 = rep["titles"][0]
check("latest copy used, older kept", t1["register"]["register_as_at"]["value"].startswith("03 MAR 2021")
      and len(t1["other_register_copies"]) == 1)
check("plan and deed grouped", len(t1["title_plans"]) == 1 and len(t1["deeds"]) == 1)
check("different owners across titles", rep["different_owners_across_titles"] is True)
check("referenced title not in folder", rep["referenced_titles_not_in_folder"] == ["ZZ654321"])
check("job-level applicant check", rep["applicant_check"]["status"] == "match")
rep2 = T.combine([doc(later, "Official Copy (Register) - ZZ123456.pdf")], cutoff=dt.date(2025, 1, 1))
check("copy after cutoff excluded", rep2["status"] == "not_found" and len(rep2["excluded_after_cutoff"]) == 1)
check("not_found has fallback reason", "never buy" in rep2["reason"])

# CLI end to end on an invented PDF
tmp = Path(tempfile.mkdtemp(prefix="test_title_reader_"))
from reportlab.pdfgen import canvas   # in requirements.txt, so CI can build the PDF (pymupdf is optional)
from reportlab.lib.pagesizes import A4
c = canvas.Canvas(str(tmp / "Official Copy (Register) - ZZ123456.pdf"), pagesize=A4); y = A4[1] - 30
for line in REGISTER.replace("£", "GBP ").replace("–", "-").splitlines():
    if y < 20: c.showPage(); y = A4[1] - 30
    c.setFont("Helvetica", 6); c.drawString(30, y, line); y -= 8
c.save()
out = tmp / "out.json"
rc = T.main([str(tmp), "--out", str(out)])
data = json.loads(out.read_text(encoding="utf-8"))
check("CLI exit 0 and JSON written", rc == 0 and data["status"] == "ok" and data["title_numbers"] == ["ZZ123456"])
check("CLI source url is a file URL", data["titles"][0]["register"]["source"]["url"].startswith("file:"))
rc_missing = T.main([str(tmp / "nope"), "--out", str(tmp / "o2.json")])
check("CLI missing path -> unavailable, exit 1", rc_missing == 1
      and json.loads((tmp / "o2.json").read_text(encoding="utf-8"))["status"] == "unavailable")
check("CLI bad cutoff -> exit 2", T.main([str(tmp), "--cutoff", "soon"]) == 2)

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

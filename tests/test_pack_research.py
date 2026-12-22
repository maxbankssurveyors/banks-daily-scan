"""Report pack research: answers go in with their source, never over the master's, never for "Surveyor to decide",
a pack is only researched again when its evidence changes, questions go in batches with file tools, and only the types
in RESEARCH_TYPES are researched anew. No network, no Claude."""
import json
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from register import job_copy as JC  # noqa: E402
from register import pack_research as PR  # noqa: E402

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok = ok and bool(cond)

def pack():
    return {"id": "C1-1|sales_particulars", "job_ref": "C1-1", "type": "sales_particulars", "report": "Sales particulars", "stage": "s",
            "questions": [{"id": "vendor", "group": "agent", "q": "Vendor", "answer": "Example Farms", "source": "the master spreadsheet (Clients tab)"},
                          {"id": "acres", "group": "client", "q": "How many acres?"},
                          {"id": "tenure", "group": "agent", "q": "Tenure"},
                          {"id": "price", "group": "office", "q": "Surveyor to decide: guide price"}]}


# the job copy is stubbed: a small temp folder, so nothing is downloaded and nothing under output/ is read
TMP = Path(tempfile.mkdtemp())
DOCS, built = {}, []                       # DOCS: job ref -> {file name: text}
def fake_build(job_ref, client_ref, files, src, token_fn, drive, root=None, log=print, scan=None):
    built.append((job_ref, client_ref, files))
    base = TMP / job_ref
    (base / "files").mkdir(parents=True, exist_ok=True)
    for n, t in DOCS.get(job_ref, {}).items(): (base / "files" / (n + ".txt")).write_text(t, encoding="utf-8")
    (base / "index.md").write_text(f"# Job copy for {job_ref}\n\n1 files.\n\n- file | made-up\n", encoding="utf-8")
    (base / "records").mkdir(exist_ok=True); (base / "records" / "quoted.jsonl").write_text("42 acres | Freehold | £500,000 | AG-1 | By post | dug q0 | q | x | kept | signed 20th December 2026", encoding="utf-8")     # what the made-up answers quote
    return base
JC.build = fake_build

real_ask_claude = PR.ask_claude
PR.ask_claude = lambda *a, **k: {}       # the review's default call: no test may start the real claude program

class FakeScan:
    asked = []
    def __init__(self): self.files = {}
    def found(self, jr): return {}
    def client_files(self, cref):
        FakeScan.asked.append(cref); return []
RealScan, PR.Scan = PR.Scan, FakeScan      # the real one reads the scan's outputs

calls, dirs = [], []
def fake_ask(payload, cfg, log, read_dir=None):
    calls.append(payload); dirs.append(read_dir)
    return {"answers": [{"id": "acres", "answer": "42 acres", "source": "emails/a.txt", "quote": "42 acres", "sure": True},
                        {"id": "tenure", "answer": "Freehold", "source": "files/Title.pdf.txt", "quote": "Freehold", "sure": False},
                        {"id": "price", "answer": "£500,000", "source": "emails/b.txt", "quote": "£500,000", "sure": True},
                        {"id": "vendor", "answer": "Someone else", "source": "emails/c.txt", "quote": "x", "sure": True}]}

rows = lambda wb, tab: {"Jobs": [{"Job ref": "C1-1", "Client ref": "K1"}], "Clients": [{"Client ref": "K1"}]}.get(tab, [])
ref = lambda s: s
PR.digests_for = lambda refs, wb, today, log: {r: {"ref": r, "hash": "h1", "events": []} for r in refs}

packs = {"C1-1|sales_particulars": pack()}
cur = PR.research(packs, {}, None, rows, ref, {}, log=lambda *_: None, ask=fake_ask)
check("research returns the ids whose research is current", cur == {"C1-1|sales_particulars"})
q = {x["id"]: x for x in packs["C1-1|sales_particulars"]["questions"]}
check("sure answer goes in with its source", q["acres"]["answer"] == "42 acres" and q["acres"]["source"] == "emails/a.txt")
check("unsure answer marked [check]", q["tenure"]["answer"] == "[check] Freehold")
check("never a 'Surveyor to decide' answer, and it is not even asked", "answer" not in q["price"]
      and all(x["id"] != "price" for x in calls[0]["pack"]["questions"]))
check("the master's answer stands", q["vendor"]["answer"] == "Example Farms")
check("site facts not looked up for a pack with no address", calls[0]["site"] == {})
check("the call gets the pack, the site and the index, no evidence blob, and the job copy as its folder",
      set(calls[0]) == {"pack", "site", "job_dir_index"} and calls[0]["job_dir_index"] == "index.md"
      and calls[0]["pack"]["job_ref"] == "C1-1" and dirs[0] == TMP / "C1-1")
check("the copy is built for the master's client ref with that client's files", built[0][:2] == ("C1-1", "K1") and FakeScan.asked[0] == "K1")

item = {"Task": json.dumps(packs["C1-1|sales_particulars"])}
packs2 = {"C1-1|sales_particulars": pack()}
calls.clear()
cur = PR.research(packs2, {"_report|C1-1|sales_particulars": item}, None, rows, ref, {}, log=lambda *_: None, ask=fake_ask)
check("unchanged evidence: reused research is current", cur == {"C1-1|sales_particulars"})
check("unchanged evidence: no new research, earlier answers kept", not calls
      and {x["id"]: x for x in packs2["C1-1|sales_particulars"]["questions"]}["acres"]["answer"] == "42 acres")

PR.digests_for = lambda refs, wb, today, log: {r: {"ref": r, "hash": "h2", "events": []} for r in refs}
packs3 = {"C1-1|sales_particulars": pack()}
PR.research(packs3, {"_report|C1-1|sales_particulars": item}, None, rows, ref, {}, log=lambda *_: None, ask=fake_ask)
check("new evidence: researched again", len(calls) == 1)
sent = {x["id"]: x for x in calls[0]["pack"]["questions"]}
check("new evidence: earlier research answers are not sent (they would be skipped as answered, then lost)",
      "answer" not in sent.get("acres", {}) and "answer" not in sent["tenure"] and sent["vendor"]["answer"] == "Example Farms")
q3 = {x["id"]: x for x in packs3["C1-1|sales_particulars"]["questions"]}
check("new evidence: the answers come back from the new research", q3["acres"]["answer"] == "42 acres"
      and q3["tenure"]["answer"] == "[check] Freehold")

PR.digests_for = lambda refs, wb, today, log: {}
packs4 = {"C1-1|sales_particulars": pack()}
calls.clear()
cur = PR.research(packs4, {"_report|C1-1|sales_particulars": item}, None, rows, ref, {}, log=lambda *_: None, ask=fake_ask)
check("no evidence on this machine: earlier research is not current", cur == set())
check("no evidence on this machine: earlier answers reused, nothing asked", not calls
      and {x["id"]: x for x in packs4["C1-1|sales_particulars"]["questions"]}["acres"]["answer"] == "42 acres")

PR.digests_for = lambda refs, wb, today, log: {r: {"ref": r, "hash": "h3"} for r in refs}
many = {f"C{i}-1|sales_particulars": dict(pack(), id=f"C{i}-1|sales_particulars", job_ref=f"C{i}-1") for i in range(10)}
calls.clear()
PR.research(many, {}, None, lambda wb, tab: [], ref, {}, log=lambda *_: None, ask=fake_ask, cap=3)
check("at most `cap` packs researched a run", len(calls) == 3)

# new packs (who / get): only questions with a source besides the master are sent; what was tried is recorded
PR.digests_for = lambda refs, wb, today, log: {r: {"ref": r, "hash": "h4", "events": [{"x": 1}]} for r in refs}
check("every report type is researched by default", PR.research_types({}) is None)
PR.RESEARCH_TYPES = "all"                  # the made-up "demo" type is researched too
DOCS["C2-1"] = {"Agreement.pdf": "Agreement AG-1"}
site_args = []
def fake_site(p, client, cache, log, ev=None, texts=()):
    site_args.append((ev, list(texts)))
    return {"located": {"lat": 1}, "facts": [], "failed": [
        {"topic": "Flood risk (rivers and sea)", "reason": "service down"}, {"topic": "Coal mining risk", "reason": "unavailable"}]}
RealSiteFor, PR.site_for = PR.site_for, fake_site
def new_pack(jr="C2-1"):
    return {"id": f"{jr}|demo", "job_ref": jr, "type": "demo", "report": "Demo", "stage": "s", "questions": [
        {"id": "name", "q": "Client name", "who": "office", "get": [{"from": "master", "key": "client.name"}]},
        {"id": "agr", "q": "Agreement number", "who": "office", "get": [{"from": "documents", "words": "agreement|notice"}]},
        {"id": "flood", "q": "Flood zone", "who": "office", "get": [{"from": "public", "topic": "flood"}]},
        {"id": "keys", "q": "Who holds the keys?", "who": "client", "get": []},
        {"id": "fee", "q": "Fee for the work", "who": "surveyor", "judgement": True}]}
rows2 = lambda wb, tab: {"Jobs": [{"Job ref": "C2-1", "Client ref": "K2"}], "Clients": [{"Client ref": "K2", "Postcode": "AB1 2CD", "Company": "Example Farms Ltd"}]}.get(tab, [])
calls.clear()
np = {"C2-1|demo": new_pack()}
cur = PR.research(np, {}, None, rows2, ref, {}, log=lambda *_: None, ask=lambda payload, cfg, log, read_dir=None: calls.append(payload) or {"answers": [
    {"id": "keys", "answer": "The neighbour", "quote": "x", "sure": True},
    {"id": "agr", "answer": "AG-1", "source": "files/Agreement.pdf.txt", "quote": "AG-1", "sure": True},
    {"id": "flood", "answer": "Zone 1", "source": "site", "sure": True}]})
sent = [x["id"] for x in calls[0]["pack"]["questions"]]
check("only questions with a non-master source are sent", sent == ["agr", "flood"])
tr = np["C2-1|demo"]["research"]["tried"]
check("tried: evidence, documents read, public located and failures by reader name",
      tr["evidence"] is True and tr["documents"] == ["Agreement.pdf"] and tr["public"]["located"] is True
      and tr["public"]["failed"] == {"flood": "service down", "coal": "unavailable"})
check("the job copy's documents are read for locating the site", site_args[-1][1] == ["Agreement AG-1"])
qq = {q["id"]: q for q in np["C2-1|demo"]["questions"]}
check("research never fills a question only a person answers", "answer" not in qq["keys"] and qq["agr"]["answer"] == "AG-1")
check("an answer is sure only with a quote", qq["flood"]["answer"] == "[check] Zone 1")
check("new pack researched is current", cur == {"C2-1|demo"})

calls.clear()
only_people = {"C3-1|demo": dict(new_pack("C3-1"), questions=[q for q in new_pack()["questions"] if q["id"] in ("name", "keys", "fee")])}
cur = PR.research(only_people, {}, None, rows2, ref, {}, log=lambda *_: None, ask=fake_ask)
check("a pack with nothing for the agent to try is not sent to Claude", not calls and cur == set())

check("public_tried: no postcode or address gives the plain reason for every topic",
      set(PR.public_tried({}, False)["failed"].values()) == {"no site postcode or address on the master"})
check("public_tried: site not located fails every topic",
      PR.public_tried({"located": None, "failed": [{"topic": "Site location", "reason": "not located: bad postcode"}]}, True)["failed"]["flood"]
      .startswith("site not found in public records"))

# Scan.key_docs: the pack's own document words widen the pick
from collections import defaultdict  # noqa: E402
sc = RealScan.__new__(RealScan)                    # no scan outputs read: the file list is set here
sc.files = defaultdict(list, {"C4-1": [{"name": "Section 8 notice.pdf", "id": "n1", "modified": "2026-11-01"},
                                       {"name": "Tenancy agreement.pdf", "id": "t1", "modified": "2026-10-01"},
                                       {"name": "Photo.jpg", "id": "p1"}]})
plain = [f["name"] for f in sc.key_docs("C4-1", "fetf_claim_pack")]
wide = [f["name"] for f in sc.key_docs("C4-1", "fetf_claim_pack", extra=PR.doc_words({"questions": [
    {"id": "n", "q": "Notice date", "who": "office", "get": [{"from": "documents", "words": "notice"}]}]}))]
check("documents words 'notice' pick 'Section 8 notice.pdf' though DOC_WORDS for the type lacks it",
      "Section 8 notice.pdf" not in plain and "Section 8 notice.pdf" in wide and "Tenancy agreement.pdf" in wide)
sc.files["C5-1"] = [{"name": f"Notice {i}.pdf", "id": str(i), "modified": f"2026-11-{i + 10:02d}"} for i in range(10)]
check("up to 8 documents when the pack names its own words", len(sc.key_docs("C5-1", "fetf_claim_pack", extra=["notice"])) == 8)

# new sources: firm answers, site visit notes, earlier jobs, GOV.UK scheme pages
import types  # noqa: E402
fake_ps = types.ModuleType("register.pack_sources")
fake_ps.firm_answers = lambda kit: {"route": {"answer": "By email", "source": "Firm standard: playbook"}, "fee2": {"answer": "£500"}}
fake_ps.past_jobs = lambda cref, ref_, jobs_, existing, this_type=None: [{"ref": "C2-0", "answers": {"SBI": "123"}}] if cref == "K2" else []
fake_ps.past_jobs_text = lambda lst: "Earlier job C2-0: SBI 123"
sys.modules["register.pack_sources"] = fake_ps
import register  # noqa: E402
register.pack_sources = fake_ps
fake_sp = types.ModuleType("agents.facts.scheme_pages")
fake_sp.scheme_text = lambda kit: {"pages": [{"title": "SFI rules", "url": "u", "text": "rates"}], "failed": []}
fake_sp.companies = lambda name: {"facts": [], "failed": [{"topic": "companies", "reason": "no Companies House key set"}]}
sys.modules["agents.facts.scheme_pages"] = fake_sp
def src_pack(jr="C2-1"):
    p = new_pack(jr)
    p["questions"] += [
        {"id": "route", "q": "How is it sent?", "who": "office", "get": [{"from": "firm"}]},
        {"id": "fee2", "q": "Fee", "who": "surveyor", "judgement": True, "get": [{"from": "firm"}]},
        {"id": "sbi", "q": "SBI", "who": "client", "get": [{"from": "past_jobs"}]},
        {"id": "seen", "q": "Buildings on site", "who": "surveyor", "get": [{"from": "visit_notes"}]},
        {"id": "rate", "q": "Payment rate", "who": "office", "get": [{"from": "public", "topic": "schemes"}]},
        {"id": "co", "q": "Company number", "who": "client", "get": [{"from": "public", "topic": "companies"}]},
        {"id": "form", "q": "Herd size", "who": "client", "get": [{"from": "client_form"}]}]
    return p
calls.clear()
sp_ = {"C2-1|demo": src_pack()}
item_notes = {"_report|C2-1|demo": {"Notes": json.dumps({"visit_notes": "Two steel portal sheds, 1990s."})}}
cur = PR.research(sp_, item_notes, None, rows2, ref, {}, log=lambda *_: None,
                  ask=lambda payload, cfg, log, read_dir=None: calls.append(payload) or {"answers": [{"id": "route", "answer": "By post", "quote": "By post", "sure": True}]})
qq = {q["id"]: q for q in sp_["C2-1|demo"]["questions"]}
notes = TMP / "C2-1" / "notes"
read = lambda n: (notes / n).read_text(encoding="utf-8") if (notes / n).exists() else ""
check("firm answer filled with its source", qq["route"]["answer"] == "By email" and qq["route"]["source"].startswith("Firm standard"))
check("firm answer never fills a judgement question", "answer" not in qq["fee2"])
check("firm and client_form questions are not sent to Claude",
      [x["id"] for x in calls[0]["pack"]["questions"]] == ["agr", "flood", "sbi", "seen", "rate", "co"])
check("site visit notes reach research", read("visit_notes.txt") == "Two steel portal sheds, 1990s.")
check("earlier jobs reach research", read("earlier_jobs.txt") == "Earlier job C2-0: SBI 123")
check("GOV.UK scheme pages reach research", json.loads(read("scheme_pages.json") or "[{}]")[0].get("title") == "SFI rules")
tr = sp_["C2-1|demo"]["research"]["tried"]
check("tried records visit notes, earlier jobs, schemes read and companies failed",
      tr["visit_notes"] is True and tr["past_jobs"] == 1 and "schemes" in tr["public"]["read"]
      and tr["public"]["failed"]["companies"] == "no Companies House key set")
check("visit notes change the fingerprint",
      PR.fingerprint(src_pack(), {"hash": "h"}, "a") != PR.fingerprint(src_pack(), {"hash": "h"}, "b"))
check("a pack whose only public topic is schemes does not look up the site", not PR.needs_site(
    {"type": "sfi_advice_letter", "questions": [{"id": "x", "get": [{"from": "public", "topic": "schemes"}]}]}))

# the site is found from the job's documents, not the client's home
home = {"Postcode": "PR1 1AA"}
docs_ev = {"documents": [{"text": "Site location plan. Land at Example Springs, Exampleton TR1 1AA. Applicant: 1 Example Cottages PR1 1AA"}]}
check("site postcode from the documents beats the client's home", PR.site_postcode({"job": "Example Springs"}, home, docs_ev) == ("TR1 1AA", "the job's documents and emails"))
check("no other postcode: the client's address is used and says so", PR.site_postcode({"job": "x"}, home, {"documents": [{"text": "Dear Sir, PR1 1AA"}]}) == ("PR1 1AA", "the client's address on the master"))
check("a postcode in the job's name wins", PR.site_postcode({"job": "Barn at LA2 9PA"}, home, docs_ev)[0] == "LA2 9PA")
check("a postcode mentioned once in passing is not enough", PR.site_postcode({"job": "x"}, home, {"events": [{"t": "copy to the agent, BB7 1AA"}]})[0] == "PR1 1AA")
check("research note is for staff, kept apart from the hint", (lambda pk: PR.apply(pk, {"answers": [{"id": "tenure", "answer": "Freehold", "sure": True, "note": "master differs"}]})["questions"][2].get("note") == "master differs" and "master differs" not in str(pk["questions"][2].get("hint")))(pack()))
check("an answer with a non-string id is ignored, not a crash", PR.apply(pack(), {"answers": [{"id": ["x"], "answer": "y"}]}) is not None)

check("letterhead and RPA postcodes are not the site", PR.site_postcode({"job": "x"}, home, {"documents": [
    {"text": "Rural Payments Agency, PO Box 352, Worksop S80 9FG. Dear client, 1 Example Cottages PR1 1AA"},
    {"text": "Banks Chartered Surveyors, 1 High Street BB7 2EU. Our ref C1-1."}]})[0] == "PR1 1AA")

check("a consultant's title block after a map legend is not the site", PR.site_postcode({"job": "x"}, {"Postcode": "WN1 1AA"}, {"documents": [
    {"name": "RP4 plan.pdf", "text": "Key: Site Access Route  A Person Example AgriConsulting Ltd Field Farm Exampleton SY1 1AA"}]*3})[0] == "WN1 1AA")

check("RESEARCH_CAP sets the research cap", PR.research_cap({"RESEARCH_CAP": "5"}) == 5)
check("no RESEARCH_CAP gives the cap 12", PR.research_cap({}) == 12 and PR.research_cap(None) == 12)
# the site is located from the whole job's text (grid ref, RPA parcel) before the postcode
import agents.facts.site_facts as SFmod  # noqa: E402
from agents.facts.locate_site import bng_to_wgs84  # noqa: E402
import agents.facts.locate_site as LSmod  # noqa: E402
def fake_centroid(en):
    def f(postcode, http=None):
        lat, lon = bng_to_wgs84(*en)
        return LSmod._cand("postcode_centroid", lat, lon, en[0], en[1], 100, "low", None, {"dataset": "test"}), None
    return f
LSmod.postcode_centroid = fake_centroid((360050, 460050))     # no network in tests
sf_calls = []
SFmod.site_facts = lambda **k: (sf_calls.append(k), {"located": {"lat": k.get("lat")}, "facts": [], "failed": []})[1]
site_pack = {"id": "C9-1|x", "job_ref": "C9-1", "type": "demo", "job": "x", "questions": [{"id": "f", "get": [{"from": "public", "topic": "flood"}]}]}
def site_call(client, texts, ev=None):
    sf_calls.clear()
    out = RealSiteFor(site_pack, client, {}, lambda m: None, ev or {}, texts=texts)
    return out, (sf_calls[0] if sf_calls else {})
out, kw = site_call({}, ["Field SD60600505 north of the farm"])
want = bng_to_wgs84(360050, 460050)
check("RPA parcel in the text, no postcode: site_facts gets that point",
      abs(kw.get("lat", 0) - want[0]) < 0.01 and abs(kw.get("lon", 0) - want[1]) < 0.01 and "postcode" not in kw)
check("the point and its source are recorded", out["looked_up"]["point_from"] == "rpa_parcel" and out["looked_up"]["point_source"]
      and PR.public_tried(out, True)["point"] == out["looked_up"]["point"])
out, kw = site_call({"Postcode": "ZZ9 9ZZ"}, ["Desk study. Site at SD 60000 60000. Applicant ZZ9 9ZZ"], {"documents": [{"text": "ZZ9 9ZZ"}]})
want = bng_to_wgs84(360000, 460000)
check("a grid ref in a document beats the postcode",
      abs(kw.get("lat", 0) - want[0]) < 0.01 and abs(kw.get("lon", 0) - want[1]) < 0.01 and out["looked_up"]["point_from"].startswith("document"))
out, kw = site_call({"Postcode": "ZZ9 9ZZ"}, [])
check("no texts: postcode lookup as before", kw.get("postcode") == "ZZ9 9ZZ" and "lat" not in kw and "point" not in out["looked_up"])
two = ["Old desk study: site at SD 60000 60000.", "Other farm's plan: SD 90000 30000 and nothing else"]
out, kw = site_call({"Postcode": "ZZ9 9ZZ"}, two, {"documents": [{"text": "ZZ9 9ZZ"}]})
want = bng_to_wgs84(360000, 460000)
check("two far-apart grid refs: the one nearest the postcode is used",
      abs(kw.get("lat", 0) - want[0]) < 0.01 and abs(kw.get("lon", 0) - want[1]) < 0.01)

PR.site_for = lambda p, client, cache, log, ev=None, texts=(): site_args.append((ev, list(texts))) or {}

# ---------------------------------------------------------------- batches of 12
def big_pack(n=30, jr="C6-1", ty="demo"):
    return {"id": f"{jr}|{ty}", "job_ref": jr, "type": ty, "report": "Demo", "stage": "s",
            "questions": [{"id": f"q{i}", "q": f"Question {i}", "who": "office", "get": [{"from": "evidence"}]} for i in range(n)]}
def answer_all(payload, word="new"):
    return {"answers": [{"id": q["id"], "answer": f"{word} {q['id']}", "source": "emails/a.txt", "quote": "q", "sure": True}
                        for q in payload["pack"]["questions"]]}
rows6 = lambda wb, tab: {"Jobs": [{"Job ref": "C6-1", "Client ref": "K6"}], "Clients": [{"Client ref": "K6"}]}.get(tab, [])
def run(packs, existing=None, ask=None, cfg=None, review=lambda payload: {}, rows_=rows6):
    return PR.research(packs, existing or {}, None, rows_, ref, cfg or {}, log=lambda *_: None,
                       ask=ask or (lambda payload, cfg, log, read_dir=None: answer_all(payload)), ask_review=review)
def as_item(p): return {f"_report|{p['id']}": {"Task": json.dumps(p)}}

sizes = []
def count_ask(payload, cfg, log, read_dir=None):
    sizes.append(len(payload["pack"]["questions"])); return answer_all(payload)
bp = {"C6-1|demo": big_pack()}
run(bp, ask=count_ask)
check("30 questions give 3 calls of at most 12", sorted(sizes) == [6, 12, 12])
check("every batch's answers are merged", all(q.get("answer") == f"new {q['id']}" for q in bp["C6-1|demo"]["questions"]))
check("a group stays in one batch where it fits", [len(b) for b in PR.batches(
    [{"id": i, "group": "agent"} for i in range(8)] + [{"id": i, "group": "client"} for i in range(8)])] == [8, 8])

# a failed batch keeps its earlier answers and the other batches' new ones
first = {"C6-1|demo": big_pack()}
run(first, ask=lambda payload, cfg, log, read_dir=None: answer_all(payload, "old"),
    review=lambda payload: {"unanswerable": [{"id": "q29", "reason": "not_yet"}]})
stored = json.loads(json.dumps(first["C6-1|demo"]))
PR.digests_for = lambda refs, wb, today, log: {r: {"ref": r, "hash": "h5"} for r in refs}
def fail_second(payload, cfg, log, read_dir=None):
    return None if any(q["id"] == "q12" for q in payload["pack"]["questions"]) else answer_all(payload)
def check_failed(name, stored_):
    got = {"C6-1|demo": big_pack()}
    cur = run(got, as_item(stored_), ask=fail_second)
    a = {q["id"]: q.get("answer") for q in got["C6-1|demo"]["questions"]}
    check(f"{name}: failed batch keeps its old answers, the others are new", cur == {"C6-1|demo"}
          and all(a[f"q{i}"] == f"old q{i}" for i in range(12, 24)) and a["q0"] == "new q0" and a["q24"] == "new q24")
    check(f"{name}: the pack is researched again next run", got["C6-1|demo"]["research"]["fp"].endswith("-retry"))
check_failed("full copy", stored)
check_failed("trimmed copy", dict(stored, research=dict(stored["research"], answers=[])))

# an earlier research answer never stops the reviewer digging the question again, and reasons are collected
seen_review = []
def digging(payload):
    seen_review.append(payload)
    return {"dug": [{"id": "q0", "answer": "dug q0", "source": "files/x.txt", "quote": "dug q0", "sure": True}],
            "unanswerable": [{"id": "q1", "reason": "site_visit"}, {"id": "q2", "reason": "not_yet"}, {"id": "q3", "reason": "odd"}]}
redo = {"C6-1|demo": big_pack(4)}
run(redo, as_item(stored), ask=lambda payload, cfg, log, read_dir=None: {"answers": []}, review=digging)
rq = {q["id"]: q for q in redo["C6-1|demo"]["questions"]}
check("a question with an earlier research answer can still be dug", rq["q0"].get("answer") == "dug q0")
check("the reviewer's reasons are kept in the research", redo["C6-1|demo"]["research"]["reasons"]
      == {"q1": "site_visit", "q2": "not_yet", "q3": "not_found"})
later = {"C6-1|demo": big_pack(4)}
calls.clear()
run(later, as_item(redo["C6-1|demo"]), ask=fake_ask)
check("reasons survive reuse on a later night", not calls and later["C6-1|demo"]["research"]["reasons"]["q2"] == "not_yet")
trimmed = dict(redo["C6-1|demo"], research=dict(redo["C6-1|demo"]["research"], answers=[]))
off = {"C6-1|demo": big_pack(4)}
un = {"C6-1|demo": big_pack(2)}
run(un, review=lambda payload: None)
check("the reviewer gave nothing: every answer is for staff to check", [q["answer"][:7] for q in un["C6-1|demo"]["questions"]] == ["[check]"] * 2)
fq = {"C6-1|demo": big_pack(1)}
run(fq, ask=lambda payload, cfg, log, read_dir=None: {"answers": [{"id": "q0", "answer": "Barn", "quote": "words not in any file", "sure": True}]})
check("a quote that is not in the files is never sure", fq["C6-1|demo"]["questions"][0]["answer"] == "[check] Barn")
seen_review.clear()
run(off, cfg={"RESEARCH_REVIEW": "off"}, review=digging)
check("review off: no review call", not seen_review and off["C6-1|demo"]["research"]["reasons"] == {})

# ---------------------------------------------------------------- the review's verdicts
base = [{"id": i, "answer": i, "source": "files/a.txt", "quote": i, "sure": True} for i in ("right", "partly", "wrong", "bad", "other")]
qs_ = [{"id": i, "q": i, "group": "agent"} for i in ("right", "partly", "wrong", "bad", "other")]
out = {a["id"]: a for a in PR.apply_review(qs_, base, {"review": [
    {"id": "right", "verdict": "right"}, {"id": "partly", "verdict": "partly", "corrected": "fixed", "quote": "fixed"},
    {"id": "wrong", "verdict": "wrong", "corrected": "true one"}, {"id": "bad", "verdict": "unsupported"},
    {"id": "other", "verdict": "right"}]}, "C6-1")}
check("review verdicts: right kept, partly and wrong corrected as [check], unsupported dropped",
      out["right"]["sure"] is True and out["partly"]["answer"] == "fixed" and out["partly"]["sure"] is False
      and out["wrong"]["answer"] == "true one" and out["wrong"]["sure"] is False and "bad" not in out)
check("an answer quoted from another client's job file is dropped", PR.apply_review(
    qs_, [dict(base[0], source="files/C9-1 letter.txt")], {}, "C6-1") == [])

# ---------------------------------------------------------------- today's date is never an answer
import datetime as dt  # noqa: E402
day = dt.date(2026, 12, 20)
def applied(answer, quote="", today=day, at=None):
    res = {"answers": [{"id": "tenure", "answer": answer, "quote": quote, "sure": True}]}
    if at: res["at"] = at
    return PR.apply(pack(), res, today)["questions"][2].get("answer")
check("today's date (ISO or long) is dropped by apply", applied("2026-12-20") is None and applied("20 December 2026.") is None)
check("today's date stays when the quote shows it, ordinals too", applied("20 December 2026", "signed 20th December 2026") == "20 December 2026")
check("reused research is judged by the day it was done", applied("20 December 2026", today=None, at="2026-12-20T06:00:00+00:00") is None)
now = dt.date.today()
dp = {"C6-1|demo": big_pack(2)}
run(dp, ask=lambda payload, cfg, log, read_dir=None: {"answers": [{"id": "q0", "answer": now.isoformat(), "quote": "no date", "sure": True},
                                                               {"id": "q1", "answer": "kept", "quote": "kept", "sure": True}]})
check("today's date is not even stored in the research", [a["id"] for a in dp["C6-1|demo"]["research"]["answers"]] == ["q1"])

# ---------------------------------------------------------------- the master spreadsheet, and nothing from monday.com
PR.digests_for = lambda refs, wb, today, log: {r: {"ref": r, "hash": "h6", "events": [
    {"id": "M1", "kind": "M", "text": "from monday"}, {"id": "E1", "kind": "E", "text": "an email"}]} for r in refs}
mrows = lambda wb, tab: {
    "Jobs": [{"Job ref": "C6-1", "Client ref": "K6", "Instruction name": "Example barn", "Fee / value £": 500, "Fee basis": "fixed",
              "Stage (monday)": "old", "Monday link": "u", "Invoiced £ (inc VAT)": 600, "Deadline": "", "Notes": None}],
    "Clients": [{"Client ref": "K6", "Company": "Example Farms Ltd", "SBI number(s)": "123456789", "Monday name": "x",
                 "Total invoiced £": 900, "Email": ""}]}.get(tab, [])
index = []
def peek(payload, cfg, log, read_dir=None):
    index.append((read_dir / "index.md").read_text(encoding="utf-8")); return answer_all(payload)
mp = {"C6-1|demo": big_pack(2)}
site_args.clear()
mp["C6-1|demo"]["questions"].append({"id": "f", "q": "Flood", "who": "office", "get": [{"from": "public", "topic": "flood"}]})
run(mp, ask=peek, rows_=mrows)
master = json.loads((TMP / "C6-1" / "notes" / "master.json").read_text(encoding="utf-8"))
check("master.json: the client's and job's non-empty cells, no money or monday columns", master == {
    "client": {"Client ref": "K6", "Company": "Example Farms Ltd", "SBI number(s)": "123456789"},
    "job": {"Job ref": "C6-1", "Client ref": "K6", "Instruction name": "Example barn"}})
check("index.md lists notes/master.json first", index and index[0].index("notes/master.json") < index[0].index("- file |")
      and index[0].startswith("# Job copy for C6-1") and index[0].count("notes/master.json") == 1)
check("monday.com events are not used to locate the site", [e["id"] for e in site_args[-1][0]["events"]] == ["E1"])

# ---------------------------------------------------------------- what staff can see goes first; "not needed" is left out
three = {f"C6-1|{n}": dict(big_pack(2, ty=n), due=d) for n, d in (("hidden", "2026-01-01"), ("shown", None), ("gone", "2026-01-01"))}
ex3 = as_item(three["C6-1|hidden"]) | as_item(three["C6-1|shown"]) | as_item(three["C6-1|gone"])
ex3["_report|C6-1|hidden"]["BoardDate"] = "_planning"; ex3["_report|C6-1|shown"]["BoardDate"] = "_reports"
ex3["_report|C6-1|gone"].update(BoardDate="_reports", Notes='{"dismissed": {"by": "Ann"}}')
go = lambda cap: PR.research({k: json.loads(json.dumps(v)) for k, v in three.items()}, ex3, None, rows6, ref, {}, log=lambda *_: None, cap=cap,
                             ask=lambda payload, cfg, log, read_dir=None: answer_all(payload), ask_review=lambda payload: {})
check("a report on the page is researched before one that is not, whatever its due date", go(1) == {"C6-1|shown"})
check("a report staff marked not needed is not researched", go(9) == {"C6-1|shown", "C6-1|hidden"})

# ---------------------------------------------------------------- only the RESEARCH_TYPES are researched anew
PR.RESEARCH_TYPES = "sfi_advice_letter,sales_particulars"
check("RESEARCH_TYPES: default, a comma list, and all", PR.research_types({}) == {"sfi_advice_letter", "sales_particulars"}
      and PR.research_types({"RESEARCH_TYPES": "demo, class_q"}) == {"demo", "class_q"}
      and PR.research_types({"RESEARCH_TYPES": "all"}) is None)
asked_refs = []
PR.digests_for = lambda refs, wb, today, log: asked_refs.extend(refs) or {r: {"ref": r, "hash": "h7"} for r in refs}
calls.clear()
kept_ = {"C6-1|demo": big_pack()}
cur = run(kept_, as_item(stored), ask=fake_ask)
check("a type not in RESEARCH_TYPES is not sent, keeps its answers and counts as current", not calls and cur == {"C6-1|demo"}
      and kept_["C6-1|demo"]["questions"][0]["answer"] == "old q0" and kept_["C6-1|demo"]["research"]["fp"] == stored["research"]["fp"]
      and not asked_refs)
kept_ = {"C6-1|demo": big_pack()}
cur = run(kept_, as_item(dict(stored, research=dict(stored["research"], answers=[]))), ask=fake_ask)
check("... also from a trimmed copy", cur == {"C6-1|demo"} and kept_["C6-1|demo"]["questions"][0]["answer"] == "old q0")
cur = run({"C6-1|demo": big_pack()}, ask=fake_ask)
check("a type not in RESEARCH_TYPES with no earlier research is left alone, not current", not calls and cur == set())
run({"C6-1|demo": big_pack(2)}, cfg={"RESEARCH_TYPES": "demo"}, ask=fake_ask)
check("RESEARCH_TYPES setting adds a type", len(calls) == 1)
calls.clear()
run({"C6-1|demo": big_pack(2)}, cfg={"RESEARCH_TYPES": "all"}, ask=fake_ask)
check("RESEARCH_TYPES all researches every type", len(calls) == 1)

# ---------------------------------------------------------------- the claude command line
argv = []
fake_ai = types.ModuleType("ai_step"); fake_ai.find_claude = lambda cfg: "claude"
sys.modules["ai_step"] = fake_ai
real_run = PR.subprocess.run
PR.subprocess.run = lambda args, **kw: argv.append(args) or types.SimpleNamespace(stdout=json.dumps({"result": '{"answers": []}'}))
try:
    real_ask_claude({}, {}, lambda *_: None, read_dir=TMP)
    real_ask_claude({}, {}, lambda *_: None, read_dir=TMP, web=True)
finally:
    PR.subprocess.run = real_run
val = lambda a, flag: a[a.index(flag) + 1]
check("with a folder: Read, Glob and Grep, no web", val(argv[0], "--tools") == "Read,Glob,Grep"
      and val(argv[0], "--allowedTools") == "Read,Glob,Grep" and "WebFetch" not in " ".join(argv[0]))
allowed = val(argv[1], "--allowedTools").split(",")
check("web=True adds WebFetch, allowed only on the listed domains", val(argv[1], "--tools") == "Read,Glob,Grep,WebFetch"
      and allowed == ["Read", "Glob", "Grep"] + [f"WebFetch(domain:{d})" for d in PR.WEB_DOMAINS])

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

"""Report pack research: answers go in with their source, never over the master's, never for "Surveyor to decide",
and a pack is only researched again when its evidence changes. No network, no Claude."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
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

calls = []
def fake_ask(payload, cfg, log):
    calls.append(payload)
    return {"answers": [{"id": "acres", "answer": "42 acres", "source": "Email from the client, 3 Dec 2026 (E4)", "sure": True},
                        {"id": "tenure", "answer": "Freehold", "source": "Title register (F2)", "sure": False},
                        {"id": "price", "answer": "£500,000", "source": "E5", "sure": True},
                        {"id": "vendor", "answer": "Someone else", "source": "E1", "sure": True}]}

rows = lambda wb, tab: {"Jobs": [{"Job ref": "C1-1", "Client ref": "K1"}], "Clients": [{"Client ref": "K1"}]}.get(tab, [])
ref = lambda s: s
PR.digests_for = lambda refs, wb, today, log: {r: {"ref": r, "hash": "h1", "events": []} for r in refs}

packs = {"C1-1|sales_particulars": pack()}
cur = PR.research(packs, {}, None, rows, ref, {}, log=lambda *_: None, ask=fake_ask)
check("research returns the ids whose research is current", cur == {"C1-1|sales_particulars"})
q = {x["id"]: x for x in packs["C1-1|sales_particulars"]["questions"]}
check("sure answer goes in with its source", q["acres"]["answer"] == "42 acres" and "E4" in q["acres"]["source"])
check("unsure answer marked [check]", q["tenure"]["answer"] == "[check] Freehold")
check("never a 'Surveyor to decide' answer, and it is not even asked", "answer" not in q["price"]
      and all(x["id"] != "price" for x in calls[0]["pack"]["questions"]))
check("the master's answer stands", q["vendor"]["answer"] == "Example Farms")
check("site facts not looked up for a pack with no address", calls[0]["site"] == {})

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
docs_seen = []
class FakeScan:
    def __init__(self): pass
    def found(self, jr): return {}
    def key_docs(self, jr, ty, n=6, extra=()):
        docs_seen.append(list(extra)); return [{"name": "Agreement.pdf", "id": "1"}]
RealScan, PR.Scan = PR.Scan, FakeScan
PR.read_docs = lambda files, token_fn, drive, log, **k: [{"name": f["name"], "modified": "", "text": "t"} for f in files]
PR.site_for = lambda p, client, cache, log, ev=None: {"located": {"lat": 1}, "facts": [], "failed": [
    {"topic": "Flood risk (rivers and sea)", "reason": "service down"}, {"topic": "Coal mining risk", "reason": "unavailable"}]}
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
cur = PR.research(np, {}, None, rows2, ref, {}, log=lambda *_: None, ask=lambda payload, cfg, log: calls.append(payload) or {"answers": [
    {"id": "keys", "answer": "The neighbour", "sure": True}, {"id": "agr", "answer": "AG-1", "source": "Agreement.pdf", "sure": True}]})
sent = [x["id"] for x in calls[0]["pack"]["questions"]]
check("only questions with a non-master source are sent", sent == ["agr", "flood"])
tr = np["C2-1|demo"]["research"]["tried"]
check("tried: evidence, documents read, public located and failures by reader name",
      tr["evidence"] is True and tr["documents"] == ["Agreement.pdf"] and tr["public"]["located"] is True
      and tr["public"]["failed"] == {"flood": "service down", "coal": "unavailable"})
check("documents words from the questions reach the document pick", docs_seen and docs_seen[-1] == ["agreement|notice"])
qq = {q["id"]: q for q in np["C2-1|demo"]["questions"]}
check("research never fills a question only a person answers", "answer" not in qq["keys"] and qq["agr"]["answer"] == "AG-1")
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
cur = PR.research(sp_, item_notes, None, rows2, ref, {}, log=lambda *_: None, ask=lambda payload, cfg, log: calls.append(payload) or {"answers": [
    {"id": "route", "answer": "By post", "sure": True}]})
qq = {q["id"]: q for q in sp_["C2-1|demo"]["questions"]}
ev = calls[0]["evidence"]
check("firm answer filled with its source", qq["route"]["answer"] == "By email" and qq["route"]["source"].startswith("Firm standard"))
check("firm answer never fills a judgement question", "answer" not in qq["fee2"])
check("firm and client_form questions are not sent to Claude",
      [x["id"] for x in calls[0]["pack"]["questions"]] == ["agr", "flood", "sbi", "seen", "rate", "co"])
check("site visit notes reach research", ev.get("visit_notes") == "Two steel portal sheds, 1990s.")
check("earlier jobs reach research", ev.get("earlier_jobs") == "Earlier job C2-0: SBI 123")
check("GOV.UK scheme pages reach research", ev.get("scheme_pages", [{}])[0].get("title") == "SFI rules")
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

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

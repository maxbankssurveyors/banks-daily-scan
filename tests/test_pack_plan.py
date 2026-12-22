"""Report pack needs plan: found / check / ask, the tried note on every ask, the plan counts, and build_pack carrying
who / get / judgement. Own fake templates only (never the real config/report_packs files). No network."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from register import pack_plan as PP, report_packs as RP  # noqa: E402

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok = ok and bool(cond)

def pack(questions, tried=None):
    p = {"id": "C1-1|demo", "job_ref": "C1-1", "type": "demo", "report": "Demo", "questions": questions}
    if tried is not None: p["research"] = {"fp": "r1-x", "at": "2026-12-15T06:00:00+00:00", "answers": [], "tried": tried}
    return p

def q_of(p, qid):
    return next(q for q in p["questions"] if q["id"] == qid)

MASTER = [{"from": "master", "key": "client.name"}]

# test_found_from_master
p = PP.plan(pack([{"id": "name", "q": "Client name", "who": "office", "get": MASTER,
                   "answer": "Example Farms", "source": "the master spreadsheet (Clients tab)"}]), False)
check("found from master", q_of(p, "name")["status"] == "found" and "tried" not in q_of(p, "name"))

# test_check_from_unsure_research
p = PP.plan(pack([{"id": "tenure", "q": "Tenure", "who": "client", "get": [{"from": "evidence"}],
                   "answer": "[check] Freehold", "source": "Title register (F2)"}], tried={"evidence": True}), True)
check("check from unsure research", q_of(p, "tenure")["status"] == "check")

# test_ask_lists_tried_sources
tried = {"evidence": True, "documents": [], "public": {"located": True, "failed": {"flood": "service down"}}}
p = PP.plan(pack([{"id": "flood", "q": "Flood zone", "who": "office",
                   "get": [{"from": "evidence"}, {"from": "public", "topic": "flood"}]}], tried=tried), True)
t = q_of(p, "flood").get("tried") or []
check("ask lists tried sources", q_of(p, "flood")["status"] == "ask"
      and "not in the job's emails, files or notes" in t and "service down" in t)

# documents: names read, or none found
p = PP.plan(pack([{"id": "a", "q": "Agreement number", "who": "office", "get": [{"from": "documents", "words": "agreement"}]}],
                 tried={"evidence": True, "documents": ["Agreement 2026.pdf", "Offer.pdf"]}), True)
check("documents reason names the documents read", q_of(p, "a")["tried"] == ["not in the documents read: Agreement 2026.pdf, Offer.pdf"])
p = PP.plan(pack([{"id": "a", "q": "Agreement number", "who": "office", "get": [{"from": "documents", "words": "agreement"}]}],
                 tried={"evidence": True, "documents": []}), True)
check("documents reason when none were found", q_of(p, "a")["tried"] == ["no matching documents in the job folder"])

# test_no_postcode_reason (research records it for a job with no postcode or address on the master)
from register import pack_research as PR  # noqa: E402
no_site = {"evidence": True, "documents": [], "public": PR.public_tried({}, False)}
p = PP.plan(pack([{"id": "flood", "q": "Flood zone", "who": "office", "get": [{"from": "public", "topic": "flood"}]},
                  {"id": "road", "q": "Road access", "who": "surveyor", "get": [{"from": "public", "topic": "road_class"}]}],
                 tried=no_site), True)
check("no postcode reason", q_of(p, "flood")["tried"] == ["no site postcode or address on the master"]
      and q_of(p, "road")["tried"] == ["no site postcode or address on the master"])
check("no postcode: the pack still plans and shows", p["plan"]["done"] is True and p["plan"]["ask"]["office"] == 1)

# test_judgement_always_ask
p = PP.plan(pack([{"id": "fee", "q": "Fee for the work", "who": "office", "judgement": True, "answer": "£500", "source": "E1"},
                  {"id": "old", "group": "office", "q": "Surveyor to decide: guide price"}]), True)
check("judgement always ask, for the surveyor, never keeps an answer", q_of(p, "fee")["status"] == "ask"
      and q_of(p, "fee")["who"] == "surveyor" and "answer" not in q_of(p, "fee")
      and q_of(p, "fee")["tried"] == ["for the surveyor to decide"])
check("older 'Surveyor to decide' question counts as judgement", q_of(p, "old")["tried"] == ["for the surveyor to decide"]
      and p["plan"]["ask"]["surveyor"] == 2)

# person only, and the other reasons
p = PP.plan(pack([{"id": "keys", "q": "Who holds the keys?", "who": "client", "get": []},
                  {"id": "phone", "q": "Phone", "who": "office", "get": [{"from": "master", "key": "client.phone"}]}]), False)
check("empty get: only a person", q_of(p, "keys")["tried"] == ["only a person can answer this"])
check("master only: not on the master", q_of(p, "phone")["tried"] == ["not on the master spreadsheet"])

# test_plan_counts
qs = [{"id": f"f{i}", "q": "x", "who": "office", "get": MASTER, "answer": "y"} for i in range(3)]
qs += [{"id": "c1", "q": "x", "who": "office", "get": [{"from": "evidence"}], "answer": "[check] y"},
       {"id": "o1", "q": "x", "who": "office", "get": []}, {"id": "s1", "q": "x", "who": "surveyor", "get": []},
       {"id": "k1", "q": "x", "who": "client", "get": [{"from": "evidence"}]}]
p = PP.plan(pack(qs, tried={"evidence": True}), True)
pl = p["plan"]
check("plan counts", pl["found"] == 3 and pl["check"] == 1 and pl["ask"] == {"office": 1, "surveyor": 1, "client": 1}
      and pl["done"] is True and pl["at"] == "2026-12-15T06:00:00+00:00")
check("not done while research is not current and there are sources to try", PP.plan(pack(qs), False)["plan"]["done"] is False)

# test_done_without_research_when_only_master
p = PP.plan(pack([{"id": "name", "q": "Client name", "who": "office", "get": MASTER},
                  {"id": "fee", "q": "Fee", "who": "surveyor", "judgement": True},
                  {"id": "keys", "q": "Keys?", "who": "client", "get": []}]), False)
check("done without research when only master", p["plan"]["done"] is True)

# older packs: group and prefill still work
p = PP.plan(pack([{"id": "v", "group": "agent", "q": "Vendor", "prefill": "client.name"},
                  {"id": "acres", "group": "client", "q": "How many acres?"}]), False)
check("older pack: planned by group, needs research for its agent questions",
      q_of(p, "v")["status"] == "ask" and q_of(p, "acres")["status"] == "ask" and p["plan"]["ask"]["client"] == 1
      and p["plan"]["done"] is False)

# test_build_pack_carries_who_get
tpl = {"type": "demo", "report": "Demo", "questions": [
    {"id": "name", "q": "Client name", "who": "office", "get": MASTER, "kit_ref": "C1"},
    {"id": "flood", "q": "Flood zone", "who": "office", "get": [{"from": "public", "topic": "flood"}], "kit_ref": "facts: Flood zone"},
    {"id": "keys", "q": "Keys?", "who": "client", "get": []},
    {"id": "fee", "q": "Fee", "who": "surveyor", "judgement": True},
    {"id": "old", "group": "client", "q": "Older question", "prefill": "client.phone"}]}
b = RP.build_pack(tpl, "C1-1", {"Job ref": "C1-1"}, {"Company": "Example Farms", "Phone": "01234"}, {})
bq = {q["id"]: q for q in b["questions"]}
check("build_pack carries who, get, judgement", bq["flood"]["who"] == "office" and bq["flood"]["get"] == [{"from": "public", "topic": "flood"}]
      and bq["fee"]["judgement"] is True and bq["keys"]["get"] == [])
check("build_pack derives group from who/get; older template keeps its group",
      bq["name"]["group"] == "agent" and bq["flood"]["group"] == "agent" and bq["keys"]["group"] == "client"
      and bq["fee"]["group"] == "office" and bq["old"]["group"] == "client")
check("build_pack prefills from the first master source in get", bq["name"].get("answer") == "Example Farms"
      and "Clients" in bq["name"]["source"] and bq["old"].get("answer") == "01234")
check("build_pack never copies kit_ref", all("kit_ref" not in q for q in b["questions"]))

# tried notes for the new sources
tried2 = {"evidence": True, "documents": [], "public": {"located": False, "failed": {}, "read": ["schemes"]},
          "past_jobs": 0, "visit_notes": False}
p = PP.plan(pack([{"id": "a", "q": "x", "who": "office", "get": [{"from": "firm"}]},
                  {"id": "b", "q": "x", "who": "client", "get": [{"from": "past_jobs"}]},
                  {"id": "c", "q": "x", "who": "surveyor", "get": [{"from": "visit_notes"}]},
                  {"id": "d", "q": "x", "who": "client", "get": [{"from": "client_form"}]},
                  {"id": "e", "q": "x", "who": "office", "get": [{"from": "public", "topic": "schemes"}]}], tried=tried2), True)
check("firm: no standard answer", q_of(p, "a")["tried"] == ["no firm standard answer for this"])
check("past jobs: none for this client", q_of(p, "b")["tried"] == ["no earlier jobs for this client"])
check("visit notes: none yet", q_of(p, "c")["tried"] == ["no site visit notes on the pack yet"])
check("client form: not answered yet", q_of(p, "d")["tried"] == ["not answered on the client form yet"])
check("schemes read but silent", q_of(p, "e")["tried"] == ["the public records read did not say"])

# a site address from the client's own address on the master is only a check
sp = RP.build_pack({"type": "t", "questions": [
    {"id": "site", "site": True, "q": "Site address", "who": "office", "get": [{"from": "master", "key": "client.address"}]},
    {"id": "name", "q": "Name", "who": "office", "get": [{"from": "master", "key": "client.name"}]}]},
    "C1-1", {}, {"Address": "1 Example Cottages", "Company": "X Ltd"}, {})
check("site question from the client's address is [check]", sp["questions"][0]["answer"] == "[check] 1 Example Cottages"
      and "check the site" in sp["questions"][0]["source"])
check("other master answers stay found", sp["questions"][1]["answer"] == "X Ltd")
check("a [check] site answer plans as check", PP.plan(sp, True)["questions"][0]["status"] == "check")

# the reviewer's reasons for blanks
whys = {"a": "client_only", "b": "site_visit", "c": "not_yet", "d": "judgement", "e": "not_found", "f": "not_applicable",
        "g": "not_yet", "h": "not_yet", "i": "not_found"}
qs = [{"id": i, "q": "x", "who": "office", "get": [{"from": "evidence"}]} for i in "abcdef"]
qs += [{"id": "g", "q": "x", "who": "office", "get": [{"from": "evidence"}], "answer": "known"},
       {"id": "h", "q": "x", "who": "surveyor", "judgement": True, "later": True},
       {"id": "i", "q": "x", "who": "client", "get": [{"from": "evidence"}, {"from": "photos"}]}]
p = pack(qs, tried={"evidence": True, "photos": 0}); p["research"]["reasons"] = whys
p = PP.plan(p, True)
check("each reason is plain English", [q_of(p, i)["tried"] for i in "abcdef"] == [[PP.REVIEWED[whys[i]]] for i in "abcdef"]
      and len({q_of(p, i)["tried"][0] for i in "abcdef"}) == 6 and not any("_" in q_of(p, i)["tried"][0] for i in "abcdef"))
check("not_yet sets later on an ask question only", q_of(p, "c")["later"] is True
      and [i for i in "abcdefghi" if "later" in q_of(p, i)] == ["c"])
check("a reason does not apply to an answered question or a judgement one", q_of(p, "g")["status"] == "found"
      and "tried" not in q_of(p, "g") and q_of(p, "h")["tried"] == ["for the surveyor to decide"])
check("the photos note stays with a reason", q_of(p, "i")["tried"] == [PP.REVIEWED["not_found"], "no photos added yet"])

# a whole folder of documents is counted, not listed on every question
p = PP.plan(pack([{"id": "a", "q": "x", "who": "office", "get": [{"from": "documents", "words": "a"}]}],
                 tried={"documents": [f"Letter {i}.pdf" for i in range(300)]}), True)
check("many documents are counted", q_of(p, "a")["tried"] == ["not in the 300 documents read from the job folder"])

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

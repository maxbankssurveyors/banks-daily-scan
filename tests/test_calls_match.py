"""test_calls_match.py - which job a call is about, and which numbers are whose (no data, no network, no AI):
python tests/test_calls_match.py
"""
import sys, json, copy, tempfile, datetime as dt
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R))
import calls as C
import calls_match as M
import mail_layer as ML

def check(ok, name):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok: raise SystemExit(1)

OWN = "banks-surveyors.co.uk"
def call(cid, num, text, direction="in"):
    t = "tel:" + num
    return dict(id="call:" + cid, mailbox="calls", folder="Calls", sent="2026-12-04T09:28:00Z", received="2026-12-04T09:28:00Z",
                frm=t if direction == "in" else "jessica@" + OWN, to=["jessica@" + OWN] if direction == "in" else [t], cc=[],
                subject="Phone call", body="Phone call, 02:00, inbound, Jessica.\n" + text, is_draft=False, is_read=True,
                has_attachments=False, attachments=[], importance="normal", categories=[], flag="", kind="call", conversation_id="", frm_name="")

jobs = {"C1-1": dict(client="C1", service="Planning", status="Active", stage="", names=["C1-1 - Barn conversion"], files=[], words=set(), known_refs=[]),
        "C1-2": dict(client="C1", service="Grants", status="Active", stage="", names=["C1-2 - Slurry store grant"], files=[], words=set(), known_refs=[]),
        "C2-1": dict(client="C2", service="Planning", status="Active", stage="", names=["C2-1 - New shed"], files=[], words=set(), known_refs=[])}
crows = [{"Client ref": "C1", "Folder name (SharePoint)": "C1 - Ann Example", "Other names (business, property, trading name, nickname)": "Example Farm", "Postcode": "PR3 1AB"},
         {"Client ref": "C2", "Folder name (SharePoint)": "C2 - Bob Sample", "Postcode": "LA2 9XY"}]
ci = M.client_index(crows, jobs)

# 1 candidates: the known client's jobs, else clients named in the call
c1 = call("a", "07700900461", "Ann rang about the slurry store grant claim.")
check([x["job_ref"] for x in M.candidates(c1, "C1", jobs, ci)] == ["C1-2", "C1-1"], "a known number offers that client's jobs")
c2 = call("b", "07999999999", "Caller asked about the barn at Example Farm, PR3 1AB.")
check({x["client_ref"] for x in M.candidates(c2, None, jobs, ci)} == {"C1"}, "an unknown number offers the clients whose names or postcode were said")
check(M.candidates(call("c", "07999999999", "Wrong number, sorry."), None, jobs, ci) == [], "nothing said that fits: no candidates")

# 2 the AI reply is checked: only offered jobs, cleaned fields
batch = [dict(id="call:a", candidates=M.candidates(c1, "C1", jobs, ci)), dict(id="call:b", candidates=[])]
reply = json.dumps([{"id": "call:a", "party": "client", "job_ref": "C1-2", "confidence": "high", "why": "slurry store grant"},
                    {"id": "call:b", "party": "client", "job_ref": "C2-1", "client_ref": "C2", "confidence": "high"},
                    {"id": "call:zz", "job_ref": "C1-1"}])
got = M.ask(batch, {}, print, runner=lambda p, t: "```json\n" + reply + "\n```")
check(got["call:a"]["job_ref"] == "C1-2" and got["call:a"]["client_ref"] == "C1", "a job from the list is kept")
check(got["call:b"]["job_ref"] == "" and got["call:b"]["client_ref"] == "C2" and "call:zz" not in got, "a job it was not offered, or a call not asked about, is dropped")
check(M.ask(batch, {}, print, runner=lambda p, t: "not json") == {}, "a broken reply changes nothing (asked again next run)")

# 3 linking order: staff > job ref > AI (high/medium) > number rules
clients = {"C1": dict(emails={"tel:07700900461"}, postcode=""), "C2": dict(emails=set(), postcode="")}
cfg = dict(own_domain=OWN, aliases=[], keywords=[], roles=[], cadence={"default": 14}, deep_check_per_run=0, rules={})
def link(m): return ML.process({m["id"]: copy.deepcopy(m)}, jobs, clients, cfg, dt.date(2026, 12, 8))["links"][m["id"]]
check(link(c1)[2].endswith("(client-level, job unclear)"), "rules alone: two live jobs, the call stays at client level")
check(link(dict(c1, match_by="AI", match_job="C1-2", match_conf="medium"))[:3] == ("C1-2", "C1", "6 AI"), "the AI's pick places it")
check(link(dict(c1, match_by="AI", match_job="C1-2", match_conf="low"))[0] == "", "a low AI guess is not used")
check(link(dict(c1, match_by="staff", match_job="C2-1"))[:3] == ("C2-1", "C2", "0 staff"), "a staff answer wins over everything")
check(link(dict(c1, body=c1["body"] + " Re C1-1.", match_by="AI", match_job="C1-2", match_conf="high"))[0] == "C1-1", "a quoted job ref beats the AI")

# 4 phone book: staff answers win, conflicts drop, own numbers never
base = {"tel:07700900461": "C1"}
learned = [dict(number="07700900123", client_ref="C2"), dict(number="07700900999", client_ref="C1"), dict(number="07700900999", client_ref="C2")]
t = M.tel_map(base, learned, {"07700900461": "NONE", "07111111111": "C2"}, {"07700900999"})
check(t == {"tel:07700900123": "C2", "tel:07111111111": "C2"}, "learned numbers join; a number on two clients is dropped; staff 'none' removes; staff answers add")

# 5 learning and the check list
store = {"call:a": c1, "call:b": c2, "call:d": call("d", "01632960555", "Council about planning fee.")}
links = {"call:a": ("C1-2", "C1", "6 AI", "high"), "call:b": ("", "C1", "4 postcode", "low"), "call:d": ("C2-1", "C2", "2 external ref", "high")}
ai = {"call:a": dict(party="client", confidence="high", why="slurry", caller="Ann"), "call:d": dict(party="third_party", confidence="high")}
rows = M.learn(store, links, ai, [], "2026-12-09")
check([(r["number"], r["client_ref"]) for r in rows] == [("07700900461", "C1")], "only numbers of clients heard on calls placed for certain are learned (not the council's)")
chk = M.to_check(store, links, ai, {})
check([r["call_id"] for r in chk] == ["call:b"] and chk[0]["suggested_client"] == "C1", "calls not placed for certain go on the check list with the best guess")
check(M.to_check(store, links, ai, {"call:b": {}}) == [], "an answered call leaves the check list")
d = Path(tempfile.mkdtemp()); p = d / "call_answers.csv"
M.save_csv(p, [dict(call_id="call:b", number="07999999999", job_ref="C1-1", client_ref="C1", belongs_to="Ann", answered_on="2026-12-09")],
           ["call_id", "number", "job_ref", "client_ref", "belongs_to", "answered_on"])
by_call, by_num = M.load_answers(p)
check(by_call["call:b"]["job_ref"] == "C1-1" and by_num == {"07999999999": "C1"}, "answers are read back by call and by number")
# 6 signals: two separate pieces of evidence on one client place a call; one does not; ordinary words are not names
sjobs = {"C5-1": dict(client="C5", service="Grants - FETF", status="Active", names=["C5-1 - Capital Grant Claim"]),
         "C5-2": dict(client="C5", service="Planning - Application / advice", status="Active", names=["C5-2 - Barn Conversion"]),
         "C6-1": dict(client="C6", service="Valuation", status="Active", names=["C6-1 - Probate Valuation"])}
srows = [{"Client ref": "C5", "Folder name (SharePoint)": "Peter Quillfeather"}, {"Client ref": "C6", "Folder name (SharePoint)": "Back Lane Farms Ltd"}]
scl = {"C5": dict(emails={"pq@example.com"}, postcode="PR39ZZ", row={"names": "Peter Quillfeather | Mary Quillfeather"}),
       "C6": dict(emails={"office@example.org"}, postcode="", row={"names": "Back Lane Farms Ltd"})}
sstore = {"m1": dict(frm="pq@example.com", to=["luke@banks-surveyors.co.uk"], sent="2026-12-07T09:00:00Z", subject="claim")}
stl = [dict(job_ref="C5-2", date="2026-12-01", detail="Planning decision notice barn", stage_marked=""),
       dict(job_ref="C5-1", date="2026-12-02", detail="Claim form hedge fencing", stage_marked="")]
six = M.signal_index(srows, scl, sjobs, sstore, "banks-surveyors.co.uk", stl)
def scall(body, num="tel:07700900461", day="2026-12-08"):
    return dict(frm=num, to=["luke@banks-surveyors.co.uk"], sent=day + "T10:00:00Z", subject="Phone call", body=body)
s1 = M.signals(scall("Spoke to Mr Quilfeather about the claim for hedge fencing."), "", six)
check(set(s1.get("C5", {})) == {"name", "mail"}, "a nearly-right surname and an email that week are two signals")
d1 = M.decide(s1, sjobs, six, scall("Spoke to Mr Quilfeather about the claim for hedge fencing."))
check(d1 and d1[0] == "C5-1" and d1[1] == "C5" and d1[2] == "medium", "two signals place the call; the job from what was said")
s2 = M.signals(scall("He will ring back about the fair price.", day="2026-11-01"), "", six)
check(s2 == {}, "ordinary words in lower case are not names; an email that week alone is not a signal")
s3 = M.signals(scall("Mr Quillfeather rang.", day="2026-11-01"), "", six)
check(M.decide(s3, sjobs, six, scall("Mr Quillfeather rang.")) is None, "one signal alone does not place a call")
d4 = M.decide(M.signals(scall("Mr Quillfeather said the decision notice came for the barn."), "C5", six), sjobs, six,
              scall("Mr Quillfeather said the decision notice came for the barn."))
check(d4 and d4[0] == "C5-2" and d4[2] == "high", "number, name and that week's email: three signals are sure; the job from what was said")
d5 = M.decide(M.signals(scall("Mr Quillfeather says the notice arrived and the decision is good news."), "C5", six), sjobs, six,
              scall("Mr Quillfeather says the notice arrived and the decision is good news."))
check(d5 and d5[0] == "C5-2" and "timeline" in d5[3], "client known, job from its timeline around the call")
sm = dict(scall("Nothing said."), id="call:s1", match_by="signals", match_job="C1-2", match_client="C1", match_conf="high")
check(link(sm)[:3] == ("C1-2", "C1", "6 signals"), "the linker uses a signals placement")
# a call between two of our staff about several clients is placed on each client it is clearly about
sx = M.split_internal(dict(frm="luke@banks-surveyors.co.uk", to=["jessica@banks-surveyors.co.uk"], id="call:i1", sent="2026-12-08T10:00:00Z",
                           subject="Phone call", body="Mr Quillfeather wants the barn decision chased. Back Lane Farms Ltd need the probate valuation by Friday."),
                      six, sjobs)
check(sorted((x["match_client"], x["match_job"]) for x in sx) == [("C5", "C5-2"), ("C6", "C6-1")], "a staff call about two clients is placed on both")
print("ALL PASS")

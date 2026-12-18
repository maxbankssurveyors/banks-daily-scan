"""test_job_status.py - a live job is not closed or starved of its email (no data, no network):
python tests/test_job_status.py
1 a paper in a submission set ("Submission/10 Appeal Decision ...") does not move a job past its "submitted" task
2 a job whose last task looks done is not Complete while it has recent activity, drafts, unread mail or a deadline
3 a Complete job with activity in the last 90 days still takes email
4 two live jobs of one service: an email goes to the job it names (Building A / B), else to the client, never a guess;
  thread inheritance does not overwrite an email that names another job
5 refs are learned only from an email naming one job by its job ref; a ref on two of a client's jobs picks neither
6 evidence packs carry dates, not day counts, so an unchanged job's pack is not rewritten the next day
"""
import sys, json, datetime as dt
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R))
import mail_layer as ML
from register.rules import is_submission_file, submitted_stage_index
from register import rules as RR

def check(ok, name):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok: raise SystemExit(1)

TODAY = dt.date(2026, 12, 8)
OWN = "banks-surveyors.co.uk"
RULES = json.load(open(R / "job_rules.json", encoding="utf-8"))["rules"]
PLAN = "Planning - Application / advice"

# ---- 1 submission files
def file_stage(svc, name, path=""):   # same logic as daily_scan.file_stage
    rules_ = RULES.get(svc, []); i = RR.step_for(svc, "file", name)
    hit = rules_[i] if i is not None else None
    if hit and is_submission_file(path, name):
        cap = submitted_stage_index([st["stage"] for st in rules_])
        if hit["order"] > cap: hit = rules_[cap]
    return hit
names = [s["stage"] for s in RULES[PLAN]]
sub = submitted_stage_index(names)
check("submit" in names[sub].lower() and sub < len(names) - 1, "planning's submitted task is found and is not the last task")
check(is_submission_file("C1 - X/C1-8 - Planning/Submission/10 Appeal Decision APP-1.pdf"), "a file in a Submission folder is a submission paper")
check(is_submission_file("C1 - X/C1-8/submissions/x.pdf") and is_submission_file("a/03 - Site Plan.pdf"), "any case of the folder name; numbered items too")
check(not is_submission_file("a/2026-11-10 Decision.pdf") and not is_submission_file("a/10.11.26 Decision.pdf") and not is_submission_file("a/Decision.pdf"),
      "dated or plain file names are not submission items")
st = file_stage(PLAN, "10 Appeal Decision APP-M0655-W-25-3372976.pdf", "C125 - W/C125-8 - Planning/Submission/10 Appeal Decision APP-M0655-W-25-3372976.pdf")
check(st["order"] == sub, "a precedent appeal decision in the submission set marks only 'submitted', not the last task")
check(file_stage(PLAN, "Decision Notice.pdf", "C1/C1-8/Decision Notice.pdf")["order"] > sub, "a real decision outside the submission set still counts")
check(file_stage(PLAN, "01 Application Form.pdf", "C1/C1-8/Submission/01 Application Form.pdf")["order"] < sub, "an earlier task in the submission set is left as it is")
no_submit = [s["stage"] for s in RULES["Valuation"]]
check(submitted_stage_index(no_submit) == len(no_submit) - 2, "a service with no submit task caps one before the last")

# ---- 2 may_close
check(not ML.may_close("2026-11-30", TODAY), "activity 8 days ago: not Complete")
check(ML.may_close("2026-09-01", TODAY), "quiet for 98 days, nothing open: Complete")
check(not ML.may_close("2026-01-01", TODAY, unsent_drafts=True), "an unsent draft: not Complete")
check(not ML.may_close("2026-01-01", TODAY, unread_important=True), "unread important mail: not Complete")
check(not ML.may_close("2026-01-01", TODAY, deadline="2026-12-20 "), "a deadline to come: not Complete")
check(ML.may_close("2026-01-01", TODAY, deadline="2026-02-01"), "a past deadline does not hold a job open")

# ---- 3 live()
check(ML.takes_mail(dict(status="Active")) and ML.takes_mail(dict(status="")) and not ML.takes_mail(dict(status="Dormant")), "Active/blank live, Dormant not")
check(ML.takes_mail(dict(status="Complete", last_activity="2026-10-01"), TODAY), "Complete with activity 68 days ago is live")
check(not ML.takes_mail(dict(status="Complete", last_activity="2026-08-01"), TODAY) and not ML.takes_mail(dict(status="Complete")), "Complete and quiet for 90+ days is not")

# ---- 4 and 5 linking
def msg(mid, frm, to, subject, body, conv=None, **kw):
    m = dict(id=mid, conversation_id=conv or mid, mailbox="luke@" + OWN, folder="Inbox", sent="2026-11-30T10:00:00Z", received="2026-11-30T10:00:00Z",
             frm=frm, frm_name="", to=to, cc=[], subject=subject, body=body, is_draft=False, is_read=True, has_attachments=False, attachments=[],
             importance="normal", categories=[], flag="")
    m.update(kw); return m
def f(name): return dict(path="C9 - Farm/x/" + name, name=name, modified="2026-11-10")
def jobs_():
    return {
        "C9-7": dict(client="C9", service=PLAN, stage="", status="Active", names=["C9-7 - Planning - Livestock Building"], words=set(), known_refs=[],
                     files=[f("C9-7 - Planning Report - Building A.pdf")], row=dict(days_since_activity="3", last_refreshed="2026-12-07")),
        "C9-8": dict(client="C9", service=PLAN, stage="", status="Complete", last_activity="2026-11-30", names=["C9-8 - Planning - Livestock Building"], words=set(),
                     known_refs=[("learned", "2026/01111/FUL")], files=[f("02 C9-8 - Planning Report - Building B.pdf"), f("C125x__C9-7 - Planning Report - Building A.docx")], row={}),
        "C9-6": dict(client="C9", service="Grants - FETF", stage="", status="Active", names=["C9-6 - FETF 2026"], words=set(), known_refs=[("learned", "2026/01111/FUL")], files=[], row={}),
    }
clients = {"C9": dict(emails={"farmer@farm.co.uk"}, postcode="", row={"ref": "C9"})}
SVC = {"planning": PLAN, "fetf": "Grants - FETF"}
config = dict(own_domain=OWN, aliases=[], keywords=[], roles=[("*.gov.uk", "council")], cadence={"default": 14}, deep_check_per_run=0, rules=RULES,
              classify=lambda t: next((v for k, v in SVC.items() if k in t.lower()), None), contact_job={"officer@council.gov.uk": "C9-7"})
CL = "farmer@farm.co.uk"; US = "luke@" + OWN
messages = {
    "b": msg("b", CL, [US], "Planning - Building B roof sheets", "Can we change the roof on building B?"),
    "u": msg("u", CL, [US], "Planning update", "Any news on the planning?"),
    "ab": msg("ab", CL, [US], "Planning for both", "Building A and Building B please."),
    "o": msg("o", "officer@council.gov.uk", [US], "Planning application - Building B", "Please send the drainage plan."),
    "t1": msg("t1", US, [CL], "C9-7 planning", "Building A plans attached", conv="T"),
    "t2": msg("t2", CL, [US], "RE: C9 planning", "and what about building B?", conv="T"),
    "t3": msg("t3", CL, [US], "RE: C9 planning", "thanks", conv="T"),
    "w": msg("w", CL, [US], "Planning 2026/02222/FUL", "the council ref is 2026/02222/FUL"),
    "w2": msg("w2", "x@council.gov.uk", [US], "2026/02222/FUL", "consultation"),
    "r1": msg("r1", US, ["x@council.gov.uk"], "C9-7 - 2026/03333/FUL", "ref"),
    "r2": msg("r2", "x@council.gov.uk", [US], "2026/03333/FUL validated", "valid"),
    "d": msg("d", US, [US], "Week ahead", "C9-7 and C9-8: 2026/04444/FUL"),
    "s": msg("s", CL, [US], "Planning 2026/01111/FUL", "is there news on 2026/01111/FUL"),
}
res = ML.process(messages, jobs_(), clients, config, TODAY)
L = res["links"]
check(L["b"][0] == "C9-8" and "named" in L["b"][2], "client email naming Building B goes to C9-8 (a Complete job with recent activity is live)")
check(L["u"][0] == "" and L["u"][3] == "low" and "job unclear" in L["u"][2], "client email naming neither building: client level, low, no guess")
check(L["ab"][0] == "", "an email naming both buildings is not guessed")
check(L["o"][0] == "C9-8", "a contact of C9-7 writing about Building B goes to C9-8")
check(L["t1"][0] == "C9-7" and L["t3"][0] == "C9-7" and L["t3"][2].startswith("thread"), "a reply naming no job inherits its thread")
check(L["t2"][0] != "C9-7", "thread inheritance does not overwrite an email that names Building B")
check(L["w2"][0] == "", "a ref from an address-linked email is not learned (no '2 external ref' from it)")
check(L["r2"][0] == "C9-7" and L["r2"][2] == "2 external ref", "a ref from a rule-1 email is learned and picks its job")
check(res["learn_from"].get("r1") == "C9-7" and "d" not in res["learn_from"], "an email naming two jobs teaches no refs")
check(L["s"][0] == "" and L["s"][3] == "low", "a ref on two of the client's jobs picks neither: falls through to client level")

# ---- 6 packs stable from day to day
def packs_on(day, row_days):
    js = jobs_(); js["C9-7"]["row"] = dict(days_since_activity=str(row_days), last_refreshed=(day - dt.timedelta(days=1)).isoformat(),
                                           last_evidence_update=day.isoformat(), days_since_client_contact=str(row_days), stage="x")
    cfg = dict(config, deep_check_per_run=5)
    return ML.process(messages, js, clients, cfg, day)["packs"]["C9-7"]
p1, p2 = packs_on(TODAY, 3), packs_on(TODAY + dt.timedelta(days=1), 4)
check("days_since_client_contact" not in p1["script_fields"] and p1["script_fields"].get("last_client_contact") == "2026-11-30",
      "pack carries the date of last client contact, not a day count")
check(not any(k in p1["job"] for k in ML.PACK_MOVING) and p1["job"].get("stage") == "x", "pack's register row drops day counts and run dates")
check(ML.pack_json(p2, ML.pack_json(p1)) is None, "the next day's pack for an unchanged job is not rewritten")

# ---- 7 quiet jobs take mail at low confidence without reopening
def quiet_jobs():
    return {
        "C8-1": dict(client="C8", service=PLAN, stage="", status="Dormant (no activity 12 months+)", names=["C8-1 - Planning"], words=set(), known_refs=[], files=[], row={}),
        "C8-2": dict(client="C8", service="Valuation", stage="", status="Complete", last_activity="2026-06-01", names=["C8-2 - Valuation"], words=set(), known_refs=[], files=[], row={}),
        "C8-3": dict(client="C8", service="Grants - FETF", stage="", status="Active", names=["C8-3 - FETF"], words=set(), known_refs=[], files=[], row={}),
        "C8-4": dict(client="C8", service="Grants - FETF", stage="", status="Active", names=["C8-4 - FETF"], words=set(), known_refs=[], files=[], row={}),   # two live jobs, neither matches: the quiet job may take it
    }
c8 = {"C8": dict(emails={"owner@farm.example.com"}, postcode="", row={"ref": "C8"})}
O8 = "owner@farm.example.com"
cfg8 = dict(config, contact_job={"agent@agency.example.com": "C8-2"}, classify=lambda t: next((v for k, v in dict(SVC, valuation="Valuation").items() if k in t.lower()), None))
m8 = {"p": msg("p", O8, [US], "Planning query", "Any news on the planning?"),
      "v": msg("v", O8, [US], "Valuation query", "Is the valuation ready?"),
      "k": msg("k", "agent@agency.example.com", [US], "Hello", "Thanks")}
r8 = ML.process(m8, quiet_jobs(), c8, cfg8, TODAY); L8 = r8["links"]
check(L8["p"][0] == "C8-1" and L8["p"][3] == "low", "test_dormant_job_gets_low_link: Dormant job takes client mail as a low link")
check(L8["v"][0] == "C8-2" and L8["v"][3] == "low", "an older Complete job takes mail as a low link too")
check(L8["k"][0] == "C8-2" and L8["k"][3] == "low", "a contact of a quiet job links low, not medium")
fl = r8["fields"]
check(all(not fl.get(j, {}).get("last_inbound") and not fl.get(j, {}).get("ball_in_court") for j in ("C8-1", "C8-2")),
      "test_low_link_does_not_reopen_complete_job: a low link is not the job's last inbound or whose court")
# status and days come from daily_scan's timeline, which keeps only high/medium links (not reachable from here), so the
# check below is the proxy: no high/medium link reaches a quiet job
check(not any(r["job_ref"] in ("C8-1", "C8-2") and r["link_confidence"] in ("high", "medium") for r in r8["messages"]),
      "no high or medium link reaches a quiet job, so the scan's timeline (status, days) is unchanged")
check(any(r["job_ref"] == "C8-1" and r["link_confidence"] == "low" for r in r8["messages"]), "the low link is still recorded in the messages index")

# ---- 8 live jobs win over quiet ones, with the real classifier (job_rules.json services)
import re as _re
_SV = [(n, _re.compile(p, _re.I)) for n, p in json.load(open(R / "job_rules.json", encoding="utf-8"))["services"]]
def real_classify(t):
    for n, p in _SV:
        if p.search(t): return n.replace(" (early)", "")
LT = "Landlord & tenant"
def jobs7():
    return {"C7-1": dict(client="C7", service=PLAN, stage="", status="Active", names=["C7-1 - Planning"], words=set(), known_refs=[], files=[], row={}),
            "C7-2": dict(client="C7", service=LT, stage="", status="Complete", last_activity="2026-06-01", names=["C7-2 - Lease"], words=set(), known_refs=[], files=[], row={}),
            "C7-3": dict(client="C7", service=PLAN, stage="", status="Active", names=["C7-3 - Planning Barn"], words={"hawthorn"}, known_refs=[], files=[], row={}),
            "C7-4": dict(client="C7", service=PLAN, stage="", status="Complete", last_activity="2026-06-01", names=["C7-4 - Planning Old Mill"], words=set(), known_refs=[], files=[], row={})}
c7 = {"C7": dict(emails={"owner@farm.example.com"}, postcode="", row={"ref": "C7"})}
O7 = "owner@farm.example.com"
cfg7 = dict(config, classify=real_classify, contact_job={"agent@agency.example.com": "C7-4"})
m7 = {"d": msg("d", O7, [US], "Drawings", "Please find the drawings attached.")}
j7 = jobs7(); del j7["C7-3"], j7["C7-4"]
l7 = ML.process(m7, j7, c7, cfg7, TODAY)["links"]["d"]
check(l7[0] == "C7-1" and l7[3] == "medium", "ordinary mail (classifier says L&T) goes medium to the only live job, not low to a quiet job")
m7c = {"s": msg("s", "agent@agency.example.com", [US], "Barn", "About the Hawthorn plans."),
       "u": msg("u", "agent@agency.example.com", [US], "Hello", "Thanks")}
l7c = ML.process(m7c, jobs7(), c7, cfg7, TODAY)["links"]
check(l7c["s"][0] == "C7-3" and l7c["s"][3] == "medium", "a quiet job's contact naming a live job goes to that live job")
check(l7c["u"][0] == "", "quiet contact: never a medium link to the quiet job")
check(l7c["u"][3] == "low", "quiet contact naming nothing stays low")
print("all job status checks passed")

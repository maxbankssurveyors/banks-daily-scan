"""test_submit_proofs.py - what moves a planning job to Submitted (register/rules.py; made-up subjects, no network):
python tests/test_submit_proofs.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from register import rules as RR

ok = True
def check(name, cond):
    global ok
    if not cond: print("FAIL " + name)
    ok &= bool(cond)

CHAINS = {"Planning - Application / advice": "Pay the fee and submit on the Planning Portal",
          "Planning - Prior approval / Class Q": "Submit the notification and pay the fee",
          "Planning - Lawful development (CLEUD)": "Submit the application and pay the fee",
          "Planning - Discharge of conditions": "Submit the discharge application"}
for svc, step in CHAINS.items():
    at = [t for t, _, _ in RR.chain(svc)].index(step)
    got = lambda ev, subj, party: RR.step_for(svc, ev, subj, party)
    for subj in ("Submission of planning application - Mock Farm", "Application submission - Mock Farm"):
        check(f"{svc}: we send it: {subj}", got("out", subj, "council (Wyre)") == at)
    for subj in ("Acknowledgement of your application 3/2027/0001", "We have received your application",
                 "Application received - Mock Farm", "Application for planning permission received",
                 "Acknowledgement: application for prior approval", "Lawful development certificate application received",
                 "Discharge of conditions application acknowledgement"):
        check(f"{svc}: council says: {subj} -> submitted", got("in", subj, "council (Wyre)") == at)
    for subj in ("Your application PP-00000000 has been submitted", "Planning Portal: submission confirmation"):
        check(f"{svc}: portal says: {subj}", got("in", subj, "other") == at)
    if svc.endswith("advice"):
        for subj in ("Application 3/2027/0001 validated", "Your application has been registered"):
            check(f"{svc}: {subj} -> validated", got("in", subj, "council (Wyre)") == at + 1)
    for subj in ("Invalid application 3/2027/0001", "Application received - further information required",
                 "Request for more information before your application can be registered", "Your application is not valid",
                 "Pre-application enquiry acknowledgement", "We have received your pre-application",
                 "Neighbour consultation: application received", "Please submit your application",
                 "Invitation to submit a planning application", "How to submit on the Planning Portal",
                 "Your Planning Portal account"):
        for party in ("council (Wyre)", "other"):
            check(f"{svc}: in ({party}) {subj} proves nothing", got("in", subj, party) is None)
    for subj in ("Pre-application submission - Mock Farm", "Before we submit the application", "Planning application query",
                 "Submission of comments on a neighbour's application"):
        check(f"{svc}: out {subj} proves nothing", got("out", subj, "council (Wyre)") is None)
    check(f"{svc}: a submission sent to the client is not submitted", got("out", "Submission of planning application", "client") != at)

A = "Planning - Application / advice"; names = [t for t, _, _ in RR.chain(A)]
check("a decision still proves the decision step", RR.step_for(A, "in", "Decision notice 3/2027/0001", "council") == names.index("Wait for the council's decision"))
check("permission granted still proves it", RR.step_for(A, "in", "Planning permission granted", "council") == names.index("Wait for the council's decision"))
P = "Planning - Prior approval / Class Q"; pn = [t for t, _, _ in RR.chain(P)]
for s in ("Prior approval not required", "Prior approval is refused", "Determination of your application"):
    check("prior approval determined: " + s, RR.step_for(P, "in", s, "council") == pn.index("Wait for the 56-day determination"))
print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)

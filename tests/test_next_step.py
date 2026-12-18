"""Next-step resolver checks: the order of levels, card freshness, draft wording. No network, no client data.
Run from the emailsync folder: python tests/test_next_step.py"""
import sys, datetime as dt
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from shared import next_step as N

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

D = dt.date
SV = "Planning - Test service"
TODAY = D(2026, 12, 18)
CHAIN = {(SV, "chase signed terms"): (1, "Draw the site plan"), (SV, "draw the site plan"): (2, ""),
         (SV, "issue c-ref and create job folder"): (3, "")}

def job(**kw):
    j = {"Job ref": "C900-1", "Service (standard)": SV, "Next action": "Draw the site plan",
         "Next action (specific)": "1. Ann: Phone the council about access. (by 20 Dec 2026)",
         "Last deep check": "2026-12-10", "Last evidence update": "2026-12-09", "Confidence": "high"}
    j.update(kw)
    return j

def go(j, card=None): return N.resolve(j, card, CHAIN, TODAY)

r = go(job(), {"Override: next action": "Phone the client about access"})
check("override wins", r["source"] == "staff" and r["text"] == "Phone the client about access")
r = go(job())
check("card fresh when newer than evidence", r["source"] == "card" and r["text"] == "Phone the council about access"
      and r["due"] == D(2026, 12, 20) and r["person"] == "Ann")
check("card stale when evidence newer", go(job(**{"Last deep check": "2026-12-01", "Last evidence update": "2026-12-15"}))["source"] == "next")
r = go(job(**{"Last evidence update": None}))
check("card with a blank evidence date counts as fresh", r["source"] == "card")
check("card with no deep check is not fresh", go(job(**{"Last deep check": None, "Last evidence update": None}))["source"] == "next")
check("fallback card not fresh", go(job(Confidence="fallback"))["source"] == "next")
check("low confidence not fresh", go(job(Confidence="low"))["source"] == "next")
check("same-day check and evidence is fresh", go(job(**{"Last deep check": "2026-12-09"}))["source"] == "card")
check("card_fresh reads the card row when the job has no value",
      N.card_fresh({"Last evidence update": None}, {"Last deep check": "2026-12-10", "Confidence": "high"})
      and not N.card_fresh({}, None))

for t in ("Send the draft", "Check the draft in Drafts", "Finish the drafted reply", "Review draft email"):
    check(f"is_draft_task: {t}", N.is_draft_task(t))
check("draft email/reply stay draft tasks", N.is_draft_task("Check the draft email to the council") and N.is_draft_task("Send the draft reply"))
check("a real email step is not a draft task", not N.is_draft_task("Send Jane Example an email about access because the council asked"))
for t in ("Draft the reply to the council", "Draft the planning statement and email the client",
          "Send Jane an email about the draft lease because the message bounced",
          "Send the draft lease to the client", "Check the draft report"):
    check(f"not a draft task: {t}", not N.is_draft_task(t))
check("a Draft... step is a real task", go(job(**{"Next action (specific)": "1. Draft the reply to the council"}))
      ["text"] == "Draft the reply to the council" and go(job(**{"Next action (specific)": "1. Draft the reply to the council"}))["source"] == "card")
check("Drafts folder mention is a draft task", N.is_draft_task("Open the email in Jane's Drafts and send it"))
check("rewritten draft step is not a draft task", not N.is_draft_task(N.no_draft("Finish the draft reply to Jane Example about access")))

r = go(job(**{"Next action (specific)": "1. Check the draft in Drafts"}))
check("draft step falls through to the chain", r["source"] == "next" and r["text"] == "Draw the site plan")
r = go(job(**{"Next action (specific)": "1. Finish the draft reply to Jane Example about access (by 19 Dec 2026)"}))
check("draft with who is rewritten as an email step", r["source"] == "card"
      and r["text"] == "Send Jane Example an email about access" and r["kind"] == "admin")
r = go(job(), {"Override: next action": "Send the draft"})
check("draft override falls through to the card", r["source"] == "card")

r = go(job(**{"Next action (specific)": "1. Luke: Open the file (by 8 Dec 2026)"}))
check("no person name in text", r["text"] == "Open the file" and r["due"] == D(2026, 12, 8) and "Luke" not in r["text"])

long_step = "Open the application on the council website and check it shows everything we sent them in full"
r = go(job(**{"Next action (specific)": long_step}))
check("long text keeps the whole line in detail", r["detail"] == long_step and go(job())["detail"] == "")

r = go(job(**{"Next action": "Chase signed terms", "Last deep check": None}))
check("chain moves past a done step", r["source"] == "next" and r["text"] == "Chase signed terms")
r = go(job(**{"Next action": "Issue C-ref and create job folder", "Last deep check": None}))
check("setup step with no chain step falls to the Monday text", r["source"] == "monday" and r["text"] == "Issue C-ref and create job folder")
r = go(job(**{"Next action": "", "Last deep check": None}))
check("nothing anywhere: empty text", r["text"] == "" and r["kind"] is None)
r = go(job(**{"Next action": "Check the draft in Drafts", "Last deep check": None}))
check("a draft Monday text is dropped", r["text"] == "")

check("step_key slug", N.step_key("C900-1", "chase", "Planning Officer (Testville)!") == "C900-1|chase|planning-officer-testville"
      and len(N.step_key("C900-1", "chase", "x" * 80).split("|")[2]) == 40)

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

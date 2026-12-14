"""Checks for "please use these email addresses" emails (no data, no network): python tests/test_contact_updates.py
- mail_layer.contact_requests finds each address and its role (accounts, general, a person, stop using)
- an address in a signature, or an email with no ask about addresses, gives nothing
- process() puts them in contact_updates, only for inbound client emails
- the run report lists a client's new addresses under Needs attention
"""
import sys, datetime as dt
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R)); sys.path.insert(0, str(R / "register"))
import mail_layer as ML
import run_report as RR

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

OWN = "banks-surveyors.co.uk"
EMMA = """Hi Jessica

Thank you for sending that through. Please can you amend email addresses for us to the following.

FOR ACCOUNTS, PLEASE USE

accounts@wct.ltd<mailto:accounts@wct.ltd>

 FOR THE  GENERAL, PLEASE USE

 office@wct.ltd<mailto:office@wct.ltd>

 FOR THE ATTENTION OF EMMA PLEASE USE

emma@wct.ltd<mailto:emma@wct.ltd>

 FOR THE ATTENTION OF JACK PLEASE USE

jack@wct.ltd<mailto:jack@wct.ltd>


Kind regards

Emma Thornton
W C Thornton & Son Ltd"""

got = {a: r for r, a, _ in ML.contact_requests(EMMA, OWN)}
check("C12: four addresses, once each", len(got) == 4)
check("C12: accounts", got.get("accounts@wct.ltd") == "accounts")
check("C12: general", got.get("office@wct.ltd") == "general")
check("C12: Emma and Jack by name", got.get("emma@wct.ltd") == "Emma" and got.get("jack@wct.ltd") == "Jack")

stop = dict((a, r) for r, a, _ in ML.contact_requests("We no longer use old@farm.com, please send everything to office@farm.com from now on.", OWN))
check("no longer use -> stop using; the new one is general", stop == {"old@farm.com": "stop using", "office@farm.com": "general"})
check("accountant for invoices -> accounts",
      [r for r, a, _ in ML.contact_requests("Could you send the invoice to our accountant, sarah@smithaccs.co.uk please", OWN)] == ["accounts"])
check("new email address -> general (from the local part)",
      [r for r, a, _ in ML.contact_requests("Our new email address is hello@greenfarm.co.uk\n\nMany thanks\nSue", OWN)] == ["general"])
check("signature address after an unrelated ask: nothing",
      ML.contact_requests("Please can you send me the map by Friday?\n\nThanks\nJohn\njohn.smith@gmail.com", OWN) == [])
check("an address copied in, no ask: nothing", ML.contact_requests("See attached. I have copied in tom@agent.co.uk.\nRegards", OWN) == [])
check("our own addresses are never a client's", ML.contact_requests("Please use jessica@banks-surveyors.co.uk for this", OWN) == [])

# process(): inbound client emails only
msg = dict(id="m1", conversation_id="x", mailbox="jessica@" + OWN, folder="Inbox", sent="2026-12-10T13:58:33Z", received="2026-12-10T13:58:51Z",
           frm="emma@wct.ltd", frm_name="Emma Thornton", to=["jessica@" + OWN], cc=[], subject="Re: C12-21- Capital Grant Offer", body=EMMA,
           is_draft=False, is_read=True, has_attachments=False, attachments=[], importance="normal", categories=[], flag="")
out = dict(msg, id="m2", frm="jessica@" + OWN, frm_name="Jessica", to=["emma@wct.ltd"])
jobs = {"C12-21": dict(client="C12", service="Grants", names=set(), words=set(), files=[], stage="", status="Active", row={})}
clients = {"C12": dict(emails={"jacknook@btconnect.com"}, names=["W C Thornton & Son Ltd"], postcode="", row={})}
conf = dict(own_domain=OWN, aliases=[], keywords=[], roles=[], cadence={"default": 14}, deep_check_per_run=0, rules={})
res = ML.process({"m1": msg, "m2": out}, jobs, clients, conf, dt.date(2026, 12, 14))
cu = res["contact_updates"]
check("process: four rows, all from Emma's email to C12", len(cu) == 4 and {r["message_id"] for r in cu} == {"m1"} and {r["client_ref"] for r in cu} == {"C12"})

# run report
old = {"Clients": (["Client ref", "Email"], [{"Client ref": "C12", "Email": "jacknook@btconnect.com"}])}
new = {"Clients": (["Client ref", "Email", RR.CONTACT_COL],
                   [{"Client ref": "C12", "Email": "office@wct.ltd", RR.CONTACT_COL: "general: office@wct.ltd; accounts: accounts@wct.ltd (Emma Thornton, 10 Dec 2026)"}])}
ch = RR.compare(old, new, dt.date(2026, 12, 14))
md, _ = RR.render(ch, {"status": "test"})
att = md.split("## Needs attention")[1].split("##")[0]
check("report: C12's addresses under Needs attention", "C12 told us which email addresses to use" in att and "accounts@wct.ltd" in att)

print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)

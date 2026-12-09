"""test_calls.py - recorded phone calls become linked evidence; card details never get through (no data, no network):
python tests/test_calls.py
"""
import sys, re, copy, datetime as dt
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R)); sys.path.insert(0, str(R / "cards"))
import calls as C
import mail_layer as ML
from common import mailbox_chip

def check(ok, name):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok: raise SystemExit(1)

OWN = "banks-surveyors.co.uk"
NOTE = """# Call 04 Dec 2026 09:28 with 07700 900461

| | |
|---|---|
| Date | Friday 04 December 2026 |
| Time | 09:28 |
| Length | 05:51 |
| Other party | 07700 900461 |
| Line | Jessica Boulton |
| Direction | Outbound |
| Recording file | from_202_to_07700900461_cr_2026_Dec_04_09_28_54.mp3 |

## Summary

Jessica rang Ann Example about the barn conversion application. Ann will send the bat survey by Friday.

## Action items

- Ann to send the bat survey.

## Key details

- **Property / land:** Example Farm

## Transcript (reviewed by Claude)

**[00:10] Jessica:** What is the long card number?

**[00:15] Ann:** 4929 1234 5678 9012

**[00:20] Jessica:** And the expiry?

**[00:22] Ann:** 0431

**[00:25] Jessica:** Security?

**[00:26] Ann:** 185.
"""
NAME = "2026-12-04 0928 - Jessica - 07700 900461.md"

# 1 parsing
c = C.parse(NAME, NOTE)
check(c["phone"] == "07700900461" and c["staff"] == "Jessica" and c["direction"] == "outbound" and c["date"] == "2026-12-04", "the table and file name give number, staff, direction and date")
check(c["summary"].startswith("Jessica rang Ann") and "bat survey" in c["actions"] and "Example Farm" in c["details"], "summary, action items and key details are read")
check(C.parse("2026-11-16 - Daily index.md", "x") is None, "the daily index is not a call")
inb = C.parse("2026-11-20 1445 - unknown number.md", NOTE.replace("| Direction | Outbound |\n", "").replace("from_202_to_07700900461", "from_07700900461_to_202"))
check(inb["direction"] == "inbound", "direction from the recording file name when the table has none")
check(C.norm_phone("+44 7700 900461") == "07700900461" and C.norm_phone("(01632) 960555") == "01632960555" and C.norm_phone("202") == "", "phone numbers are normalised")

# 2 card details never get through
red = C.redact(C._section(NOTE, "Transcript"))
check("4929" not in red and "0431" not in red and "185" not in red and "[00:26]" in red, "card number, expiry and security code are removed; time stamps stay")
m = C.to_message("ID1", NAME, NOTE, OWN)
check(m["body"].count("4929") == 0 and "bat survey" in m["body"], "a reviewed call keeps its summary, never the transcript")
raw = C.to_message("ID2", NAME, NOTE.split("## Summary")[0] + "## Transcript\n\n" + C._section(NOTE, "Transcript"), OWN)
check("not yet reviewed" in raw["body"] and not re.search(r"4929|0431|\b185\b", raw["body"]), "an unreviewed call uses the start of the transcript, card details removed")

# 3 as a mail-store entry
check(m["id"] == "call:ID1" and m["mailbox"] == "calls" and m["frm"] == "jessica@" + OWN and m["to"] == ["tel:07700900461"], "an outbound call is from our staff member to the number")
mi = C.to_message("ID3", NAME, NOTE.replace("Outbound", "Inbound"), OWN)
check(mi["frm"] == "tel:07700900461" and mi["to"] == ["jessica@" + OWN], "an inbound call is from the number to our staff member")
own = C.own_phone_map("07700 900461=luke", OWN)
check(C.to_message("ID4", NAME, NOTE, OWN, own)["to"] == ["luke@" + OWN], "a call to one of our own mobiles is internal")
check(mailbox_chip("calls") == "CALL", "cards show calls as CALL")

# 4 phone book: clients only, never shared or our own numbers
book = C.phone_book([{"Client ref": "C1", "Phone": "07700 900461 / 01632 960001"}, {"Client ref": "C2", "Phone": "01632 960001"}],
                    [dict(job_ref="C3-1", phone="07700 900123", role="client"), dict(job_ref="C4-1", phone="01632 960555", role="council")],
                    own_phones={"07700900999"})
check(book == {"tel:07700900461": "C1", "tel:07700900123": "C3"}, "client numbers only; a number on two clients and council numbers are left out")

# 5 linking: the number links the call like a client's email; an organisation's name is not a property name
jobs = {"C1-1": dict(client="C1", service="Planning", status="Active", files=[], words={"example farm"}, known_refs=[]),
        "C9-1": dict(client="C9", service="Planning", status="Active", files=[], words={"lancashire county council"}, known_refs=[])}
clients = {"C1": dict(emails={"tel:07700900461"}, postcode=""), "C9": dict(emails=set(), postcode="")}
cfg = dict(own_domain=OWN, aliases=[], keywords=[], roles=[], cadence={"default": 14}, deep_check_per_run=0, rules={})
res = ML.process({m["id"]: copy.deepcopy(m)}, jobs, clients, cfg, dt.date(2026, 12, 8))
check(res["links"]["call:ID1"][0] == "C1-1", "a call from a client's number links to the client's only live job")
other = dict(C.to_message("ID5", "2026-12-04 0928 - Jessica - 01632 960555.md", NOTE.replace("07700 900461", "01632 960555").replace("Example Farm", "Lancashire County Council"), OWN))
res = ML.process({other["id"]: other}, jobs, clients, cfg, dt.date(2026, 12, 8))
check(res["links"]["call:ID5"][0] != "C9-1", "a council's name in a folder name does not pull its calls onto that job")
print("ALL PASS")

"""Sender labels: "who → whom" for every email, from its headers. Made-up people.
Run from the emailsync folder: python tests/test_senders.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from shared import senders as S

OWN = "example.org"
ROLES = {"jane@gmail.com": "client?", "planning@fylde.gov.uk": "council (Fylde)", "sam@law.co.uk": "solicitor",
         "x@nowhere.com": "other", "luke@example.org": "internal", "jessica@example.org": "internal",
         "info@example.org": "internal", "tel:07700900461": "client"}
role = lambda a: ROLES.get(a, "other")
book = S.name_book([{"frm": "jane@gmail.com", "frm_name": "Tucker, Jane"},
                    {"frm": "planning@fylde.gov.uk", "frm_name": "'Planning Team'"}])
staff = ["Maxwell", "Jessica", "Luke", "Josh"]
lab = lambda m: S.label(m, role, book, OWN, staff)

assert lab({"frm": "jane@gmail.com", "frm_name": "Tucker, Jane", "to": ["luke@example.org"], "mailbox": "luke@example.org"}) == "Jane Tucker (client) → Luke"
assert lab({"frm": "luke@example.org", "to": ["planning@fylde.gov.uk"]}) == "Luke → Planning Team (council, Fylde)"
assert lab({"frm": "jessica@example.org", "to": ["sam@law.co.uk", "jane@gmail.com", "x@nowhere.com", "luke@example.org"]}) \
    == "Jessica → sam@law.co.uk (solicitor), Jane Tucker (client) and 1 other"
assert lab({"frm": "luke@example.org", "to": ["jessica@example.org"]}) == "Luke → Jessica"
# a shared office address is not a person; an unknown sender has no invented type
assert lab({"frm": "info@example.org", "to": ["x@nowhere.com"]}) == "Our office → x@nowhere.com"
assert lab({"frm": "x@nowhere.com", "frm_name": "Pat Lee", "to": ["info@example.org"], "cc": [], "mailbox": "josh@example.org"}) == "Pat Lee → Our office"
# a former colleague, not on the staff list, is still named
assert lab({"frm": "eleanor@example.org", "to": ["jane@gmail.com"]}) == "Eleanor → Jane Tucker (client)"
# copied in only: the mailbox it was found in
assert lab({"frm": "x@nowhere.com", "frm_name": "Pat Lee", "to": [], "mailbox": "josh@example.org"}) == "Pat Lee → Josh"
# phone calls: the number is never shown
assert lab({"frm": "tel:07700900461", "frm_name": "", "to": ["luke@example.org"]}) == "the client → Luke"
assert lab({"frm": "luke@example.org", "to": ["tel:07700900999"]}) == "Luke → phone caller"
assert lab({"frm": "", "to": []}) == ""

# the three places it shows
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cards"))
import to_register, mail_layer
from register import tasks
ups = tasks.updates_by_job([{"Job ref": "C9-1", "Date": "2026-12-01", "Event": "email in", "Detail": "Access",
                             "Who / party": "client", "From → to": "Jane Tucker (client) → Luke"}], lambda v: v)
assert ups["C9-1"][0]["what"] == "Email in, Jane Tucker (client) → Luke: Access", ups
assert to_register._who({"cites": ["E1", "F1", "E2", "E1"]}, {"E1": "A → B", "E2": "B → A"}) == " [A → B; B → A]"
assert to_register._who({"cites": ["F1"]}, {}) == ""
print("ALL PASS")

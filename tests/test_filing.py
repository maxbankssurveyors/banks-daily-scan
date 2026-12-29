"""test_filing.py - marketing and personal emails stay off jobs (no data, no network): python tests/test_filing.py
- the firm's own postcodes, and a postcode two clients share, never file an email
- a guessed link never makes a stranger a job contact
- an old contact of no known kind is not trusted until a firm link names them again
"""
import sys, datetime as dt
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R))
import mail_layer as ML

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

OWN = "example.org"
def msg(i, frm, to, subject, body=""):
    return dict(id=i, internet_id=i, conversation_id=i, mailbox="luke@" + OWN, folder="Inbox", sent="2026-12-01", received="2026-12-01",
                frm=frm, frm_name="", to=to, cc=[], subject=subject, body=body, is_draft=False, is_read=True, attachments=[],
                importance="normal", categories=[])
job = lambda c: dict(client=c, service="Valuation", status="Active", files=[], words=set(), known_refs=[], last_activity="2026-12-01", names=[])
jobs = {"C900-1": job("C900"), "C901-1": job("C901")}
clients = {"C900": dict(emails={"farmer@example.com"}, postcode="ZZ1 1ZZ"), "C901": dict(emails=set(), postcode="ZZ2 2ZZ")}
conf = dict(own_domain=OWN, aliases=[], keywords=[], roles=[], cadence={}, rules={}, contact_job={}, link_overrides={},
            deep_check_per_run=0, not_postcodes={"ZZ1 1ZZ"})
store = {m["id"]: m for m in [
    msg("shop", "offers@shop.example", ["luke@" + OWN], "15% off", "Delivering to ZZ1 1ZZ"),
    msg("guess", "news@gym.example", ["luke@" + OWN], "Race day", "Venue ZZ2 2ZZ"),
    msg("firm", "builder@build.example", ["luke@" + OWN], "C901-1 quote")]}
res = ML.process(store, jobs, clients, conf, dt.date(2026, 12, 2))
rows = {r["message_id"]: r for r in res["messages"]}
check("the office postcode files nothing", not rows["shop"]["job_ref"])
check("another client postcode still files", rows["guess"]["job_ref"] == "C901-1")
who = {c["email"] for c in res["contacts"]}
check("a firm link makes a contact", "builder@build.example" in who)
check("a guessed link makes no contact of a stranger", "news@gym.example" not in who)

check("a postcode two clients share is found", ML.shared_postcodes([("C1", "zz3 3zz"), ("C2", "ZZ3 3ZZ"), ("C1", "ZZ4 4ZZ"), ("C1", "ZZ4 4ZZ")]) == {"ZZ3 3ZZ"})

prev = [dict(job_ref="C900-1", email=e, role=r) for e, r in [("news@gym.example", "other"), ("sale@gmail.com", "client?"),
        ("sam@law.example", "solicitor")]]
check("old contacts: known kinds only", [c["email"] for c in ML.trusted_contacts(prev)] == ["sam@law.example"])

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

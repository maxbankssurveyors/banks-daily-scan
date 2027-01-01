"""test_link_evidence.py - a weak rule never puts another client's email on a job (made-up data, no network):
python tests/test_link_evidence.py
A contact seen on one job (council officer, utility, agent) is not enough on its own: the email must say something
about that job's client, and evidence for another client beats or blocks the weak link."""
import sys, datetime as dt
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import mail_layer as ML

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

OWN = "example.org"
OFFICER, AGENT, PAT, SAM = "officer@council.example.test", "agent@agents.example.test", "pat@example.test", "sam@example.test"
jobs = {"C900-1": dict(client="C900", service="Planning", status="Active", words={"test hill farm"}, names=["C900-1 - Test Hill Farm"], files=[], known_refs=[]),
        "C901-1": dict(client="C901", service="Planning", status="Active", words={"sample brook barn"}, names=["C901-1 - Sample Brook Barn"], files=[], known_refs=[]),
        "C901-2": dict(client="C901", service="Valuation", status="Active", words=set(), names=[], files=[], known_refs=[])}
clients = {"C900": dict(emails={PAT}, postcode="ZZ1 1AA", row={"names": "Pat Testerson"}),
           "C901": dict(emails={SAM}, postcode="ZZ2 2BB", row={"names": "Sam Otherby"})}
def ctx(**kw):
    c = dict(jobs=jobs, clients=clients, aliases=[], ref_index={"3/2027/0001": {"C900-1"}, "3/2027/0002": {"C901-1", "C901-2"}},
             contact_job={OFFICER: "C900-1", AGENT: "C900-1"}, addr_client={PAT: "C900", SAM: "C901"},
             word_job={"test hill farm": "C900-1", "sample brook barn": "C901-1"}, postcode_client={"ZZ1 1AA": "C900", "ZZ2 2BB": "C901"},
             roles=[("council.example.test", "council")], classify=None, today=dt.date(2027, 1, 4), own=OWN)
    c["tokens"] = lambda j: frozenset(jobs[j]["words"]); c.update(kw); return c
def msg(frm=OFFICER, subject="Hello", body="", to=None, **k):
    return dict(dict(frm=frm, to=to or ["staff@" + OWN], cc=[], subject=subject, body=body, attachments=[]), **k)
link = lambda m, **kw: ML.link_message(m, ctx(**kw))
on_job = lambda lk, j="C900-1": lk[0] == j and lk[3] in ("high", "medium")

check("a council officer's email about nothing of this job is only low", link(msg(body="Please see my note."))[3] in ("low", "none"))
check("an unknown planning application on another place is only low", link(msg(subject="Application 3/2027/0999 - Mock Lane"))[3] in ("low", "none"))
check("a shared agent's email naming nobody we know is only low", link(msg(AGENT, body="Mrs Nobody's barn."))[3] in ("low", "none"))
lk = link(msg(body="About Sample Brook Barn."))
check("naming another client's place goes to that client, not the contact's job", lk[1] == "C901" and not lk[0].startswith("C900"))
lk = link(msg(subject="Application 3/2027/0002"))   # on two jobs of another client
check("another client's council reference blocks the contact link", not on_job(lk))
check("... and blocks a property name of someone else", not on_job(link(msg(frm="x@other.example.test", subject="3/2027/0002", body="next to Test Hill Farm"))))
lk = link(msg(OFFICER, to=[SAM]))
check("another client's own address beats a job contact", lk[1] == "C901" and "client address" in lk[2])
lk = link(msg(AGENT, to=["staff@" + OWN], cc=[SAM]))
check("... also when copied in", lk[1] == "C901")

# legitimate matches still link
check("contact naming the job's place links", on_job(link(msg(body="Re Test Hill Farm."))))
check("contact giving the client's surname links", on_job(link(msg(body="Your client Mr Testerson."))))
check("contact giving the client's postcode links", on_job(link(msg(body="Site at ZZ1 1AA."))))
check("contact giving the job's council reference links", on_job(link(msg(subject="3/2027/0001"))))
check("the client's own email links", on_job(link(msg(PAT))))
check("a private address seen on the job (family) still links", on_job(link(msg("kin@gmail.com"), contact_job={"kin@gmail.com": "C900-1"})))
check("a client's phone number still links", on_job(link(msg("tel:07000000000"), contact_job={"tel:07000000000": "C900-1"})))
check("a staff answer still links", on_job(link(msg(match_by="staff", match_job="C900-1"))))

# threads
def thread(second):
    ms = {"a": dict(msg(PAT, subject="C900-1 plans"), conversation_id="t"), "b": dict(second, conversation_id="t")}
    return ML.link_all(ms, ctx())["b"]
check("a reply with nothing in it follows its conversation", on_job(thread(msg(body="Thanks."))))
check("a message in the thread about another client's place does not follow it", not on_job(thread(msg(body="Now, Sample Brook Barn."))))
check("nor one quoting another client's council reference", not on_job(thread(msg("x@other.example.test", subject="3/2027/0002"))))
print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)

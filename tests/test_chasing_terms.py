"""Chaser: one start date, the launch cap, and the one client chase (unsigned terms of business on BanksSign).
No network, no data. Run from the emailsync folder: python tests/test_chasing_terms.py"""
import sys, csv, json, tempfile, datetime as dt
from pathlib import Path
import openpyxl
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "chasing"))
import config as C, candidates, wording, run_chase
from send import Graph, SkipChase
ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

D = dt.date
LUKE = "luke@banks-surveyors.co.uk"
FYLDE = "planning@fylde.gov.uk"
S = dict(C.SETTINGS)

# 1. one start date
check("one start date: CHASE_START is 1 Jan 2027", C.start_date({}) == D(2027, 1, 1) and dict(C.SETTINGS)["chase_start_date"] == C.CHASE_START)
check("the Settings tab can move it", C.start_date({"chase_start_date": "2027-02-01"}) == D(2027, 2, 1))
check("a bad value falls back to CHASE_START", C.start_date({"chase_start_date": "soon"}) == D(2027, 1, 1))
src = (ROOT / "chasing" / "run_chase.py").read_text(encoding="utf-8") + (ROOT / "chasing" / "candidates.py").read_text(encoding="utf-8")
check("no second copy of the start date in run_chase.py or candidates.py", "2027" not in src and "chase_start_date" not in src.split('"""', 2)[-1])

# 2. launch cap
HOL = {D(2027, 1, 1)}
check("before the start: not the launch window", not C.in_launch(S, D(2026, 12, 31), HOL))
check("first working day (4 Jan, 1 Jan a bank holiday) is in it", C.in_launch(S, D(2027, 1, 4), HOL))
check("10th working day (15 Jan) is in it", C.in_launch(S, D(2027, 1, 15), HOL))
check("11th working day (18 Jan) is not", not C.in_launch(S, D(2027, 1, 18), HOL))
check("live in the launch window: 5 a run", C.run_cap(S, D(2027, 1, 4), HOL, live=True) == 5)
check("dry run in the launch window: not held by the launch cap", C.run_cap(S, D(2027, 1, 4), HOL, live=False) == 0)
check("live after the launch window: chase_daily_cap_after (0 = none)", C.run_cap(S, D(2027, 1, 18), HOL, live=True) == 0
      and C.run_cap(dict(S, chase_daily_cap_after="12"), D(2027, 1, 18), HOL, live=True) == 12)
many = [dict(job_ref=f"C{i}-1", role="council", to=f"o{i}@x.gov.uk") for i in range(8)]
check("cap 0 sends all", len(candidates.apply_caps(many, S, cap=0)[0]) == 8)
check("cap 5 holds the rest", [len(x) for x in candidates.apply_caps(many, S, cap=5)] == [5, 3])
d = Path(tempfile.mkdtemp())
(d / "settings.csv").write_text("setting,value\nauto_chase,on\nchase_daily_cap,25\n", encoding="utf-8")
C.ensure_config(d)
check("a register on the old shipped 25 moves to the launch cap 5", C.settings(d)["chase_daily_cap"] == "5" and C.settings(d)["chase_daily_cap_after"] == "0")
(d / "settings.csv").write_text("setting,value\nchase_daily_cap,25\nchase_daily_cap_after,0\n", encoding="utf-8")
C.ensure_config(d)
check("25 set on purpose after the launch cap exists is kept", C.settings(d)["chase_daily_cap"] == "25")
check("terms chasing is off by default", C.settings(d)["chase_terms"] == "off" and C.settings(d)["chase_terms_days"] == "2")

# 3. unsigned terms of business
TODAY = D(2027, 1, 11)   # a Monday
CLIENT = "farmer@gmail.com"
def job(ref="C5-1", status="Active", pause="", lo=""):
    return {"Job ref": ref, "Job status": status, "Priority score": 10, "Pause chasing": pause, "Last outbound (date | to | role)": lo}
def master(jobs=None, timeline=None, log=None, contacts=None):
    jobs = jobs if jobs is not None else [job()]
    return dict(jobs={j["Job ref"]: j for j in jobs}, timeline=timeline or {}, contacts=contacts or {}, names={}, log=log or [])
def signer(pos=1, name="Alan Farmer", email=CLIENT, status="waiting", emailed="2027-01-07T10:00:00Z", turn=True):
    return dict(position=pos, name=name, email=email, status=status, emailed_at=emailed, turn=turn, link=f"https://sign.banks-surveyors.co.uk/s/e1/{pos}/mac")
def env(title="Terms of business", status="out", ref="C5-1", signers=None, notify="email", sender=LUKE, expires="2027-02-06T10:00:00Z"):
    return dict(id="e1", job_ref=ref, title=title, status=status, notify=notify, sender_email=sender, expires_at=expires,
                signers=signers if signers is not None else [signer()])
def terms(m, envs, today=TODAY, log=(), dnc=()):
    return candidates.find_terms(m, envs, S, [LUKE], today, do_not_chase=dnc, extra_log=log)

due, st, sk = terms(master(), [env()])
check("terms out, signing email Thu 7 Jan: chased Mon 11 Jan (2 working days)", len(due) == 1 and due[0]["to"] == CLIENT and due[0]["mailbox"] == LUKE
      and due[0]["role"] == C.TERMS_ROLE and due[0]["chase_no"] == 1 and due[0]["first_name"] == "Alan")
due, st, _ = terms(master(), [env()], today=D(2027, 1, 8))
check("not before 2 working days; the Jobs column says when", not due and "due 2027-01-11" in st["C5-1"][0])
log1 = [dict(mode="sent", job_ref="C5-1", role=C.TERMS_ROLE, to=CLIENT, run_at="2027-01-11T06:00:00Z")]
due, st, _ = terms(master(log=log1), [env()], today=D(2027, 1, 12))
check("next terms chase 2 working days after the last one", not due and "chase 2 due 2027-01-13" in st["C5-1"][0])
due, *_ = terms(master(log=log1), [env()], today=D(2027, 1, 13))
check("then chase 2", len(due) == 1 and due[0]["chase_no"] == 2)
for s_ in ("completed", "declined", "voided"):
    due, st, sk = terms(master(), [env(status=s_)])
    check(f"terms {s_}: never chased", not due and not st and not sk)
due, *_ = terms(master(), [env(signers=[signer(status="signed", turn=False)])])
check("signer has signed: not chased", not due)
due, *_ = terms(master(), [env(signers=[signer(status="declined", turn=False)])])
check("signer declined: not chased", not due)
# only the pending signer, never another client address
two = [signer(1, "Alan Farmer", CLIENT, "signed", turn=False), signer(2, "Beth Farmer", "beth@farm.example", "waiting")]
due, *_ = terms(master(contacts={"C5-1": [dict(email="other@farm.example", role="client", last_seen="2027-01-05")]},
                       jobs=[job(lo=f"2027-01-05 | other@farm.example | client")]), [env(signers=two)])
check("only the signer whose turn it is, from the envelope", len(due) == 1 and due[0]["to"] == "beth@farm.example" and due[0]["first_name"] == "Beth")
order = [signer(1, "Alan Farmer", CLIENT, "waiting", turn=True), signer(2, "Beth Farmer", "beth@farm.example", "waiting", turn=False)]
due, *_ = terms(master(), [env(signers=order)])
check("signer 2 waits for signer 1: only signer 1 chased", [x["to"] for x in due] == [CLIENT])
due, *_ = terms(master(), [env(signers=[signer(1, status="signed", turn=False), signer(2, "Luke Banks", LUKE, "waiting")])])
check("Banks countersigning: no chase", not due)
due, *_ = terms(master(), [env(signers=[signer(email="")])])
check("no email for the signer: no chase", not due)
# guards kept
due, *_ = terms(master(), [env(title="Farm business tenancy - Glebe Farm")])
check("only terms of business: no other agreement chased", not due)
due, *_ = terms(master(), [env(title="Terms of business and form of appointment - Glebe Farm")])
check("terms of business with a form of appointment: chased", len(due) == 1)
due, *_ = terms(master([job(status="Quiet (3-12 months)")]), [env()])
check("job not Active: not chased", not due)
due, *_ = terms(master([]), [env()])
check("job not on the master: not chased", not due)
due, st, _ = terms(master([job(pause="client on holiday")]), [env()])
check("Pause chasing stops it", not due and st["C5-1"][0].startswith("Paused"))
due, *_ = terms(master(), [env()], dnc=[CLIENT])
check("Do not chase stops it", not due)
due, *_ = terms(master(), [env(sender="someone@banks-surveyors.co.uk")])
check("sent from a mailbox the Chaser does not use: not chased", not due)
due, *_ = terms(master(), [env(notify="none")])
check("BanksSign never emailed the signer (link sent by hand): not chased", not due)
due, *_ = terms(master(), [env(expires="2027-01-08T10:00:00Z")])
check("link expired: not chased", not due)
due, *_ = terms(master([job("C5-1", status="Complete"), job("C5-2")]), [env(ref="C5")])
check("client-level terms (C5): chased while one of the client's jobs is Active", len(due) == 1 and due[0]["status_refs"] == ["C5-2"])
due, *_ = terms(master([job("C5-1", status="Complete")]), [env(ref="C5")])
check("client-level terms, no Active job: not chased", not due)
# the client exception is terms only: a client wait on the Timeline is still never chased
ev = dict(event="email out", date=D(2027, 1, 1), party="client", mailbox=LUKE, folder="Sent Items", message_id="m1", detail="C5-1 site visit")
due, *_ = candidates.find(master([job(lo=f"2027-01-01 | {CLIENT} | client")], {"C5-1": [ev]}), C.cadence(Path(tempfile.mkdtemp())), S, [LUKE], TODAY)
check("a client on the Timeline is still never chased", not due)

# 4. wording: fixed, with the signing link, never a third-party wording
due, *_ = terms(master(log=log1), [env()], today=D(2027, 1, 13))
text, html = wording.render(due[0], [], [])
check("terms wording: title, date, link", "Terms of business I sent you on 7th January" in text and "https://sign.banks-surveyors.co.uk/s/e1/1/mac" in text
      and 'href="https://sign.banks-surveyors.co.uk/s/e1/1/mac"' in html and text.startswith("Good Morning Alan"))
check("chase 2 still the terms wording, not a third party's", "our client" not in text and "For reference" not in text)
text_c, _ = wording.render(dict(due[0], our_text="Could you sign?"), [dict(role="terms", chase_no="1", text="{greeting}\\n\\nPlease sign the {title}: {link}")], [])
check("Chase wording tab row 'terms' wins; nothing quoted from the email", "Please sign the Terms of business:" in text_c and "Could you sign?" not in text_c)

# 5. Graph: reply in the BanksSign thread, To = the signer only
class FakeGraph(Graph):
    def __init__(self, thread): super().__init__(lambda: "t"); self.calls = []; self._thread = thread
    def _call(self, method, url, **kw):
        self.calls.append((method, url, kw))
        if method == "GET" and url.endswith("/mailFolders/sentitems/messages"):
            return {"value": [dict(id="s0", toRecipients=[{"emailAddress": {"address": "someone@else.example"}}], sentDateTime="2027-01-08T10:00:00Z"),
                              dict(id="s1", toRecipients=[{"emailAddress": {"address": CLIENT}}], sentDateTime="2027-01-07T10:00:00Z")]}
        if method == "GET" and url.endswith("/messages/s1"):
            return dict(id="s1", conversationId="cv", sentDateTime="2027-01-07T10:00:00Z", uniqueBody={"content": "Please sign"})
        if method == "GET": return {"value": self._thread}
        if url.endswith("/createReply"): return {"id": "draft1", "body": {"content": "<html><body><p>quoted</p></body></html>"}}
        return {}
mine = dict(id="s1", isDraft=False, sentDateTime="2027-01-07T10:00:00Z")
due, *_ = terms(master(), [env()])
fg = FakeGraph([mine]); fg.send(LUKE, due[0], "<div>chase</div>", None)
patch = next(kw["json"] for m_, u, kw in fg.calls if m_ == "PATCH")
check("terms chase replies to the signing email sent to the signer", any(u.endswith("/messages/s1/createReply") for m_, u, kw in fg.calls))
check("To is the signer only; no Cc or Bcc", [r["emailAddress"]["address"] for r in patch["toRecipients"]] == [CLIENT] and not patch["ccRecipients"] and not patch["bccRecipients"])
due, *_ = terms(master(), [env()])
fg = FakeGraph([mine, dict(id="r1", isDraft=False, sentDateTime="2027-01-08T09:00:00Z", **{"from": {"emailAddress": {"address": CLIENT}}})])
try: fg.send(LUKE, due[0], "<div>chase</div>", None); check("the client replied in the thread: not chased", False)
except SkipChase: check("the client replied in the thread: not chased", not any(m_ == "POST" for m_, u, kw in fg.calls))

# 6. whole step: terms off by default, on with the feed, the launch cap on live sends only
out = Path(tempfile.mkdtemp()); cfgd = Path(tempfile.mkdtemp())
wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Jobs"
cols = list(job().keys()); ws.append(cols)
for i in range(8): ws.append(list(job(f"C{i}-1", lo=f"2026-12-01 | o{i}@fylde.gov.uk | council (Fylde)").values()))
ws.append(list(job("C5-1").values()))
ws = wb.create_sheet("Timeline"); ws.append(["Job ref", "Date", "Event", "Detail", "Who / party", "Mailbox", "Folder", "isDraft", "Message id"])
for i in range(8): ws.append([f"C{i}-1", "2026-12-01", "email out", f"C{i}-1 application", "council (Fylde)", LUKE, "Sent Items", "False", f"m{i}"])
wb.save(out / "live.xlsx")
(out / C.TERMS_FEED).write_text(json.dumps({"agreements": [env()]}), encoding="utf-8")
sent = []
class OkGraph:
    def check(self, mb, d): return {"id": "x"}
    def send(self, mb, d, html, at, checked=None): sent.append(d["to"]); return "new"
run_chase.bank_holidays = lambda: set(HOL)
def step(now): return run_chase.chase_step(out, cfgd, out / "live.xlsx", {"MAILBOXES": LUKE}, None, lambda s: None, now=now, allow_send=True, graph=OkGraph())
def log_rows(): return list(csv.DictReader(open(out / "chase_log.csv", encoding="utf-8")))
res = step(dt.datetime(2027, 1, 11, 6, tzinfo=dt.timezone.utc))
check("terms off (default): no terms chase, even with the feed", all(r["role"] != C.TERMS_ROLE for r in log_rows()) and res["due"] == 8)
check("dry run (default) is not held by the launch cap", res["would send"] == 8 and res["held"] == 0 and not sent)
(cfgd / "settings.csv").write_text((cfgd / "settings.csv").read_text().replace("chase_terms,off", "chase_terms,on"), encoding="utf-8")
res = step(dt.datetime(2027, 1, 11, 6, tzinfo=dt.timezone.utc))
tr = [r for r in log_rows() if r["role"] == C.TERMS_ROLE]
check("terms on: one would-send row to the signer", len(tr) == 1 and tr[0]["to"] == CLIENT and tr[0]["chase_no"] == "1" and res["due"] == 9)
(out / C.TERMS_FEED).unlink()
said = []
run_chase.chase_step(out, cfgd, out / "live.xlsx", {"MAILBOXES": LUKE}, None, said.append, now=dt.datetime(2027, 1, 11, 6, tzinfo=dt.timezone.utc), allow_send=True, graph=OkGraph())
check("terms on but no feed: says so, chases no terms", any("no BanksSign feed" in x for x in said) and all(r["role"] != C.TERMS_ROLE for r in log_rows()))
(out / C.TERMS_FEED).write_text(json.dumps({"agreements": [env()]}), encoding="utf-8")
(cfgd / "settings.csv").write_text((cfgd / "settings.csv").read_text().replace("auto_chase,dry-run", "auto_chase,on"), encoding="utf-8")
res = step(dt.datetime(2026, 12, 18, 6, tzinfo=dt.timezone.utc))
check("auto_chase on before the start date: nothing sent", not res["sending"] and not sent)
res = step(dt.datetime(2027, 1, 11, 6, tzinfo=dt.timezone.utc))
check("live in the launch window: 5 sent, 4 held", res["sent"] == 5 and res["held"] == 4 and len(sent) == 5)
(out / C.TERMS_FEED).write_text(json.dumps({"agreements": [env(signers=[signer(status="signed", turn=False)], status="completed")]}), encoding="utf-8")
n = len(sent); res = step(dt.datetime(2027, 1, 19, 6, tzinfo=dt.timezone.utc))
check("terms signed: no more terms chases", CLIENT not in sent[n:])
check("after the launch window: no run cap", res["held"] == 0)

# the board keeps its chase tasks until live chasing starts: auto_chase=on before the start date counts as dry-run
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from register import tasks as _T
_d = Path(tempfile.mkdtemp()); (_d / "settings.csv").write_text("setting,value\nauto_chase,on\nchase_start_date,2027-01-01\n", encoding="utf-8")
check("board: auto_chase on before the start date keeps chase tasks", _T.chaser_mode(_d, dt.date(2026, 12, 20)) == "dry-run")
check("board: from the start date the Chaser covers its chases", _T.chaser_mode(_d, dt.date(2027, 1, 4)) == "on")

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)


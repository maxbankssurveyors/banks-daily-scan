"""Automatic chasing checks. No network, no data. Run from the emailsync folder: python tests/test_chasing.py
Everything the chaser decides comes from the master spreadsheet (the job Timelines say who we wait on), so the
fixtures are small master workbooks."""
import sys, csv, tempfile, datetime as dt
from pathlib import Path
import requests, openpyxl
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "chasing"))
import config as C, candidates, wording, run_chase
from send import Graph, SkipChase, send_time
ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

TODAY = dt.date(2026, 12, 3)   # a Thursday
LUKE = "luke@banks-surveyors.co.uk"
FYLDE = "planning@fylde.gov.uk"
COUNCIL = "council (Fylde)"

def job(ref="C1-1", status="Active", lo=f"2026-11-18 | {FYLDE} | {COUNCIL}", pause="", priority=50):
    return {"Job ref": ref, "Job status": status, "Priority score": priority, "Pause chasing": pause, "Last outbound (date | to | role)": lo}

def ev(event="email out", date="2026-11-18", party=COUNCIL, mailbox=LUKE, folder="Sent Items", mid="m1", detail="C1-1 planning application"):
    return dict(event=event, date=dt.date.fromisoformat(date), party=party, mailbox=mailbox, folder=folder, message_id=mid, detail=detail)

def master(jobs=None, timeline=None, contacts=None, log=None):
    jobs = jobs if jobs is not None else [job()]
    return dict(jobs={j["Job ref"]: j for j in jobs}, timeline=timeline if timeline is not None else {"C1-1": [ev()]},
                contacts=contacts or {}, names={FYLDE: "Sam Officer"}, log=log or [])

CAD = C.cadence(Path(tempfile.mkdtemp())); S = dict(C.SETTINGS)
def run(m, dnc=(), extra_log=()):
    return candidates.find(m, CAD, S, [LUKE], TODAY, do_not_chase=dnc, extra_log=extra_log)

# 1. the Timeline says we are waiting: our email out, nothing back from them since
due, st, sk = run(master())
check("waiting on the council per the Timeline: chased", len(due) == 1 and due[0]["to"] == FYLDE and due[0]["first_name"] == "Sam")
check("reply to the Timeline email, from its mailbox, with its subject", due[0]["chased_message_id"] == "m1" and due[0]["mailbox"] == LUKE and due[0]["subject"] == "C1-1 planning application")
due, *_ = run(master(timeline={"C1-1": [ev(), ev("email in", "2026-11-20", mid="i1")]}))
check("they emailed back after: not chased", not due)
due, *_ = run(master(timeline={"C1-1": [ev(), ev("email in", "2026-11-18", mid="i1")]}))
check("they emailed the same day (dates only): treated as answered", not due)
due, *_ = run(master(timeline={"C1-1": [ev("email in", "2026-11-10", mid="i1"), ev()]}))
check("their email before ours does not stop it", len(due) == 1)
due, *_ = run(master(timeline={"C1-1": [ev(), ev("email in", "2026-11-25", party="client", mid="i1")]}))
check("the client writing since does not hide the council wait", len(due) == 1)
due, st, _ = run(master(timeline={"C1-1": [ev(date="2026-11-25")]}, jobs=[job(lo=f"2026-11-25 | {FYLDE} | {COUNCIL}")]))
check("not before the cadence; the Jobs column says when", not due and "due 2026-12-09" in st["C1-1"][0])
# 2. address: Jobs Last outbound when it is that email, otherwise the party's contact on Job contacts
due, *_ = run(master([job(lo="2026-11-25 | farmer@gmail.com | client")], {"C1-1": [ev(), ev(date="2026-11-25", party="client", mid="m2")]},
                     contacts={"C1-1": [dict(email="old@fylde.gov.uk", role=COUNCIL, last_seen="2026-01-01"), dict(email="sam@fylde.gov.uk", role=COUNCIL, last_seen="2026-11-18")]}))
check("address from Job contacts (latest seen) when Last outbound went to someone else", len(due) == 1 and due[0]["to"] == "sam@fylde.gov.uk")
due, *_ = run(master([job(lo="2026-11-25 | farmer@gmail.com | client")], {"C1-1": [ev(), ev(date="2026-11-25", party="client", mid="m2")]}))
check("no address for the party: not chased", not due)
# 3. who and what is never chased
due, *_ = run(master([job(lo="2026-11-18 | farmer@gmail.com | client")], {"C1-1": [ev(party="client")]}))
check("client never chased", not due)
due, *_ = run(master(timeline={"C1-1": [ev(party="other")]}))
check("unknown party ('other') never chased", not due)
due, *_ = run(master([job(lo="2026-11-18 | eco@example.com | ecologist")], {"C1-1": [ev(party="ecologist")]}))
check("any other third party (an ecologist) is chased too", len(due) == 1 and due[0]["to"] == "eco@example.com")
due, *_ = run(master([job(status="Quiet (3-12 months)")]))
check("job not Active on the master not chased", not due)
due, st, _ = run(master([job(pause="client away until Jan")]))
check("Pause chasing column stops it and shows why", not due and st["C1-1"][0].startswith("Paused"))
due, *_ = run(master(), dnc=["@fylde.gov.uk"])
check("Do not chase by domain", not due)
due, *_ = run(master(), dnc=["C1-1"])
check("Do not chase by job ref", not due)
due, *_ = run(master(timeline={"C1-1": [ev(), ev("draft", "2026-11-20", party="draft", folder="Drafts", mid="d1")]}))
check("a draft on the job since our email blocks the chase", not due)
due, *_ = run(master([job(lo=f"2026-11-18 | noreply@fylde.gov.uk | {COUNCIL}")]))
check("no-reply address not chased", not due)
due, *_ = run(master([job(lo=f"2026-06-01 | {FYLDE} | {COUNCIL}")], {"C1-1": [ev(date="2026-06-01")]}))
check("older than the lookback not chased", not due)
due, *_ = run(master(timeline={"C1-1": [ev(mailbox="jessica@banks-surveyors.co.uk")]}))
check("mailbox outside MAILBOXES not used", not due)
due, *_ = run(master(timeline={"C1-1": [ev(detail="Re: Invoice #INV-0335 from Banks Surveyors Limited is due")]}))
check("invoice emails left to Xero's reminders", not due)
# 4. chase numbers and spacing from the master's Chase log
log1 = [dict(mode="sent", job_ref="C1-1", role=COUNCIL, to=FYLDE, run_at="2026-11-25T06:00:00Z")]
due, *_ = run(master(log=log1))
check("next chase spaced from the last chase on the Chase log", not due)
log1 = [dict(mode="sent", job_ref="C1-1", role=COUNCIL, to=FYLDE, run_at="2026-11-18T06:00:00Z")]
due, *_ = run(master(timeline={"C1-1": [ev(date="2026-11-01", mid="m0"), ev()]}, log=log1))
check("second chase: number 2, dated from the first unanswered email", due and due[0]["chase_no"] == 2 and due[0]["first_unanswered"] == "2026-11-01")
log3 = [dict(mode="sent", job_ref="C1-1", role=COUNCIL, to=FYLDE, run_at=f"2026-11-{d}T06:00:00Z") for d in (12, 16, 18)]
due, st, _ = run(master(timeline={"C1-1": [ev(date="2026-11-01", mid="m0"), ev()]}, log=log3))
check("after 3 chases: no email, URGENT phone", not due and st["C1-1"][0].startswith("URGENT: phone council"))
due, *_ = run(master(log=[dict(mode="would send", job_ref="C1-1", role=COUNCIL, to=FYLDE, run_at="2026-11-25T06:00:00Z")]))
check("dry-run rows do not count as chases", due and due[0]["chase_no"] == 1)
due, *_ = run(master(timeline={"C1-1": [ev("email in", "2026-11-10", mid="i1"), ev()]}, log=[dict(mode="sent", job_ref="C1-1", role=COUNCIL, to=FYLDE, run_at="2026-11-01T06:00:00Z")]))
check("chases before their last reply do not count", due and due[0]["chase_no"] == 1)
due, *_ = run(master(), extra_log=[dict(mode="sent", job_ref="C1-1", role=COUNCIL, to=FYLDE, run_at="2026-12-02T06:00:00Z")])
check("local log guards against a second send when the master upload failed", not due)
# 5. caps
many = [job(ref=f"C{i}-1", lo=f"2026-11-18 | officer{i % 2}@fylde.gov.uk | {COUNCIL}") for i in range(10)]
due, *_ = run(master(many, {f"C{i}-1": [ev(mid=f"m{i}")] for i in range(10)}))
send, held = candidates.apply_caps(due, dict(S, chase_daily_cap="5", chase_per_recipient_per_day="2"))
check("caps: 2 per recipient", len(send) == 4 and len(held) == 6)
send, held = candidates.apply_caps(due, dict(S, chase_daily_cap="3"))
check("caps: daily cap", len(send) == 3)
# 6. wording
due, *_ = run(master())
text, html = wording.render(due[0], [], [])
check("wording: greeting, date, signature", text.startswith("Good Morning Sam") and "my email of 18th November regarding" in text and "Luke" in text and "<div" in html)
check("last year's email: the date says its year", "my email of 18th November 2026 regarding" in wording.render(dict(due[0], today="2027-01-04"), [], [])[0])
check("Luke's own email: Calibri 12pt, Kind Regards once, a line, his name in bold, mobile, website, logo",
      "font-family:Calibri" in html and "12pt" in html and html.count("Kind Regards") == 1 and "<hr" in html
      and "<b>Luke Banks BSc (Hons) MRICS FAAV</b>" in html and "07857877925" in html and "banks-surveyors.co.uk" in html
      and 'src="cid:banks-logo"' in html and "Many thanks" not in text)
_, html_m = wording.render(dict(due[0], mailbox="maxwell@banks-surveyors.co.uk"), [], [])
check("each sender's own font: Maxwell in Aptos 11pt", "Aptos" in html_m and "11pt" in html_m and "<b>Maxwell Lloyd-Stafford</b>" in html_m)
text3, _ = wording.render(dict(due[0], chase_no=3, role="solicitor"), [], [])
check("third chase says when we will phone", "call" in text3 and "Thursday 10th December" in text3)
for mb, hi in (("jessica@banks-surveyors.co.uk", "Dear Sam\n"), ("josh@banks-surveyors.co.uk", "Hi Sam,"), ("maxwell@banks-surveyors.co.uk", "Hi Sam,")):
    t_, _ = wording.render(dict(due[0], mailbox=mb), [], [])
    check(f"{mb.split('@')[0]} writes in their own voice: '{hi.strip()}', their own words", t_.startswith(hi) and t_ != text)
t_, _ = wording.render(dict(due[0], first_name=""), [], [])
check("no name known: Luke's greeting without a name", t_.startswith("Good Morning\n"))
text_c, _ = wording.render(due[0], [dict(role="council (Fylde)", chase_no="1", text="{greeting}\\n\\nCustom Fylde text.")], [dict(mailbox=LUKE, signature="Luke Banks\\nDirector")])
check("wording and signature from the register tabs", "Custom Fylde text." in text_c and "Director" in text_c)
# 7. send time
check("held until the send hour", send_time(dt.datetime(2026, 12, 3, 6, 5, tzinfo=dt.timezone.utc), 9) == dt.datetime(2026, 12, 3, 9, 0, tzinfo=dt.timezone.utc))
check("after the send hour sends now", send_time(dt.datetime(2026, 12, 3, 10, 0, tzinfo=dt.timezone.utc), 9) is None)
check("working days skip the weekend", candidates.working_days_after(dt.date(2026, 12, 4), 1) == dt.date(2026, 12, 7))

# 8. Graph: To = the master address only, no Cc; newer email or moved email cancels it
class FakeGraph(Graph):
    def __init__(self, thread, moved=False): super().__init__(lambda: "t"); self.calls = []; self._thread = thread; self.moved = moved
    def _call(self, method, url, **kw):
        self.calls.append((method, url, kw))
        if method == "GET" and url.endswith("/messages/m1"):
            if self.moved:
                r = requests.Response(); r.status_code = 404; raise requests.HTTPError(response=r)
            return dict(id="m1", conversationId="cv", sentDateTime="2026-11-18T10:00:00Z",
                        uniqueBody={"content": "Dear Sam\n\nPlease find attached the plans.\n\nCould you confirm when the application will be validated?\n\nKind Regards\nLuke"})
        if method == "GET": return {"value": self._thread}
        if url.endswith("/createReply"): return {"id": "draft1", "body": {"content": "<html><body><p>quoted</p></body></html>"}}
        return {}
ours = dict(id="m1", isDraft=False, sentDateTime="2026-11-18T10:00:00Z", **{"from": {"emailAddress": {"address": LUKE}}})
fg = FakeGraph([ours]); at = dt.datetime(2026, 12, 3, 9, tzinfo=dt.timezone.utc)
fg.send(LUKE, due[0], "<div>chase</div>", at)
patch = next(kw["json"] for m_, u, kw in fg.calls if m_ == "PATCH")
check("To is only the master address; Cc and Bcc empty", [r["emailAddress"]["address"] for r in patch["toRecipients"]] == [FYLDE] and patch["ccRecipients"] == [] and patch["bccRecipients"] == [])
check("reply to the Timeline message id", any(u.endswith("/messages/m1/createReply") for m_, u, kw in fg.calls))
check("chase text above the quote", patch["body"]["content"].index("chase") < patch["body"]["content"].index("quoted"))
check("held until 09:00 GMT", patch["singleValueExtendedProperties"][0]["value"] == "2026-12-03T09:00:00Z")
att = next((kw["json"] for m_, u, kw in fg.calls if m_ == "POST" and u.endswith("/draft1/attachments")), {})
check("the logo goes in inline, before sending", att.get("isInline") is True and att.get("contentId") == "banks-logo" and len(att.get("contentBytes", "")) > 1000
      and [u for m_, u, kw in fg.calls].index(next(u for m_, u, kw in fg.calls if u.endswith("/attachments"))) < [u for m_, u, kw in fg.calls].index(next(u for m_, u, kw in fg.calls if u.endswith("/send"))))
check("then sent", any(u.endswith("/draft1/send") for m_, u, kw in fg.calls))
check("our own email's text is read for the chase", "validated" in due[0].get("our_text", ""))
t_, h_ = wording.render(due[0], [], [])
check("the chase quotes our question word for word, not 'please find attached'",
      "Could you confirm when the application will be validated?" in t_ and "find attached" not in t_ and "border-left" in h_)
check("topic from the subject, without RE: or the job reference", wording.topic("RE: C26-5 - Capital Grant 2026 evidence") == "Capital Grant 2026 evidence")
t_rpa, _ = wording.render(dict(due[0], role="RPA", our_text="Please find attached the evidence."), [], [])
check("RPA, nothing to quote: the fixed RPA line", "confirm you have received the evidence" in t_rpa and "For reference" not in t_rpa)
t_rpa, _ = wording.render(dict(due[0], role="RPA", our_text="x"), [dict(role="RPA", chase_no="ask", text="Has the claim been paid?")], [])
check("the Chase wording tab's ask row wins", "Has the claim been paid?" in t_rpa)
check("nothing to quote: no reminder line", "For reference" not in wording.render(dict(due[0], our_text="Please find attached the plans."), [], [])[0])
reply = dict(id="x2", isDraft=False, sentDateTime="2026-12-02T08:00:00Z", **{"from": {"emailAddress": {"address": FYLDE}}})
fg = FakeGraph([ours, reply])
try: fg.send(LUKE, due[0], "<div>chase</div>", at); check("reply since the master was built cancels the chase", False)
except SkipChase: check("reply since the master was built cancels the chase", not any(m_ == "POST" for m_, u, kw in fg.calls))
fg = FakeGraph([ours], moved=True)
try: fg.send(LUKE, due[0], "<div>chase</div>", at); check("moved email: not sent", False)
except SkipChase as e: check("moved email: not sent", "moved" in str(e) and not any(m_ == "POST" for m_, u, kw in fg.calls))

ro = FakeGraph([ours]); ro.read_only = True
ro._call = Graph._call.__get__(ro)   # the real guard, before any request
try: ro._call("POST", "/users/x/messages/m1/createReply", json={}); check("dry run: a draft can never be created", False)
except PermissionError: check("dry run: a draft can never be created", True)

# 9. config: added to a register's old tabs without changing what is set
d = Path(tempfile.mkdtemp())
(d / "chase_cadence.csv").write_text("role,days\nclient,7\ncouncil,21\n", encoding="utf-8")
(d / "settings.csv").write_text("setting,value\ncards_ai_per_run,100\nauto_chase,on\n", encoding="utf-8")
(d / "protected_columns.csv").write_text("tab,column,owner\nJobs,Notes,human\n", encoding="utf-8")
C.ensure_config(d)
cad = C.cadence(d)
check("cadence keeps the register's 21 days for council", cad["council"] == (21, True, 3) and cad["client"][1] is False)
check("settings keep auto_chase=on, add the rest", C.settings(d)["auto_chase"] == "on" and C.settings(d)["chase_daily_cap"] == "25")
check("new tabs and the protected Pause chasing column added", (d / "chase_wording.csv").exists() and "Pause chasing" in (d / "protected_columns.csv").read_text())


# 10. whole step on a master workbook
out = Path(tempfile.mkdtemp()); cfgd = Path(tempfile.mkdtemp())
wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Jobs"
j = job(); ws.append(list(j.keys())); ws.append(list(j.values()))
ws = wb.create_sheet("Timeline"); ws.append(["Job ref", "Date", "Event", "Detail", "Who / party", "Mailbox", "Folder", "isDraft", "Message id"])
ws.append(["C1-1", "2026-11-10", "email in", "Re: C1-1", COUNCIL, LUKE, "Inbox", "False", "i1"])
ws.append(["C1-1", "2026-11-18", "email out", "C1-1 planning application", COUNCIL, LUKE, "Sent Items", "False", "m1"])
ws.append(["C1-1", "2026-11-18", "email out", "C1-1 copy in another folder", COUNCIL, LUKE, "Archive", "False", "m9"])
ws.append(["C1-1", "2026-11-19", "file", "drawing.pdf", None, None, None, None, None])
ws = wb.create_sheet("Job contacts"); ws.append(["job_ref", "name", "email", "role", "last_seen"]); ws.append(["C1-1", "Sam Officer", FYLDE, COUNCIL, "2026-11-10"])
wb.save(out / "live.xlsx")
mm = run_chase.read_master(out / "live.xlsx")
check("read_master: Timeline emails only (no file rows)", [e["event"] for e in mm["timeline"]["C1-1"]] == ["email in", "email out", "email out"])
check("read_master: the Sent Items copy is the one replied to", candidates.find(mm, CAD, S, [LUKE], TODAY)[0][0]["chased_message_id"] == "m1")
class NoGraph:
    def check(self, mb, d): d["our_text"] = "Could you confirm the start date?"; return {"id": "m1"}
    def send(self, *a, **k): raise AssertionError("must not send in dry-run")
run_chase.bank_holidays = lambda: set()
step = lambda now, g: run_chase.chase_step(out, cfgd, out / "live.xlsx", {"MAILBOXES": LUKE}, None, lambda s: None, now=now, allow_send=True, graph=g)
res = step(dt.datetime(2026, 12, 3, 6, tzinfo=dt.timezone.utc), NoGraph())
rows = list(csv.DictReader(open(out / "chase_log.csv", encoding="utf-8")))
check("dry-run (the default) logs 'would send' only", res["would send"] == 1 and rows[0]["mode"] == "would send" and rows[0]["to"] == FYLDE and not res["sending"])
check("dry-run reads the thread: the logged chase quotes our question", "Could you confirm the start date?" in rows[0]["text"])
class SkipGraph(NoGraph):
    def check(self, mb, d): raise SkipChase("newer email in the thread")
res = step(dt.datetime(2026, 12, 3, 6, tzinfo=dt.timezone.utc), SkipGraph())
check("dry-run shows a chase the check would drop", res["would send"] == 0 and "newer" in list(csv.DictReader(open(out / "chase_log.csv", encoding="utf-8")))[0]["note"])
(cfgd / "settings.csv").write_text((cfgd / "settings.csv").read_text().replace("auto_chase,dry-run", "auto_chase,on"), encoding="utf-8")
res = step(dt.datetime(2026, 12, 3, 6, tzinfo=dt.timezone.utc), NoGraph())
check("auto_chase=on before 1 January 2027: still a dry run", not res["sending"] and res.get("sent", 0) == 0)
(cfgd / "settings.csv").write_text((cfgd / "settings.csv").read_text().replace("chase_start_date,2027-01-01", "chase_start_date,2026-12-01"), encoding="utf-8")
sent = []
class OkGraph(NoGraph):
    def send(self, mb, d, html, at, checked=None): sent.append((mb, d["to"])); return "new1"
res = step(dt.datetime(2026, 12, 3, 6, tzinfo=dt.timezone.utc), OkGraph())
check("on: sends to the master address and logs 'sent'", res["sent"] == 1 and sent[0] == (LUKE, FYLDE))
res = step(dt.datetime(2026, 12, 3, 7, 30, tzinfo=dt.timezone.utc), OkGraph())
check("a second run the same day does not chase again", res.get("sent", 0) == 0 and len(sent) == 1)
res = step(dt.datetime(2026, 12, 5, 6, tzinfo=dt.timezone.utc), OkGraph())
check("nothing sent on a Saturday", not res["sending"])
res = run_chase.chase_step(out, cfgd, None, {"MAILBOXES": LUKE}, None, lambda s: None, now=dt.datetime(2026, 12, 3, 6, tzinfo=dt.timezone.utc), allow_send=True, graph=NoGraph())
check("no master spreadsheet: nothing chased", res["due"] == 0 and not res["sending"])

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

"""Priority order, key dates and the day's fill (shared/plan.py), and how they reach the tasks and the All jobs rows.
No network, made-up data. Run from the repo folder: python tests/test_plan.py"""
import datetime as dt, json, sys
from pathlib import Path
import openpyxl
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from shared import plan as PL
from register import tasks as T
import mail_layer as ML

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)
D = dt.date

cases = json.loads((HERE / "tests" / "plan_cases.json").read_text(encoding="utf-8")); T0 = D.fromisoformat(cases["today"])
for c in cases["fill"]:
    items = [dict(i, date=D.fromisoformat(i["date"]) if i.get("date") else None) for i in c["items"]]
    day, left = PL.fill(items, c["hours"], T0)
    check("fill: " + c["name"], [x["id"] for x in day] == c["day"] and [x["id"] for x in left] == c["left"])

kinds = {"Last day to serve notice on the tenancy": "fixed", "Last day to tell the council its description is wrong": "fixed",
         "The council's deadline to decide the application": "theirs", "Council target date": "theirs", "Appeal window ends": "fixed",
         "Appeal against the council's decision must be in": "fixed", "Last day to accept the grant offer": "fixed",
         "Council has until this date to decide": "theirs", "Promised the client a draft": "promise", "Site visit": "ours",
         "RPA claim deadline": "fixed", "Consultation closes": "fixed"}
for w, k in kinds.items(): check(f"key date: '{w}' is {k}", PL.date_kind(w) == k)
check("key date read from the card", PL.key_date("31 Dec 2026 – Last day to serve notice") == (D(2026, 12, 31), "Last day to serve notice")
      and PL.key_date("9 Oct 2026 – Refused (this date has passed)")[1] == "Refused" and PL.key_date("backlog if no progress by 2026-12-01") == (None, ""))
jd = lambda dl, note, staff=None: PL.job_date(dl, note, T0, staff)
check("an empty Deadline box takes the key date", jd(None, "31 Dec 2026 – Last day to serve notice")["kind"] == "fixed")
check("a fixed key date beats an old Deadline, an ordinary one does not", jd(D(2026, 9, 11), "8 Jan 2027 – Appeal must be in")["date"] == D(2027, 1, 8)
      and jd(D(2026, 12, 30), "8 Jan 2027 – Site visit")["date"] == D(2026, 12, 30))
check("staff's own date wins, and clearing it clears it", jd(D(2026, 12, 30), "", {"date": "2027-02-01", "fixed": True}) == {"date": D(2027, 2, 1), "kind": "fixed", "what": "set on the board"}
      and jd(D(2026, 12, 30), "", {"date": ""}) is None)

# "surveyor: ..." in lower case (28 Dec 2026): 31 of 58 titles started with it, and 18 of 21 went to Admin
check("role prefix comes off in any case", T.card_action("1. surveyor: chase Pat for the form (by 9 Dec 2026)") == ("Chase Pat for the form", "Surveyor", D(2026, 12, 9))
      and T.card_action("Admin: Raise the fee account") == ("Raise the fee account", "Admin", None))

wb = openpyxl.Workbook(); wb.remove(wb.active)
JC = ["Job ref", "Client (folder)", "Service (standard)", "Fee / value £", "Job status", "Waiting on / whose court", "Days since activity",
      "Next action", "Deadline", "Owner", "Next action (specific)", "Confidence", "Last deep check", "Last inbound (date | from | role)"]
ws = wb.create_sheet("Jobs"); ws.append(JC)
for r in [
    ["C900-1", "Notice Farm", "Valuation", 100, "Active", None, 1, None, None, "Luke Banks", "1. surveyor: Serve the notice", "high", "2026-12-28", None],
    ["C901-1", "Gold Farm", "Valuation", 100, "Awaiting payment", None, 1, None, None, None, "1. surveyor: Tell the council about the width", "high", "2026-12-28", None],
    ["C902-1", "Paid Farm", "Valuation", 100, "Awaiting payment", None, 1, None, None, None, "1. surveyor: Anything", "high", "2026-12-28", None],
    ["C903-1", "Chase Farm", "Valuation", 100, "Active", "them (client)", 42, None, None, None, "1. surveyor: Chase Pat for the form", "high", "2026-12-28", None],
    ["C904-1", "Closed Farm", "Valuation", 100, "Active", None, 1, None, None, None, "1. admin: Post the plan", "high", "2026-12-28", None],
    ["C905-1", "Phone Farm", "Valuation", 100, "Active", "us (reply owed to client)", 5, None, None, None, None, None, None, "2026-12-23 | tel:07700900123 | client"],
    ["C906-1", "Council Farm", "Valuation", 100, "Active", None, 1, None, None, None, "1. Wait for the decision", "high", "2026-12-28", None]]: ws.append(r)
ws = wb.create_sheet("Job cards"); ws.append(["Job ref", "Deadline note", "Deadline"])
for r in [["C900-1", "31 Dec 2026 – Last day to serve notice on the tenancy", None], ["C901-1", "30 Dec 2026 – Last day to tell the council its description is wrong", None],
          ["C902-1", "", None], ["C906-1", "30 Dec 2026 – Council target date", None]]: ws.append(r)
for n in ("Invoices", "Timeline", "Facts", "Rules", "Clients"): wb.create_sheet(n)
tasks, _ = T.build_tasks(wb, T0, [], states={"C904-1": {"completed": {"by": "Luke"}}, "C900-1": {"hours": 1.5}})
by = {}
for t in tasks: by.setdefault(t["job"], []).append(t)
check("a key date on the card alone makes a dated, fixed task", by["C900-1"][0]["due"] == D(2026, 12, 31) and by["C900-1"][0]["date_kind"] == "fixed")
check("a gold job with a legal date this week is on the list; without one it is not", "C901-1" in by and "C902-1" not in by)
check("the card's chase and the court's chase are one task again, with its own role", len(by["C903-1"]) == 1 and by["C903-1"][0]["kind"] == "chase" and by["C903-1"][0]["person"] == "Surveyor")
check("a job completed on the board gives no tasks", "C904-1" not in by)
check("a phone number is never a name", by["C905-1"][0]["task"] == "Reply to the client")
check("the council's own target is not our deadline", not any(t.get("due") for t in by.get("C906-1", [])))
check("staff's time for the next step is used", by["C900-1"][0]["effort"] == 1.5)
parked = T.build_tasks(wb, T0, [], states={"C900-1": {"step_done": {"task": by["C900-1"][0]["id"], "chase": "2027-01-05"}}})[0]
tid = by["C900-1"][0]["id"]
back = T.build_tasks(wb, D(2027, 1, 5), [], states={"C900-1": {"step_done": {"task": tid, "chase": "2027-01-05"}}})[0]
check("a step done on the board stays off until its chase date, then is back", tid not in {t["id"] for t in parked} and tid in {t["id"] for t in back})
cards, rows = T.job_cards(wb, people={}, xero={"C902-1": [{"number": "1", "date": "", "total": 5.0, "due": 0.0, "status": "PAID"}]}, today=T0, plans=T.job_plans(tasks, T0, {tid: "Luke"}))
row = {r["Job ref"]: r for r in rows}
check("All jobs: the Deadline box is filled from the key date, with its kind", row["C900-1"]["Deadline"] == "2026-12-31" and row["C900-1"]["Deadline kind"] == "fixed" and row["C906-1"]["Deadline kind"] == "theirs")
check("All jobs: the plan, who has it, and what Xero shows paid", row["C900-1"]["Plan"]["for"] == "Luke" and row["C900-1"]["Plan"]["hours"] == 1.5 and row["C902-1"]["Xero paid"] and "Xero paid" not in row["C900-1"])

# only the step the date belongs to carries it (29 Dec 2026: "Set the service" and "Raise the fee account" were jumping the queue)
wd = openpyxl.Workbook(); wd.remove(wd.active)
ws = wd.create_sheet("Jobs"); ws.append(JC)
for r in [
    ["C910-1", "Notice Farm", None, 100, "Active", "us (reply owed to client)", 3, None, None, None, "1. surveyor: Serve the notice", "high", "2026-12-28", None],
    ["C911-1", "Grant Farm", "Valuation", 100, "Active", "us (reply owed to client)", 3, None, None, None, "1. admin: Raise the fee account", "high", "2026-12-28", None]]: ws.append(r)
ws = wd.create_sheet("Job cards"); ws.append(["Job ref", "Deadline note", "Deadline"])
for r in [["C910-1", "31 Dec 2026 – Last day to serve notice on the tenancy", None], ["C911-1", "31 Dec 2026 – Last day to accept the grant offer", None]]: ws.append(r)
for n in ("Invoices", "Timeline", "Facts", "Rules", "Clients"): wd.create_sheet(n)
dated = {}
for t in T.build_tasks(wd, T0, [])[0]: dated.setdefault(t["job"], {})[t["task"]] = t.get("date_kind")
fixed = lambda j: [k for k, v in dated[j].items() if v == "fixed"]
check("the date goes on the job's next step only, not the reply or 'set the service'", fixed("C910-1") == ["Serve the notice"] and len(dated["C910-1"]) == 3)
check("a billing step never takes the date: a check on the deadline is added for it", len(fixed("C911-1")) == 1 and fixed("C911-1")[0].startswith("Check the job is on track") and len(dated["C911-1"]) == 3)

# grant dates, in the words the job cards use (29 Dec 2026)
for w in ["The date Pat gave for accepting a Rural Payments Agency offer", "The date by which the grant offer had to be accepted",
          "The date we had noted for accepting the grant offer", "The grant agency needs the claim evidence by this date",
          "Latest date for the agency to receive claim evidence; which claim it covers is not known", "The last date an email gives for sending claim evidence",
          "Latest date the grant body will accept the client's evidence", "The date the capital works must be finished, as the extension was refused",
          "The date by which all grant works must be finished, as set out in the award letter", "Completion date on the yard and roof items we asked the agency to extend",
          "The Rural Payments Agency will withdraw the claim if the evidence has not arrived.",
          "The fencing work has to be finished", "The current date by which the silage clamp roof must be finished"]:
    check(f"grant date is fixed: '{w[:50]}'", PL.date_kind(w) == "fixed")
for w in ["The agency's deadline to accept the offer; we accepted on 17 Dec 2026", "The agency's last day to accept the offer; we sent our acceptance on 14 Dec 2026",
          "The Rural Payments Agency's accept-by date for the offer. We already accepted it on 17 Dec 2026.", "The agency's deadline to accept the offer; we accepted on 17 Dec 2026, so it is met"]:
    check(f"already accepted is not a deadline: '{w[-45:]}'", PL.date_kind(w) == "met")
check("a date already met is not shown as a deadline", jd(None, "9 Jan 2027 – Last day to accept the offer; we accepted on 17 Dec 2026") is None
      and jd(D(2027, 1, 9), "9 Jan 2027 – Last day to accept the offer; we accepted on 17 Dec 2026") is None)

# newsletters and our own summaries never attach to a job; councils' no-reply mail still does
ctx = {"jobs": {"C1-1": {"client": "C1", "service": "", "status": "Active"}}, "clients": {"C1": {}}, "aliases": [], "ref_index": {}, "contact_job": {},
       "addr_client": {"pat@example.com": "C1"}, "word_job": {}, "postcode_client": {"PR4 1AA": "C1"}, "own": "example.org", "today": T0}
msg = lambda frm, subject="Hello", body="", **k: dict({"frm": frm, "to": ["luke@example.org"], "cc": [], "subject": subject, "body": body, "attachments": []}, **k)
link = lambda m: ML.link_message(m, ctx)[2]
check("a newsletter with a client's postcode is not linked", link(msg("hello@farm.example", body="PR4 1AA ... Unsubscribe here")) == "0 newsletter or alert")
check("a Searchland alert is not linked", link(msg("alerts@searchland.co.uk", body="PR4 1AA")) == "0 newsletter or alert")
check("a council no-reply email is still linked", ML.link_message(msg("noreply@wyre.gov.uk", body="PR4 1AA unsubscribe"), ctx)[1] == "C1")
check("our own tracker summary is not linked, a reply to it is read as usual", link(msg("luke@example.org", "Planning Tracker summary C1-1")) == "0 our own summary"
      and link(msg("luke@example.org", "RE: Planning Tracker C1-1")).startswith("1 job ref"))
check("a client's own email with an unsubscribe footer is still linked", ML.link_message(msg("pat@example.com", body="Unsubscribe"), ctx)[1] == "C1")
check("an ordinary client email is linked as before", ML.link_message(msg("pat@example.com"), ctx)[1] == "C1")

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

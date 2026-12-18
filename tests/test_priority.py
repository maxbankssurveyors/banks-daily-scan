"""Priority and task checks: the formula, working days, the board, and tasks built from a small made-up master.
No network, no client data. Run from the emailsync folder: python tests/test_priority.py"""
import sys, re, datetime as dt, tempfile, shutil
from pathlib import Path
import openpyxl
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from shared import priority as P
from register import tasks as T

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

D = dt.date
pol = P.policy_from_rules([])

# --- working days and bank holidays (England and Wales)
bh26, bh27 = P.bank_holidays(2026), P.bank_holidays(2027)
check("2026 bank holidays", {D(2026, 4, 3), D(2026, 4, 6), D(2026, 5, 4), D(2026, 5, 25), D(2026, 8, 31), D(2026, 12, 25), D(2026, 12, 28)} <= bh26 and len(bh26) == 8)
check("2027 Christmas falls on a Saturday: 27 and 28 Dec", {D(2027, 12, 27), D(2027, 12, 28), D(2027, 3, 26), D(2027, 3, 29)} <= bh27)
check("New Year 2028 moves to Monday 3 Jan", D(2028, 1, 3) in P.bank_holidays(2028))
check("working days skip weekends", P.working_days(D(2027, 1, 11), D(2027, 1, 25)) == 10)
check("working days skip bank holidays", P.working_days(D(2026, 12, 24), D(2026, 12, 29)) == 1)
check("working days backwards are negative", P.working_days(D(2027, 1, 25), D(2027, 1, 11)) == -10)
check("month end is the last working day", P.month_end(D(2027, 1, 5)) == D(2027, 1, 29) and P.month_end(D(2026, 12, 1)) == D(2026, 12, 31))

# --- the three worked examples in the plan
appeal = {"kind": "build", "value": 2500, "loss": 1.0, "due": D(2027, 1, 25), "days_needed": 3, "effort": 6}
s_appeal, why = P.priority(appeal, pol, D(2027, 1, 11))
check("appeal statement: £60/h", round(s_appeal) == 60)
check("Why line is plain: the date and the fee, no formula", why == "Due 25 Jan. £2,500 fee on this job.")
reply = {"kind": "respond", "value": 0, "client_value": 8000, "waited": 4}
check("reply to a client: £320/h", round(P.priority(reply, pol, D(2027, 1, 11))[0]) == 320)
bill = {"kind": "bill", "value": 1200}
check("raise a £1,200 invoice 5 days before month end: £298/h", round(P.priority(bill, pol, D(2027, 1, 22))[0]) == 298)

# --- behaviour
check("less slack raises priority", P.priority(dict(appeal, due=D(2027, 1, 19)), pol, D(2027, 1, 11))[0] > s_appeal)
check("more effort lowers priority", P.priority(dict(appeal, effort=12), pol, D(2027, 1, 11))[0] < s_appeal)
over = P.cost_of_delay(dict(appeal, due=D(2027, 1, 4)), pol, D(2027, 1, 11))[0]
check("overdue counts as 1 day of slack", abs(over - 2500) < 0.01)
check("unblocked cost of delay adds through", abs(P.cost_of_delay(dict(reply, unblocked=50), pol, D(2027, 1, 11))[0] - 130) < 0.01)
check("waiting is capped at 30 days", P.cost_of_delay(dict(reply, waited=90), pol)[0] == P.cost_of_delay(dict(reply, waited=30), pol)[0])
check("no cost inside the 2 grace days", P.cost_of_delay(dict(reply, waited=2), pol)[0] == 0)
chase = {"kind": "chase", "value": 1000, "waited": 20, "cadence": 7}
check("a chase costs nothing before its cadence", P.cost_of_delay(dict(chase, waited=6), pol)[0] == 0)
check("a chase grows after its cadence, up to the cap", P.cost_of_delay(chase, pol)[0] == 1000 * 0.002 * 13
      and P.cost_of_delay(dict(chase, waited=99), pol)[0] == 1000 * 0.002 * 23)
p2 = P.policy_from_rules([{"Policy": "client patience", "Value": "1%"}, {"Policy": "effort respond", "Value": 0.5},
                           {"Policy": "nonsense", "Value": 3}, {"Policy": "grace days", "Value": "x"}])
check("a Rules policy value changes the result", round(P.priority(reply, p2, D(2027, 1, 11))[0]) == 320 and p2["grace_days"] == 2)
check("estimated values say so", "(estimate)" in P.priority(dict(bill, estimated=True), pol, D(2027, 1, 22))[1])

# --- Why lines: one short plain sentence or two, in the owner's style (7 Dec 2026)
W = lambda t, today=D(2026, 12, 7): P.why_line(t, pol, today)
check("why: a passed deadline", W({"kind": "build", "value": 3750, "due": D(2026, 11, 23)}) == "Deadline was 23 Nov. £3,750 fee on this job.")
check("why: a chase", W({"kind": "chase", "value": 10000, "waited": 42, "cadence": 14})
      == "No reply from them in 42 days (we chase after 14). £10,000 fee on this job.")
check("why: a reply with an estimated fee says it is an estimate", W({"kind": "respond", "value": 2380, "estimated": True, "waited": 21, "party": "client"})
      == "Client has waited 21 days for our reply. About £2,380 fee on this job (estimate).")
check("why: billed, with the client's billing", W({"kind": "respond", "value": 0, "client_value": 1960, "party": "client"})
      == "Fee already billed. We have billed this client £1,960 in 3 years.")
check("why: part billed says what is left", W({"kind": "build", "value": 500, "fee": 2000}) == "£500 still to bill on this job.")
check("why: a card's target date, and a reason first", W({"kind": "admin", "value": 100, "due": D(2026, 12, 8), "due_label": "our target date"})
      == "Due 8 Dec (our target). £100 fee on this job." and W({"kind": "check", "value": 100, "reason": "Xero has INV-1"}).startswith("Xero has INV-1. "))
check("why: a chase not yet due does not claim a long wait", "No reply" not in W({"kind": "chase", "value": 100, "waited": 3, "cadence": 14}))
odd = [W(x) for x in (appeal, reply, bill, chase, dict(chase, waited=99))]
check("why: never a formula, £/h, slack or free days", not any(w for w in odd if re.search(r"£/h|slack|free\)|=|;", w)))

# --- the board
def t(i, score, effort): return {"id": i, "score": score, "effort": effort}
quick = [t(f"q{i}", 1000 - i, 0.25) for i in range(60)]
longs = [t(f"l{i}", 50 - i, 4) for i in range(10)]
b = P.pick_board(quick + longs, 30)
check("board fills to the team's hours", 28 <= sum(x["effort"] for x in b) <= 34)
check("board keeps a lane for longer work", sum(1 for x in b if x["effort"] >= 1) == 5 and len(b) <= 40)
check("board is in score order", [x["score"] for x in b] == sorted((x["score"] for x in b), reverse=True))
check("board with only quick tasks stops at 40 cards", len(P.pick_board(quick, 30)) == 40)

# --- tasks from a small made-up master
tmp = Path(tempfile.mkdtemp())
wb = openpyxl.Workbook(); wb.remove(wb.active)
JC = ["Job ref", "Client (folder)", "Service (standard)", "Fee / value £", "Deadline", "Job status", "Internal deadline",
      "Waiting on / whose court", "Days since activity", "Next action", "Stage (auto)"]
jobs = [
    ["C900-1", "Test Farm", "Planning - Application / advice", 2000, None, "Active", None, "us (reply owed to client)", 10, "Write the planning statement / report", "Write"],
    ["C900-2", "Test Farm", "Planning - Application / advice", 1000, None, "Active", None, "us (reply owed to client)", 5, None, None],
    ["C901-1", "Sample Estate", "Valuation", None, None, "Active", None, "us (reply owed to council)", 45, "Raise fee account", None],
    ["C902-1", "Example Dairy", "Grants - SFI", None, None, "Active", None, "them (client)", 20, "Wait for RPA offer", None],
    ["C903-1", "Old Client", "Valuation", 500, None, "Dormant (no activity 12 months+)", None, "us (reply owed to client)", 400, "Raise fee account", None],
    ["C904-1", "Late Grant", "Grants - FETF", None, None, "Active", "OVERDUE: submission 40 day(s) late (deadline 2026-11-01)", None, 3, None, None],
    ["C905-1", "No Service", None, None, D(2027, 1, 20), "Active", None, None, 1, "Send drafts to client for approval", None],
]
ws = wb.create_sheet("Jobs"); ws.append(JC); [ws.append(r) for r in jobs]
ws = wb.create_sheet("Invoices"); ws.append(["Invoice no", "Job ref", "Date", "Total £ (inc VAT)"])
ws.append(["0001", "C900-9", "2025-06-01", 1200])
ws = wb.create_sheet("Timeline"); ws.append(["Job ref", "Date", "Event"])
ws.append(["C902-1", "2026-12-01", "email in"])
ws = wb.create_sheet("Facts"); ws.append(["Job ref", "Fact", "Value", "Evidence (sentence)", "Source file"])
ws.append(["C902-1", "money", "100,000.00", "Your total agreement value is £100,000.00", "C902-1/C902-1 - Award Letter.pdf"])
ws = wb.create_sheet("Rules"); ws.append(["Service (standard)", "Task no."])
xero = [{"job": "C901-1", "date": D(2026, 10, 1), "net": 700.0, "total": 840.0, "number": "INV-0999", "status": "PAID", "due": 0.0}]
today = D(2027, 1, 11)
tasks, est = T.build_tasks(wb, today, xero)
by = {}
for x in tasks: by.setdefault(x["job"], []).append(x)
check("task ids are unique", len({x["id"] for x in tasks}) == len(tasks))
check("only Active jobs give tasks", "C903-1" not in by)
cv = [x for x in tasks if x.get("client_value")]
check("client value counted once, on the client's best reply", len(cv) == 1 and cv[0]["job"] == "C900-1" and round(cv[0]["client_value"]) == 1000)
k901 = sorted((x["kind"], x["source"]) for x in by["C901-1"])
check("stale reply and Xero-billed fee account become checks", k901 == [("check", "court"), ("check", "next")]
      and "INV-0999" in [x for x in by["C901-1"] if x["source"] == "next"][0]["task"])
check("grant fee from the award letter, new fees", est["C902-1"][0] == 2900 and "award" in est["C902-1"][1])
check("a wait past its cadence becomes a chase", [x["kind"] for x in by["C902-1"]] == ["chase"])
check("a long-passed deadline becomes a check", [x["task"][:17] for x in by["C904-1"]] == ["Confirm or update"]
      and by["C904-1"][0]["kind"] == "check" and "passed" in by["C904-1"][0]["why"])
check("a reply with no name known says 'the client'", [x["task"] for x in by["C900-2"]] == ["Reply to the client"])
check("no title or why uses the old formula words", not any(re.search(r"£/h|slack|\(\d+ free\)", x["why"]) for x in tasks))
k905 = {x["source"]: x for x in by["C905-1"]}
check("a dated next action carries its deadline, and a missing service is a task", k905["next"].get("due") == D(2027, 1, 20)
      and k905["next"]["loss"] == 0.3 and "service" in k905)
check("typed fees get no estimate", "C900-1" not in est and "C901-1" in est)
check("tasks are sorted by score", [x["score"] for x in tasks] == sorted((x["score"] for x in tasks), reverse=True))

T.write_all_tasks(wb, tasks, {tasks[0]["id"]})
T.write_fee_columns(wb, est)
wb.save(tmp / "copy.xlsx")
wb2 = openpyxl.load_workbook(tmp / "copy.xlsx")
head = [c.value for c in wb2["Jobs"][1]]
check("All tasks tab written after Jobs", wb2.sheetnames.index("All tasks") == wb2.sheetnames.index("Jobs") + 1
      and wb2["All tasks"].max_row == len(tasks) + 1 and wb2["All tasks"]["M2"].value == "yes")
check("fee columns sit after the typed fee", head[3:6] == ["Fee / value £", "Fee estimate £", "Fee basis"])
check("the typed fee column is untouched", [wb2["Jobs"].cell(r, 4).value for r in range(2, 9)] == [j[3] for j in jobs])
T.write_fee_columns(wb2, est)
check("running twice does not add columns again", [c.value for c in wb2["Jobs"][1]].count("Fee basis") == 1)
check("team hours by weekday (board hours: Jessica and Josh 7.5, Luke 3, Maxwell 0; Jessica 5.5 on Wed)", T.team_hours(D(2026, 12, 7)) == 18 and T.team_hours(D(2026, 12, 9)) == 16 and T.team_hours(D(2026, 12, 10)) == 18)

# --- where the next task comes from: staff override, then a fresh job card, then the Rules chain (made-up data)
check("card_action: number, name and (by ...) come off", T.card_action(
    "1. Ann: Open the application on the council's website and check it shows everything we sent. (by 8 Dec 2026)\n2. Bob: Other.")
    == ("Open the application on the council's website and check it shows everything we sent", "Ann", D(2026, 12, 8)))
check("card_action: no name, no date", T.card_action("Reply to the buyer's solicitor") == ("Reply to the buyer's solicitor", None, None))
check("card_kind maps the first verb", [T.card_kind(x) for x in ("Reply to Pat", "Email Pat the plan", "Chase Pat", "Draft the statement",
      "Check the portal", "Review the lease", "Raise the £500 fee account", "Phone Pat", "Wait for the decision")]
      == ["respond", "respond", "chase", "build", "check", "review", "bill", "admin", "none"])
check("titles stay short and cut at a clause", T.short("Send the drafted email to the client, copying the agent, and ask for the plan by Friday please")
      == "Send the drafted email to the client, copying the agent…" and len(T.short("x " * 80)) <= T.TITLE_MAX)

today2 = D(2026, 12, 7)
wb3 = openpyxl.Workbook(); wb3.remove(wb3.active)
JC3 = ["Job ref", "Client (folder)", "Service (standard)", "Fee / value £", "Job status", "Waiting on / whose court",
       "Days since activity", "Next action", "Stage (auto)", "Stages reached (timeline)", "Ball in court (thread)",
       "Last inbound (date | from | role)", "Waiting on (who + why)", "Next action (specific)", "Confidence", "Last deep check", "Last evidence update"]
SV = "Planning - Test service"
CARD1 = ("1. Ann: Open the application on the council's website and check it shows everything we sent. (by 8 Dec 2026)\n"
         "2. Bob: Update the stage. (by 8 Dec 2026)")
jobs3 = [
    # stuck chain: the ref and folder already exist, so the chain's following step is the task
    ["C910-1", "Test One", SV, 1000, "Active", None, 1, "Issue C-ref and create job folder", "Chase signed terms",
     "Chase signed terms (2026-11-05)", None, None, None, None, None, None],
    # Chase signed terms already shown in Stages reached: past it, and past the ref step too
    ["C911-1", "Test Two", SV, 1000, "Active", None, 1, "Chase signed terms", "Send fee proposal and terms of engagement",
     "Send fee proposal and terms of engagement (2026-10-01) > Chase signed terms (2026-11-05)", None, None, None, None, None, None],
    # terms only sent: Chase signed terms stays
    ["C912-1", "Test Three", SV, 1000, "Active", None, 1, "Chase signed terms", "Send fee proposal and terms of engagement",
     "Send fee proposal and terms of engagement (2026-10-01)", None, None, None, None, None, None],
    # a fresh card beats the stuck chain; the council reply names the person and the council
    ["C913-1", "Test Four", SV, 3750, "Active", "us (reply owed to council)", 4, "Issue C-ref and create job folder", "Chase signed terms",
     "Chase signed terms (2026-11-05)", "us (reply owed to council (Testville): Jane Testperson)", "2026-12-03 | Jane Testperson | council (Testville)",
     "COUNCIL – Testville Council: reviewing it.", CARD1, "high", "2026-12-07"],
    # a card checked before the latest evidence, and a low-confidence card: the chain is used
    ["C914-1", "Test Five", SV, 1000, "Active", None, 1, "Draw the site plan", None, None, None, None, None, CARD1, "high", "2026-11-01", "2026-12-01"],
    ["C915-1", "Test Six", SV, 1000, "Active", None, 1, "Draw the site plan", None, None, None, None, None, CARD1, "low", "2026-12-07"],
    # a staff override on the Job cards tab beats the card
    ["C916-1", "Test Seven", SV, 1000, "Active", None, 1, "Draw the site plan", None, None, None, None, None, CARD1, "high", "2026-12-07"],
    # the card's chase and the court's chase are one task, with the court's wait
    ["C917-1", "Test Eight", SV, 1000, "Active", "them (client)", 42, "Draw the site plan", None, None, "them (client: pat@example.com)", None,
     "CLIENT – Pat Example, the client: Pat must sign.", "1. Ann: Chase Pat for the signed form. (by 9 Dec 2026)", "medium", "2026-12-06"],
    # a council chase named from the thread and the last email in ("Surname, First" turned round); no card
    ["C918-1", "Test Nine", SV, 1000, "Active", "them (council)", 42, None, None, None, "them (council (Testville): planning@example.com)",
     "2026-10-20 | Officer, Test | council (Testville)", None, None, None, None],
    # nothing known: the plain fallback; our own staff and monday.com are never named
    ["C919-1", "Test Ten", SV, 1000, "Active", "them (other)", 42, None, None, None, None, None, None, None, None, None],
    ["C920-1", "Test Eleven", SV, 1000, "Active", "us (reply owed to other)", 3, None, None, None,
     "us (reply owed to other: Jessica Example via monday.com)", "2026-12-04 | Jessica Example via monday.com | other", None, None, None, None],
    # a fresh card naming who we wait on, for a chase with no card next action of that kind
    ["C921-1", "Test Twelve", SV, 1000, "Active", "them (client)", 42, None, None, None, "them (client: sam@example.com)", None,
     "CLIENT – Sam Sample, the client: Sam must reply.", "1. Ann: Phone the surveyor. (by 9 Dec 2026)", "medium", "2026-12-06"],
]
ws = wb3.create_sheet("Jobs"); ws.append(JC3); [ws.append(r) for r in jobs3]
ws = wb3.create_sheet("Job cards"); ws.append(["Job ref", "Next action", "Override: next action"])
ws.append(["C916-1", "card text", "Reply to the buyer's solicitor about the plan"])
ws.append(["C913-1", "card text", None])
ws = wb3.create_sheet("Rules"); ws.append(["Service (standard)", "Task no.", "Task (do this)", "Then next task"])
for i, (a, b) in enumerate([("Send fee proposal and terms of engagement", "Chase signed terms"),
                            ("Chase signed terms", "Issue C-ref and create job folder"),
                            ("Issue C-ref and create job folder", "Draw the site plan"),
                            ("Draw the site plan", "Submit the application")], 1):
    ws.append([SV, i, a, b])
tasks3, _ = T.build_tasks(wb3, today2, [])
by3 = {}
for x in tasks3: by3.setdefault(x["job"], []).append(x)
nx = lambda j: [x for x in by3.get(j, []) if x["source"] in ("next", "card", "staff")]
check("no task ever says to issue a C-ref or make the job folder", not any(T.SETUP_STEP.search(x["task"]) for x in tasks3))
check("stuck chain: the chain's following step instead", [(x["task"], x["kind"], x["source"]) for x in nx("C910-1")]
      == [("Draw the site plan", "build", "next")])
check("Chase signed terms skipped once Stages reached shows it", [x["task"] for x in nx("C911-1")] == ["Draw the site plan"])
check("Chase signed terms kept when only the terms were sent", [x["task"] for x in nx("C912-1")] == ["Chase signed terms"])
c913 = nx("C913-1")
check("a fresh card leads: one task from its first line, (by) date; admin is for Admin", len(c913) == 1 and c913[0]["source"] == "card"
      and c913[0]["id"] == "C913-1|admin|next-step" and c913[0]["person"] == "Admin" and c913[0]["due"] == D(2026, 12, 8)
      and c913[0]["task"].startswith("Open the application") and len(c913[0]["task"]) <= T.TITLE_MAX
      and c913[0]["detail"].endswith("everything we sent") and "Due 8 Dec (our target)." in c913[0]["why"])
check("a reply names the person and the council", [x["task"] for x in by3["C913-1"] if x["source"] == "court"]
      == ["Reply to Jane Testperson at Testville Council"])
check("an old card, or a low-confidence card, leaves the chain in charge", [x["source"] for x in nx("C914-1")] == ["next"]
      and [x["source"] for x in nx("C915-1")] == ["next"])
check("a staff override leads", [(x["task"], x["kind"], x["source"]) for x in nx("C916-1")]
      == [("Reply to the buyer's solicitor about the plan", "respond", "staff")])
c917 = by3["C917-1"]
check("the card's chase and the court's chase are one task, with the court's wait", len(c917) == 1 and c917[0]["source"] == "card"
      and c917[0]["kind"] == "chase" and c917[0]["waited"] == 42 and c917[0]["cadence"] == 7
      and c917[0]["why"].startswith("No reply from them in 42 days (we chase after 7)."))
check("a council chase names the officer and the council", [x["task"] for x in by3["C918-1"]]
      == ["Chase Test Officer at Testville Council: no reply in 42 days"])
check("nobody known: the other side", [x["task"] for x in by3["C919-1"]] == ["Chase the other side: no reply in 42 days"])
check("our own staff and monday.com are never named", [x["task"] for x in by3["C920-1"]] == ["Reply to the other side"])
check("a chase uses the card's name for who we wait on", [x["task"] for x in by3["C921-1"] if x["source"] == "court"]
      == ["Call and email Sam Sample (client): no reply in 42 days"])
check("every title is short", all(len(x["task"]) <= T.TITLE_MAX for x in tasks3))

# --- a task keeps its id when its source changes (the same step from the card, then from the chain)
def one_job_tasks(card_fresh_ok, extra_jobs=(), invoices=()):
    w = openpyxl.Workbook(); w.remove(w.active)
    w.create_sheet("Jobs").append(JC3)
    ws_ = w["Jobs"]
    ws_.append(["C922-1", "Test Id", SV, 1000, "Active", None, 1, "Issue C-ref and create job folder", None, None, None, None, None,
                "1. Ann: Draw the site plan. (by 9 Dec 2026)", "medium" if card_fresh_ok else "low", "2026-12-06"])
    for r in extra_jobs: ws_.append(r)
    w.create_sheet("Invoices").append(["Invoice no", "Job ref", "Date", "Total £ (inc VAT)"])
    w.create_sheet("Job cards").append(["Job ref", "Next action", "Override: next action"])
    rs = w.create_sheet("Rules"); rs.append(["Service (standard)", "Task no.", "Task (do this)", "Then next task"])
    rs.append([SV, 1, "Issue C-ref and create job folder", "Draw the site plan"])
    rs.append([SV, 2, "Draw the site plan", "Submit the application"])
    return T.build_tasks(w, today2, [])[0]
via_card, via_next = one_job_tasks(True), one_job_tasks(False)
check("id: the same job and step from the card, then from the chain, has one id",
      [(x["source"]) for x in via_card] == ["card"] and [(x["source"]) for x in via_next] == ["next"]
      and via_card[0]["id"] == via_next[0]["id"] == "C922-1|build|next-step")
two_bills = [["C923-1", "Test Bills", SV, 1000, "Active", None, 1, "Raise fee account", None, None, None, None, None, None, None, None]]
bills_wb = openpyxl.Workbook(); bills_wb.remove(bills_wb.active)
bills_wb.create_sheet("Jobs").append(JC3); [bills_wb["Jobs"].append(r) for r in two_bills]
for n in ("Invoices", "Job cards", "Rules"): bills_wb.create_sheet(n)
x1 = [{"job": "C923-1", "date": D(2026, 10, 1), "net": 500.0, "total": 600.0, "number": "INV-9001", "status": "PAID", "due": 0.0}]
x2 = [{"job": "C923-1", "date": D(2026, 11, 1), "net": 500.0, "total": 600.0, "number": "INV-9002", "status": "PAID", "due": 0.0}]
id1 = [x["id"] for x in T.build_tasks(bills_wb, today2, x1)[0]]
id2 = [x["id"] for x in T.build_tasks(bills_wb, today2, x2)[0]]
check("id: a fee check is keyed by its invoice number, so two invoices make two ids",
      id1 == ["C923-1|check|inv-9001"] and id2 == ["C923-1|check|inv-9002"])
check("id: two chases of one job to different parties differ", T.step_key("C1-1", "chase", "the-council") != T.step_key("C1-1", "chase", "the-client"))

# a reworded card keeps the id, so a done mark still holds (same kind = same step)
def card_ids(text):
    w = openpyxl.Workbook(); w.remove(w.active)
    w.create_sheet("Jobs").append(JC3)
    w["Jobs"].append(["C924-1", "Test Reword", SV, 1000, "Active", None, 1, "Draw the site plan", None, None, None, None, None,
                      text, "medium", "2026-12-06"])
    for n in ("Invoices", "Job cards", "Rules"): w.create_sheet(n)
    return T.build_tasks(w, today2, [])[0]
run1, run2 = card_ids("1. Ann: Phone the client about access"), card_ids("1. Ann: Ring the client about site access")
check("id: a reworded card of the same kind keeps its id", len(run1) == len(run2) == 1 and run1[0]["task"] != run2[0]["task"]
      and run1[0]["id"] == run2[0]["id"] == "C924-1|admin|next-step")
from shared import board_list as BLX
done_row = {run1[0]["id"]: {"Done": '{"by": "Bo", "at": "2026-12-07T09:00:00Z"}'}}
check("id: a done mark from run 1 keeps the reworded task off the board in run 2", BLX.carry_over(run2, done_row, today2)[0] == [])
check("id: no new id looks like an old-format one", not any(BLX.legacy_id(x["id"]) for x in tasks3 + tasks + run1 + via_card))

# who does it: a role, never a person (Maxwell, 18 Dec 2026): surveying work is the Surveyor's, admin work is Admin's
roles = T.staff_roles()
check("staff roles: Jessica admin, Luke and Josh surveying", roles.get("admin") == ["Jessica"] and roles.get("surveying") == ["Luke", "Josh"])
check("admin work is for Admin, even when the card names Luke", T.who_does("bill", "", roles) == "Admin"
      and T.who_does("chase", "Luke", roles) == "Admin" and T.who_does("check", "", roles) == "Admin" and T.who_does("admin", "", roles) == "Admin")
check("surveying work is for the Surveyor; a name the card gives is ignored", T.who_does("respond", "", roles) == "Surveyor"
      and T.who_does("build", "Josh", roles) == "Surveyor" and T.who_does("review", "Jessica", roles) == "Surveyor"
      and T.who_does("respond", "Luke", {}) == "Surveyor")
check("a role the card line names is used", T.who_does("respond", "Admin", roles) == "Admin" and T.who_does("chase", "surveyor", roles) == "Surveyor")
check("every task carries a role, never a name", all(x.get("person") in ("Admin", "Surveyor") for x in tasks3))

# the Chaser (Maxwell, 14 Dec 2026): it emails councils, the RPA and every other third party by itself; clients are
# always phoned and emailed by a person. Once auto_chase is on, a third-party chase it is sending leaves the board.
def chase_master(auto):
    w = openpyxl.Workbook(); w.remove(w.active)
    ws = w.create_sheet("Jobs"); ws.append(["Job ref", "Client (folder)", "Service (standard)", "Fee / value £", "Job status",
                                            "Waiting on / whose court", "Days since activity", "Auto chasing"])
    for r in [["C930-1", "Test A", SV, 1000, "Active", "them (council)", 42, auto],
              ["C931-1", "Test B", SV, 1000, "Active", "them (client)", 42, None],
              ["C932-1", "Test C", SV, 1000, "Active", "them (solicitor)", 42, None],
              ["C933-1", "Test D", SV, 1000, "Active", "them (RPA)", 42,
               "URGENT: phone RPA (rpa@example.com) - 3 chases unanswered since 2026-09-01"]]: ws.append(r)
    return w
cfg = tmp / "cfg"; shutil.copytree(HERE / "config", cfg)
def set_mode(m):
    (cfg / "settings.csv").write_text("setting,value\nchase_start_date,2026-12-01\nauto_chase," + m + "\n", encoding="utf-8")
COVER = "Waiting on council (Testville) (planning@example.com): chase 2 of 3 due 2026-12-20"
set_mode("on")
tk, _ = T.build_tasks(chase_master(COVER), today2, [], cfg_dir=cfg)
byc = {}
for x in tk: byc.setdefault(x["job"], []).append(x["task"])
check("Chaser on: a council chase it is sending is not on the board", not any(t.startswith("Chase") for t in byc.get("C930-1", [])))
check("Chaser on: a client is still called and emailed by a person", any(t.startswith("Call and email") for t in byc["C931-1"]))
check("Chaser on: a third party it is not chasing (no address, paused...) stays a person's task",
      any(t.startswith("Chase") for t in byc["C932-1"]))
check("all automatic chases unanswered: phone them", any(t.startswith("Phone RPA") for t in byc["C933-1"]))
tk, _ = T.build_tasks(chase_master("Paused: council (Testville) not chased (client asked us to wait)"), today2, [], cfg_dir=cfg)
check("paused on the master: the council chase is back on the board", any(x["task"].startswith("Chase") for x in tk if x["job"] == "C930-1"))
set_mode("dry-run")
tk, _ = T.build_tasks(chase_master(COVER), today2, [], cfg_dir=cfg)
check("dry-run: nothing is sent, so the council chase stays on the board", any(x["task"].startswith("Chase") for x in tk if x["job"] == "C930-1"))
from register import briefs as B
hc = B.load_howto(B.howto_kind({"kind": "chase", "party": "client"}))
check("a client chase uses the phone-and-email how-to", hc["kind"] == "chase-client" and hc["title"].startswith("Phone and email")
      and B.howto_kind({"kind": "chase", "party": "council"}) == "chase")

shutil.rmtree(tmp, ignore_errors=True)
# a drafted email sits in one person's Outlook: the task is to send the email, never to finish or check a draft
check("no draft tasks: 'finish the draft reply' becomes send an email about it",
      T.no_draft("Finish the draft reply to Jane Tucker about the access licence") == "Send Jane Tucker an email about the access licence")
check("no draft tasks: a named person's draft, with a because",
      T.no_draft("Check Luke's drafted email to the RPA about the claim, because the window closes Friday")
      == "Send the RPA an email about the claim because the window closes Friday")
check("no draft tasks: no subject known", T.no_draft("Send the unsent draft to Bob Smith") == "Send Bob Smith an email about this job")
check("no draft tasks: other actions untouched", T.no_draft("Reply to Jane Tucker about the fee") == "Reply to Jane Tucker about the fee"
      and T.no_draft("Draft the planning statement") == "Draft the planning statement")
check("no draft tasks: the card's next action is rewritten",
      T.card_action("1. Luke: Finish the draft reply to Jane Tucker about the licence. (by 8 Dec 2026)")[0] == "Send Jane Tucker an email about the licence")

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

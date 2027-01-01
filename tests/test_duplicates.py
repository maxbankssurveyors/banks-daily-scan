"""One task per real action, jobs on hold, learned suggested times and the "Stage checked" date (register/tasks.py).
No network, made-up data. Run from the repo folder: python tests/test_duplicates.py"""
import datetime as dt, sys
from pathlib import Path
import openpyxl
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from register import tasks as T

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)
D = dt.date
TODAY = D(2027, 1, 11)

JC = ["Job ref", "Client (folder)", "Service (standard)", "Fee / value £", "Deadline", "Job status", "Waiting on / whose court",
      "Days since activity", "Ball in court (thread)", "Last inbound (date | from | role)", "Next action (specific)", "Confidence",
      "Last deep check"]
def job(ref="C900-1", court="them (council)", next_=None, deadline=None, inbound=None, ball=None, fee=1000, checked="2027-01-08",
        conf="high", status="Active"):
    return [ref, "Test Farm", "Valuation", fee, deadline, status, court, 40, ball, inbound, next_, conf, checked]

def book(jobs, cards=()):
    w = openpyxl.Workbook(); w.remove(w.active)
    ws = w.create_sheet("Jobs"); ws.append(JC)
    for r in jobs: ws.append(r)
    c = w.create_sheet("Job cards")
    c.append(["Job ref", "Where it's at", "Next action", "Override: next action", "Deadline note", "Card updated", "Confidence"])
    for r in cards: c.append(list(r) + [None] * (7 - len(r)))
    for n in ("Invoices", "Rules"): w.create_sheet(n)
    return w

def build(jobs, cards=(), states=None):
    return T.build_tasks(book(jobs, cards), TODAY, [], states=states)[0]
def ids(ts, job_ref=None): return sorted(t["id"] for t in ts if not job_ref or t["job"] == job_ref)
def chases(ts): return [t for t in ts if t["kind"] == "chase" or t["task"].startswith(("Chase", "Phone", "Call"))]

# --- one job: the court chase and a card step for the same chase
EMAIL = "1. Admin: Phone the council for the decision"
one = build([job(next_=EMAIL)])
check("one job, chase and phone the same council: one task", len(chases(one)) == 1)
check("the survivor keeps an id it would have had anyway", one and all(t["id"] in ("C900-1|chase|council", "C900-1|admin|next-step") for t in chases(one)))
check("different parties stay two tasks", len(chases(build([job(next_="1. Admin: Phone the solicitor for the title plan")]))) == 2)
check("a bill and a chase stay two tasks", len(build([job(next_="1. Admin: Raise the fee account")])) == 2)
two = build([job(next_="1. Admin: Phone the council about application 3/2027/0002")])
check("a ref only one side names does not stop the merge", len(chases(two)) == 1)
apart = T.same_action({"job": "C900-1", "client_ref": "C900", "kind": "chase", "source": "card", "task": "Chase the council about the barn application"},
                      {"job": "C900-1", "client_ref": "C900", "kind": "admin", "source": "card", "task": "Phone the council about the slurry store application"})
check("same council, different applications: not the same action", not apart)
act = lambda title, kind="chase", j="C900-1", **kw: dict({"job": j, "client_ref": j.split("-")[0], "kind": kind, "source": "court", "task": title}, **kw)
check("two different councils: not the same action", not T.same_action(act("Chase Testvale Council: no reply in 40 days"), act("Chase Mockford Council: no reply in 40 days")))
check("same email subject on one job: the same action", T.same_action(act("Reply to Pat Example about the access licence", "respond"),
                                                                       act("Reply to the other side about the access licence", "respond")))
check("a reply and a chase are different actions", not T.same_action(act("Reply to Pat Example", "respond"), act("Chase Pat Example")))
check("a deadline task is never merged", not T.same_action(act("Check the job is on track for the deadline", "admin", source="deadline"),
                                                           act("Check the job is on track for the deadline", "admin", source="deadline")))

# --- two jobs given the same ref by mistake share their ids: one task stays, never none
twin = [job(next_="1. Surveyor: Email Pat Example the corrected plan"), job(next_="1. Surveyor: Email Pat Example the corrected plan")]
one_ref = lambda ts: [t for t in ts if t["id"].endswith("next-step")]
check("two jobs with one ref: the task is not lost", len(one_ref(build(twin[:1]))) == 1 and len(one_ref(build(twin))) >= 1)
same = [act("Reply to Pat Example", "respond", id="C900-1|respond|client", date_kind=None, effort=0.5, value=0, due=None, waited=3) for _ in range(2)]
check("two tasks with one id: exactly one stays", len(T.one_each(same, TODAY)) == 1)
held = lambda text: T.on_hold({}, {"Where it's at": text}, {})
check("on hold only when the card says so", held("The client put the sale on hold until spring.") and not held("We cannot tell if it is being sold or on hold.")
      and not held("Ask whether the project is still on hold.") and not held("The job is no longer on hold."))

# --- two jobs of one client, one chase of one party from one email
IN = "2027-01-02 | Pat Example | solicitor"
pair = [job("C900-1", "them (solicitor)", inbound=IN), job("C900-2", "them (solicitor)", inbound=IN, fee=3000)]
got = build(pair)
check("one chase over two jobs of a client: one task, on the bigger job", ids(got) == ["C900-2|chase|solicitor"])
check("three tasks between two jobs for that chase: one",
      len(chases(build([pair[0][:10] + ["1. Admin: Phone Pat Example for the deeds"] + pair[0][11:], pair[1]]))) == 1)
check("another client's job is not merged", len(build([pair[0], job("C901-1", "them (solicitor)", inbound=IN)])) == 2)
check("another email thread is not merged", len(build([pair[0], job("C900-2", "them (solicitor)", inbound="2027-01-03 | Pat Example | solicitor")])) == 2)
check("no thread evidence: keep both", len(build([job("C900-1", "them (solicitor)"), job("C900-2", "them (solicitor)")])) == 2)

# --- a fixed deadline always wins, and is never dropped
NOTE = "15 Jan 2027 – Appeal must be in"
fx = build([job("C900-1", "them (solicitor)", inbound=IN, fee=9000), job("C900-2", "them (solicitor)", inbound=IN, fee=10,
            next_="1. Admin: Chase Pat Example for the appeal papers")], [["C900-2", None, None, None, NOTE]])
check("the task with the fixed deadline survives a bigger fee", [t["job"] for t in chases(fx)] == ["C900-2"] and chases(fx)[0].get("date_kind") == "fixed")

# --- ticked off: the twin does not take its place
tick = {"C900-2": {"step_done": {"task": "C900-2|chase|solicitor", "chase": "2027-01-20"}}}
check("a chase ticked off and waiting does not come back as its twin", chases(build(pair, states=tick)) == [])

# --- on hold: no chase
held = build([job()], [["C900-1", "The job is on hold until the client decides."]])
check("a card that says on hold gives no chase", chases(held) == [])
check("no longer on hold: chased", len(chases(build([job()], [["C900-1", "No longer on hold; with the council."]]))) == 1)
check("on hold still gives other tasks", len(build([job(next_="1. Admin: Raise the fee account")], [["C900-1", "On hold."]])) == 1)

# --- a chase is not overdue before its own chase date
later = build([job(next_="1. Admin: Chase the council after 20 Jan 2027")])
check("'chase after 20 Jan': nothing to chase before then", chases(later) == [])
own = build([job(next_="1. Admin: Chase the council (by 20 Jan 2027)", deadline=D(2027, 1, 5))])
c = chases(own)
check("a chase keeps its own date, not a passed deadline", len(c) == 1 and c[0].get("due") == D(2027, 1, 20) and "was" not in c[0]["why"]
      and c[0].get("date") is None)
check("the passed deadline still has a task", any(t["source"] == "deadline" for t in own))

# --- learned suggested times
def done(task, took, at="2027-01-08T10:00:00Z"): return {"step_done": {"task": task, "took": took, "at": at, "chase": "2027-01-09"}}
def logs(*rows): return {"log": [{"by": "Bo", "at": f"2027-01-0{1 + i % 8}T10:00:00Z", "text": x} for i, x in enumerate(rows)]}
line = lambda step, n: f"Done: {step}. Waiting until 20 Jan 2027. Took {n} min"
st = {f"C95{i}-1": done(f"C95{i}-1|chase|council", n) for i, n in enumerate((20, 22, 23, 30))}
check("fewer than 5 real times: the policy value stands", "chase" not in T.learned_effort(st))
st["C959-1"] = logs(line("Chase the council: no reply in 20 days", 26))
check("5 real times (step_done and the log): their median to the nearest 5 minutes", abs(T.learned_effort(st)["chase"] - 25 / 60) < 1e-9)
check("clamped to 5 minutes and 4 hours", abs(T.learned_effort({"C950-1": logs(*[line("Reply to Pat", 1)] * 5)})["respond"] - 5 / 60) < 1e-9
      and T.learned_effort({"C950-1": logs(*[line("Raise fee account", 600)] * 5)})["bill"] == 4)
undone = logs(*[line("Reply to Pat", 30)] * 5, "Put back: the step was not done after all")
check("a time put back is not counted", T.learned_effort({"C950-1": undone}) == {})
check("a step whose kind is not known is left out", T.learned_effort({"C950-1": logs(*[line("Sort the thing", 30)] * 9)}) == {})
both = {"C950-1": dict(done("C950-1|respond|client", 30), **logs(*[line("Reply to Pat", 30)] * 4))}
both["C950-1"]["log"].append({"at": "2027-01-08T10:00:00Z", "text": line("Reply to Pat", 30)})
check("step_done and its own log line count once", len(T.done_times(both)) == 5)
got = [t for t in build([job()], states=st) if t["kind"] == "chase"]
check("the morning run uses the learned time", got and abs(got[0]["effort"] - 25 / 60) < 1e-9)
own_h = build([job()], states=dict(st, **{"C900-1": {"hours": 1.5, "hours_task": "C900-1|chase|council"}}))
check("staff's own hours for the job still win", own_h[0]["effort"] == 1.5)

# --- "Stage checked"
def stage(j, card=()):
    cards, rows = T.job_cards(book([j], [list(card)] if card else []), people={}, xero={}, today=TODAY)
    return cards["C900-1"].get("Stage checked"), rows[0].get("Stage checked")
check("Stage checked: the last deep check, on the card and the row", stage(job(checked="2027-01-08")) == ("2027-01-08",) * 2)
check("Stage checked: else the card's date", stage(job(checked=None), ["C900-1", None, None, None, None, D(2027, 1, 7)]) == ("2027-01-07",) * 2)
check("Stage checked: left out when unknown or only a fallback card", stage(job(checked=None)) == (None, None)
      and stage(job(conf="fallback")) == (None, None))

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

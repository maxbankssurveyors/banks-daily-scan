// The page's day planning against the same cases as the morning run (tests/plan_cases.json), and the lanes.
// Run from the repo folder: node desk/test_day.mjs
import { readFileSync } from "node:fs";
import { fill, laneOf, withState, archived, inArchive, finishedOn, dayFor, jobItem, lookAgain, claimer, cardItem, toClaim, looseCards, openJobs, stageCheck } from "./public/day.js";
import { phaseOf } from "./public/phase.js";
import { changeJob, changeTodo, newTodos } from "./public/job-state.js";
import { claimItem, unclaimItem } from "./public/work.js";
let ok = true;
const check = (n, c) => { console.log((c ? "PASS " : "FAIL ") + n); ok &&= !!c; };
const { today, fill: cases } = JSON.parse(readFileSync(new URL("../tests/plan_cases.json", import.meta.url)));
for (const c of cases) {
  const r = fill(c.items, c.hours, today);
  check("fill: " + c.name, JSON.stringify([r.day.map((x) => x.id), r.left.map((x) => x.id)]) === JSON.stringify([c.day, c.left]));
}
const row = (x, st) => withState({ "Job ref": "C1-1", "Job status": "Active", ...x }, st), lane = (x, st) => laneOf(row(x, st), today);
const who = { me: "Luke", now: `${today}T10:00:00Z`, names: ["Luke", "Jessica"] };
check("lanes: a fixed deadline this week is Do now, even while an invoice is unpaid", lane({ "Job status": "Awaiting payment", Deadline: "2026-12-30", "Deadline kind": "fixed", "Owed £": 90 }) === "now");
check("lanes: an unpaid invoice does not hide work waiting on us", lane({ "Owed £": 90, Court: "us" }) === "ours" && lane({ "Job status": "Awaiting payment", Court: "us" }) === "ours");
check("lanes: with the council", lane({ Court: "them" }) === "waiting" && lane({ "Waiting on": "COUNCIL – Wyre" }) === "waiting");
check("lanes: a chase that is due is our move", lane({ Court: "them", Plan: { kind: "chase", step: "Chase" } }) === "ours");
check("lanes: work done, money to come; paid is ready to close; quiet is in none", lane({ "Job status": "To invoice" }) === "money" && lane({ "Job status": "Complete" }) === "close" && lane({ "Job status": "On hold" }) === null);
check("lanes: the council's own target is not Do now", lane({ Deadline: "2026-12-29", "Deadline kind": "theirs", Court: "them" }) === "waiting");
const done = changeJob({}, { action: "step_done", step: "Serve notice", task: "x", chase: "2027-01-05" }, who);
check("Done parks the job in Waiting until its date, or until there is a new step", lane({ Plan: { step: "Serve notice" } }, done) === "waiting" && lane({ Plan: { step: "Something new" } }, done) === "ours"
  && laneOf(row({ Plan: { step: "Serve notice" } }, done), "2027-01-05") === "ours");
const close = (invoiced, paid) => changeJob({}, { action: "complete", sent: true, invoiced, paid }, who);
check("Completed and unpaid: stays with the money until Xero shows it paid, then archived", lane({ "Owed £": 90 }, close("yes", false)) === "money" && !archived(row({}, close("yes", false)))
  && archived(row({ "Xero paid": true, "Xero n": 1 }, close("yes", false))));
const change = (st, body, x = {}, by = who) => changeJob(st, body, { ...by, row: { "Job ref": "C1-1", ...x } }), refused = (f) => { try { f(); return false; } catch (e) { return e.status === 400; } };
const closed = change({}, { action: "complete", sent: true, invoiced: "yes", paid: false }, { "Xero n": 1, "Xero paid": true });
check("Completed: a deposit already paid does not archive a job whose last bill is unpaid; a newer paid one does", !archived(row({ "Xero paid": true, "Xero n": 1 }, closed)) && archived(row({ "Xero paid": true, "Xero n": 2 }, closed)));
const notBilled = change({}, { action: "complete", sent: true, invoiced: "no", paid: false });
check("Completed before the bill: archived once a new invoice is paid", !archived(row({}, notBilled)) && archived(row({ "Xero paid": true, "Xero n": 1 }, notBilled)));
const fixedRow = { Deadline: "2026-12-31", "Deadline kind": "fixed", Plan: { task: "x", step: "Serve notice" } }, step = (o) => ({ action: "step_done", step: "Serve notice", task: "x", chase: "2027-01-05", ...o });
check("Done cannot park a job past its fixed deadline unless the deadline is met", refused(() => change({}, step(), fixedRow)) && lane(fixedRow, change({}, step({ chase: "2026-12-31" }), fixedRow)) === "waiting");
const met = change({}, step({ met: true }), fixedRow);
check("deadline met: it is cleared, and Undo brings it back", row(fixedRow, met).Deadline === "" && row(fixedRow, change(met, { action: "step_undo" }, fixedRow)).Deadline === "2026-12-31");
const both = change(change({}, step({ task: "a", chase: "2027-01-05" })), step({ task: "b", chase: "2027-01-06" }));
check("both finished steps are remembered", both.parked.a === "2027-01-05" && both.parked.b === "2027-01-06" && !("b" in change(both, { action: "step_undo" }).parked));
check("Undo puts a job back on today's list", change(change({ today }, step()), { action: "step_undo" }).today === today);
const cleared = change({}, { action: "deadline", date: "" }, { Deadline: "2026-12-30" });
check("a deadline removed stays removed, but a new fixed one shows", row({ Deadline: "2026-12-30", "Deadline kind": "fixed" }, cleared).Deadline === "" && withState({ Deadline: "2027-01-20", "Deadline kind": "fixed" }, cleared, today).Deadline === "2027-01-20");
const still = change({}, { action: "stage", value: "Waiting" }, { Stage: "Waiting" });
check("Still right does not freeze the stage", withState({ Stage: "Waiting" }, still, today).Stage === "Waiting" && withState({ Stage: "Decided" }, still, today).Stage === "Decided");
check("time is for the step it was set on", jobItem(row({ Plan: { task: "x", hours: 0.25 } }, change({}, { action: "hours", value: 2, task: "x" })), today).hours === 2 && jobItem(row({ Plan: { task: "y", hours: 0.25 } }, change({}, { action: "hours", value: 2, task: "x" })), today).hours === 0.25);
check("a chase dated ahead is Waiting, and not red", lane({ Court: "us", Hold: "2027-01-11", Deadline: "2026-12-24", "Deadline kind": "promise" }) === "waiting" && phaseOf(row({ Hold: "2027-01-11", Deadline: "2026-12-24", "Deadline kind": "promise" }), today) === "doing");
check("Completed: said to be paid, but Xero shows money owed: not archived", !archived(row({ "Owed £": 90 }, close("yes", true))) && archived(row({}, close("yes", true))) && archived(row({}, close("none", false))));
const fin = (s, x, st) => inArchive(row({ "Job status": s, ...x }, st));
check("Archive: jobs the master shows finished are listed without anyone pressing Completed", fin("Complete") && fin("Payment not confirmed"));
check("Archive: live, quiet, unbilled and unpaid jobs are not listed", !fin("Active") && !fin("Quiet (3-12 months)") && !fin("Dormant (no activity 12 months+)") && !fin("To invoice") && !fin("Awaiting payment") && !fin("") && !fin("Payment not confirmed", { "Owed £": 90 }));
check("Archive: listing a job does not call it paid: it stays with the money", !archived(row({ "Job status": "Payment not confirmed" })) && lane({ "Job status": "Payment not confirmed" }) === "money");
check("Archive: the person's answer wins over the master: said unpaid leaves it, said paid keeps it", !fin("Payment not confirmed", {}, close("yes", false)) && fin("Payment not confirmed", {}, close("yes", true)));
check("Archive: dated by Completed, else the last thing that happened; a date in words is left out", finishedOn(row({}, close("yes", true))) === today && finishedOn(row({ Updated: "2025-04-02", "Last activity": "2025-01-01" })) === "2025-04-02"
  && finishedOn(row({ "Last activity": "2024-07-22" })) === "2024-07-22" && finishedOn(row({ "Last activity": "early 2025" })) === "");
check("Completed but not invoiced: still to invoice", lane({}, close("no", false)) === "money");
check("colours: unpaid never hides a near deadline or live work", phaseOf(row({ "Owed £": 90, Deadline: "2026-12-30", "Deadline kind": "fixed" }), today) === "urgent"
  && phaseOf(row({ "Owed £": 90 }), today) === "doing" && phaseOf(row({ "Job status": "Awaiting payment", "Owed £": 90 }), today) === "invoice"
  && phaseOf(row({ Deadline: "2026-12-30", "Deadline kind": "theirs" }), today) === "doing" && phaseOf(row({}, close("yes", true)), today) === "done");
const team = [{ name: "Luke", hours: 3, role: "surveying" }, { name: "Jessica", hours: 7.5, role: "admin" }];
check("nobody is given a job: not its owner, not the admin person, not a name the morning run or the board put on it", ["Luke", "Jessica"].every((n) => !dayFor(n, [row({ Surveyor: "Luke", Court: "us", Plan: { role: "Admin", for: "Luke" } }, { owner: "Luke" }),
  row({ Surveyor: "Luke", Deadline: "2026-12-30", "Deadline kind": "fixed" })], [], team, today).day.length));
const d = dayFor("Luke", [Object.assign(row({ Court: "us", Plan: { task: "s", role: "Surveyor", hours: 1 } }), { _card_claim: "Luke" })], [{ id: "t", who: "Luke", due: today, title: "x" }, { id: "u", who: "Luke", due: "2027-02-01", title: "later" }], team, today);
check("a day holds jobs and tasks due; a later task waits", d.day.length === 2 && Math.abs(d.used - 1.25) < 1e-9);
check("a task weeks late still goes on the day", dayFor("Luke", [], [{ id: "t", who: "Luke", due: "2026-11-01", title: "x" }], [{ name: "Luke", hours: 3, role: "surveying" }], today).day.length === 1 && fill([{ id: "t", todo: { }, hours: 0.25, value: 0, date: "2026-11-01", date_kind: "promise" }, { id: "fee", hours: 0.25, value: 900 }], 3, today).day[0].id === "t");
check("look again: a week on, but before a fixed deadline", lookAgain(row({}), today) === "2027-01-04" && lookAgain(row({ Deadline: "2026-12-31", "Deadline kind": "fixed" }), today) === "2026-12-30" && lookAgain(row({ Deadline: "2027-01-04", "Deadline kind": "fixed" }), today) === "2027-01-01");
check("someone with no job hours still sees their tasks", dayFor("Max", [], [{ id: "t", who: "Max", due: today, title: "x" }], team, today).day.length === 1);
// ---------------- one list: claims, cards that are no job's step, and tasks for everyone ----------------
{
  const names = ["Luke", "Jessica", "Josh"], luke = { ...who, names }, josh = { ...luke, me: "Josh" }, ids = (l) => l.map((t) => t.id).join();
  const plan = { task: "s1", step: "Write it", role: "Surveyor", hours: 0.5, value: 100 };
  const job = (x, st, card) => Object.assign(row({ Court: "us", Plan: plan, ...x }, st), card && { _card_claim: card });
  const claim = (o) => ({ action: "claim", task: "s1", step: "Write it", expect: "", ...o }), unclaim = { action: "unclaim", task: "s1", step: "Write it" };
  const says = (f) => { try { f(); return ""; } catch (e) { return `${e.status} ${e.message}`; } }, X = { Surveyor: "Josh", Plan: plan };
  const mine = change({}, claim(), X, luke);
  check("claim: saved for the signed-in person and this step, and in the job's history; the owner stays", mine.claim.name === "Luke" && mine.claim.task === "s1" && mine.claim.by === "Luke" && mine.log.at(-1).text === "Claimed" && !("owner" in mine));
  check("claim: whoever owns the job, it is the claimer's", claimer(job({ Surveyor: "Josh" }, { ...mine, owner: "Josh" })) === "Luke");
  const next = { Plan: { ...plan, task: "s2", step: "Send it" } };
  check("claim: for that task only: the job's next task is nobody's, and back in To claim", claimer(job(next, mine)) === "" && !dayFor("Luke", [job(next, mine)], [], team, today).day.length && ids(toClaim([job(next, mine)], [], [], team, names, today)) === "C1-1");
  check("claim: the next task can be claimed by anyone, with nothing to take over", change(mine, claim({ task: "s2", step: "Send it" }), { ...X, ...next }, josh).claim.name === "Josh" && !change(mine, claim({ task: "s2", step: "Send it" }), { ...X, ...next }, josh).claim.was
    && says(() => change(mine, { ...unclaim, task: "s2", step: "Send it" }, { ...X, ...next }, luke)).startsWith("409 Nobody") && claimer(job(next, mine, "Josh")) === "Josh");
  const noId = change({}, { action: "claim", task: "", step: "Ring" }, { Plan: { step: "Ring" } }, luke);
  check("claim: with no task id, the step's words are what count", claimer(job({ Plan: { step: "Ring" } }, noId)) === "Luke" && claimer(job({ Plan: { step: "Write" } }, noId)) === ""
    && claimer(job({ Plan: { step: "Ring" } }, noId, "Josh")) === "Luke" && claimer(job({ Plan: { step: "Write" } }, noId, "Josh")) === "Josh");
  check("claim: one made on the board's card carries over; a released one beats it", claimer(job({}, {}, "Josh")) === "Josh" && claimer(job({}, change({}, unclaim, X, { ...josh, card: "Josh" }), "Josh")) === "");
  check("claim: someone else got there first: 409 with their name", says(() => change(mine, claim(), X, josh)) === "409 Luke claimed this a moment ago."
    && says(() => change({}, claim(), X, { ...luke, card: "Josh" })) === "409 Josh claimed this a moment ago.");
  check("claim: taken over when the page knew who had it; fine if they have let go since; twice is harmless", change(mine, claim({ expect: "Luke" }), X, josh).claim.name === "Josh"
    && change({}, claim({ expect: "Josh" }), X, luke).claim.name === "Luke" && change(mine, claim(), X, luke).claim.name === "Luke");
  check("claim: refused when the job has moved on, the step is ticked off, or the job is completed", says(() => change({}, claim({ task: "old" }), X, luke)).startsWith("409")
    && says(() => change(change({}, step({ task: "s1", step: "Write it" }), X, josh), claim(), X, luke)).startsWith("409 Josh") && says(() => change(close("yes", false), claim(), X, luke)).startsWith("409"));
  const let_go = change(mine, unclaim, X, luke);
  check("unclaim: kept with no name; only by whoever has it", let_go.claim.name === "" && let_go.log.at(-1).text === "Unclaimed" && says(() => change(mine, unclaim, X, josh)).startsWith("409 Luke") && says(() => change(let_go, unclaim, X, luke)).startsWith("409"));
  const fin = change(mine, step({ task: "s1", step: "Write it" }), X, luke);
  check("Done ends the claim: when the task is due again it is in To claim, not in anyone's day", fin.claim.name === "" && laneOf(job({}, fin), today) === "waiting" && !dayFor("Luke", [job({}, fin, "Luke")], [], team, "2027-01-05").day.length && ids(toClaim([job({}, fin, "Luke")], [], [], team, names, "2027-01-05")) === "C1-1");
  check("Done by someone else ends it too, on the job or on the card; Done on a task nobody claimed gives it to no one", claimer(job({}, change(mine, step({ task: "s1", step: "Write it" }), X, josh))) === ""
    && claimer(job(next, change({}, step({ task: "s1", step: "Write it" }), X, { ...josh, card: "Luke" }))) === "" && claimer(job({}, change({}, step({ task: "s1", step: "Write it" }), X, { ...josh, card: "" }), "Josh")) === "");
  check("changing the owner moves the job to nobody's list, and leaves it with whoever claimed it", claimer(job({}, change(mine, { action: "owner", name: "Josh" }, X, luke))) === "Luke" && claimer(job({}, change({}, { action: "owner", name: "Josh" }, X, luke))) === "");
  check("Completed ends the claim, a card's too", claimer(job({}, change(mine, { action: "complete", sent: true, invoiced: "yes", paid: true }, X, luke), "Jessica")) === "");
  check("Undo of Done leaves the claim as it was", claimer(job({}, change(fin, { action: "step_undo" }, X, luke))) === "Luke"
    && claimer(job({}, change(change({}, step({ task: "s1", step: "Write it" }), X, { ...luke, card: "Josh" }), { action: "step_undo" }, X, { ...luke, card: "Josh" }), "Josh")) === "Josh"
    && claimer(job({}, change(change({}, step({ task: "s1", step: "Write it" }), X, { ...luke, card: "" }), { action: "step_undo" }, X, { ...luke, card: "Luke" }), "Luke")) === "");
  check("ticking off an older step, from a page not refreshed, leaves the claim on the new one", claimer(job({}, change(mine, step({ task: "old", step: "Ring" }), X, luke))) === "Luke");
  check("claimed work is our move, whatever lane it was in", laneOf(job({ Court: "them" }, mine), today) === "ours" && laneOf(job({ Hold: "2027-02-01" }, mine), today) === "ours" && laneOf(job({ "Job status": "To invoice", Court: "" }, {}, "Luke"), today) === "ours"
    && laneOf(job({}, fin, "Luke"), today) === "waiting");

  const busy = [{ name: "Luke", hours: 1, role: "surveying" }, { name: "Josh", hours: 1, role: "surveying" }];
  const jobs = [job({ "Job ref": "C950-1", Surveyor: "Luke", Plan: { ...plan, value: 900 } }), job({ "Job ref": "C950-2", Surveyor: "Luke", Plan: { ...plan, value: 800 } }), job({ "Job ref": "C950-3", Surveyor: "Josh", Plan: { ...plan, value: 10 } }, mine),
    job({ "Job ref": "C950-4", Plan: { ...plan, value: 700 } }), job({ "Job ref": "C950-5", Surveyor: "Luke", Court: "them" })];
  const card = (id, x) => ({ id, title: id, job_ref: "C950-1", effort_h: 0.25, value: null, due: null, kind: "bill", done: null, snoozed_until: null, claimed_by: null, ...x });
  const cards = [card("k1", { claimed_by: "Luke" }), card("k2", { value: { amount: 750 } }), card("k3", { claimed_by: "Left" })];
  const l = dayFor("Luke", jobs, [], busy, today, cards);
  check("a claimed job and a claimed card are in the day however full it is, in their usual place", ids(l.day) === "C950-3,card|k1" && !l.left.length && l.used === 0.75 && ids(dayFor("Luke", [1, 2, 3, 4].map((n) => job({ "Job ref": `C95-${n}` }, mine)), [], busy, today).day) === "C95-1,C95-2,C95-3,C95-4" && jobItem(jobs[2], today).claimed === true && jobItem(jobs[0], today).claimed === false);
  check("claimed work shows for someone who is off today", ids(dayFor("Max", [job({}, {}, "Max")], [], busy, today, [card("k", { claimed_by: "Max" })]).day) === "C1-1,card|k");
  check("to claim: everything nobody has claimed, whoever owns it, in order; not what is waiting", ids(toClaim(jobs, cards, [], busy, ["Luke", "Josh"], today)) === "C950-1,C950-2,card|k2,C950-4,card|k3");
  check("to claim: a task someone was given is never offered", ids(toClaim([job({ Surveyor: "Luke", Plan: { ...plan, hours: 0.75 } })], [], [{ id: "t", who: "Luke", due: today, title: "x" }], busy, ["Luke"], today)) === "C1-1");
  check("to claim: a claim by someone off today is not offered again", !toClaim([job({}, {}, "Max")], [card("k", { claimed_by: "Max" })], [], busy, ["Luke", "Max"], today).length);
  const it = cardItem(card("k", { kind: "reply", effort_h: 2, value: { amount: 40 }, due: "2026-12-30", fixed: true, claimed_by: "Luke" }));
  check("a card's place in the order comes from its own date, value and time", it.id === "card|k" && it.card.id === "k" && it.hours === 2 && it.value === 40 && it.date === "2026-12-30" && it.date_kind === "fixed" && it.claimed && it.replying && it.waited === 0);
  const loose = (cs, js) => ids(looseCards(cs, js, today));
  check("cards of their own: not a job's step in the list, done, put off, or off the board", loose([card("s1"), card("a"), card("b", { done: { by: "Luke" } }), card("c", { snoozed_until: "2026-12-30" }), card("d", { snoozed_until: today }), card("e", { on_board: false })], [job({})]) === "a,d");
  check("cards of their own: no open card vanishes when its job is waiting, quiet, gone or completed; a step ticked off is not offered", [[job({ Court: "them" })], [job({ "Job status": "On hold" })], [], [job({ "Job status": "To invoice", Court: "" })], [job({}, close("no", false))]]
    .every((js) => loose([card("s1")], js) === "s1") && loose([card("s1")], [job({}, fin)]) === "");

  // Done on a job that had no step of its own, then the morning run finds one: that is new work
  const blank = change({}, { action: "step_done", step: "", task: "", chase: "2027-01-05" }, { "Next step": "Ring" }, luke), found = { Plan: { ...plan, for: undefined }, Deadline: "2026-12-30", "Deadline kind": "fixed" };
  check("Done with no step of its own: the job waits, until the morning run finds a step", laneOf(job({ Plan: undefined, Court: "us" }, blank), today) === "waiting" && laneOf(job(found, blank), today) === "now" && change(blank, claim(), { Plan: plan }, luke).claim.name === "Luke");
  // claiming the card of a job that is waiting claims the job's step: the same as its sheet
  const pressed = async (press, st, x, cd = card("s1")) => { const sent = [], c = { me: "Luke", today, putOff: [], jobs: [job({ Court: "them", Plan: { ...plan, kind: "check" }, ...x }, st)], change: (ref, b) => sent.push(`${ref} ${b.action} ${b.task}`), card: (id, a) => sent.push(`card ${id} ${a}`) }; await press(cardItem(cd), c); return sent.join(); };
  check("claim on a waiting job's card row, after it was let go: goes on the job, so it is not beaten by the claim let go", await pressed(claimItem, let_go) === "C1-1 claim s1" && await pressed(unclaimItem, {}) === "C1-1 unclaim s1"
    && await pressed(claimItem, {}, {}, card("other")) === "card other claim" && await pressed(claimItem, close("no", false)) === "card s1 claim");
  const took = change(mine, claim({ expect: "Luke" }), X, josh), back = { ...unclaim, back: true };
  check("Undo of a take-over gives it back to whoever had it, on the job or the card; Unclaim does not", change(took, back, X, josh).claim.name === "Luke" && change(took, unclaim, X, josh).claim.name === ""
    && change(change({}, claim({ expect: "Josh" }), X, { ...luke, card: "Josh" }), back, X, luke).claim.name === "Josh" && change(mine, back, X, luke).claim.name === "" && change(change(took, claim(), X, josh), back, X, josh).claim.name === "Luke");
  check("a private mark that is not a plain yes or no is refused, never shared", ["true", 1].every((v) => ["Luke", "Everyone"].every((w) => refused(() => newTodos({ title: "x", who: w, due: today, private: v }, luke)))));
  check("a copy of a task for everyone cannot be passed on: they have their own", refused(() => changeTodo({ title: "x", who: "Luke", group: "g" }, { action: "pass", who: "Josh" }, luke)) && changeTodo({ title: "x", who: "Luke" }, { action: "pass", who: "Josh" }, luke).who === "Josh");

  const each = newTodos({ title: "Close the gates", who: "Everyone", due: today, job: "c950-1" }, luke);
  check("a task for everyone: a copy each, the adder's too, in one group", each.map((t) => t.who).join() === "Luke,Jessica,Josh" && each.every((t) => t.by === "Luke" && t.job === "C950-1" && t.group === each[0].group) && /^[0-9a-f-]{36}$/.test(each[0].group));
  const one = newTodos({ title: "x", who: "Josh", due: today }, luke);
  check("a task for one person has no group; private and everyone cannot go together", one.length === 1 && one[0].who === "Josh" && !("group" in one[0]) && refused(() => newTodos({ title: "x", who: "Everyone", due: today, private: true }, luke)));
}
// a step whose card was put off or ticked off is not still to do; its job shows again when the card comes back
const oj = (card, x = {}, st) => openJobs([row({ "Job ref": "C950-1", "Waiting on": "Us", Plan: { task: "C950-1|check|a", step: "Check it" }, ...x }, st)], [{ id: "C950-1|check|a", ...card }], today).length;
check("openJobs: an open card, or none, leaves the job", oj({}) === 1 && oj({ id: "C950-2|check|a", done: { by: "Sam" } }) === 1);
check("openJobs: put off until later hides it, until today does not", oj({ snoozed_until: "2099-01-01" }) === 0 && oj({ snoozed_until: today }) === 1);
check("openJobs: ticked off on the board, so not still to do", oj({ done: { by: "Sam", at: today } }) === 0);
check("openJobs: a completed job stays, to be invoiced", oj({ done: { by: "Sam", at: today } }, {}, { completed: { by: "Sam", at: today, invoiced: "no", paid: false } }) === 1);
// stage last confirmed: the latest of the morning run's evidence, a staff change of stage and "Still right"
{
  const sc = (x, st) => stageCheck(row({ Stage: "Waiting", ...x }, st), "2027-01-31");
  const at = (d) => ({ by: "Luke", at: `${d}T09:00:00Z` });
  check("stage: never confirmed is a warning", JSON.stringify(sc({})) === JSON.stringify({ on: "", days: null, warn: true }));
  check("stage: the run's date alone; 14 days is fine, 15 is a warning", !sc({ "Stage checked": "2027-01-17" }).warn && sc({ "Stage checked": "2027-01-16" }).warn && sc({ "Stage checked": "2027-01-16" }).days === 15);
  check("stage: the latest of the three wins", sc({ "Stage checked": "2026-12-01" }, { stage: { value: "x", was: "Waiting", ...at("2027-01-20") } }).on === "2027-01-20"
    && sc({ "Stage checked": "2027-01-25" }, { stage_ok: at("2027-01-22") }).on === "2027-01-25" && sc({ "Stage checked": "2026-12-01" }, { stage_ok: at("2027-01-30") }).on === "2027-01-30");
  check("stage: a completed, finished or not Active job has no warning", !sc({}, { completed: at("2027-01-01") }).warn && !sc({ "Job status": "Complete" }).warn
    && !sc({ "Job status": "Payment not confirmed" }).warn && !sc({ "Job status": "On hold" }).warn);
  const a = changeJob({}, { action: "confirm_stage" }, who), b = changeJob(a, { action: "confirm_stage" }, { ...who, me: "Jessica" });
  check("confirm_stage: who and when, and a log line", a.stage_ok.by === "Luke" && a.stage_ok.at === who.now && a.log.at(-1).text === "Stage confirmed as still right" && !a.stage);
  const u = changeJob(b, { action: "confirm_undo" }, who);
  check("confirm_undo: back to the one before, then to none, then refused", u.stage_ok.by === "Luke" && !("stage_ok" in changeJob(u, { action: "confirm_undo" }, who))
    && (() => { try { changeJob({}, { action: "confirm_undo" }, who); return false; } catch (e) { return e.status === 409; } })());
  const dir = (st, body, director) => { try { return changeJob(st, body, { ...who, director }); } catch (e) { return e.status; } };
  check("director only: set and cleared by a director, 403 for anyone else", dir({}, { action: "director", on: true }, true).director.by === "Luke"
    && !("director" in dir({ director: {} }, { action: "director", on: false }, true)) && dir({}, { action: "director", on: true }, false) === 403
    && dir({ director: {} }, { action: "director", on: false }) === 403 && dir({}, { action: "director" }, true) === 400);
}
console.log(ok ? "ALL PASS" : "SOME FAILED"); process.exit(ok ? 0 : 1);

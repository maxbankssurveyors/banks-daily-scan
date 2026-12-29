// The page's day planning against the same cases as the morning run (tests/plan_cases.json), and the lanes.
// Run from the repo folder: node desk/test_day.mjs
import { readFileSync } from "node:fs";
import { fill, laneOf, withState, archived, inArchive, finishedOn, whose, dayFor, jobItem, lookAgain } from "./public/day.js";
import { phaseOf } from "./public/phase.js";
import { changeJob } from "./public/job-state.js";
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
check("whose: admin steps to the admin person, unless someone was named here", whose(row({ Surveyor: "Luke", Plan: { role: "Admin" } }), team) === "Jessica"
  && whose(row({ Surveyor: "Jessica", Plan: { role: "Admin" } }, { owner: "Luke" }), team) === "Luke" && whose(row({ Plan: { role: "Surveyor", for: "Luke" } }), team) === "Luke");
const d = dayFor("Luke", [row({ Surveyor: "Luke", Court: "us", Plan: { role: "Surveyor", hours: 1 } })], [{ id: "t", who: "Luke", due: today, title: "x" }, { id: "u", who: "Luke", due: "2027-02-01", title: "later" }], team, today);
check("a day holds jobs and tasks due; a later task waits", d.day.length === 2 && Math.abs(d.used - 1.25) < 1e-9);
check("whose: whoever the morning run gave it to, so a claimed or passed-on admin step is in their day", whose(row({ Plan: { role: "Admin", for: "Luke" } }), team) === "Luke");
check("a task weeks late still goes on the day", dayFor("Luke", [], [{ id: "t", who: "Luke", due: "2026-11-01", title: "x" }], [{ name: "Luke", hours: 3, role: "surveying" }], today).day.length === 1 && fill([{ id: "t", todo: { }, hours: 0.25, value: 0, date: "2026-11-01", date_kind: "promise" }, { id: "fee", hours: 0.25, value: 900 }], 3, today).day[0].id === "t");
check("look again: a week on, but before a fixed deadline", lookAgain(row({}), today) === "2027-01-04" && lookAgain(row({ Deadline: "2026-12-31", "Deadline kind": "fixed" }), today) === "2026-12-30" && lookAgain(row({ Deadline: "2027-01-04", "Deadline kind": "fixed" }), today) === "2027-01-01");
check("someone with no job hours still sees their tasks", dayFor("Max", [], [{ id: "t", who: "Max", due: today, title: "x" }], team, today).day.length === 1);
check("the named owner is off: whoever the morning run gave it to", whose(row({ Plan: { for: "Luke" } }, { owner: "Josh" }), team) === "Luke");
console.log(ok ? "ALL PASS" : "SOME FAILED"); process.exit(ok ? 0 : 1);

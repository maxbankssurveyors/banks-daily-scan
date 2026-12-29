// The page's day planning against the same cases as the morning run (tests/plan_cases.json), and the lanes.
// Run from the repo folder: node desk/test_day.mjs
import { readFileSync } from "node:fs";
import { fill, laneOf, withState, archived, whose, dayFor } from "./public/day.js";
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
  && archived(row({ "Xero paid": true }, close("yes", false))));
check("Completed: said to be paid, but Xero shows money owed: not archived", !archived(row({ "Owed £": 90 }, close("yes", true))) && archived(row({}, close("yes", true))) && archived(row({}, close("none", false))));
check("Completed but not invoiced: still to invoice", lane({}, close("no", false)) === "money");
check("colours: unpaid never hides a near deadline or live work", phaseOf(row({ "Owed £": 90, Deadline: "2026-12-30", "Deadline kind": "fixed" }), today) === "urgent"
  && phaseOf(row({ "Owed £": 90 }), today) === "doing" && phaseOf(row({ "Job status": "Awaiting payment", "Owed £": 90 }), today) === "invoice"
  && phaseOf(row({ Deadline: "2026-12-30", "Deadline kind": "theirs" }), today) === "doing" && phaseOf(row({}, close("yes", true)), today) === "done");
const team = [{ name: "Luke", hours: 3, role: "surveying" }, { name: "Jessica", hours: 7.5, role: "admin" }];
check("whose: admin steps to the admin person, unless someone was named here", whose(row({ Surveyor: "Luke", Plan: { role: "Admin" } }), team) === "Jessica"
  && whose(row({ Surveyor: "Jessica", Plan: { role: "Admin" } }, { owner: "Luke" }), team) === "Luke" && whose(row({ Plan: { role: "Surveyor", for: "Luke" } }), team) === "Luke");
const d = dayFor("Luke", [row({ Surveyor: "Luke", Court: "us", Plan: { role: "Surveyor", hours: 1 } })], [{ id: "t", who: "Luke", due: today, title: "x" }, { id: "u", who: "Luke", due: "2027-02-01", title: "later" }], team, today);
check("a day holds jobs and tasks due; a later task waits", d.day.length === 2 && Math.abs(d.used - 1.25) < 1e-9);
check("someone with no job hours still sees their tasks", dayFor("Max", [], [{ id: "t", who: "Max", due: today, title: "x" }], team, today).day.length === 1);
check("the named owner is off: whoever the morning run gave it to", whose(row({ Plan: { for: "Luke" } }, { owner: "Josh" }), team) === "Luke");
console.log(ok ? "ALL PASS" : "SOME FAILED"); process.exit(ok ? 0 : 1);

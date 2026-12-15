// Plain node test for the pack page's grouping helpers (no browser): node desk/test_pack_groups.mjs
import { blockOf, planSummary, packProgress } from "./public/pack.js";

let failed = 0;
function check(name, got, want) {
  if (got === want) console.log(`PASS ${name}`);
  else { failed++; console.log(`FAIL ${name}: got ${JSON.stringify(got)}, want ${JSON.stringify(want)}`); }
}

// planned questions: status (and who for asks)
check("found -> found", blockOf({ status: "found", who: "office", group: "agent" }), "found");
check("check -> found", blockOf({ status: "check", who: "office", group: "agent" }), "found");
check("ask client -> client", blockOf({ status: "ask", who: "client", group: "client" }), "client");
check("ask office -> people", blockOf({ status: "ask", who: "office", group: "agent" }), "people");
check("ask surveyor -> people", blockOf({ status: "ask", who: "surveyor", group: "office" }), "people");

// old packs: only group
check("legacy agent -> found", blockOf({ group: "agent" }), "found");
check("legacy office -> people", blockOf({ group: "office" }), "people");
check("legacy client -> client", blockOf({ group: "client" }), "client");

const q = (id, status, who) => ({ id, q: id, status, who });
const pack = {
  questions: [
    q("a", "found", "office"), q("b", "found", "office"), q("c", "found", "client"),
    q("d", "check", "office"),
    q("e", "ask", "office"), q("f", "ask", "surveyor"),
    q("g", "ask", "client"),
  ],
  photos: [],
};
check("planSummary counts", planSummary(pack), "The agent found 4 of 7. 2 for the office or surveyor, 1 for the client.");
check("planSummary on a task's .pack", planSummary({ pack }), "The agent found 4 of 7. 2 for the office or surveyor, 1 for the client.");

// agent-filled answers count until a person ticks them (or marks them not applicable, or clears the answer)
const filled = { questions: [{ id: "a", answer: "Flood zone 1" }, { id: "b", answer: "[check] Grade II" }, { id: "c" }, { id: "d", answer: "Ann" }, { id: "e", answer: "x" }],
  photos: [], pack_state: { answers: { d: { answer: "Ann", ticked: true }, e: { answer: "" } } } };
const pr = packProgress(filled);
check("ticked counts as done", pr.qDone, 1);
check("agent-filled and not ticked", pr.qAgent, 2);
if (failed) { console.log(`${failed} failed`); process.exit(1); }
console.log("all passed");

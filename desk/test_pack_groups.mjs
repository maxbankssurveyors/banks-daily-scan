// Plain node test for the pack page's grouping helpers (no browser): node desk/test_pack_groups.mjs
import { readFileSync } from "node:fs";
import { drafting, blockOf, planSummary, packProgress, pile, queue, askable, laterCount, laterLine, cleanAnswer, optionsOf, joinChosen, chosenIn, isOpen, setAnswer, applies, splitReason, joinReason, clientWaitsOn } from "./public/pack.js";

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

// one question at a time: the two piles
check("surveyor -> surveyor pile", pile({ who: "surveyor" }), "surveyor");
check("judgement -> surveyor pile", pile({ who: "office", judgement: true }), "surveyor");
check("office -> office pile", pile({ who: "office" }), "office");
check("client -> office pile", pile({ who: "client" }), "office");
check("old pack -> office pile", pile({ group: "agent" }), "office");

// the queue: open questions of one pile, skipped ones at the back, later ones left out
const sq = (id, more) => ({ id, q: id, who: "surveyor", ...more });
const work = { questions: [sq("a"), sq("b", { answer: "Yes" }), sq("c"), sq("d", { later: true }), { id: "o", who: "office" }, sq("e")],
  photos: [], pack_state: { answers: { e: { answer: "done", ticked: true } } } };
const ids = (list) => list.map((x) => x.id).join(",");
check("queue: open, this pile, not later", ids(queue(work, "surveyor")), "a,b,c");
check("queue: other pile", ids(queue(work, "office")), "o");
check("queue: skipped go to the back", ids(queue(work, "surveyor", ["b", "a"])), "c,b,a");
check("askable keeps answered ones for the count", ids(askable(work, "surveyor")), "a,b,c,e");
check("later counted", laterCount(work, "surveyor"), 1);
check("later line", laterLine(2), "2 more will be asked later, once the work is done");
setAnswer(work, work.questions[0], { na: true, ticked: false });
check("doesn't apply leaves the queue", ids(queue(work, "surveyor")), "b,c");
setAnswer(work, work.questions[1], { answer: "Yes", ticked: true });
check("answered leaves the queue", ids(queue(work, "surveyor")), "c");
check("later still counts for the draft gate", packProgress({ questions: [sq("d", { later: true })], photos: [] }).ready, false);

// answers and options
check("[check] prefix removed", cleanAnswer("[check] Grade II"), "Grade II");
check("plain answer unchanged", cleanAnswer("Grade II"), "Grade II");
check("options: at most nine strings", optionsOf({ options: ["1", "", 2, "3", "4", "5", "6", "7", "8", "9", "10", "11"] }).join(), "1,3,4,5,6,7,8,9,10");
check("no options", optionsOf({}).length, 0);
check("many joined in option order", joinChosen(["Hay", "Straw", "Grain"], ["Grain", "Hay"]), "Hay; Grain");
check("many read back", chosenIn(["Hay", "Straw", "Grain"], "[check] Hay; Grain").join(), "Hay,Grain");
const form = { questions: [{ id: "c", who: "client" }], photos: [], pack_state: { answers: { c: { answer: "30 seats", ticked: false, from: "client form", at: "2026-12-06" } } } };
setAnswer(form, form.questions[0], { answer: "30 seats", ticked: true, na: false });
check("yes keeps From the client form", form.pack_state.answers.c.from, "client form");
check("yes ticks", isOpen(form, form.questions[0]), false);
setAnswer(form, form.questions[0], { answer: "40 seats", ticked: true });
check("changed words drop From", form.pack_state.answers.c.from, undefined);

// what the agent had is kept with a settled answer
const ag = { questions: [{ id: "a", answer: "[check] Grade II", status: "check" }, { id: "b" }], photos: [] };
const [qa, qb] = ag.questions, got = (id) => JSON.stringify(ag.pack_state?.answers[id]?.agent);
setAnswer(ag, qa, { answer: "Grade", ticked: false });
check("typing does not record the agent's answer", got("a"), undefined);
setAnswer(ag, qa, { answer: "Grade II*", ticked: true });
check("changed: agent's answer kept with its prefix", got("a"), '{"answer":"[check] Grade II","status":"check"}');
qa.answer = "None"; qa.status = "found";
setAnswer(ag, qa, { answer: "Grade I", ticked: false });
setAnswer(ag, qa, { na: false });
check("unrelated edits keep it", got("a"), '{"answer":"[check] Grade II","status":"check"}');
setAnswer(ag, qa, { answer: "None", ticked: true });
check("settling again: the same words are not stored twice", got("a"), '{"status":"found"}');
setAnswer(ag, qa, { answer: "Other", ticked: false });
check("changed later: the agent's words come back", got("a"), '{"answer":"None","status":"found"}');
setAnswer(ag, qb, { na: true, ticked: false });
check("doesn't apply, agent had nothing", got("b"), '{"status":""}');

// `only`: asked just when the other question's ticked answer includes one of the options
const frame = { id: "frame", judgement: true, options: ["New", "Retro", "Again"], pick: "many" };
const why = { id: "why", judgement: true, reason: true, only: { frame: ["Again"] } };
const built = { id: "built", who: "client", status: "ask", only: { frame: ["Retro"] } };
const op = { questions: [frame, why, built], photos: [] };
check("only: not asked while the other is open", applies(op, why) || applies(op, built), false);
check("only: open leaves progress", packProgress(op).qAll, 1);
check("only: open leaves the queue", ids(queue(op, "surveyor")) + "|" + ids(queue(op, "office")), "frame|");
check("only: left out of the summary", planSummary(op), "The agent found 0 of 1. 1 for the office or surveyor, 0 for the client.");
// an answer that matches no button hides nothing already gathered
const og = { questions: [frame, { ...why, answer: "Herd grew" }, built], photos: [], pack_state: { answers: { frame: { answer: "Householder extension", ticked: true } } } };
check("only: an answer from before the buttons hides nothing", og.questions.filter((q) => applies(og, q)).length, 3);
setAnswer(og, frame, { answer: "Glamping pods", ticked: true });
check("only: typed since, just the ones with an answer stay", ids(og.questions.filter((q) => applies(og, q))), "frame,why");
og.pack_state.draft = { by: "Sam", at: "2026-12-01T10:00:00Z" };
check("a draft request stands when new questions arrive", drafting(og), true);
setAnswer(op, frame, { answer: "Retro; Again", ticked: false });
check("only: an unticked answer is still open", applies(op, why), false);
setAnswer(op, frame, { answer: "Retro; Again", ticked: true });
check("only: both come in", ids(queue(op, "surveyor")) + "|" + ids(queue(op, "office")), "why|built");
setAnswer(op, why, { answer: "Also: smaller now", ticked: true });
setAnswer(op, built, { answer: "2024", ticked: true });
check("only: all answered is ready", packProgress(op).ready, true);
setAnswer(op, frame, { answer: "New" });
check("only: first answer changed, they go", `${packProgress(op).qDone}/${packProgress(op).qAll}`, "1/1");
setAnswer(op, frame, { answer: "Again" });
check("only: and come back with their answers kept", `${packProgress(op).qDone}/${packProgress(op).qAll} ${op.pack_state.answers.why.answer}`, "2/2 Also: smaller now");
setAnswer(op, frame, { na: true, ticked: false });
check("only: other not applicable, so asked", applies(op, why) && applies(op, built), true);
check("only: other not in the pack, so asked", applies(op, { id: "z", only: { nope: ["x"] } }), true);
check("only: odd shapes are asked", [null, "x", [], { frame: "Again" }, { frame: [] }].every((only) => applies(op, { id: "z", only })), true);
const loop = { questions: [{ id: "a", only: { b: ["x"] } }, { id: "b", only: { a: ["x"] } }, { id: "c", only: { c: ["x"] } }], photos: [] };
check("only: a loop or itself does not hang", `${packProgress(loop).qAll}`, "1");

// reasoning answers
const R = ["Hay", "Straw", "Grain"];
check("reason joined in option order, point last", joinReason(R, ["Grain", "Hay"], "new herd"), "Hay; Grain; Also: new herd");
check("reason: point alone", joinReason(R, [], " new herd "), "Also: new herd");
check("reason: nothing", joinReason(R, [], "  "), "");
check("reason: ; in the point becomes ,", joinReason(R, ["Hay"], "a; b"), "Hay; Also: a, b");
const sp = (a) => { const x = splitReason(R, a); return `${x.chosen.join()}|${x.also}`; };
check("reason split", sp("Hay; Grain; Also: a, b"), "Hay,Grain|a, b");
check("reason split: point alone", sp("Also: Hay is short"), "|Hay is short");
check("reason split: typed words are kept", sp("[check] Hay; roof leaks"), "Hay|roof leaks");
check("reason split: empty", sp(undefined), "|");

// the demo packs keep to the contract
const demo = JSON.parse(readFileSync(new URL("./public/demo-board.json", import.meta.url), "utf8"));
const dq = demo.reports.flatMap((r) => r.questions);
check("demo options: 2 to 9 short strings, no ;", dq.filter((x) => x.options).every((x) => x.options.length >= 2 && x.options.length <= 9 && x.options.every((o) => typeof o === "string" && o.length <= 40 && !o.includes(";"))), true);
check("demo reasoning questions are judgement, many, with options; evidence names an option", dq.filter((x) => x.reason).every((x) => x.judgement && x.pick === "many" && x.options && (x.evidence || []).every((e) => x.options.includes(e.o))), true);
check("demo has reason and only", dq.some((x) => x.reason) && dq.some((x) => x.only), true);
check("demo pick is one or many", dq.every((x) => x.pick === undefined || x.pick === "one" || x.pick === "many"), true);
check("demo has pick many and later", dq.some((x) => x.pick === "many") && dq.some((x) => x.later === true), true);
check("demo has an SFI advice letter", demo.reports.some((r) => r.report === "SFI advice letter"), true);

// the kind of job is answered before the client is sent questions that depend on it
{
  const kind = { id: "kind", q: "Kind?", who: "surveyor", judgement: true, options: ["Building", "Track"], pick: "one" };
  const cq = { id: "route", q: "Route?", who: "client", only: { kind: ["Track"] } }, plain = { id: "name", q: "Name?", who: "client" };
  const pk = (qs, answers = {}) => ({ id: "C1-1|x", questions: qs, photos: [], pack_state: { answers } });
  check("client questions wait for the kind of job", clientWaitsOn(pk([kind, cq, plain]))?.id, "kind");
  check("... not once it is answered", clientWaitsOn(pk([kind, cq, plain], { kind: { answer: "Building", ticked: true } })), null);
  check("... nor when no client question depends on it", clientWaitsOn(pk([kind, plain, { ...cq, who: "surveyor" }])), null);
}

if (failed) { console.log(`${failed} failed`); process.exit(1); }
console.log("all passed");

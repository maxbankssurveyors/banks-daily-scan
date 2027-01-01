// What staff can change on a job, and on a task they added. Used by the desk Worker (which saves it) and by the page's
// demo mode, so both follow the same rules. Pure: who, when and the staff names are passed in, never taken from the request.
//
// A job's state (kept in its "_state|<ref>" List item; the morning run reads it, shared/board_list.job_states):
//   stage {value, was, by, at}    deadline {date, fixed, was, by, at}    owner "Luke"    hours 0.5, hours_task    today "2026-12-29"
//   step_done {by, at, task, step, chase, took, before}    parked {task id: look-again date}    help {by, at, why}
//   claim {name, task, step, by, at, was}: who is doing that step. It ends when the step is done;
//     name "" once let go or done, so it beats an older claim on the card. was: who it was taken over from, so Undo can give it back
//   completed {by, at, sent, invoiced, paid, n, owed}      log [{by, at, text}], the newest 60
//   stage_ok {by, at, was}: someone pressed "Still right" on the stage; was: the one before, for Undo
//   director {by, at}: Director only. The Worker hides the whole job from everyone who is not a director
// A task someone added ("_todo|<id>"): {title, who, due, job, by, at, done {by, at, took}, history [{by, at, text}],
//   group: the same on every copy of a task given to everyone}

import { withState, owes, heldBy, parked } from "./day.js";
export class ChangeError extends Error { constructor(status, message) { super(message); this.status = status; } }
const bad = (m) => { throw new ChangeError(400, m); };

export const isDay = (s) => {
  if (typeof s !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
  const d = new Date(`${s}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === s;
};
const line = (v, max) => (typeof v === "string" ? v.replace(/\s+/g, " ").trim().slice(0, max) : "");
const uk = (s) => new Date(`${s}T12:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const minutes = (v) => (Number.isFinite(v) && v >= 1 && v <= 600 ? Math.round(v) : null);
export const timeText = (h) => { const m = Math.round(h * 60); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} hr${m % 60 ? ` ${m % 60} min` : ""}`; };

// -> the job's new state. body {action, ...}; ctx {me, now (ISO time), names (staff), row (the job as the morning run wrote
// it), card (who the board's card for this step is claimed by; undefined when not known), director (is me one)}. "was" is the run's own stage or date at the time, so a new one it finds later is not hidden (day.js withState).
export function changeJob(state, body, { me, now, names, row = {}, card, director }) {
  const s = { ...state }, today = now.slice(0, 10), stamp = { by: me, at: now };
  const log = (text) => { s.log = [...(Array.isArray(state.log) ? state.log : []), { ...stamp, text }].slice(-60); };
  const unpark = () => { if (s.parked && s.step_done) { const { [s.step_done.task]: _, ...rest } = s.parked; s.parked = rest; } };
  const plan = { task: row.Plan?.task || "", step: row.Plan?.step || "" }, claim = heldBy(state, row.Plan, card), has = claim?.name || "";
  const setClaim = (name, was) => { s.claim = { name, ...plan, ...stamp, ...(was && { was }) }; };
  const isStep = (body.task || "") === plan.task && (!!plan.task || line(body.step, 300) === line(plan.step, 300));
  const sameStep = () => { if (!isStep) throw new ChangeError(409, "This job has moved on to a new step. Refresh the page to see it."); };
  switch (body.action) {
    case "claim": {
      sameStep();
      if (state.completed) throw new ChangeError(409, "This job is completed. Reopen it first.");
      const done = parked({ ...row, _st: state }, today);
      if (done) throw new ChangeError(409, `${done.by} has ticked this off. Put it back first if it still needs doing.`);
      if (has && has !== me && has !== (body.expect || "")) throw new ChangeError(409, `${has} claimed this a moment ago.`);
      setClaim(me, has === me ? claim.was : has); if (has !== me) log("Claimed");
      break;
    }
    case "unclaim": {               // back: Undo of a take-over, to whoever had it before
      sameStep();
      if (has !== me) throw new ChangeError(409, has ? `${has} has this now, so it was not changed.` : "Nobody has claimed this now.");
      const to = body.back === true && names.includes(claim.was) ? claim.was : "";
      setClaim(to); log(to ? `Unclaimed: back with ${to}` : "Unclaimed"); break;
    }
    case "stage": {
      const value = line(body.value, 120) || bad("Write the stage first.");
      s.stage = { value, was: row.Stage || "", ...stamp }; log(value === state.stage?.value ? `Stage confirmed: ${value}` : `Stage set to: ${value}`);
      break;
    }
    case "confirm_stage": {
      const { was: _, ...was } = state.stage_ok || {};
      s.stage_ok = { ...stamp, ...(state.stage_ok && { was }) }; log("Stage confirmed as still right"); break;
    }
    case "confirm_undo":
      if (!state.stage_ok) throw new ChangeError(409, "That has already been put back.");
      if (state.stage_ok.was) s.stage_ok = state.stage_ok.was; else delete s.stage_ok;
      log("Stage confirmation taken back"); break;
    case "director":
      if (!director) throw new ChangeError(403, "Only a director can change who sees a job.");
      if (typeof body.on !== "boolean") bad("Choose Director only, or Show to everyone.");
      if (body.on) s.director = stamp; else delete s.director;
      log(body.on ? "Marked Director only" : "Shown to everyone"); break;
    case "deadline": {
      const date = body.date || "";
      if (date && !isDay(date)) bad("Choose a date.");
      s.deadline = { date, fixed: !!date && body.fixed === true, was: row.Deadline || "", ...stamp };
      log(date ? `Deadline set to ${uk(date)}${s.deadline.fixed ? " (fixed: legal, council, appeal or grant)" : ""}` : "Deadline removed");
      break;
    }
    case "owner":
      if (body.name && !names.includes(body.name)) bad("Choose someone from the team.");
      s.owner = body.name || ""; log(s.owner ? `Owner set to ${s.owner}` : "Owner removed");       // a label: whoever claimed the task keeps it
      break;
    case "hours":
      if (!Number.isFinite(body.value) || body.value < 5 / 60 - 1e-6 || body.value > 4) bad("Choose a time from 5 minutes to 4 hours.");
      s.hours = Math.round(body.value * 1000) / 1000; s.hours_task = line(body.task, 255); log(`Time for the next step set to ${timeText(s.hours)}`);
      break;
    case "today": s.today = today; unpark(); delete s.step_done; log("Put on today's list"); break;
    case "not_today": delete s.today; break;
    case "step_done": {
      if (!isDay(body.chase) || body.chase <= today) bad("Choose a date after today to look at it again.");
      const step = line(body.step, 300), task = line(body.task, 255), now_ = withState(row, state, today);
      const fixed = now_["Deadline kind"] === "fixed" && now_.Deadline >= today ? now_.Deadline : "";
      if (fixed && body.chase > fixed && body.met !== true) bad(`There is a fixed deadline on ${uk(fixed)}. Choose that day or sooner, or tick that it has been met.`);
      s.step_done = { ...stamp, step, task, chase: body.chase, took: minutes(body.took), before: { deadline: state.deadline, today: state.today, hours: state.hours, hours_task: state.hours_task, claim: (isStep && claim && { ...plan, ...claim }) || undefined } };
      s.parked = Object.fromEntries(Object.entries(state.parked || {}).filter(([, d]) => d > today));
      if (task) s.parked[task] = body.chase;
      if (fixed && body.met === true) s.deadline = { date: "", fixed: false, was: row.Deadline || "", ...stamp };
      delete s.today; delete s.hours; delete s.hours_task;
      if (isStep) setClaim("");      // a claim is for one task: done, it is over, and the job's next task is anyone's
      if (fixed && body.met === true) log(`Deadline of ${uk(fixed)} met`);
      log(`Done: ${step || "the next step"}. Waiting until ${uk(body.chase)}${s.step_done.took ? `. Took ${s.step_done.took} min` : ""}`);
      break;
    }
    case "step_undo":
      if (!state.step_done) throw new ChangeError(409, "That has already been put back.");
      for (const [k, v] of Object.entries(state.step_done.before || {})) if (k !== "deadline" && k !== "claim" && v && !s[k]) s[k] = v;
      if (state.deadline?.at === state.step_done.at) { if (state.step_done.before?.deadline) s.deadline = state.step_done.before.deadline; else delete s.deadline; }   // it was cleared as met
      if (state.claim?.at === state.step_done.at) {      // no one has claimed it since. With none before, ticking the card off put a name on it, so it stays let go
        if (state.step_done.before?.claim) s.claim = state.step_done.before.claim; else if (card === undefined) delete s.claim;
      }
      unpark(); delete s.step_done; log("Put back: the step was not done after all"); break;
    case "help": {
      const why = line(body.why, 200) || bad("Say in one line what you need help with.");
      s.help = { ...stamp, why }; log(`Needs help: ${why}`); break;
    }
    case "help_done": delete s.help; log("Help no longer needed"); break;
    case "complete": {
      if (typeof body.sent !== "boolean" || !["yes", "no", "none"].includes(body.invoiced) || typeof body.paid !== "boolean") bad("Answer all three questions first.");
      if (body.paid && body.invoiced === "no") bad("It can't be paid if no invoice has been raised.");
      s.completed = { ...stamp, sent: body.sent, invoiced: body.invoiced, paid: body.paid, n: row["Xero n"] || 0, owed: owes(row) };
      delete s.today; delete s.step_done; delete s.parked; delete s.help; setClaim("");
      log(`Completed. Sent to the client: ${body.sent ? "yes" : "no"}. Invoice raised: ${{ yes: "yes", no: "no", none: "nothing to bill" }[body.invoiced]}. Paid: ${body.paid ? "yes" : "no"}`);
      break;
    }
    case "reopen":
      if (!state.completed) throw new ChangeError(409, "This job is already open.");
      delete s.completed; log("Reopened"); break;
    default: bad("That is not something the board can do.");
  }
  return s;
}

// a new task from the Add task form -> {title, who, due, job, by, at, history}
export function newTodo(body, { me, now, names }) {
  const title = line(body.title, 200) || bad("Write what needs doing.");
  const who = body.private === true ? me : body.who;
  if (!names.includes(who)) bad("Choose who it is for.");
  if (!isDay(body.due)) bad("Choose when it is due.");
  const job = line(body.job, 12).toUpperCase();
  if (job && !/^C\d{1,5}-\d{1,4}$/.test(job)) bad("Write the job as C12-3, or leave it blank.");
  return { title, who, due: body.due, job, by: me, at: now, done: null, history: who === me ? [] : [{ by: me, at: now, text: `Given to ${who}` }] };
}

// -> the task, or a copy for each person when it is for everyone, so each ticks off their own
export const EVERYONE = "Everyone";
export function newTodos(body, ctx) {
  if (body.private != null && typeof body.private !== "boolean") bad("Tick or untick Private first.");      // never shared by mistake
  if (body.who !== EVERYONE) return [newTodo(body, ctx)];
  if (body.private === true) bad("A private task is only for you. Untick Private to give it to everyone.");
  const group = crypto.randomUUID();
  return ctx.names.map((who) => ({ ...newTodo({ ...body, who }, ctx), group }));
}

export function changeTodo(t, body, { me, now, names }) {
  const stamp = { by: me, at: now };
  switch (body.action) {
    case "done": return { ...t, done: { ...stamp, took: minutes(body.took) } };
    case "undone": return { ...t, done: null };
    case "due": return isDay(body.due) ? { ...t, due: body.due } : bad("Choose a date.");
    case "pass": {
      if (t.group) bad("Everyone has their own copy of this task, so it can't be passed on.");
      if (!names.includes(body.who)) bad("Choose who to pass it to.");
      const note = line(body.note, 300);
      return { ...t, who: body.who, history: [...(t.history || []), { ...stamp, text: `Passed to ${body.who}${note ? `: ${note}` : ""}` }].slice(-30) };
    }
    default: return bad("That is not something the board can do.");
  }
}

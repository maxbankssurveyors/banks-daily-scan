// What staff can change on a job, and on a task they added. Used by the desk Worker (which saves it) and by the page's
// demo mode, so both follow the same rules. Pure: who, when and the staff names are passed in, never taken from the request.
//
// A job's state (kept in its "_state|<ref>" List item; the morning run reads it, shared/board_list.job_states):
//   stage {value, was, by, at}    deadline {date, fixed, was, by, at}    owner "Luke"    hours 0.5, hours_task    today "2026-12-29"
//   step_done {by, at, task, step, chase, took, before}    parked {task id: look-again date}    help {by, at, why}
//   completed {by, at, sent, invoiced, paid, n, owed}      log [{by, at, text}], the newest 60
// A task someone added ("_todo|<id>"): {title, who, due, job, by, at, done {by, at, took}, history [{by, at, text}]}

import { withState, owes } from "./day.js";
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
// it)}. "was" is the run's own stage or date at the time, so a new one it finds later is not hidden (day.js withState).
export function changeJob(state, body, { me, now, names, row = {} }) {
  const s = { ...state }, today = now.slice(0, 10), stamp = { by: me, at: now };
  const log = (text) => { s.log = [...(Array.isArray(state.log) ? state.log : []), { ...stamp, text }].slice(-60); };
  const unpark = () => { if (s.parked && s.step_done) { const { [s.step_done.task]: _, ...rest } = s.parked; s.parked = rest; } };
  switch (body.action) {
    case "stage": {
      const value = line(body.value, 120) || bad("Write the stage first.");
      s.stage = { value, was: row.Stage || "", ...stamp }; log(value === state.stage?.value ? `Stage confirmed: ${value}` : `Stage set to: ${value}`);
      break;
    }
    case "deadline": {
      const date = body.date || "";
      if (date && !isDay(date)) bad("Choose a date.");
      s.deadline = { date, fixed: !!date && body.fixed === true, was: row.Deadline || "", ...stamp };
      log(date ? `Deadline set to ${uk(date)}${s.deadline.fixed ? " (fixed: legal, council, appeal or grant)" : ""}` : "Deadline removed");
      break;
    }
    case "owner":
      if (body.name && !names.includes(body.name)) bad("Choose someone from the team.");
      s.owner = body.name || ""; log(s.owner ? `Given to ${s.owner}` : "Owner removed");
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
      s.step_done = { ...stamp, step, task, chase: body.chase, took: minutes(body.took), before: { deadline: state.deadline, today: state.today, hours: state.hours, hours_task: state.hours_task } };
      s.parked = Object.fromEntries(Object.entries(state.parked || {}).filter(([, d]) => d > today));
      if (task) s.parked[task] = body.chase;
      if (fixed && body.met === true) s.deadline = { date: "", fixed: false, was: row.Deadline || "", ...stamp };
      delete s.today; delete s.hours; delete s.hours_task;
      if (fixed && body.met === true) log(`Deadline of ${uk(fixed)} met`);
      log(`Done: ${step || "the next step"}. Waiting until ${uk(body.chase)}${s.step_done.took ? `. Took ${s.step_done.took} min` : ""}`);
      break;
    }
    case "step_undo":
      if (!state.step_done) throw new ChangeError(409, "That has already been put back.");
      for (const [k, v] of Object.entries(state.step_done.before || {})) if (k !== "deadline" && v && !s[k]) s[k] = v;
      if (state.deadline?.at === state.step_done.at) { if (state.step_done.before?.deadline) s.deadline = state.step_done.before.deadline; else delete s.deadline; }   // it was cleared as met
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
      delete s.today; delete s.step_done; delete s.parked; delete s.help;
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

export function changeTodo(t, body, { me, now, names }) {
  const stamp = { by: me, at: now };
  switch (body.action) {
    case "done": return { ...t, done: { ...stamp, took: minutes(body.took) } };
    case "undone": return { ...t, done: null };
    case "due": return isDay(body.due) ? { ...t, due: body.due } : bad("Choose a date.");
    case "pass": {
      if (!names.includes(body.who)) bad("Choose who to pass it to.");
      const note = line(body.note, 300);
      return { ...t, who: body.who, history: [...(t.history || []), { ...stamp, text: `Passed to ${body.who}${note ? `: ${note}` : ""}` }].slice(-30) };
    }
    default: return bad("That is not something the board can do.");
  }
}

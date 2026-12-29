// Where each job stands and what fits in a person's day (Luke, 28 Dec 2026). The order and the sums are the same as the
// morning run's (shared/plan.py): tests/plan_cases.json is run against both. Pure functions, no page code.
export const SOON = 7, STALE = 14, BIG = 0.5, MAX_BIG = 3, SHARE = 0.85;
const daysTo = (d, today) => Math.round((Date.parse(`${String(d).slice(0, 10)}T00:00:00Z`) - Date.parse(`${today}T00:00:00Z`)) / 864e5);

export function tier(t, today) {
  const left = t.date ? daysTo(t.date, today) : null, near = left != null && (t.todo || left >= -STALE) && left <= SOON;   // a task given to someone never goes stale
  if (near && t.date_kind === "fixed") return 1;
  if (near && t.date_kind === "promise") return 2;
  return t.replying ? 3 : 4;
}
function key(t, today) {
  const n = tier(t, today);
  const days = n <= 2 ? daysTo(t.date, today) : 0, passed = n === 1 && days < 0;     // passed fixed dates: after those to come
  return [t.picked ? 0 : 1, n, passed ? 1 : 0, n <= 2 ? (passed ? -days : days) : n === 3 ? -(t.waited || 0) : -(t.value || 0), t.hours];
}
export function ranked(items, today) {
  return items.map((t) => [key(t, today), t]).sort(([a, x], [b, y]) => {
    for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return a[i] - b[i];
    return x.id < y.id ? -1 : x.id > y.id ? 1 : 0;
  }).map(([, t]) => t);
}
// one person's items -> {day, left, used, room}: priority order; picked and fixed deadlines always go on
export function fill(items, hours, today) {
  const room = Math.round(hours * SHARE * 1e4) / 1e4, day = [], rest = [];
  let used = 0, big = 0;
  for (const t of ranked(items, today)) {
    const left = room - used, isBig = t.hours > BIG, must = t.picked || tier(t, today) === 1;
    const starts = isBig && t.hours > room && big === 0 && left > BIG;      // longer than the day: started, takes the time left
    if (!must && ((isBig && big >= MAX_BIG) || (t.hours > left + 1e-6 && !starts))) { rest.push(t); continue; }
    used += starts ? Math.min(t.hours, left) : t.hours; big += isBig; day.push(t);
  }
  return { day, left: rest, used, room };
}

// ---------------- a job with what staff changed on the board laid over the morning's row ----------------
// A stage or date set here holds until the morning run finds a new one (.was: what the run said when it was changed): a new
// stage always shows; a new date only when it is fixed, still to come, and no sooner date was set here (shared/plan.job_date).
const newFixed = (row, d, today) => d.was != null && row["Deadline kind"] === "fixed" && row.Deadline >= today && row.Deadline !== d.was && !(d.date >= today && d.date <= row.Deadline);
export function withState(row, st, today = new Date().toISOString().slice(0, 10)) {
  if (!st || !Object.keys(st).length) return { ...row, _st: {} };
  const r = { ...row, _st: st };
  if (st.stage && (st.stage.was == null || st.stage.was === (row.Stage || ""))) r.Stage = st.stage.value;
  if (st.deadline && !newFixed(row, st.deadline, today)) Object.assign(r, { Deadline: st.deadline.date || "", "Deadline kind": st.deadline.fixed ? "fixed" : "promise", "Deadline what": "set on the board" });
  if (st.owner != null) r.Surveyor = st.owner;
  return r;
}
// money still owed on a job, as Xero shows it (the pipeline adds "Owed £" and "Unpaid invoices" to the row)
export const owes = (r) => +r["Owed £"] > 0 || (r["Unpaid invoices"] || []).length > 0;
const status = (r) => String(r["Job status"] || "").toLowerCase();
export const completed = (r) => r._st?.completed || null;
// Completed, and nothing left to bill or be paid. Xero's word beats the person's, but not on an old invoice: when they said
// it was not billed or not paid, Xero must since show a newer invoice paid, or the one that was owed then.
export function archived(r) {
  const c = completed(r);
  return !!c && !owes(r) && (c.paid || c.invoiced === "none" || (r["Xero paid"] === true && ((r["Xero n"] || 0) > (c.n || 0) || (c.owed === true && c.invoiced === "yes"))));
}
// what the Archive lists: jobs completed here, and those the morning run found finished without anyone pressing Completed.
// "Payment not confirmed" is finished work billed before Xero: listed and labelled, but not archived(), so it stays on the
// Debtors list until someone says it was paid.
export const inArchive = (r) => (completed(r) ? archived(r) : !owes(r) && ["complete", "payment not confirmed"].includes(status(r)));
// the day it was completed here, or else the last thing that happened on it
export const finishedOn = (r) => [completed(r)?.at, r.Updated, r["Last activity"]].map((d) => String(d || "").slice(0, 10)).find(day10) || "";
const onUs = (r) => r.Court === "us" || (!r.Court && /^us\b/i.test(r["Waiting on"] || ""));
const onThem = (r) => r.Court === "them" || (!r.Court && /^(them|client|council|third party|others?|rpa)\b/i.test(r["Waiting on"] || ""));
const billing = (r) => ["awaiting payment", "to invoice", "payment not confirmed"].includes(status(r));
// a step ticked off here and not yet due to be looked at again, unless the morning run has since found a different step
export function parked(r, today) {
  const s = r._st?.step_done;
  return s && s.chase > today && (!r.Plan || !s.step || r.Plan.step === s.step) ? s : null;
}

export const LANES = [
  ["now", "Do now", "Fixed deadlines within 7 days, and promises that are late"],
  ["ours", "Our move", "Waiting on us"],
  ["waiting", "Waiting", "With the client, council or someone else"],
  ["money", "To invoice / unpaid", "Work done, money to come"],
  ["close", "Ready to close", "Paid, with nothing left to do: press Completed"],
];
export function laneOf(r, today) {
  if (completed(r)) return archived(r) ? null : "money";
  if (parked(r, today)) return "waiting";
  const left = r.Deadline && day10(r.Deadline) ? daysTo(r.Deadline, today) : null, k = r["Deadline kind"];
  if (left != null && k === "fixed" && left <= SOON && left >= -STALE) return "now";
  if (r._st?.today === today) return "ours";
  if (r.Hold > today) return "waiting";                         // the step itself says to wait until that day
  if (status(r) === "complete") return "close";
  if (billing(r) && !onUs(r)) return "money";
  if (status(r) !== "active" && !billing(r)) return null;       // quiet or on hold: on All jobs only
  if (left != null && k === "promise" && left < 0 && left >= -STALE && !onThem(r)) return "now";
  const kind = r.Plan?.kind;
  return onThem(r) && (!kind || kind === "check") ? "waiting" : "ours";
}
const day10 = (s) => /^\d{4}-\d{2}-\d{2}/.test(String(s || ""));

// whose day a job is in: the owner set here; else whoever the morning run gave it to; else the admin person for an admin
// step, or its owner
export function whose(r, team) {
  const here = (n) => team.some((p) => p.name === n);
  if (r._st?.owner) return !here(r._st.owner) && r.Plan?.for ? r.Plan.for : r._st.owner;   // off today: whoever is covering
  if (r.Plan?.for && here(r.Plan.for)) return r.Plan.for;
  if (r.Plan?.role === "Admin") { const a = team.find((p) => p.role === "admin"); if (a) return a.name; }
  return here(r.Surveyor) ? r.Surveyor : r.Plan?.for || r.Surveyor || "";
}
// time staff set is for the step they set it on, not the ones after it
export const stepHours = (r) => (r._st?.hours && (r._st.hours_task || "") === (r.Plan?.task || "") ? r._st.hours : r.Plan?.hours || 0.25);
// the day to look at a finished step again: a week on, but the working day before a fixed deadline (tomorrow at the soonest)
export function lookAgain(r, today) {
  const go = (s, n, step) => { const d = new Date(`${s}T12:00:00Z`); d.setUTCDate(d.getUTCDate() + n); while (!(d.getUTCDay() % 6)) d.setUTCDate(d.getUTCDate() + step); return d.toISOString().slice(0, 10); };
  const week = go(today, 7, 1);
  if (r["Deadline kind"] !== "fixed" || !(r.Deadline >= today) || r.Deadline > week) return week;
  const before = go(r.Deadline, -1, -1);
  return before > today ? before : go(today, 1, 1);
}
export function jobItem(r, today) {
  const p = r.Plan || {};
  return { id: r["Job ref"], job: r, hours: stepHours(r), value: p.value ?? (+r["Fee £"] || 0), replying: p.kind === "respond", waited: p.waited || 0,
    date: day10(r.Deadline) ? r.Deadline : null, date_kind: r["Deadline kind"], picked: r._st?.today === today };
}
// a task someone was given: its due date is a promise, so it goes up the list as the day nears
export const todoItem = (t) => ({ id: `todo|${t.id}`, todo: t, hours: 0.25, value: 0, date: t.due, date_kind: "promise" });

// one person's day: their jobs that need something from us, and their tasks due today or late
export function dayFor(name, jobs, todos, team, today) {
  const mine = jobs.filter((r) => ["now", "ours"].includes(laneOf(r, today)) && whose(r, team) === name).map((r) => jobItem(r, today));
  const tasks = todos.filter((t) => t.who === name && t.due <= today).map(todoItem);
  const hours = team.find((p) => p.name === name)?.hours || 0;
  if (!hours) tasks.forEach((t) => { t.picked = true; });        // no time set aside for jobs: their tasks still show
  return fill([...mine, ...tasks], hours, today);
}

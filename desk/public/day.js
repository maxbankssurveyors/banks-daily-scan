// Where each job stands and what fits in a person's day (Luke, 28 Dec 2026). The order and the sums are the same as the
// morning run's (shared/plan.py): tests/plan_cases.json is run against both. Pure functions, no page code.
export const SOON = 7, STALE = 14, BIG = 0.5, MAX_BIG = 3, SHARE = 0.85;
const daysTo = (d, today) => Math.round((Date.parse(`${String(d).slice(0, 10)}T00:00:00Z`) - Date.parse(`${today}T00:00:00Z`)) / 864e5);

export function tier(t, today) {
  const left = t.date ? daysTo(t.date, today) : null, near = left != null && left >= -STALE && left <= SOON;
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
export function withState(row, st) {
  if (!st || !Object.keys(st).length) return { ...row, _st: {} };
  const r = { ...row, _st: st };
  if (st.stage) r.Stage = st.stage.value;
  if (st.deadline) Object.assign(r, { Deadline: st.deadline.date || "", "Deadline kind": st.deadline.fixed ? "fixed" : "promise", "Deadline what": "set on the board" });
  if (st.owner != null) r.Surveyor = st.owner;
  return r;
}
// money still owed on a job, as Xero shows it (the pipeline adds "Owed £" and "Unpaid invoices" to the row)
export const owes = (r) => +r["Owed £"] > 0 || (r["Unpaid invoices"] || []).length > 0;
const status = (r) => String(r["Job status"] || "").toLowerCase();
export const completed = (r) => r._st?.completed || null;
// Completed, and nothing left to bill or be paid: Xero's word beats the person's
export function archived(r) {
  const c = completed(r);
  return !!c && !owes(r) && c.invoiced !== "no" && (c.paid || c.invoiced === "none" || r["Xero paid"] === true);
}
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
  if (status(r) === "complete") return "close";
  if (billing(r) && !onUs(r)) return "money";
  if (status(r) !== "active" && !billing(r)) return null;       // quiet or on hold: on All jobs only
  if (left != null && k === "promise" && left < 0 && left >= -STALE && !onThem(r)) return "now";
  const kind = r.Plan?.kind;
  return onThem(r) && (!kind || kind === "check") ? "waiting" : "ours";
}
const day10 = (s) => /^\d{4}-\d{2}-\d{2}/.test(String(s || ""));

// whose day a job is in: its owner; an admin step goes to the admin person unless someone gave the job an owner here
export function whose(r, team) {
  const here = (n) => team.some((p) => p.name === n);
  if (r._st?.owner) return !here(r._st.owner) && r.Plan?.for ? r.Plan.for : r._st.owner;   // off today: whoever is covering
  if (r.Plan?.role === "Admin") { const a = team.find((p) => p.role === "admin"); if (a) return a.name; }
  return here(r.Surveyor) ? r.Surveyor : r.Plan?.for || r.Surveyor || "";
}
export function jobItem(r, today) {
  const p = r.Plan || {};
  return { id: r["Job ref"], job: r, hours: r._st?.hours || p.hours || 0.25, value: p.value ?? (+r["Fee £"] || 0), replying: p.kind === "respond", waited: p.waited || 0,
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

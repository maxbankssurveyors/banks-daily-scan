// My day (each person's jobs and tasks, in order, filled by time), the lanes, tasks people add, the Archive, and the
// buttons on a job's page. The sums are in day.js; what may be changed is in job-state.js.
import { ask } from "./ask.js";
import { LANES, laneOf, whose, dayFor, jobItem, todoItem, ranked, tier, parked, completed, archived, inArchive, finishedOn, owes, stepHours, lookAgain } from "./day.js";
import { timeText } from "./job-state.js";
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const uk = (s) => (/^\d{4}-\d{2}-\d{2}/.test(String(s || "")) ? new Date(`${String(s).slice(0, 10)}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : String(s || ""));
const plus = (s, n) => { const d = new Date(`${s}T12:00:00Z`); d.setUTCDate(d.getUTCDate() + n); while (!(d.getUTCDay() % 6)) d.setUTCDate(d.getUTCDate() + 1); return d.toISOString().slice(0, 10); };
const btn = (text, cls, on, label) => { const b = el("button", `btn btn-small ${cls || ""}`, text); b.type = "button"; if (label) b.setAttribute("aria-label", label); b.onclick = on; return b; };
const TIMES = [5, 10, 15, 30, 45, 60, 90, 120, 180, 240];
const stepOf = (r) => (parked(r, "") ? "" : r.Plan?.step) || r["Next step"] || "Open the job page to see what is next";

export const dayUI = { all: false, open: new Set(), more: new Set() };

// c: {jobs, todos, secret (private tasks, or null when not set up), team, people, me, today, change(ref, body), todo(id, body), add(preset), openJob(ref), brief(id), toast}
export function renderDay(root, c) {
  root.replaceChildren();
  const bar = el("div", "day-bar"), pills = el("div", "pills");
  for (const [all, label] of [[false, "My work"], [true, "Everyone"]]) {
    const b = el("button", null, label); b.type = "button"; b.setAttribute("aria-pressed", String(dayUI.all === all)); b.setAttribute("aria-selected", String(dayUI.all === all));
    b.onclick = () => { dayUI.all = all; renderDay(root, c); c.head(); }; pills.append(b);
  }
  bar.append(pills); root.append(bar);
  dayUI.all ? everyone(root, c) : mine(root, c);
}

export function daySummary(c) {
  if (dayUI.all) {
    const open = c.jobs.filter((r) => laneOf(r, c.today)), none = open.filter((r) => !whose(r, c.team)).length;
    return `${open.length} live jobs.${none ? ` ${none} have nobody's name against them.` : ""}`;
  }
  const { day, left, used, room } = dayFor(c.me, c.jobs, mineTodos(c), c.team, c.today);
  if (!room) return day.length ? `${day.length} on your list today.` : "Nothing on your list today.";
  return `${day.length} on your list: ${timeText(used)} of work. ${left.length ? `${left.length} more did not fit and are underneath.` : "Everything fits."}`;
}
const mineTodos = (c) => [...c.todos, ...(c.secret || [])];

function mine(root, c) {
  const jobs = c.jobs, { day, left } = dayFor(c.me, jobs, mineTodos(c), c.team, c.today);
  section(root, "Today", "In order: fixed deadlines, promises, replies we owe, then fee. Start at the top.", day, c, { n: true, empty: "Nothing on your list today." });
  const later = mineTodos(c).filter((t) => t.who === c.me && t.due > c.today).sort((a, b) => a.due.localeCompare(b.due)).map(todoItem);
  section(root, "Did not fit today", "Do today moves one to the top, and shows what drops out.", left, c, { key: "left", cap: 8 });
  section(root, "Your tasks later on", "", later, c, { key: "later", cap: 8 });
  const help = jobs.filter((r) => r._st?.help && !completed(r));
  section(root, "Need help", "", help.map((r) => jobItem(r, c.today)), c, { key: "help" });
  const out = c.todos.filter((t) => t.who !== c.me && (t.by === c.me || t.history?.some((h) => h.by === c.me && /^Passed/.test(h.text)))).sort((a, b) => a.due.localeCompare(b.due)).map(todoItem);
  section(root, "You handed out", "", out, c, { key: "out" });
  const own = jobs.filter((r) => whose(r, c.team) === c.me);
  for (const k of ["waiting", "money", "close"]) lane(root, k, own, c);
}

function everyone(root, c) {
  const none = c.jobs.filter((r) => ["now", "ours"].includes(laneOf(r, c.today)) && !whose(r, c.team)).map((r) => jobItem(r, c.today));
  section(root, "Nobody's name against it", "Open a job and choose an owner, so it lands in someone's day.", ranked(none, c.today), c, { key: "none", cap: 5 });
  for (const [k] of LANES) lane(root, k, c.jobs, c, true);
  section(root, "Tasks", "", [...c.todos].sort((a, b) => a.due.localeCompare(b.due)).map(todoItem), c, { key: "tasks", fold: true });
}
function lane(root, k, jobs, c, all) {
  const [, name, hint] = LANES.find((l) => l[0] === k), rows = jobs.filter((r) => laneOf(r, c.today) === k);
  section(root, name, hint, ranked(rows.map((r) => jobItem(r, c.today)), c.today), c, { key: `lane-${k}`, fold: k !== "now", cap: 25, always: all });
}

function section(root, name, hint, items, c, { n, key, cap, empty, fold, always } = {}) {
  if (!items.length && !empty && !always) return;
  const s = el(fold ? "details" : "section", "day-sec"), h = el("h2", null, name); h.append(el("span", "n", String(items.length)));
  if (fold) {
    const sum = el("summary"); sum.append(h); s.append(sum); s.open = dayUI.open.has(key);
    s.ontoggle = () => { s.open ? dayUI.open.add(key) : dayUI.open.delete(key); };
  } else s.append(h);
  if (hint && items.length) s.append(el("p", "day-hint", hint));
  const ol = el("ol", "day-list"), show = cap && !dayUI.more.has(key) ? items.slice(0, cap) : items;
  ol.append(...show.map((t, i) => (t.todo ? todoRow(t, c, n && i + 1) : jobRow(t, c, n && i + 1))));
  s.append(items.length ? ol : el("p", "day-hint", empty || "None."));
  if (show.length < items.length) { const m = el("button", "link-btn", `Show all ${items.length}`); m.type = "button"; m.onclick = () => { dayUI.more.add(key); c.redraw(); }; s.append(m); }
  root.append(s);
}

const chip = (text, cls) => el("span", `day-chip ${cls || ""}`, text);
function dueChip(date, kind, today) {
  if (!date) return null;
  const late = date < today, soon = date <= plus(today, 7);
  if (kind === "theirs") return chip(`Their target ${uk(date)}`);
  return chip(`${kind === "fixed" ? (late ? "Fixed deadline passed:" : "Fixed deadline") : late ? "Was due" : "Due"} ${uk(date)}`, kind === "fixed" && soon ? "is-fixed" : late ? "is-late" : "");
}
function line(cls, n) { const li = el("li", `day-row ${cls}`); if (n) li.append(el("span", "day-n", String(n))); return li; }

function jobRow(t, c, n) {
  const r = t.job, ref = r["Job ref"], li = line(tier(t, c.today) === 1 ? "is-fixed" : "", n), main = el("div", "day-main"), wait = parked(r, c.today), l = laneOf(r, c.today);
  const title = el("a", "day-title", wait ? `${wait.step || "Step done"}: look again ${uk(wait.chase)}` : l === "money" ? "To invoice or be paid" : l === "close" ? "Paid, nothing left to do" : stepOf(r));
  title.href = c.brief(r.Plan?.task) ? `#task=${encodeURIComponent(r.Plan.task)}` : `#job=${encodeURIComponent(ref)}`;
  const facts = el("p", "day-facts"), a = el("a", null, ref); a.href = `#job=${encodeURIComponent(ref)}`;
  facts.append(a, ` ${[r.Client, r["Job in short"]].filter(Boolean).join(" · ")}`);
  const chips = el("p", "day-chips"), who = whose(r, c.team);
  if (r._st?.help) chips.append(chip(`${r._st.help.by} needs help: ${r._st.help.why}`, "is-late"));
  if (r.Plan?.role) chips.append(chip(r.Plan.role));
  const d = dueChip(t.date, t.date_kind, c.today); if (d) chips.append(d);
  if (t.replying && t.waited) chips.append(chip(`They have waited ${t.waited} days`));
  if (owes(r)) chips.append(chip("£ unpaid invoice", "is-owed"));
  if (dayUI.all || who !== c.me) chips.append(chip(who || "No owner"));
  main.append(title, facts, chips);
  const acts = el("div", "day-acts");
  if (["now", "ours"].includes(l)) {
    acts.append(timePick(t.hours, (v) => c.change(ref, { action: "hours", value: v, task: r.Plan?.task || "" }), ref));
    acts.append(btn("Done", "btn-go", () => doneStep(r, c), `Done: ${stepOf(r)}, ${ref}`));
    acts.append(t.picked ? btn("Not today", "btn-quiet", () => c.change(ref, { action: "not_today" })) : n ? "" : btn("Do today", "", () => doToday(r, c), `Do today: ${ref}`));
  } else if (wait) acts.append(btn("Put back", "", () => c.change(ref, { action: "step_undo" })));
  else if (l === "close") acts.append(btn("Completed", "btn-done", () => completeJob(r, c)));
  li.append(main, acts); return li;
}
export function timePick(hours, on, ref) {
  const s = el("select", "day-time"), m = Math.round(hours * 60); s.setAttribute("aria-label", `Time needed for ${ref}`);
  s.append(...[...new Set([...TIMES, m])].sort((a, b) => a - b).map((x) => new Option(timeText(x / 60), x))); s.value = m;
  s.onchange = () => on(+s.value / 60); return s;
}

function todoRow(t, c, n) {
  const x = t.todo, li = line("is-todo", n), main = el("div", "day-main");
  main.append(el("span", "day-title", x.title));
  const chips = el("p", "day-chips"); chips.append(chip(x.private ? "Private: only you can see this" : "Task"), dueChip(x.due, "promise", c.today));
  if (x.who !== c.me) chips.append(chip(`With ${x.who}`)); if (x.by !== c.me) chips.append(chip(`From ${x.by}`));
  if (x.job) { const a = el("a", "day-chip", x.job); a.href = `#job=${encodeURIComponent(x.job)}`; chips.append(a); } else if (!x.private) chips.append(chip("General"));
  main.append(chips);
  const last = x.history?.at(-1); if (last && /^Passed/.test(last.text)) main.append(el("p", "day-facts", `${last.by}: ${last.text}`));
  const acts = el("div", "day-acts");
  acts.append(btn("Done", "btn-go", () => c.todo(x.id, { action: "done" }), `Done: ${x.title}`));
  if (!x.private) acts.append(btn("Pass on", "", () => ask({ title: `Pass on: ${x.title}`, submit: "Pass on", fields: [
    { key: "who", label: "Who to", type: "select", options: c.people.filter((p) => p !== x.who).map((p) => [p, p]) },
    { key: "note", label: "Note", type: "text", optional: true, max: 300 }], save: (v) => c.todo(x.id, { action: "pass", ...v }, true) })));
  li.append(main, acts); return li;
}

// ---------------- the small forms ----------------
export function addTask(c, preset = {}) {
  return ask({ title: "Add a task", submit: "Add task", intro: "For a one-off action. If it needs a fee or a folder, it is a job.", fields: [
    { key: "title", label: "What needs doing", type: "text", placeholder: "For example: ring the council" },
    { key: "who", label: "Who", type: "select", value: c.me, options: c.people.map((p) => [p, p]) },
    { key: "due", label: "Due", type: "date", value: c.today },
    { key: "job", label: "Job", type: "text", optional: true, value: preset.job || "", placeholder: "C12-3, or leave blank", max: 12 },
    ...(c.secret ? [{ key: "private", label: "Private: only I can see it", type: "check",
      onchange: (i, f) => { const w = f.querySelector('[data-key="who"] select'); if (i.checked) w.value = c.me; w.disabled = i.checked; } }] : [])],
  save: (v) => c.add(v) });
}
function doneStep(r, c) {
  const fixed = r["Deadline kind"] === "fixed" && r.Deadline >= c.today;
  return ask({ title: `Done: ${stepOf(r)}`, submit: "Done", go: true, intro: `${r["Job ref"]} moves to Waiting until the date below, then comes back to be chased.`, fields: [
    { key: "chase", label: "Look at it again on", type: "date", value: lookAgain(r, c.today), min: plus(c.today, 1) },
    ...(fixed ? [{ key: "met", label: `The fixed deadline of ${uk(r.Deadline)} has been met`, type: "check" }] : []),
    { key: "took", label: "How long it took, in minutes", type: "number", optional: true, min: 1, max: 600, hint: "Helps the board suggest better times" }],
  save: (v) => c.change(r["Job ref"], { action: "step_done", step: r.Plan?.step || "", task: r.Plan?.task || "", ...v }, true) });
}
async function doToday(r, c) {
  const ref = r["Job ref"], who = whose(r, c.team) || c.me, ids = (jobs) => dayFor(who, jobs, mineTodos(c), c.team, c.today).day;
  const before = ids(c.jobs), nobodys = !whose(r, c.team);
  if (nobodys && !(await c.change(ref, { action: "owner", name: c.me }))) return;       // nobody's job: whoever presses it has it
  const now = await c.change(ref, { action: "today" });
  if (!now) return;
  const after = new Set(ids(now).map((t) => t.id)), out = before.filter((t) => !after.has(t.id)).map((t) => t.todo?.title || t.id);
  c.toast(`${ref} is ${nobodys ? "yours and " : ""}at the top. ${out.length ? `Dropped out of today: ${out.join(", ")}` : "Nothing dropped out."}`);
}
export function completeJob(r, c) {
  const yn = [[true, "Yes"], [false, "No"]];
  return ask({ title: `Complete ${r["Job ref"]}`, submit: "Completed", go: true,
    intro: owes(r) ? "Xero shows money still owed. The job leaves the live list but stays on the Debtors list until it is paid." : "The job leaves the live list. Nothing is deleted, and it can be reopened from the Archive.",
    fields: [{ key: "sent", label: "Decision or work sent to the client?", type: "choice", options: yn },
      { key: "invoiced", label: "Invoice raised?", type: "choice", options: [["yes", "Yes"], ["no", "No"], ["none", "Nothing to bill"]] },
      { key: "paid", label: "Invoice paid?", type: "choice", options: yn }],
    save: (v) => c.change(r["Job ref"], { action: "complete", ...v }, true) });
}

// ---------------- the buttons on a job's page ----------------
export function manageBox(r, c) {
  const ref = r["Job ref"], st = r._st || {}, box = el("section", "jc-manage"), done = completed(r), held = st.stage && r.Stage === st.stage.value ? st.stage : null;
  if (done) {
    const p = el("p", "jc-closed", `Completed ${uk(done.at)} by ${done.by}. ${archived(r) ? "It is in the Archive." : done.invoiced === "no" ? "It still needs an invoice." : "It moves to the Archive once Xero shows it paid."}`);
    box.append(p, btn("Reopen", "", () => c.change(ref, { action: "reopen" }))); return box;
  }
  const cell = (label, value, note, ...acts) => { const d = el("div", "jc-cell"); d.append(el("span", "jc-kicker2", label)); if (value instanceof Node) d.append(value); else d.append(el("strong", null, value)); if (note) d.append(el("small", null, note)); const a = el("span", "jc-cell-acts"); a.append(...acts); d.append(a); return d; };
  const days = held ? Math.round((Date.parse(c.today) - Date.parse(held.at.slice(0, 10))) / 864e5) : null;
  box.append(cell("Stage", r.Stage || "Not set", held ? `Last confirmed ${uk(held.at)} by ${held.by}${days > 14 ? ": over 14 days ago" : ""}` : (st.stage ? "New since it was last confirmed" : "Never confirmed on the board"),
    btn("Change", "", () => ask({ title: `Stage of ${ref}`, fields: [{ key: "value", label: "Stage", type: "text", value: r.Stage || "", max: 120, placeholder: "For example: Submitted, waiting for the council" }], save: (v) => c.change(ref, { action: "stage", ...v }, true) })),
    ...(r.Stage ? [btn("Still right", "btn-quiet", () => c.change(ref, { action: "stage", value: r.Stage }))] : [])));
  box.append(cell("Deadline", r.Deadline ? uk(r.Deadline) : "None", { fixed: "Fixed: legal, council, appeal or grant", theirs: "Their target, not ours" }[r["Deadline kind"]] || r["Deadline what"] || "",
    btn("Change", "", () => ask({ title: `Deadline for ${ref}`, fields: [{ key: "date", label: "Date", type: "date", value: r.Deadline || "", optional: true, hint: "Leave blank for no deadline" },
      { key: "fixed", label: "Fixed: legal, council, appeal or grant. Goes to the top when it is within 7 days", type: "check", value: r["Deadline kind"] === "fixed" }], save: (v) => c.change(ref, { action: "deadline", ...v }, true) }))));
  const own = el("select"); own.setAttribute("aria-label", "Owner"); own.append(new Option("Nobody", ""), ...[...new Set([...c.people, ...(r.Surveyor ? [r.Surveyor] : [])])].map((p) => new Option(p, p))); own.value = r.Surveyor || "";
  own.onchange = () => c.change(ref, { action: "owner", name: own.value });
  box.append(cell("Owner", own), cell("Time for the next step", timePick(stepHours(r), (v) => c.change(ref, { action: "hours", value: v, task: r.Plan?.task || "" }), ref)));
  const acts = el("div", "jc-manage-acts");
  if (st.help) acts.append(el("p", "jc-help", `${st.help.by} needs help: ${st.help.why}`), btn("Sorted", "", () => c.change(ref, { action: "help_done" })));
  else acts.append(btn("Need help", "", () => ask({ title: `What do you need help with on ${ref}?`, submit: "Ask for help", fields: [{ key: "why", label: "In one line", type: "text" }], save: (v) => c.change(ref, { action: "help", ...v }, true) })));
  acts.append(btn("Add a task", "", () => addTask(c, { job: ref })), btn("Completed", "btn-done", () => completeJob(r, c)));
  box.append(acts);
  const open = mineTodos(c).filter((t) => t.job === ref);
  if (open.length) { const ol = el("ol", "day-list"); ol.append(...open.map((t) => todoRow(todoItem(t), c))); box.append(ol); }
  return box;
}

// ---------------- the Archive ----------------
let q = "";
export function renderArchive(root, c) {
  const all = c.jobs.filter(inArchive).sort((a, b) => finishedOn(b).localeCompare(finishedOn(a)));
  const s = el("label", "search jobs-search"), i = el("input"), count = el("p", "jobs-count"), list = el("ol", "day-list");
  i.type = "search"; i.placeholder = "Search ref, client, address, type of work or year"; i.value = q; i.autocomplete = "off"; s.append(el("span", "sr", "Search the Archive"), i);
  const draw = () => {
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    const rows = all.filter((r) => { const hay = [r["Job ref"], r.Client, r.Address, r.Service, r["Job in short"], r.find, finishedOn(r), completed(r)?.by].join(" ").toLowerCase(); return words.every((w) => hay.includes(w)); });
    count.textContent = all.length ? `${rows.length} of ${all.length} finished jobs, newest first` : "No finished jobs yet.";
    list.replaceChildren(...rows.map((r) => {
      const ref = r["Job ref"], d = completed(r), li = line(""), main = el("div", "day-main"), a = el("a", "day-title", `${ref} · ${r["Job in short"] || r.Service || ""}`); a.href = `#job=${encodeURIComponent(ref)}`;
      main.append(a, el("p", "day-facts", [r.Client, r.Address, r.Service].filter(Boolean).join(" · ")));
      const chips = el("p", "day-chips"); const last = finishedOn(r);
      if (d) chips.append(chip(`Completed ${uk(d.at)} by ${d.by}`));
      else chips.append(chip(`Finished${last ? `, last activity ${uk(last)}` : ""}`), String(r["Job status"]).toLowerCase() === "complete" ? chip("Paid") : chip("Payment not confirmed", "is-late"));
      if (d && /^Email in/.test(r["Latest update"] || "") && String(r.Updated) > d.at.slice(0, 10)) chips.append(chip(`New email since, ${uk(r.Updated)}: reopen it?`, "is-late"));
      main.append(chips); const acts = el("div", "day-acts"); acts.append(d ? btn("Reopen", "", () => c.change(ref, { action: "reopen" }), `Reopen ${ref}`) : btn("Mark completed", "", () => completeJob(r, c), `Mark ${ref} completed`)); li.append(main, acts); return li;
    }));
  };
  i.oninput = () => { q = i.value.trim(); draw(); };
  root.replaceChildren(s, count, list); draw();
}

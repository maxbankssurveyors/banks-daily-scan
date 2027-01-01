// My day (each person's jobs and tasks in order, and under it the work anyone can claim), the lanes, tasks people add, the
// Archive, and the buttons on a job's page. The sums are in day.js; what may be changed is in job-state.js.
import { ask } from "./ask.js";
import { icon } from "./icons.js";
import { LANES, laneOf, claimer, dayFor, toClaim, openJobs, jobItem, cardItem, todoItem, ranked, tier, parked, completed, archived, inArchive, finishedOn, owes, stepHours, lookAgain, stageCheck } from "./day.js";
import { timeText, EVERYONE } from "./job-state.js";
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const uk = (s) => (/^\d{4}-\d{2}-\d{2}/.test(String(s || "")) ? new Date(`${String(s).slice(0, 10)}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : String(s || ""));
const plus = (s, n) => { const d = new Date(`${s}T12:00:00Z`); d.setUTCDate(d.getUTCDate() + n); while (!(d.getUTCDay() % 6)) d.setUTCDate(d.getUTCDate() + 1); return d.toISOString().slice(0, 10); };
const btn = (text, cls, on, label) => { const b = el("button", `btn btn-small ${cls || ""}`, text); b.type = "button"; if (label) b.setAttribute("aria-label", label); b.onclick = on; return b; };
const TIMES = [5, 10, 15, 30, 45, 60, 90, 120, 180, 240];
const stepOf = (r) => (parked(r, "") ? "" : r.Plan?.step) || r["Next step"] || "Open the job page to see what is next";

export const dayUI = { all: false, open: new Set(), more: new Set(), q: "", putOff: false };
const key = (e, k) => { e.dataset.k = k; return e; };        // what keepFocus finds a control by after a redraw
const typing = (i) => i.type === "search";

// draws again without losing the person's place: the same control keeps the focus (and what is being typed), or the next one like it
export function keepFocus(root, draw) {
  const on = document.activeElement, k = root.contains(on) && on.dataset.k, like = () => [...root.querySelectorAll("[data-k]")].filter((e) => e.dataset.k.split("|")[0] === k.split("|")[0]);
  const at = k && like().indexOf(on), sel = k && typing(on) && [on.selectionStart, on.selectionEnd];
  draw();
  if (!k || document.querySelector("dialog[open]")) return;
  const to = like().find((e) => e.dataset.k === k) || like()[Math.min(at, like().length - 1)] || root.querySelector("[data-k]");
  to?.focus({ preventScroll: true }); if (sel && to) to.setSelectionRange(...sel);
}

// c: {jobs, tasks (the board's cards), cards (open cards that are no job's next step), putOff (cards marked Not today), done (finished today), todos,
//   secret (private tasks, or null when not set up), team, people, me, today, change(ref, body), card(id, action, extra),
//   todo(id, body), add(preset), brief(id), toast, director (may I mark a job Director only)}
export function renderDay(root, c) {
  keepFocus(root, () => {
    root.replaceChildren();
    const bar = el("div", "day-bar"), pills = el("div", "pills");
    for (const [all, label] of [[false, "My work"], [true, "Everyone"]]) {
      const b = key(el("button", null, label), `view|${label}`); b.type = "button"; b.setAttribute("aria-pressed", String(dayUI.all === all));
      b.onclick = () => { dayUI.all = all; renderDay(root, c); c.head(); }; pills.append(b);
    }
    bar.append(pills, key(btn("Add task", "btn-primary", () => addTask(c)), "add")); root.append(bar);
    draw(root, c);
  });
}

const namesOf = (c) => [...new Set([c.me, ...c.people, ...c.team.map((p) => p.name)])];
const mineTodos = (c) => [...c.todos, ...(c.secret || [])];
// everybody's day and what is left to claim, worked out once for each redraw; work put off until later or ticked off is in none of it
function shared(c) {
  if (c.plan) return c.plan;
  const jobs = openJobs(c.jobs, c.tasks, c.today), todos = mineTodos(c), names = namesOf(c);
  return c.plan = { jobs, claim: toClaim(jobs, c.cards, todos, c.team, names, c.today),
    days: names.map((name) => ({ name, ...dayFor(name, jobs, todos, c.team, c.today, c.cards) })) };
}
export const myDay = (c) => shared(c).days[0];
// whose day an item is in, or ""
export const holder = (id, c) => shared(c).days.find((d) => d.day.some((t) => t.id === id))?.name || "";

export function daySummary(c) {
  const { day, used, room } = myDay(c), n = shared(c).claim.length, fixed = shared(c).claim.filter((t) => tier(t, c.today) === 1).length;
  const more = n ? ` ${n} to claim underneath${fixed ? `, ${fixed} with a fixed deadline this week` : ""}.` : "";
  if (dayUI.all) return `${c.jobs.filter((r) => laneOf(r, c.today)).length} live jobs.${n ? ` ${n} to claim${fixed ? `, ${fixed} with a fixed deadline this week` : ""}.` : ""}`;
  if (!day.length) return `Nothing on your list today.${more}`;
  return `${day.length} on your list${room ? `: ${timeText(used)} of work` : ""}.${more}`;
}

function draw(root, c) {
  const { jobs, days, claim } = shared(c), all = dayUI.all, seen = new Set(), todos = mineTodos(c);
  const put = (name, hint, items, o) => { for (const t of items) seen.add(t.id); section(root, name, hint, items, c, o); };
  const [mine, ...others] = days;
  put("Today", "In order: fixed deadlines, promises, replies we owe, then fee. Start at the top.", mine.day, { n: true, mode: "mine", empty: "Nothing on your list today. Claim something underneath." });
  if (all) for (const d of others) put(d.name, "", d.day, { key: `day-${d.name}`, cap: 8, mode: "theirs" });
  for (const t of claim) seen.add(t.id);
  claimSection(root, claim, c);
  // the rows further down stand for jobs not shown above: neither by their own row nor by a card, nor ticked off today
  const done = c.done.filter((d) => all || d.by === c.me), carded = new Set(c.cards.filter((t) => seen.has(`card|${t.id}`)).map((t) => t.job_ref));
  for (const d of done) if (d.job) seen.add(d.job);
  const rest = (list) => list.filter((r) => !seen.has(r["Job ref"]));
  if (!all) {
    const later = todos.filter((t) => t.who === c.me && t.due > c.today).sort(byDue).map(todoItem);
    put("Your tasks later on", "", later, { key: "later", cap: 8 });
  }
  put("Need help", "", rest(jobs.filter((r) => r._st?.help && !completed(r) && !carded.has(r["Job ref"]))).map((r) => jobItem(r, c.today)), { key: "help" });
  if (all) put("Tasks later on", "", oneLine(c.todos.filter((t) => !seen.has(`todo|${t.id}`)), c), { key: "tasks", fold: true });
  else put("You handed out", "", oneLine(c.todos.filter((t) => t.who !== c.me && (t.by === c.me || t.history?.some((h) => h.by === c.me && /^Passed/.test(h.text)))), c), { key: "out" });
  for (const [k, name, hint] of LANES) {
    if (["now", "ours"].includes(k)) continue;            // in someone's day or in To claim, above
    // finished work nobody has claimed shows for everyone, so an invoice or a job to close is never missed
    // Waiting is what the person ticked off themselves: it comes back to To claim on its date
    const own = jobs.filter((r) => all || (k === "waiting" ? parked(r, c.today)?.by === c.me : !claimer(r) || claimer(r) === c.me));
    put(name, hint, ranked(rest(own).filter((r) => laneOf(r, c.today) === k && (k === "close" || !carded.has(r["Job ref"]))).map((r) => jobItem(r, c.today)), c.today), { key: `lane-${k}`, fold: true, cap: 25, always: all });
  }
  section(root, "Done today", "", done, c, { key: "done", fold: true });
  if (c.putOff.length) {
    const n = c.putOff.length, b = key(el("button", "link-btn", dayUI.putOff ? "Hide what was put off" : `Show ${n} put off until later`), "put-off"); b.type = "button";
    b.setAttribute("aria-expanded", String(dayUI.putOff)); b.onclick = () => { dayUI.putOff = !dayUI.putOff; c.redraw(); };
    root.append(b);
    if (dayUI.putOff) section(root, "Put off until later", "", [...c.putOff].sort((a, b) => a.snoozed_until.localeCompare(b.snoozed_until)).map(cardItem), c, { mode: "off" });
  }
}
const byDue = (a, b) => a.due.localeCompare(b.due);
// a task given to everyone is one line, with who still has it to do
function oneLine(todos, c) {
  const groups = new Map(), out = [];
  for (const t of [...todos].sort(byDue)) {
    if (!t.group) { out.push(todoItem(t)); continue; }
    if (groups.has(t.group)) continue;
    const left = c.todos.filter((x) => x.group === t.group).map((x) => (x.who === c.me ? "you" : x.who));
    groups.set(t.group, true); out.push({ ...todoItem(t), left });
  }
  return out;
}

// everything in nobody's day, with a search; only the list is drawn again while someone types
function claimSection(root, items, c) {
  const s = el("section", "day-sec"), h = el("h2", null, "To claim"); h.append(el("span", "n", String(items.length)));
  s.append(h); root.append(s);
  if (!items.length) { dayUI.q = ""; s.append(el("p", "day-hint", "Nothing to claim: someone has everything that needs doing.")); return; }
  const box = el("label", "search day-search"), i = key(el("input"), "claim-q"), body = el("div");
  i.type = "search"; i.placeholder = "Search clients, jobs, tasks"; i.value = dayUI.q; i.autocomplete = "off";
  box.innerHTML = icon("search"); box.append(el("span", "sr", "Search the work to claim"), i);
  s.append(el("p", "day-hint", "Nobody has these yet. Claim what you want to do: a task is yours until it is done, then the job's next task comes back here."), box, body);
  const list = () => {
    const words = dayUI.q.toLowerCase().split(/\s+/).filter(Boolean);
    const hits = items.filter((t) => { const hay = textOf(t, c).toLowerCase(); return words.every((w) => hay.includes(w)); });
    // a fixed deadline this week, or someone asking for help, is never left behind "Show all"
    const rows = dayUI.more.has("claim") ? hits : hits.filter((t, n) => n < 10 || tier(t, c.today) === 1 || helpOf(t, c));
    const ol = el("ol", "day-list"); ol.append(...rows.map((t) => row(t, c, 0, "claim")));
    body.replaceChildren(hits.length ? ol : el("p", "day-hint", `Nothing to claim matches "${dayUI.q.trim()}".`));
    if (rows.length < hits.length) body.append(showAll(hits.length, () => { dayUI.more.add("claim"); keepFocus(body, list); }));
  };
  i.oninput = () => { dayUI.q = i.value; list(); };
  list();
}
const showAll = (n, on) => { const m = key(el("button", "link-btn", `Show all ${n}`), "all"); m.type = "button"; m.onclick = on; return m; };
const jobOf = (ref, c) => c.jobs.find((r) => r["Job ref"] === ref);
const helpOf = (t, c) => (t.job || jobOf(t.card.job_ref, c))?._st?.help;
const helpChip = (h) => chip(`${h.by} needs help: ${h.why}`, "is-late");
const titleOf = (t) => t.todo?.title || t.card?.title || stepOf(t.job);
// the job's owner, to show only: it puts the work in nobody's day
const ownerOf = (t, c) => (t.job || jobOf(t.card.job_ref, c))?.Surveyor || "";
const textOf = (t, c) => { const r = t.job || {}, k = t.card || {}; return [titleOf(t), r["Job ref"], r.Client, r["Job in short"], r.Service, k.job_ref, k.client?.name, k.job, ownerOf(t, c)].filter(Boolean).join(" "); };

function section(root, name, hint, items, c, { n, key: k, cap, empty, fold, always, mode } = {}) {
  if (!items.length && !empty && !always) return;
  const s = el(fold ? "details" : "section", "day-sec"), h = el("h2", null, name); h.append(el("span", "n", String(items.length)));
  if (fold) {
    const sum = key(el("summary"), `fold|${k}`); sum.append(h); s.append(sum); s.open = dayUI.open.has(k);
    s.ontoggle = () => { s.open ? dayUI.open.add(k) : dayUI.open.delete(k); };
  } else s.append(h);
  if (hint && items.length) s.append(el("p", "day-hint", hint));
  const ol = el("ol", "day-list"), show = cap && !dayUI.more.has(k) ? items.slice(0, cap) : items;
  ol.append(...show.map((t, i) => row(t, c, n && i + 1, mode)));
  s.append(items.length ? ol : el("p", "day-hint", empty || "None."));
  if (show.length < items.length) s.append(showAll(items.length, () => { dayUI.more.add(k); c.redraw(); }));
  root.append(s);
}
// mode: mine (my day), theirs (someone else's), claim (nobody's), off (put off until later); none for the lanes further down
const row = (t, c, n, mode) => (t.undo !== undefined ? doneRow(t, c) : t.todo ? todoRow(t, c, n) : t.card ? cardRow(t, c, n, mode) : jobRow(t, c, n, mode));

// ---------------- claiming ----------------
// a card shown by itself may still be its job's next step (a job that is waiting): that is claimed on the job, as in its sheet
const onJob = (t, c) => { const r = t.card && c.jobs.find((r) => r.Plan?.task === t.card.id && !completed(r)); return r ? jobItem(r, c.today) : t; };
// Claims a job's next step, or a card that is no job's, for whoever is signed in. from: whose day it is in now, asked about first
export async function claimItem(t, c, from = "") {
  t = onJob(t, c);
  const r = t.job, had = r ? claimer(r) : t.card.claimed_by || "";
  from ||= had;                  // claimed by someone who has no day here
  if (from && from !== c.me && !(await ask({ title: `Take this over from ${from}?`, submit: "Take over", intro: `${titleOf(t)}. It moves from ${from}'s day to yours.`, fields: [] }))) return null;
  const off = c.putOff.find((x) => x.id === (r ? r.Plan?.task : t.card.id)), until = off?.snoozed_until;
  if (off && !(await c.card(off.id, "snooze", { until: c.today }))) return null;      // claimed, so it is wanted today after all
  const again = off && (() => c.card(off.id, "snooze", { until }));      // Undo puts it off again
  return r ? c.change(r["Job ref"], { action: "claim", ...stepRef(r), expect: had }, false, again) : c.card(t.card.id, "claim", {}, again);
}
export const unclaimItem = (t, c) => ((t = onJob(t, c)).job ? c.change(t.job["Job ref"], { action: "unclaim", ...stepRef(t.job) }) : c.card(t.card.id, "unclaim"));
const stepRef = (r) => ({ task: r.Plan?.task || "", step: r.Plan?.step || "" });
function once(b, on) { let busy = false; b.onclick = async () => { if (busy) return; busy = true; b.setAttribute("aria-busy", "true"); try { await on(); } finally { busy = false; b.removeAttribute("aria-busy"); } }; return b; }
const claimBtn = (t, c, mode) => once(key(btn("Claim", "btn-primary", null, `Claim: ${titleOf(t)}`), `claim|${t.id}`), () => claimItem(t, c, mode === "claim" ? "" : holder(t.id, c)));
const unclaimBtn = (t, c) => once(key(btn("Unclaim", "btn-quiet", null, `Unclaim: ${titleOf(t)}`), `unclaim|${t.id}`), () => unclaimItem(t, c));
const ownerChip = (name, c) => chip(`Owner: ${name === c.me ? "you" : name}`);

const chip = (text, cls) => el("span", `day-chip ${cls || ""}`, text);
function dueChip(date, kind, today) {
  if (!date) return null;
  const late = date < today, soon = date <= plus(today, 7);
  if (kind === "theirs") return chip(`Their target ${uk(date)}`);
  return chip(`${kind === "fixed" ? (late ? "Fixed deadline passed:" : "Fixed deadline") : late ? "Was due" : "Due"} ${uk(date)}`, kind === "fixed" && soon ? "is-fixed" : late ? "is-late" : "");
}
function line(cls, n) { const li = el("li", `day-row ${cls}`); if (n) li.append(el("span", "day-n", String(n))); return li; }

function jobRow(t, c, n, mode) {
  const r = t.job, ref = r["Job ref"], li = line(tier(t, c.today) === 1 ? "is-fixed" : "", n), main = el("div", "day-main"), wait = parked(r, c.today), l = laneOf(r, c.today);
  const title = el("a", "day-title", wait ? `${wait.step || "Step done"}: look again ${uk(wait.chase)}` : l === "money" ? "To invoice or be paid" : l === "close" ? "Paid, nothing left to do" : stepOf(r));
  title.href = c.brief(r.Plan?.task) ? `#task=${encodeURIComponent(r.Plan.task)}` : `#job=${encodeURIComponent(ref)}`; key(title, `open|${r.Plan?.task || ref}`);
  const facts = el("p", "day-facts"), a = el("a", null, ref); a.href = `#job=${encodeURIComponent(ref)}`;
  facts.append(a, ` ${[r.Client, r["Job in short"]].filter(Boolean).join(" · ")}`);
  const chips = el("p", "day-chips"), who = claimer(r);
  if (r._st?.help) chips.append(helpChip(r._st.help));
  if (r.Plan?.role) chips.append(chip(r.Plan.role));
  const d = dueChip(t.date, t.date_kind, c.today); if (d) chips.append(d);
  if (t.replying && t.waited) chips.append(chip(`They have waited ${t.waited} days`));
  if (owes(r)) chips.append(chip("£ unpaid invoice", "is-owed"));
  if (r.Surveyor && r.Surveyor !== who) chips.append(ownerChip(r.Surveyor, c));
  if (!mode && (dayUI.all || who !== c.me)) chips.append(chip(who ? `With ${who === c.me ? "you" : who}` : "Not claimed"));
  main.append(title, facts, chips);
  const acts = el("div", "day-acts"), ours = ["now", "ours"].includes(l);
  if (ours && mode === "mine") {
    acts.append(key(timePick(t.hours, (v) => c.change(ref, { action: "hours", value: v, task: r.Plan?.task || "" }), ref), `time|${ref}`));
    acts.append(key(btn("Done", "btn-go", () => doneStep(r, c), `Done: ${stepOf(r)}, ${ref}`), `done|${ref}`));
    acts.append(unclaimBtn(t, c));
  } else if (ours) acts.append(claimBtn(t, c, mode));
  else if (wait) acts.append(btn("Put back", "", () => c.change(ref, { action: "step_undo" })));
  else if (l === "close") acts.append(btn("Completed", "btn-done", () => completeJob(r, c)));
  li.append(main, acts); return li;
}
// a card that is no job's next step
function cardRow(t, c, n, mode) {
  const k = t.card, li = line(tier(t, c.today) === 1 ? "is-fixed" : "", n), main = el("div", "day-main"), title = key(el("a", "day-title", k.title), `open|${k.id}`);
  title.href = `#task=${encodeURIComponent(k.id)}`;
  const facts = el("p", "day-facts"), chips = el("p", "day-chips"), who = ownerOf(t, c);
  if (k.job_ref) { const a = el("a", null, k.job_ref); a.href = `#job=${encodeURIComponent(k.job_ref)}`; facts.append(a, " "); }
  facts.append([k.client?.name, jobOf(k.job_ref, c)?.["Job in short"]].filter(Boolean).join(" · "));
  const help = helpOf(t, c); if (help) chips.append(helpChip(help));
  if (["Admin", "Surveyor"].includes(k.person)) chips.append(chip(k.person));
  const d = dueChip(t.date, t.date_kind, c.today); if (d) chips.append(d);
  chips.append(chip(timeText(t.hours)));
  if (mode === "off") chips.append(chip(`Back on ${uk(k.snoozed_until)}`));
  if (who && (mode === "claim" || who !== k.claimed_by)) chips.append(ownerChip(who, c));
  main.append(title, facts, chips);
  const acts = el("div", "day-acts");
  if (mode === "off") acts.append(once(key(btn("Bring back", "", null, `Bring back: ${k.title}`), `back|${k.id}`), () => c.card(k.id, "snooze", { until: c.today })));
  else if (mode === "mine") acts.append(key(btn("Done", "btn-go", () => doneCard(k, c), `Done: ${k.title}`), `done|${t.id}`), unclaimBtn(t, c));
  else acts.append(claimBtn(t, c, mode));
  li.append(main, acts); return li;
}
// a card or step finished today. d: {id, title, brief, ref, client, by, at, job, undo()}, undo null when it is not put back from here
function doneRow(d, c) {
  const li = line(""), main = el("div", "day-main"), title = el("a", "day-title", d.title), facts = el("p", "day-facts"), acts = el("div", "day-acts");
  title.href = d.brief ? `#task=${encodeURIComponent(d.brief)}` : `#job=${encodeURIComponent(d.ref)}`;
  const at = new Date(d.at).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  facts.append([d.ref, d.client, `Done by ${d.by === c.me ? "you" : d.by} at ${at}`].filter(Boolean).join(" · "));
  main.append(title, facts); if (d.undo) acts.append(once(key(btn("Undo", "", null, `Undo: ${d.title}`), `undo|${d.id}`), d.undo));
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
  if (t.left) chips.append(chip(`Still to do: ${t.left.join(", ")}`)); else if (x.who !== c.me) chips.append(chip(`With ${x.who}`));
  if (x.by !== c.me) chips.append(chip(`From ${x.by}`));
  if (x.job) { const a = el("a", "day-chip", x.job); a.href = `#job=${encodeURIComponent(x.job)}`; chips.append(a); } else if (!x.private) chips.append(chip("General"));
  main.append(chips);
  const last = x.history?.at(-1); if (last && /^Passed/.test(last.text)) main.append(el("p", "day-facts", `${last.by}: ${last.text}`));
  if (t.left) { li.append(main); return li; }             // given to everyone: each person ticks off their own
  const acts = el("div", "day-acts");
  acts.append(key(btn("Done", "btn-go", () => c.todo(x.id, { action: "done" }), `Done: ${x.title}`), `done|${t.id}`));
  if (!x.private && !x.group) acts.append(btn("Pass on", "", () => ask({ title: `Pass on: ${x.title}`, submit: "Pass on", fields: [
    { key: "who", label: "Who to", type: "select", options: c.people.filter((p) => p !== x.who).map((p) => [p, p]) },
    { key: "note", label: "Note", type: "text", optional: true, max: 300 }], save: (v) => c.todo(x.id, { action: "pass", ...v }, true) })));
  li.append(main, acts); return li;
}

// ---------------- the small forms ----------------
export function addTask(c, preset = {}) {
  // a private task is only for yourself, so Private and Everyone rule each other out
  const lock = (i, f) => {
    const w = f.querySelector('[data-key="who"] select'), p = f.querySelector('[data-key="private"] input'); if (!p) return;
    if (i === p) { if (p.checked) w.value = c.me; w.disabled = p.checked; }
    else { p.disabled = w.value !== c.me; if (p.disabled) p.checked = false; }
  };
  return ask({ title: "Add a task", submit: "Add task", intro: "For a one-off action. If it needs a fee or a folder, it is a job.", fields: [
    { key: "title", label: "What needs doing", type: "text", placeholder: "For example: ring the council" },
    { key: "who", label: "Who", type: "select", value: c.me, options: [...[...new Set([c.me, ...c.people])].map((p) => [p, p === c.me ? `${p} (you)` : p]), [EVERYONE, "Everyone (a copy each)"]], onchange: lock },
    { key: "due", label: "Due", type: "date", value: c.today },
    { key: "job", label: "Job", type: "text", optional: true, value: preset.job || "", placeholder: "C12-3, or leave blank", max: 12 },
    ...(c.secret ? [{ key: "private", label: "Private: only I can see it", type: "check", onchange: lock }] : [])],
  save: (v) => c.add(v) });
}
const doneCard = (k, c) => ask({ title: `Done: ${k.title}`, submit: "Done", go: true, fields: [{ key: "what", label: "What happened?", type: "text", max: 500, placeholder: "For example: fee account sent by email" }],
  save: async (v) => { if (!(await c.card(k.id, "done", v))) throw new Error("That was not saved. Try again."); } });
function doneStep(r, c) {
  const fixed = r["Deadline kind"] === "fixed" && r.Deadline >= c.today;
  return ask({ title: `Done: ${stepOf(r)}`, submit: "Done", go: true, intro: `${r["Job ref"]} waits until the date below, then goes back in To claim.`, fields: [
    { key: "chase", label: "Look at it again on", type: "date", value: lookAgain(r, c.today), min: plus(c.today, 1) },
    ...(fixed ? [{ key: "met", label: `The fixed deadline of ${uk(r.Deadline)} has been met`, type: "check" }] : []),
    { key: "took", label: "How long it took, in minutes", type: "number", optional: true, min: 1, max: 600, hint: "Helps the board suggest better times" }],
  save: (v) => c.change(r["Job ref"], { action: "step_done", step: r.Plan?.step || "", task: r.Plan?.task || "", ...v }, true) });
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
  const ref = r["Job ref"], st = r._st || {}, box = el("section", "jc-manage"), done = completed(r);
  // Director only: a director marks it, or shows it to everyone again (the Worker does the hiding)
  const who = !c.director ? [] : st.director ? [chip("Director only", "is-late"), btn("Show to everyone", "", () => c.change(ref, { action: "director", on: false }))]
    : [btn("Director only", "btn-quiet", () => c.change(ref, { action: "director", on: true }))];
  if (done) {
    const p = el("p", "jc-closed", `Completed ${uk(done.at)} by ${done.by}. ${archived(r) ? "It is in the Archive." : done.invoiced === "no" ? "It still needs an invoice." : "It moves to the Archive once Xero shows it paid."}`);
    box.append(p, ...who, btn("Reopen", "", () => c.change(ref, { action: "reopen" }))); return box;
  }
  const cell = (label, value, note, ...acts) => { const d = el("div", "jc-cell"); d.append(el("span", "jc-kicker2", label)); if (value instanceof Node) d.append(value); else d.append(el("strong", null, value)); if (note) d.append(el("small", null, note)); const a = el("span", "jc-cell-acts"); a.append(...acts); d.append(a); return d; };
  const chk = stageCheck(r, c.today);
  const stage = cell("Stage", r.Stage || "Not set", chk.warn || !chk.on ? "" : `Stage last confirmed ${uk(chk.on)}`,
    btn("Change", "", () => ask({ title: `Stage of ${ref}`, fields: [{ key: "value", label: "Stage", type: "text", value: r.Stage || "", max: 120, placeholder: "For example: Submitted, waiting for the council" }], save: (v) => c.change(ref, { action: "stage", ...v }, true) })),
    ...(chk.warn && r.Stage ? [btn("Still right", "", () => c.change(ref, { action: "confirm_stage" }))] : []));
  if (chk.warn) stage.lastChild.before(el("p", "jc-help", chk.on ? `Not confirmed for ${chk.days} days` : "Not confirmed yet"));
  box.append(stage);
  box.append(cell("Deadline", r.Deadline ? uk(r.Deadline) : "None", { fixed: "Fixed: legal, council, appeal or grant", theirs: "Their target, not ours" }[r["Deadline kind"]] || r["Deadline what"] || "",
    btn("Change", "", () => ask({ title: `Deadline for ${ref}`, fields: [{ key: "date", label: "Date", type: "date", value: r.Deadline || "", optional: true, hint: "Leave blank for no deadline" },
      { key: "fixed", label: "Fixed: legal, council, appeal or grant. Goes to the top when it is within 7 days", type: "check", value: r["Deadline kind"] === "fixed" }], save: (v) => c.change(ref, { action: "deadline", ...v }, true) }))));
  const own = el("select"); own.setAttribute("aria-label", "Owner"); own.append(new Option("Nobody", ""), ...[...new Set([...c.people, ...(r.Surveyor ? [r.Surveyor] : [])])].map((p) => new Option(p, p))); own.value = r.Surveyor || "";
  own.onchange = () => c.change(ref, { action: "owner", name: own.value });
  box.append(cell("Owner", own), cell("Time for the next step", timePick(stepHours(r), (v) => c.change(ref, { action: "hours", value: v, task: r.Plan?.task || "" }), ref)));
  const acts = el("div", "jc-manage-acts");
  if (st.help) acts.append(el("p", "jc-help", `${st.help.by} needs help: ${st.help.why}`), btn("Sorted", "", () => c.change(ref, { action: "help_done" })));
  else acts.append(btn("Need help", "", () => ask({ title: `What do you need help with on ${ref}?`, submit: "Ask for help", fields: [{ key: "why", label: "In one line", type: "text" }], save: (v) => c.change(ref, { action: "help", ...v }, true) })));
  acts.append(btn("Add a task", "", () => addTask(c, { job: ref })), ...who, btn("Completed", "btn-done", () => completeJob(r, c)));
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

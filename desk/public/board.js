// Banks job board: today's ranked tasks, explained for someone new, claimed and ticked off by the team.
// Two modes:
//   demo (default): reads demo-board.json, keeps claims, notes, pins, snoozes and ticks in this browser only.
//   live: <meta name="board-api"> (or ?api=/api, on this computer only). GET {api}/board, POST {api}/tasks/{id}
//         {action, ...}. The desk Worker (desk/worker) answers both from the SharePoint "Job board" List.

import { icon } from "./icons.js";
import { renderPack, packProgress, drafting, progressMeter } from "./pack.js";
import { renderJobs, renderJob } from "./jobs.js";
import { renderDebtors, debtLines } from "./debtors.js";
import { renderLeads, leadsBusy, closeReasons, countLeads } from "./leads.js";
import { withState, dayFor, archived, completed, whose, parked, lookAgain } from "./day.js";
import { renderDay, daySummary, renderArchive, manageBox, addTask } from "./work.js";
import { changeJob, newTodo, changeTodo } from "./job-state.js";
import { asking } from "./ask.js";
import { agreementStore, signPage, waitingCount, autoSaveSigned } from "./agreements.js";

const $ = (s, el = document) => el.querySelector(s);
// The Worker sets the meta tag when it serves the page, and then ?api= is ignored. Otherwise ?api= is only for
// trying the page against a Worker on this computer.
const LOCAL = ["localhost", "127.0.0.1", "[::1]", ""].includes(location.hostname);
const API = $('meta[name="board-api"]')?.content || (LOCAL && new URLSearchParams(location.search).get("api")) || "";
const POLL_MS = 30_000;
const KIND = { priority: "Priority", reply: "Reply", chase: "Chase", bill: "Bill", check: "Check", review: "Check a draft", draft: "Write", setup: "Set up", admin: "Admin" };

const state = { board: null, me: "", filter: "all", q: "", open: null, showSnoozed: false, undo: null, view: "day", report: null, leads: null, leadsError: "" };
const els = new Map();   // task id -> card <li>, reused so focus survives a refresh

// ---------------- data ----------------
const store = API ? liveStore() : demoStore();
// e-signing on each job's page and BanksSign (agreements.js); the job lookup fills in the client on the send form
const agreements = agreementStore(API, () => state.me, { job: (ref) => store.job(ref), jobs: () => loadJobs() });

const demoCtx = () => ({ me: state.me, now: `${state.board.date}T${new Date().toISOString().slice(11)}`, names: state.board.team.map((p) => p.name) });
function demoKept(what, put, none = {}) {      // the demo keeps changes in this browser only
  const k = `banks-board-demo-${state.board.date}-${what}`;
  if (put) localStorage.setItem(k, JSON.stringify(put));
  return JSON.parse(localStorage.getItem(k) || JSON.stringify(none));
}
function demoStore() {
  const key = (b) => `banks-board-demo-${b.date}`;
  // demo leads: the made-up ones plus those added here and what was pressed, all kept in this browser
  const heldLeads = () => JSON.parse(localStorage.getItem(`${key(state.board)}-leads`) || "null") || structuredClone(state.board.leads || []);
  const keepLeads = (all) => localStorage.setItem(`${key(state.board)}-leads`, JSON.stringify(all));
  const shownLead = (l) => ({ ...l, state: l.state || {},
    group: l.state?.lost ? "lost" : l.state?.not_lead ? "hidden" : !l.needs_reply ? "alerts" : l.auto?.status || "to_reply" });
  return {
    async load() {
      const b = await (await fetch("demo-board.json", { cache: "no-store" })).json();
      const saved = JSON.parse(localStorage.getItem(key(b)) || "{}");
      for (const p of JSON.parse(localStorage.getItem(`${key(b)}-priority`) || "[]")) if (!b.tasks.some((t) => t.id === p.id)) b.tasks.push(p);
      for (const t of b.tasks) Object.assign(t, saved[t.id] || {});
      const packs = JSON.parse(localStorage.getItem(`${key(b)}-reports`) || "{}");
      for (const r of b.reports || []) if (packs[r.id]) r.pack_state = packs[r.id];
      const forms = JSON.parse(localStorage.getItem(`${key(b)}-forms`) || "{}");
      for (const r of b.reports || []) if (forms[r.id]) r.client_form = forms[r.id];
      b.reports_planning ||= 0;   // packs still being prepared, not on the page yet
      b.me = localStorage.getItem("banks-board-me") || b.team[0]?.name || "";
      return b;
    },
    async jobs() { return { jobs: state.board.jobs || [], states: demoKept("states") }; },
    async change(ref, body) {
      const all = demoKept("states"); all[ref] = changeJob(all[ref] || {}, body, { ...demoCtx(), row: (state.board.jobs || []).find((x) => x["Job ref"] === ref) });
      demoKept("states", all); return all[ref];
    },
    async todos() { const all = demoKept("todos", null, []).filter((t) => !t.done); return { todos: all.filter((t) => !t.private), mine_private: all.filter((t) => t.private && t.by === state.me) }; },
    async addTodo(body) { const t = { ...newTodo(body, demoCtx()), id: crypto.randomUUID(), private: body.private === true }; demoKept("todos", [...demoKept("todos", null, []), t]); return t; },
    async todo(id, body) {
      const all = demoKept("todos", null, []), i = all.findIndex((t) => t.id === id);
      all[i] = { ...all[i], ...changeTodo(all[i], body, demoCtx()) }; demoKept("todos", all); return all[i];
    },
    async leads() { return heldLeads().map(shownLead).filter((l) => l.group !== "hidden"); },
    async addLead({ name, phone, service, word_of_mouth }) {
      if (!name) throw new Error("Type their name.");
      if (!/^(\+44|0)\d{9,10}$/.test(phone.replace(/[\s()-]/g, ""))) throw new Error("Type a full UK phone number.");
      const at = `${state.board.date}T12:00:00Z`, way = "in_person", id = crypto.randomUUID().replaceAll("-", "").slice(0, 24);
      const lead = { id, name, email: "", phone, postcode: "", wants: "", service, way, source: word_of_mouth ? "word of mouth" : "", at,
        needs_reply: true, check: false, dry: false, auto: { status: "to_reply", at: "" }, touches: [{ id, way, at, wants: "" }] };
      keepLeads([...heldLeads(), lead]);
      return shownLead(lead);
    },
    async leadAct(id, action, reason) {
      const all = heldLeads(), l = all.find((x) => x.id === id), by = state.me || "You", at = new Date().toISOString();
      if (!l) throw new Error("That lead is not there any more.");
      l.state = action === "lost" ? { lost: { by, at, reason } } : action === "not_lead" ? { not_lead: { by, at } } : {};
      keepLeads(all);
      return shownLead(l);
    },
    async job(ref) {
      const j = (state.board.jobs || []).find((x) => x["Job ref"] === ref);
      return j ? { ...j, _notes: demoNotes[ref] || [], _state: demoKept("states")[ref] || {} } : null;
    },
    async addNote(ref, text) {   // the demo keeps notes in this tab only
      (demoNotes[ref] ||= []).push({ by: state.board.me || "You", at: new Date().toISOString(), text: text.trim() });
      return demoNotes[ref];
    },
    async saveReport(r) {
      const k = `${key(state.board)}-reports`, all = JSON.parse(localStorage.getItem(k) || "{}");
      all[r.id] = r.pack_state;
      try { localStorage.setItem(k, JSON.stringify(all)); }
      catch { throw new Error("This browser is out of room for the demo's photos. Take some out and try again."); }
    },
    // demo of POST /api/reports/{id}/form: a made-up link that opens nothing; the form is kept in this browser
    async clientForm(r, action = "open") {
      const k = `${key(state.board)}-forms`, all = JSON.parse(localStorage.getItem(k) || "{}");
      const now = new Date().toISOString(), was = r.client_form;
      let form = was;
      if (action === "close") form = was ? { ...was, status: "closed", closed_by: state.me || "You", closed_at: now } : null;
      else if (!was || was.status !== "open") {
        form = { id: crypto.randomUUID(), status: "open", created_by: state.me || "You", created_at: now, submitted_at: null,
          closed_by: null, closed_at: null, questions: r.questions.filter((q) => q.who === "client" && !q.judgement).length, answered: 0 };
      }
      all[r.id] = form; localStorage.setItem(k, JSON.stringify(all));
      return { form, link: `https://sign.banks-surveyors.co.uk/f/${form?.id || "demo"}/demo-link-opens-nothing` };
    },
    // demo of POST /api/jobs/{ref}/priority: pin the job's card on today's board, or add a card for today only
    async priority(ref) {
      const b = state.board, me = b.me || state.me || "You";
      const on = b.tasks.filter((t) => t.job_ref === ref && onToday(t) && !t.done && !isSnoozed(t)).sort((x, y) => (x.rank ?? 99) - (y.rank ?? 99))[0];
      if (on) { on.pinned = true; await this.act(on); return { task_id: on.id, created: false }; }
      const j = (b.jobs || []).find((x) => x["Job ref"] === ref);
      if (!j) throw new Error(`There is no job ${ref}.`);
      const what = j["Job in short"] || ref, id = `${ref}|priority|staff`;
      const t = { id, kind: "priority", title: `Work on ${what}`, job_ref: ref, score: 0, effort_h: 1, due: j.Deadline || null, value: null,
        why: `Made today's priority by ${me}.`, about_task: [j["In plain English"], j["Next step"] && `Next step: ${j["Next step"]}`].filter(Boolean),
        you_need: [], client: { name: j.Client }, job: what, words: [], steps: [], done_looks_like: "", links: [], email: null,
        ask: "Surveyor", person: me, detail: "", on_board: true, rank: 0, pinned: true, claimed_by: me, notes: [], done: null, snoozed_until: null };
      const k = `${key(b)}-priority`, kept = JSON.parse(localStorage.getItem(k) || "[]").filter((x) => x.id !== id);
      localStorage.setItem(k, JSON.stringify([...kept, t]));
      b.tasks = b.tasks.filter((x) => x.id !== id).concat(t); await this.act(t);
      return { task_id: id, created: true };
    },
    async act(t) {
      const all = JSON.parse(localStorage.getItem(key(state.board)) || "{}");
      all[t.id] = { claimed_by: t.claimed_by, notes: t.notes, pinned: t.pinned, snoozed_until: t.snoozed_until, done: t.done };
      localStorage.setItem(key(state.board), JSON.stringify(all));
    },
  };
}

function liveStore() {
  // signed out (the 12-hour sign-in ran out): go through Microsoft sign-in and come back here
  const signIn = (r) => {
    if (r.status !== 401) return;
    location.href = "/auth/login?next=" + encodeURIComponent(location.pathname + location.search);
    throw new Error("Signing you in again.");
  };
  // the leads addresses: the Worker's own plain message on an error, ours when it cannot be reached at all
  const leadCall = async (path, send, failed) => {
    const r = await fetch(`${API}/leads${path}`, { credentials: "include", cache: "no-store",
      ...(send && { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(send) }) })
      .catch(() => { throw new Error(`${failed} Check your connection and try again.`); });
    signIn(r);
    const body = await r.json().catch(() => null);
    if (!r.ok || !body) throw new Error(body?.error || `${failed} Try again.`);
    return body;
  };
  const send = async (path, body) => {
    const r = await fetch(API + path, { credentials: "include", cache: "no-store",
      ...(body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {}) });
    signIn(r);
    const out = await r.json().catch(() => null);
    if (!r.ok || !out) throw new Error(out?.error || `That was not saved (${r.status}). Try again.`);
    return out;
  };
  return {
    async leads() { return (await leadCall("", null, "The leads could not be loaded.")).leads || []; },
    async addLead(form) { return (await leadCall("", form, "The lead was not saved.")).lead; },
    async leadAct(id, action, reason) { return (await leadCall(`/${encodeURIComponent(id)}`, { action, reason }, "That change was not saved.")).lead; },
    async load() {
      const r = await fetch(`${API}/board`, { credentials: "include", cache: "no-store" });
      signIn(r);
      if (!r.ok) throw new Error(`The board could not be loaded (${r.status}).`);
      const b = await r.json();
      // the report packs; while someone has one open, keep what this page holds, so a poll never undoes typing
      try {
        const rr = await fetch(`${API}/reports`, { credentials: "include", cache: "no-store" });
        if (rr.ok) {
          const held = new Map((state.board?.reports || []).map((x) => [x.id, x]));
          const got = await rr.json();
          b.reports = (got.reports || []).map((x) => (held.has(x.id) && state.report === x.id ? held.get(x.id) : x));
          b.reports_planning = got.planning || 0;   // packs still being prepared, not on the page yet
        } else { b.reports = state.board?.reports || []; b.reports_planning = state.board?.reports_planning || 0; }
      } catch { b.reports = state.board?.reports || []; b.reports_planning = state.board?.reports_planning || 0; }
      return b;
    },
    async act(t, action, extra = {}) {
      const r = await fetch(`${API}/tasks/${encodeURIComponent(t.id)}`, {
        method: "POST", credentials: "include", headers: { "content-type": "application/json" },
        body: JSON.stringify({ action, ...extra }),
      });
      signIn(r);
      const body = await r.json().catch(() => null);
      if (!r.ok) throw new Error(body?.error || `That change was not saved (${r.status}). Try again.`);
      return body;   // the task's state as saved, with the Worker's own names and times
    },
    async jobs() {          // every job's short row; the Worker reads them from the List (written each morning)
      const r = await fetch(`${API}/jobs`, { credentials: "include", cache: "no-store" });
      signIn(r);
      const body = await r.json().catch(() => null);
      if (!r.ok) throw new Error(body?.error || `The jobs could not be loaded (${r.status}).`);
      return { jobs: body.jobs || [], states: body.states || {} };
    },
    async change(ref, body) { return (await send(`/jobs/${encodeURIComponent(ref)}/state`, body)).state; },
    async todos() { return send("/todos"); },
    async addTodo(body) { return (await send("/todos", body)).todo; },
    async todo(id, body) { return (await send(`/todos/${encodeURIComponent(id)}`, body)).todo; },
    async priority(ref) {   // make the job today's priority: {task_id, created}
      const r = await fetch(`${API}/jobs/${encodeURIComponent(ref)}/priority`, {
        method: "POST", credentials: "include", headers: { "Content-Type": "application/json" }, body: "{}",
      });
      signIn(r);
      const body = await r.json().catch(() => null);
      if (!r.ok) throw new Error(body?.error || `It was not made today's priority (${r.status}). Try again.`);
      return body;
    },
    async job(ref) {        // one job's card
      const r = await fetch(`${API}/jobs/${encodeURIComponent(ref)}`, { credentials: "include", cache: "no-store" });
      signIn(r);
      if (r.status === 404) return null;
      const body = await r.json().catch(() => null);
      if (!r.ok) throw new Error(body?.error || `The job could not be loaded (${r.status}).`);
      return body.job ? { ...body.job, _notes: body.notes || [], _state: body.state || {} } : null;
    },
    async addNote(ref, text) {   // a note on the job's context file; the Worker adds who and when
      const r = await fetch(`${API}/jobs/${encodeURIComponent(ref)}/notes`, {
        method: "POST", credentials: "include", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }),
      });
      signIn(r);
      const body = await r.json().catch(() => null);
      if (!r.ok) throw new Error(body?.error || `The note was not saved (${r.status}). Try again.`);
      return body.notes || [];
    },
    // answers and ticks to the List; photos keep their name, date, checks and ref, not the picture: the reading copy and
    // its preview are saved on their own (uploadPhoto), so 30 and more photos fit in the List item
    async saveReport(rep) {
      const s = rep.pack_state || {};
      const slim = (p) => { if (!p || typeof p !== "object") return p; const { thumb, ...rest } = p; return rest; };
      const photos = Object.fromEntries(Object.entries(s.photos || {}).map(([k, v]) => [k, slim(v)]));
      const r = await fetch(`${API}/reports/${encodeURIComponent(rep.id)}`, {
        method: "POST", credentials: "include", headers: { "content-type": "application/json" },
        body: JSON.stringify({ action: "pack", pack_state: { answers: s.answers || {}, photos, draft: s.draft || null, dismissed: s.dismissed || null,
          visit_notes: typeof s.visit_notes === "string" ? s.visit_notes : null } }),
      });
      signIn(r);
      const body = await r.json().catch(() => null);
      if (!r.ok) throw new Error(body?.error || `The report pack was not saved (${r.status}). Try again.`);
      if (body?.pack_state?.draft && s.draft) s.draft = body.pack_state.draft;   // who and when, as the Worker saved them
    },
    // a pack photo's reading copy (JPEG, longest side 2000 px) -> its ref; then its 200 px preview, which may fail
    async uploadPhoto(rep, copy, thumb, name) {
      const at = `${API}/reports/${encodeURIComponent(rep.id)}/photos`;
      const r = await fetch(at, { method: "POST", credentials: "include",
        headers: { "Content-Type": "image/jpeg", "X-File-Name": encodeURIComponent(String(name || "").slice(0, 120)) }, body: copy });
      signIn(r);
      const body = await r.json().catch(() => null);
      if (!r.ok || !body?.ref) throw new Error(body?.error || `The photo was not saved (${r.status}).`);
      if (thumb) {
        await fetch(`${at}/${body.ref}/thumb`, { method: "POST", credentials: "include", headers: { "Content-Type": "image/jpeg" }, body: thumb })
          .catch(() => null);   // without it the page shows the reading copy instead
      }
      return body.ref;
    },
    photoUrl(rep, ref, thumb = false) {   // staff view a saved copy with their sign-in
      return `${API}/reports/${encodeURIComponent(rep.id)}/photos/${encodeURIComponent(ref)}${thumb ? "/thumb" : ""}`;
    },
    async clientForm(rep, action = "open") {   // make (or reuse) the client form and get its private link; or close it
      const r = await fetch(`${API}/reports/${encodeURIComponent(rep.id)}/form`, {
        method: "POST", credentials: "include", headers: { "content-type": "application/json" },
        body: JSON.stringify(action === "close" ? { action: "close" } : {}),
      });
      signIn(r);
      const body = await r.json().catch(() => null);
      if (!r.ok) throw new Error(body?.error || `The client form could not be made (${r.status}). Try again.`);
      return body;
    },
  };
}

// ---------------- helpers ----------------
const today = () => new Date().toISOString().slice(0, 10);
const day0 = () => (state.board.demo ? state.board.date : today());   // "today" for snoozes: the demo keeps its own day
const d = (s) => new Date(`${s}T12:00:00`);
const dayName = (s) => d(s).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
const shortDay = (s) => d(s).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
const money = (n) => "£" + Math.round(n).toLocaleString("en-GB");
const hours = (h) => (h < 1 ? `about ${Math.round(h * 60 / 5) * 5 || 5} min` : `about ${+h.toFixed(1)} h`);
const initials = (n) => n.split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
const timeOf = (iso) => new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
function workingDaysUntil(s) {
  let n = 0; const end = d(s); const x = d(state.board.date);
  while (x < end) { x.setDate(x.getDate() + 1); if (x.getDay() % 6) n++; }
  return n;
}
function addDays(s, n) { const x = d(s); x.setDate(x.getDate() + n); return x.toISOString().slice(0, 10); }
function nextMonday(s) { const x = d(s); x.setDate(x.getDate() + ((8 - x.getDay()) % 7 || 7)); return x.toISOString().slice(0, 10); }

// Text with "[check]" marks (the agent was unsure, so the reader checks before relying on it)
// and the task's jargon, which can be tapped or hovered for a plain-English meaning.
let terms = [];   // [{term, meaning}] for the task open in the sheet, longest first
function rich(el, text) {
  el.replaceChildren();
  const seen = new Set();
  for (const part of String(text || "").split(/(\[check\])/)) {
    if (part === "[check]") { const m = document.createElement("mark"); m.className = "check"; m.textContent = "check"; m.title = "The board was not sure of this. Check before relying on it."; el.append(m); }
    else if (part) withTerms(el, part, seen);
  }
  return el;
}
function withTerms(el, text, seen) {
  if (!terms.length) return el.append(text);
  const esc = terms.map((w) => w.term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const re = new RegExp(`\\b(${esc.join("|")})\\b`, "gi");
  let at = 0;
  for (const m of text.matchAll(re)) {
    const w = terms.find((x) => x.term.toLowerCase() === m[0].toLowerCase());
    if (!w || seen.has(w.term)) continue;   // explain each word once per paragraph
    seen.add(w.term);
    el.append(text.slice(at, m.index));
    const t = document.createElement("dfn"); t.className = "term"; t.tabIndex = 0;
    const tip = document.createElement("span"); tip.className = "tip"; tip.setAttribute("role", "tooltip"); tip.textContent = w.meaning;
    t.append(m[0], tip); el.append(t);
    at = m.index + m[0].length;
  }
  el.append(text.slice(at));
}
const isSnoozed = (t) => t.snoozed_until && t.snoozed_until > day0() && !t.done;
// Only https links are made clickable (job folders, emails); anything else is shown as plain text.
const safeHref = (h) => { try { const u = new URL(h); return u.protocol === "https:" ? u.href : null; } catch { return null; } };


// ---------------- small pieces ----------------
const svg = icon;
const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const task = (id) => state.board?.tasks.find((x) => x.id === id);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
function fact(icon, text, cls) { const s = el("span", cls); s.innerHTML = svg(icon); s.append(text); return s; }
function dueFact(t) {
  if (!t.due) return null;
  const w = workingDaysUntil(t.due);
  return fact("due", w <= 0 ? `Overdue since ${shortDay(t.due)}` : `Due ${shortDay(t.due)}`, w <= 0 ? "late" : w <= 5 ? "soon" : "");
}
function greeting() { const h = new Date().getHours(); return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening"; }
function avatar(name) { const a = el("span", "avatar" + (name === state.me ? " me" : ""), initials(name)); a.setAttribute("aria-hidden", "true"); return a; }

// ---------------- the list ----------------
function order() {
  const ts = state.board.tasks.slice();
  if (!API) {   // demo: number the tasks by score. Live: the morning run's Rank, from the Worker, is the order
    ts.sort((a, b) => b.score - a.score);
    ts.filter((t) => t.kind !== "priority").forEach((t, i) => (t.rank = i + 1));
  }
  const rank = (t) => t.rank ?? Infinity;   // the morning order is fixed; pinning only lifts a task to the top
  const top = (t) => (t.kind === "priority" ? 1 : 0);   // a job made today's priority goes above everything
  return ts.sort((a, b) => (!!a.done - !!b.done) || (top(b) - top(a)) || (b.pinned - a.pinned) || (rank(a) - rank(b) || 0));
}

function visible(t) {
  if (isSnoozed(t) && !state.showSnoozed) return false;
  if (state.filter === "open" && (t.claimed_by || t.done)) return false;
  if (state.filter === "mine" && t.claimed_by !== state.me) return false;
  if (state.filter === "done" && !t.done) return false;
  if (state.q) {
    const hay = [t.title, t.job_ref, t.client?.name, t.job, KIND[t.kind]].join(" ").toLowerCase();
    if (!state.q.toLowerCase().split(/\s+/).every((w) => hay.includes(w))) return false;
  }
  return true;
}

let firstPaint = true, shownReports = null;
function render() {
  countViews();
  for (const a of document.querySelectorAll(".side-nav a")) {
    if (a.dataset.v === state.view) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  const onReports = state.view === "reports", onJobs = state.view === "jobs", onSign = state.view === "sign", onDebtors = state.view === "debtors", onLeads = state.view === "leads";
  const onDay = state.view === "day", onArchive = state.view === "archive";
  $("#board-view").hidden = state.view !== "today"; $("#day-view").hidden = !onDay; $("#archive-view").hidden = !onArchive; $("#reports-view").hidden = !onReports; $("#jobs-view").hidden = !onJobs;
  $("#sign-view").hidden = !onSign; $("#debtors-view").hidden = !onDebtors; $("#leads-view").hidden = !onLeads;
  $("#ring").hidden = state.view !== "today";
  if (state.view !== "today") {
    $("#hello-date").textContent = dayName(state.board.date);
    $("#hello").textContent = onDay ? `${greeting()}, ${state.me}.` : onArchive ? "Archive" : onReports ? "Reports" : onSign ? "BanksSign" : onDebtors ? "Debtors list" : onLeads ? "Leads" : "All jobs";
    $("#hello-sum").textContent = onDay ? (jobsCache ? daySummary(workCtx()) : "Loading your day…")
      : onArchive ? "Completed and paid jobs. Nothing is deleted: open one to see it as it was, or reopen it."
      : onReports
      ? "Answer the questions and add the photos for each report. Once everything is in, press Draft report."
      : onDebtors ? "Every invoice still to be paid, as Xero shows it. Open one to see its job card."
      : onLeads ? "Everyone who has shown an interest, the longest waiting first. Open one to see how to reach them."
      : onSign ? "Send any agreement to be signed online. Each person signs in turn: BanksSign emails them their link from your Outlook when it's their turn."
      : "Every job on the master. Search for anything, then open a job to see its job card.";
  }
  $("#me-avatar").textContent = initials(state.me || "?");
  if (onReports || onJobs || onSign || onDebtors || onLeads || onDay || onArchive) {
    const k = `${state.view}|${state.report}|${state.job}`;
    if (shownReports !== k) { shownReports = k; onReports ? renderReports() : onSign ? drawSign() : onDebtors ? drawDebtors() : onLeads ? openLeads() : onDay || onArchive ? drawWork() : drawJobs(); }
    if (state.open) { const t = task(state.open); t ? fillSheet(t) : closeSheet(); }
    return;
  }
  shownReports = null;
  const b = state.board, ts = order().filter(onToday), live = ts.filter((t) => !isSnoozed(t));
  const teamH = b.team.reduce((s, p) => s + p.hours, 0);
  const workH = live.reduce((s, t) => s + t.effort_h, 0);
  const done = live.filter((t) => t.done).length;
  const claimed = live.filter((t) => t.claimed_by && !t.done).length;
  const mine = live.filter((t) => t.claimed_by === state.me && !t.done).length;

  // hello and the ring
  if (state.view === "today") {
  $("#hello-date").textContent = dayName(b.date);
  $("#hello").textContent = `${greeting()}, ${state.me}.`;
  $("#hello-sum").textContent = `${live.length} tasks on today's board, ${hours(workH)} of work, and the team has ${+teamH.toFixed(1)} hours. `
    + (done === live.length && live.length ? "Everything is done." : mine ? `You have ${mine} claimed.` : "Claim one to get started.");
  const pct = (n) => (live.length ? (n / live.length) * 100 : 0);
  $(".ring-done").style.strokeDasharray = `${pct(done)} 100`;
  $(".ring-claimed").style.strokeDasharray = `${pct(done + claimed)} 100`;
  $("#ring-n").textContent = done;
  $("#ring-of").textContent = `of ${live.length} done`;
  $("#ring").title = `${done} done, ${claimed} claimed, ${live.length - done - claimed} not claimed yet`;
  }
  const stale = !b.demo && b.date !== today();
  $("#stale").hidden = !stale;
  if (stale) $("#stale").textContent = `This board was not refreshed this morning. It shows ${dayName(b.date)}'s list. Claims and notes still save.`;

  const n = { all: live.length, open: live.filter((t) => !t.claimed_by && !t.done).length, mine: live.filter((t) => t.claimed_by === state.me).length, done };
  for (const btn of $("#tabs").children) {
    btn.replaceChildren(btn.dataset.label ||= btn.textContent.trim());
    btn.append(el("span", "n", n[btn.dataset.f]));
  }

  // cards, moved only when their place changes (so focus and typing survive), then animated from where they were
  const openL = $("#cards"), doneL = $("#cards-done"), before = new Map();
  for (const [id, li] of els) if (li.isConnected) before.set(id, li.getBoundingClientRect().top);
  const shown = ts.filter(visible), idx = new Map([[openL, 0], [doneL, 0]]);
  shown.forEach((t, i) => {
    const li = update(t), list = t.done ? doneL : openL, k = idx.get(list);
    if (list.children[k] !== li) list.insertBefore(li, list.children[k] || null);
    idx.set(list, k + 1);
    if (firstPaint) li.style.setProperty("--i", i);
  });
  for (const [id, li] of els) if (!shown.some((t) => t.id === id)) li.remove();
  $("#done-head").hidden = !doneL.children.length;

  if (firstPaint) {
    firstPaint = false;
    if (!reduced()) { openL.classList.add("intro"); doneL.classList.add("intro"); setTimeout(() => { openL.classList.remove("intro"); doneL.classList.remove("intro"); }, 1400); }
  } else if (!reduced()) {
    for (const t of shown) {
      const li = els.get(t.id), was = before.get(t.id);
      if (was == null) { li.animate([{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }], { duration: 220, easing: "ease-out" }); continue; }
      const dy = was - li.getBoundingClientRect().top;
      if (Math.abs(dy) > 1) li.animate([{ transform: `translateY(${dy}px)` }, { transform: "none" }], { duration: 360, easing: "cubic-bezier(.2,.8,.2,1)" });
    }
  }

  const empty = $("#empty"), openShown = shown.filter((t) => !t.done).length;
  const allDone = shown.length && !openShown && state.filter === "all" && !state.q;
  empty.hidden = shown.length > 0 && !allDone;
  empty.textContent = allDone ? "Everything on today's board is done. Nice work, team."
    : state.q ? `Nothing on today's board matches "${state.q}".`
    : state.filter === "mine" ? "You haven't claimed anything yet. Choose Claim on a task to take it."
    : state.filter === "done" ? "Nothing is done yet today."
    : state.filter === "open" ? "Every task on today's board has been claimed." : "There is nothing on today's board.";
  const sn = ts.filter(isSnoozed).length, tog = $("#snoozed-toggle");
  tog.hidden = !sn;
  tog.textContent = state.showSnoozed ? "Hide snoozed tasks" : `Show ${sn} snoozed ${sn === 1 ? "task" : "tasks"}`;

  if (state.open) { const t = task(state.open); t ? fillSheet(t) : closeSheet(); }
}

let footN = 0;
// a job ref that opens the job's page (its job card)
function refLink(ref) {
  const a = el("a", "ref-link"); a.href = `#job=${encodeURIComponent(ref)}`; a.title = `Open the job page for ${ref}`;
  a.innerHTML = svg("ref"); a.append(ref); return a;
}

function build(t) {
  const id = t.id, T = () => task(id) || t;   // the live board is reloaded every 30 s, so always look the task up again
  const li = el("li", "card"); li.dataset.id = id;
  const open = el("button", "card-open"); open.type = "button"; open.setAttribute("aria-haspopup", "dialog");
  open.append(el("span", "card-top"), el("span", "card-title"));
  // the footer sits outside the button, so its job ref can be a link; clicking the rest of it still opens the task
  const foot = el("div", "card-foot"); foot.id = `card-foot-${++footN}`; open.setAttribute("aria-describedby", foot.id);
  const who = el("div", "card-who");
  const pin = el("button", "pin"); pin.type = "button"; pin.innerHTML = svg("star");
  li.append(open, foot, who, pin);
  open.onclick = () => openSheet(id);
  li.onclick = (e) => { if (!e.target.closest("a, button, .card-who")) openSheet(id); };
  pin.onclick = () => act(T(), T().pinned ? "unpin" : "pin");
  return li;
}

function update(t) {
  let li = els.get(t.id);
  if (!li) { li = build(t); els.set(t.id, li); }
  const mine = t.claimed_by === state.me;
  li.className = "card" + (t.pinned && !t.done ? " is-pinned" : "") + (t.done ? " is-done" : mine ? " is-mine" : "");

  const top = $(".card-top", li); top.replaceChildren();
  if (t.done) { const m = el("span", "done-mark"); m.innerHTML = svg("tick"); top.append(m); }
  top.append(el("span", `tag t-${t.kind}`, KIND[t.kind] || t.kind));
  if (t.person === "Admin" || t.person === "Surveyor") top.append(el("span", "tag t-role", t.person));
  if (t.fixed && !t.done) top.append(el("span", "tag t-fixed", "Fixed deadline"));
  if (t.kind === "priority" && onToday(t)) top.append(el("span", "rank", "Today's priority"));
  else if (t.rank != null && onToday(t)) top.append(el("span", "rank", `#${t.rank}`));
  else if (!onToday(t)) top.append(el("span", "rank", "not on today's board"));
  if (t.value?.amount) {
    const m = el("span", "money", money(t.value.amount));
    m.append(el("small", null, t.value.estimated ? "estimate" : t.kind === "bill" ? "to bill" : "fee"));
    m.title = t.value.basis ? `Where this figure comes from: ${t.value.basis}` : "";
    top.append(m);
  }
  $(".card-title", li).textContent = t.title;
  const foot = $(".card-foot", li); foot.replaceChildren(fact("client", t.client.name));
  if (t.done) foot.append(fact("tick", `Done by ${t.done.by === state.me ? "you" : t.done.by} at ${timeOf(t.done.at)}`));
  else {
    if (t.job_ref) foot.append(refLink(t.job_ref));
    const due = dueFact(t); if (due) foot.append(due); foot.append(fact("time", hours(t.effort_h)));
    const rep = reportFor(t), pr = rep && packProgress(rep);
    if (pr) foot.append(drafting(rep) ? fact("ok", "Drafting asked for", "pack-ready") : pr.ready ? fact("ok", "Ready to draft: press Draft report", "pack-ready") : fact("need", `Report pack: questions ${pr.qDone}/${pr.qAll}${pr.qAgent ? ` (${pr.qAgent} filled in by the agent, to tick)` : ""}, photos ${pr.pDone}/${pr.pAll}`, "pack-wait"));
  }

  const who = $(".card-who", li); who.replaceChildren();
  if (!t.done && t.claimed_by) who.append(avatar(t.claimed_by), mine ? "You" : t.claimed_by);
  else if (!t.done) {
    const c = el("button", "claim-quick", "Claim"); c.type = "button";
    c.setAttribute("aria-label", `Claim: ${t.title}`);
    c.onclick = () => act(task(t.id) || t, "claim");
    who.append(c);
  }
  const pin = $(".pin", li);
  pin.hidden = !!t.done;
  pin.innerHTML = svg(t.pinned ? "starFill" : "star");
  pin.setAttribute("aria-pressed", !!t.pinned);
  pin.setAttribute("aria-label", t.pinned ? `Unpin: ${t.title}` : `Pin to the top: ${t.title}`);
  pin.title = t.pinned ? "Unpin" : "Pin to the top";
  return li;
}

// ---------------- the sheet: one task, explained in full ----------------
const sheet = $("#sheet");
let closeTimer;
const hashId = () => { const m = location.hash.match(/^#task=(.+)$/); return m ? decodeURIComponent(m[1]) : null; };

function openSheet(id, push = true) {
  const t = task(id); if (!t) return;
  const was = state.open, switching = !!was && sheet.open && !sheet.classList.contains("closing");
  state.open = id;
  if (was !== id) {
    $("#s-done-form").hidden = true; $("#s-buttons").hidden = false; $("#s-snooze-menu").hidden = true; $("#s-note").value = ""; sheet.dataset.notes = "";
    $("#s-ctx-inline").open = false;   // narrower screens: the context file starts folded for each task
  }
  fillSheet(t);
  clearTimeout(closeTimer); sheet.classList.remove("closing");   // reopened (Back, then Forward) while it was still closing
  if (!sheet.open) sheet.showModal();
  $(".s-body", sheet).scrollTop = 0;
  const h = `#task=${encodeURIComponent(id)}`;
  // moving from one task to another inside the sheet replaces the address, so Back and Close still leave the sheet
  if (push && location.hash !== h) {
    if (switching) history.replaceState(history.state?.task ? { task: id } : null, "", h);
    else history.pushState({ task: id }, "", h);
  }
}

// ---------------- the job's context file beside the task ----------------
// Each job's card is read once per visit. Wide screens show it in a panel on the left of the sheet; narrower
// screens fold it into the sheet, under the task's header. One card, moved between the two places.
const ctxJobs = new Map();                      // job ref -> promise of the job's card
const ctxCard = el("div", "s-ctx-card");
const wide = matchMedia("(min-width: 1100px)");  // keep in step with board.css
let ctxKey = null, ctxRef = null;
function placeCtx() { (wide.matches ? $("#s-ctx-slot") : $("#s-ctx-inline-slot")).append(ctxCard); }
wide.addEventListener("change", placeCtx);
placeCtx();

function showCtx(t) {
  const ref = t.job_ref || null;
  sheet.classList.toggle("has-ctx", !!ref);
  $("#s-ctx").hidden = $("#s-ctx-inline").hidden = !ref;
  const key = ref && `${ref}|${t.id}`;
  if (key === ctxKey) return;   // already showing (the board is redrawn on every poll and change)
  ctxKey = key;
  if (!ref) { ctxRef = null; ctxCard.replaceChildren(); return; }
  for (const s of sheet.querySelectorAll(".s-ctx-ref")) s.textContent = ` · ${ref}`;
  if (ref !== ctxRef) { ctxRef = ref; ctxCard.replaceChildren(el("p", "s-ctx-msg", "Loading the context file…")); $("#s-ctx-slot").scrollTop = 0; }
  if (!ctxJobs.has(ref)) ctxJobs.set(ref, store.job(ref));
  ctxJobs.get(ref).then((r) => {
    if (ctxKey !== key) return;   // another task was opened while it loaded
    if (!r) return ctxCard.replaceChildren(el("p", "s-ctx-msg", `There is no context file for ${ref} yet.`));
    renderJob(ctxCard, withState(r, r._state), {
      compact: true,
      notes: r._notes || [],
      reports: reports().filter((x) => x.job_ref === ref),
      tasks: state.board.tasks.filter((x) => x.job_ref === ref && !x.done && x.id !== t.id),
    });
  }, (err) => {
    ctxJobs.delete(ref);
    if (ctxKey !== key) return;
    ctxKey = ctxRef = null;   // tried again the next time the sheet is drawn
    ctxCard.replaceChildren(el("p", "s-ctx-msg", `The context file could not be loaded. ${err.message}`));
  });
}

// ---------------- reports: one pack per report, what the drafter needs ----------------
const reports = () => (state.board?.reports || []).filter((r) => !r.pack_state?.dismissed);
function reportFor(t) { return reports().find((r) => r.task === t.id) || (t.kind === "draft" ? reports().find((r) => r.job_ref === t.job_ref) : null); }

// The pack saves as the team works (each tick, answer and photo). -> a promise of true once saved, false if not
const packTimers = new Map();   // one per report, so saving one never drops another's change
const packWaiting = new Map();  // report id -> the promises waiting on its next save
function savePack(r) {
  for (const t of state.board.tasks) if (reportFor(t) === r && els.has(t.id)) update(t);
  countViews();
  clearTimeout(packTimers.get(r.id));
  const done = new Promise((resolve) => { if (!packWaiting.has(r.id)) packWaiting.set(r.id, []); packWaiting.get(r.id).push(resolve); });
  packTimers.set(r.id, setTimeout(async () => {
    const waiting = packWaiting.get(r.id) || []; packWaiting.delete(r.id);
    let ok = true;
    try { await store.saveReport(r); } catch (err) { ok = false; toast(err.message); }
    for (const w of waiting) w(ok);
  }, 400));
  return done;
}

function renderReports() {
  const root = $("#reports-view"), r = reports().find((x) => x.id === state.report);
  root.replaceChildren();
  if (r) {
    const back = el("a", "back-link", "All reports"); back.href = "#reports";
    const head = el("header", "rep-head");
    head.append(back, el("p", "rep-ref", `${r.job_ref} · ${r.client}`), el("h2", null, r.report), el("p", "dim", r.job));
    const facts = el("p", "rep-facts");
    if (r.surveyor) facts.append(fact("client", `Surveyor: ${r.surveyor}`));
    if (r.due) facts.append(dueFact(r));
    if (r.visit?.date) facts.append(fact("due", `Visit ${shortDay(r.visit.date)}`));
    head.append(facts);
    const pk = el("section", "pack");
    root.append(head, pk);
    renderPack(r, pk, () => savePack(r), toast, state.me, { clientForm: (x, action) => store.clientForm(x, action),
      ...(store.uploadPhoto ? { uploadPhoto: (...a) => store.uploadPhoto(...a), photoUrl: (...a) => store.photoUrl(...a) } : {}) });
    return;
  }
  const list = el("ul", "rep-list");
  const rows = reports().map((x) => ({ x, pr: packProgress(x) })).sort((a, b) => (a.pr.ready - b.pr.ready) || String(a.x.due || "9").localeCompare(String(b.x.due || "9")));
  for (const { x, pr } of rows) {
    const li = el("li"), a = el("a", "rep-row" + (pr.ready ? " is-ready" : ""));
    a.href = `#report=${encodeURIComponent(x.id)}`;
    const main = el("span", "rep-main");
    main.append(el("strong", null, x.report), el("span", "dim", `${x.job_ref} · ${x.client}`));
    const prog = el("span", "rep-prog");
    prog.append(progressMeter("Questions", pr.qDone, pr.qAll, pr.qAgent, "span"), progressMeter("Photos", pr.pDone, pr.pAll, 0, "span"));
    const st = el("span", "rep-state", drafting(x) ? "Drafting asked for" : pr.ready ? "Ready to draft" : `${pr.qAll - pr.qDone + pr.pAll - pr.pDone} to go`);
    const due = x.due ? el("span", "dim small", `Due ${shortDay(x.due)}`) : el("span");
    a.append(main, prog, st, due); li.append(a); list.append(li);
  }
  root.append(list);
  const n = state.board?.reports_planning || 0;
  if (n > 0) root.append(el("p", "rep-planning", n === 1 ? "1 more report being prepared" : `${n} more reports being prepared`));
}

// ---------------- views: today's board, the full board, reports ----------------
const onToday = (t) => t.on_board !== false;
function countViews() {
  if (!state.board) return;
  $("#n-today").textContent = state.board.tasks.filter((t) => onToday(t) && !t.done).length;
  const js = jobsCache || (state.board.jobs || []).map((j) => withState(j));
  $("#n-jobs").textContent = js.filter((j) => j["Job status"] === "Active" && !completed(j)).length || "";
  $("#n-archive").textContent = js.filter(archived).length || "";
  $("#n-day").textContent = jobsCache ? dayFor(state.me, js, [...todos.shared, ...(todos.secret || [])], state.board.team, day0()).day.length || "" : "";
  $("#n-debtors").textContent = debtLines(jobsCache || state.board.jobs || []).length || "";
  $("#n-reports").textContent = reports().filter((r) => !drafting(r)).length || "";
  $("#n-leads").textContent = countLeads(state.leads || [], "to_reply") || "";
  showCurrentLink();
}
// On a phone the menu scrolls sideways: bring the current page's link into it when the page opens, or when the counts
// change the menu's width. Only the menu moves, and otherwise it stays where the person left it.
let navShown = "";
function showCurrentLink() {
  const nav = $(".side-nav"), link = $(`a[data-v="${state.view}"]`, nav), now = `${state.view}|${nav.scrollWidth}`;
  if (!link || now === navShown) return;
  navShown = now;
  const at = link.getBoundingClientRect(), box = nav.getBoundingClientRect();
  if (at.left < box.left || at.right > box.right) nav.scrollLeft += at.left - box.left - (box.width - at.width) / 2;
}
function route() {
  const h = decodeURIComponent(location.hash.slice(1));
  if (h.startsWith("task=")) return;   // a task sheet opens over whichever view is showing
  const m = h.match(/^report=(.+)$/), j = h.match(/^job=(.+)$/);
  state.view = m ? "reports" : j || h === "jobs" || h === "all" ? "jobs" : h === "reports" ? "reports" : h === "sign" ? "sign" : h === "debtors" ? "debtors" : h === "leads" ? "leads" : h === "archive" ? "archive" : h === "today" ? "today" : "day";
  state.report = m ? m[1] : null;
  state.job = j ? j[1] : null;
  if (state.view === "leads") closeReasons();   // here, not on a redraw, so saving a task leaves an open one alone
  if (state.board) { render(); scrollTo(0, 0); }
}
addEventListener("hashchange", route);

// BanksSign: every agreement, read fresh each time the page is opened; the menu shows how many wait for signatures
let signWaiting = "";
const showSignCount = (n) => { signWaiting = n || ""; $("#n-sign").textContent = signWaiting; showCurrentLink(); };
function drawSign() {
  signPage($("#sign-view"), agreements, { jobs: () => loadJobs(), onCount: showSignCount });
}

// Today's priority, from All jobs or a job's page: pin the job's card on today's board (or add one for today),
// then show today's board with that card open
function onBoard(ref) {   // the job's best card on today's board, or null
  return (state.board?.tasks || []).filter((t) => t.job_ref === ref && onToday(t) && !t.done && !isSnoozed(t))
    .sort((x, y) => (y.pinned ? 1 : 0) - (x.pinned ? 1 : 0) || (x.rank ?? 99) - (y.rank ?? 99))[0] || null;
}
async function makePriority(ref) {
  const { task_id } = await store.priority(ref);
  const r = (await loadJobs()).find((j) => j["Job ref"] === ref), c = workCtx();        // and at the top of My day, the same as Do today
  if (r && (whose(r, c.team) || (await c.change(ref, { action: "owner", name: c.me })))) await c.change(ref, { action: "today" });
  state.board = await store.load();
  els.clear(); $("#cards").replaceChildren(); $("#cards-done").replaceChildren();
  history.pushState(null, "", "#today"); route();
  openSheet(task_id);
}

// the jobs list is read once and kept for 10 minutes; a job's card is read each time it is opened
const demoNotes = {};
let jobsCache = null, jobsAt = 0;
async function loadJobs() {
  if (!jobsCache || Date.now() - jobsAt > 6e5) { const r = await store.jobs(); state.rawJobs = new Map(r.jobs.map((j) => [j["Job ref"], j])); jobsCache = r.jobs.map((j) => withState(j, r.states[j["Job ref"]], day0())); jobsAt = Date.now(); countViews(); }
  return jobsCache;
}

// ---------------- My day, the Archive, and changes to jobs and tasks (work.js) ----------------
const todos = { shared: [], secret: null };
async function loadTodos() { const r = await store.todos(); todos.shared = r.todos || []; todos.secret = r.mine_private; }
const FROM_DAY = "Done from My day", CLOSED = "Job completed";      // shared/board_list.py _PAGE_DONE
const people = () => state.board.people || state.board.team.map((p) => p.name);
function workCtx() {
  const redraw = () => { shownReports = null; render(); };
  // quiet: a form is open and shows the error itself
  const tried = async (fn, quiet) => { try { return await fn(); } catch (err) { redraw(); if (quiet) throw err; toast(err.message); return null; } };
  return {
    jobs: jobsCache || [], todos: todos.shared, secret: todos.secret, team: state.board.team, people: people(), me: state.me, today: day0(), toast, redraw,
    head: () => { $("#hello-sum").textContent = daySummary(workCtx()); }, brief: (id) => !!id && !!task(id),
    change: (ref, body, quiet) => tried(async () => {
      const st = await store.change(ref, body);
      jobsCache = (jobsCache || []).map((j) => (j["Job ref"] === ref ? withState(state.rawJobs.get(ref) || j, st, day0()) : j));
      // the same step on today's board is ticked off too, so it is not done twice
      const t = body.action === "step_done" && task(body.task);
      if (t && !t.done) await act(t, "done", { what: FROM_DAY });
      const back = body.action === "step_undo" && state.board.tasks.find((x) => x.job_ref === ref && x.done?.what === FROM_DAY);
      if (back) await act(back, "undone");
      // a completed job's cards leave today's board for everyone (its bill stays if there is one to raise); reopened, they come back
      if (body.action === "complete") for (const x of state.board.tasks.filter((x) => x.job_ref === ref && !x.done && !(x.kind === "bill" && body.invoiced === "no"))) await act(x, "done", { what: CLOSED });
      if (body.action === "reopen") for (const x of state.board.tasks.filter((x) => x.job_ref === ref && x.done?.what === CLOSED)) await act(x, "undone");
      ctxJobs.delete(ref); redraw();
      if (body.action !== "today") toast({ stage: "Stage saved", deadline: "Deadline saved", owner: body.name ? `Given to ${body.name}` : "Owner removed", hours: "Time saved", step_done: "Done. Moved to Waiting",
        complete: "Completed", reopen: "Reopened", help: "Flagged for help" }[body.action] || "Saved",
        body.action === "step_done" ? () => workCtx().change(ref, { action: "step_undo" }) : body.action === "complete" ? () => workCtx().change(ref, { action: "reopen" }) : null);
      return jobsCache;
    }, quiet),
    todo: (id, body, quiet) => tried(async () => {
      await store.todo(id, body); await loadTodos(); redraw();
      toast(body.action === "pass" ? `Passed to ${body.who}` : body.action === "done" ? "Task done" : "Saved", body.action === "done" ? () => workCtx().todo(id, { action: "undone" }) : null);
    }, quiet),
    add: async (body) => { const t = await store.addTodo(body); await loadTodos(); redraw(); toast(t.private ? "Added to your private list" : t.who === state.me ? "Task added" : `Task given to ${t.who}`); },
  };
}
// a card ticked (or unticked) on Today's board is the same step as on My day: the job moves to Waiting, or comes back
async function syncStep(t, done) {
  try {
    const r = (await loadJobs()).find((j) => j["Job ref"] === t.job_ref), last = r?._st?.step_done;
    if (!r || completed(r)) return;
    let body = null;
    if (done && r.Plan?.task === t.id && !parked(r, day0())) body = { action: "step_done", step: r.Plan.step || "", task: t.id, chase: lookAgain(r, day0()) };
    if (!done && last && last.task === t.id) body = { action: "step_undo" };
    if (!body) return;
    const st = await store.change(t.job_ref, body);
    jobsCache = jobsCache.map((j) => (j["Job ref"] === t.job_ref ? withState(state.rawJobs.get(t.job_ref) || j, st, day0()) : j));
    shownReports = null; render();
  } catch (err) { toast(`The card was saved, but My day was not. ${err.message}`); }
}
async function drawWork() {
  const view = state.view, root = $(view === "day" ? "#day-view" : "#archive-view");
  if (!jobsCache) root.replaceChildren(el("p", "jobs-count", "Loading…"));
  try { await Promise.all([loadJobs(), todosLoaded ||= loadTodos()]); }
  catch (err) { todosLoaded = null; root.replaceChildren(el("p", "jobs-count", err.message)); return; }
  if (state.view !== view) return;
  const c = workCtx(), y = scrollY;
  view === "day" ? renderDay(root, c) : renderArchive(root, c);
  if (view === "day") c.head();
  countViews(); scrollTo(0, y);
}
let todosLoaded = null;
$("#add-task").onclick = async () => {
  if (!state.board) return;
  try { await (todosLoaded ||= loadTodos()); } catch (err) { todosLoaded = null; return toast(err.message); }
  addTask(workCtx(), state.job ? { job: state.job } : {});
};
async function drawDebtors() {
  const root = $("#debtors-view");
  if (!jobsCache) root.replaceChildren(Object.assign(document.createElement("p"), { className: "jobs-count", textContent: "Loading…" }));
  let jobs;
  try { jobs = await loadJobs(); } catch (err) {
    root.replaceChildren(Object.assign(document.createElement("p"), { className: "jobs-count", textContent: err.message }));
    return;
  }
  if (state.view !== "debtors") return;     // moved on while it loaded
  renderDebtors(root, jobs, (ref) => (location.hash = `job=${encodeURIComponent(ref)}`));
}
// Leads: read on first load (for the menu count), when the page is opened and with each poll. A read that was
// overtaken by a button press is dropped, and nothing is redrawn while someone is filling in Add lead or a reason,
// except after a press was refused (`force`).
let leadsRead = null, leadsChanges = 0;
const leadsInUse = () => state.view === "leads" && leadsBusy();
function refreshLeads(force = false) {
  const held = () => !force && leadsInUse();
  if (held()) return Promise.resolve();
  return (leadsRead ||= (async () => {
    const before = leadsChanges;
    try {
      const got = await store.leads();
      if (before !== leadsChanges || held()) return;
      state.leads = got; state.leadsError = "";
    } catch (err) { state.leadsError = err.message; }   // the rest of the board carries on
    countViews();
    if (state.view === "leads" && !held()) drawLeads();
  })().finally(() => (leadsRead = null)));
}
function openLeads() { drawLeads(); refreshLeads(); }
function drawLeads() {
  const root = $("#leads-view");
  if (!state.leads) return root.replaceChildren(el("p", "jobs-count", state.leadsError || "Loading…"));
  const now = state.board.demo ? `${state.board.date}T12:00:00Z` : undefined;   // the demo keeps its own day
  renderLeads(root, state.leads, leadActions, now, !!state.leadsError);
}
// put one lead as saved into the list, or take it out once it is not a lead
function keepLead(lead) {
  state.leads = state.leads.filter((l) => l.id !== lead.id).concat(lead.group === "hidden" ? [] : [lead]);
  countViews();
}
async function saveLead(id, action, reason) {
  leadsChanges++;
  try {
    const lead = await store.leadAct(id, action, reason);
    keepLead(lead); drawLeads();
    return true;
  } catch (err) {
    toast(err.message);
    leadsChanges++;   // someone else may have changed it: read the list again, after any read already on its way
    await leadsRead; await refreshLeads(true);
    return false;
  } finally { leadsChanges++; }
}
async function pressLead(id, action, reason) {
  const name = state.leads.find((l) => l.id === id)?.name || "this lead";
  const was = state.leads.find((l) => l.id === id)?.state?.lost?.reason;
  if (!(await saveLead(id, action, reason))) return;
  const said = { lost: "Marked lost", not_lead: "Not a lead", restore: "Put back" }[action];
  const undo = action !== "restore" ? () => saveLead(id, "restore") : was ? () => saveLead(id, "lost", was) : null;
  toast(`${said}: ${name}`, undo);
}
const leadActions = {
  lost: (id, reason) => pressLead(id, "lost", reason),
  notLead: (id) => pressLead(id, "not_lead"),
  restore: (id) => pressLead(id, "restore"),
  async add(form) {   // an error goes to the form, which stays open
    leadsChanges++;
    const had = new Set(state.leads.map((l) => l.id));
    try {
      const lead = await store.addLead(form);
      keepLead(lead); drawLeads();
      toast(had.has(lead.id) ? `Already on the list: ${lead.name}. Added to their lead.` : `Lead added: ${lead.name}`);
      return lead;
    } finally { leadsChanges++; }
  },
};
async function drawJobs() {
  const root = $("#jobs-view"), want = `${state.job}`;
  const same = state.job && root.dataset.job === want;       // the same job drawn again after a change: keep the place and a half-typed note
  if (!jobsCache || (state.job && !same)) root.replaceChildren(Object.assign(document.createElement("p"), { className: "jobs-count", textContent: "Loading…" }));
  let jobs, r;
  try {
    jobs = await loadJobs();
    r = state.job ? await store.job(state.job) : null;
    if (r) { r = withState(r, r._state, day0()); await (todosLoaded ||= loadTodos()).catch(() => { todosLoaded = null; }); }
  } catch (err) {
    root.replaceChildren(Object.assign(document.createElement("p"), { className: "jobs-count", textContent: err.message }));
    return;
  }
  if (`${state.job}` !== want || state.view !== "jobs") return;     // moved on while it loaded
  const typed = same && $("#jc-note-new")?.value, y = scrollY;
  root.dataset.job = r ? want : "";
  if (!r) {
    renderJobs(root, jobs, (ref) => (location.hash = `job=${encodeURIComponent(ref)}`), undefined, { onBoard, priority: makePriority });
    if (state.job) root.prepend(Object.assign(document.createElement("p"), { className: "jobs-count", textContent: `There is no job ${state.job}.` }));
    return;
  }
  renderJob(root, r, {
    reports: reports().filter((x) => x.job_ref === r["Job ref"]),
    tasks: state.board.tasks.filter((t) => t.job_ref === r["Job ref"] && !t.done),
    notes: r._notes || [],
    addNote: (text) => store.addNote(r["Job ref"], text),
    onBoard: onBoard(r["Job ref"]), priority: completed(r) ? null : makePriority,
    agreements, manage: manageBox(r, workCtx()),
  });
  if (typed) $("#jc-note-new").value = typed;
  if (same) scrollTo(0, y);
}

function closeSheet(fromHistory = false) {
  if (!sheet.open || sheet.classList.contains("closing")) { state.open = null; return; }
  const id = state.open; state.open = null;
  $("#s-snooze-menu").hidden = true;
  const finish = () => { sheet.classList.remove("closing"); sheet.close(); els.get(id)?.querySelector(".card-open")?.focus({ preventScroll: true }); };
  if (reduced()) finish(); else { sheet.classList.add("closing"); closeTimer = setTimeout(finish, 180); }
  if (!fromHistory) {
    if (history.state?.task) history.back();
    else if (location.hash) history.replaceState(null, "", location.pathname + location.search);
  }
}

function fillSheet(t) {
  const mine = t.claimed_by === state.me;
  const tag = $("#s-tag"); tag.className = `tag t-${t.kind}`; tag.textContent = KIND[t.kind] || t.kind;
  const sref = $("#s-ref"); sref.replaceChildren();
  if (t.job_ref) { const a = el("a", null, t.job_ref); a.href = `#job=${encodeURIComponent(t.job_ref)}`; a.title = `Open the job page for ${t.job_ref}`; sref.append(a); }
  if (t.kind === "priority") sref.append(`${t.job_ref ? ", " : ""}today's priority`);
  else if (t.rank != null) sref.append(`${t.job_ref ? ", " : ""}number ${t.rank} on today's board`);
  showCtx(t);
  $("#s-title").textContent = typeof t.detail === "string" && t.detail.trim() ? t.detail : t.title;   // the full line when the card title was cut short
  const f = $("#s-facts"); f.replaceChildren(fact("client", t.client.name));
  if (t.value?.amount) {
    const v = fact("coin", `${money(t.value.amount)} ${t.kind === "bill" ? "to bill" : "of fees on this job"}${t.value.estimated ? " (estimate)" : ""}`);
    if (t.value.basis) v.title = `Where this figure comes from: ${t.value.basis}`;
    f.append(v);
  }
  const due = dueFact(t); if (due) f.append(due);
  f.append(fact("time", hours(t.effort_h)));

  terms = (t.words || []).slice().sort((a, b) => b.term.length - a.term.length);
  rich($("#s-why"), t.why);
  const about = [].concat(t.about_task || []);
  $("#s-about-wrap").hidden = !about.length;
  $("#s-about").replaceChildren(...about.map((p) => rich(el("p"), p)));
  const need = t.you_need || [];
  $("#s-need-wrap").hidden = !need.length;
  $("#s-need").replaceChildren(...need.map((n) => { const li = el("li"); li.innerHTML = svg("need"); li.append(rich(el("span"), n)); return li; }));
  // a report task points to its pack on the Reports page
  const sr = $("#s-report"), rep = reportFor(t);
  sr.hidden = !rep; sr.replaceChildren();
  if (rep) {
    const pr = packProgress(rep);
    sr.append(el("h3", null, "Report pack"),
      el("p", null, drafting(rep) ? "Drafting has been asked for. The draft goes in the job folder." : pr.ready ? "Everything the drafter needs is in. Open the pack and press Draft report."
        : `Before the ${rep.report} can be drafted, the pack needs ${pr.qAll - pr.qDone} more answers and ${pr.pAll - pr.pDone} more photos.`));
    const go = el("a", "btn btn-primary", "Open the report pack"); go.href = `#report=${encodeURIComponent(rep.id)}`;
    go.onclick = (e) => { e.preventDefault(); closeSheet(); setTimeout(() => (location.hash = `report=${encodeURIComponent(rep.id)}`), 200); };
    sr.append(go);
  }
  $("#s-steps").replaceChildren(...t.steps.map(stepItem));
  rich($("#s-goal"), t.done_looks_like);

  // notes: a new one rises in, the rest stay still
  const had = sheet.dataset.notes === "" ? t.notes.length : +sheet.dataset.notes;
  $("#s-notes").replaceChildren(...t.notes.map((n, i) => {
    const x = el("li", i >= had ? "new" : null);
    const head = el("span", "who", n.by === state.me ? "You" : n.by);
    const tm = el("time", null, timeOf(n.at)); tm.dateTime = n.at; head.append(tm);
    x.append(avatar(n.by), head, el("span", null, n.text));
    return x;
  }));
  sheet.dataset.notes = t.notes.length;

  $("#s-client").textContent = t.client.name;
  $("#s-client-about").textContent = [t.client.about, t.client.since ? `A client since ${t.client.since}.` : ""].filter(Boolean).join(" ");
  const jobs = t.client.other_jobs || [];
  $("#s-jobs").replaceChildren(...jobs.map((j) => el("li", null, j)));
  $("#s-jobs").hidden = !jobs.length;
  rich($("#s-job"), t.job);
  $("#s-words-panel").hidden = !t.words?.length;
  $("#s-words").replaceChildren(...(t.words || []).flatMap((w) => [el("dt", null, w.term), el("dd", null, w.meaning)]));
  $("#s-links").replaceChildren(...(t.links || []).map((l) => {
    const href = safeHref(l.href), a = el(href ? "a" : "span");
    if (href) { a.href = href; a.target = "_blank"; a.rel = "noopener"; }
    a.innerHTML = svg(l.kind === "card" ? "card" : l.kind === "mail" ? "mail" : "folder"); a.append(l.label); return a;
  }));
  const mail = $("#s-mail"); mail.replaceChildren(); mail.hidden = !t.email;
  if (t.email) {
    const head = el("p"); head.append(el("strong", null, `Latest email from ${t.email.from}`), ` on ${shortDay(t.email.date)}.`);
    mail.append(head, el("p", null, t.email.summary));
    const href = safeHref(t.email.href);
    if (t.email.owner === state.me && href) { const a = el("a", null, "Open the email"); a.href = href; a.target = "_blank"; a.rel = "noopener"; mail.append(a); }
    else mail.append(el("p", null, `It is in ${t.email.owner}'s mailbox, so only ${t.email.owner} can open it.`));
  }
  const ask = t.ask || "Surveyor";
  $("#s-ask").textContent = ask === state.me ? "This is one of your jobs. If something is unclear, add a note so the team can help."
    : `Ask ${ask === "Surveyor" ? "the surveyor" : ask}. Add a note here too, so the team can see the question and the answer.`;

  // the action bar
  const dl = $("#s-done-line"); dl.hidden = !t.done;
  if (t.done) dl.textContent = `Done by ${t.done.by === state.me ? "you" : t.done.by} at ${timeOf(t.done.at)}: ${t.done.what}`;
  const claim = $("#s-claim");
  claim.hidden = !!t.done;
  claim.textContent = mine ? "Unclaim" : t.claimed_by ? `Take over from ${t.claimed_by}` : "Claim this task";
  claim.classList.toggle("is-mine", mine);
  $("#s-done").textContent = t.done ? "Not done after all" : "Mark done";
  $("#s-done").classList.toggle("btn-go", !t.done && mine);
  $(".menu-wrap", sheet).hidden = !!t.done;
  const pin = $("#s-pin"); pin.hidden = !!t.done;
  pin.setAttribute("aria-pressed", !!t.pinned);
  pin.textContent = t.pinned ? "Pinned to the top" : "Pin to the top";
}

// A step is either plain text, or {do, why, clicks: [...], check}: what to do, why it matters,
// every click in order, and how you can tell it worked.
function stepItem(s) {
  const li = el("li");
  if (typeof s === "string") return rich(li, s);
  li.append(rich(el("p", "step-do"), s.do));
  if (s.why) { const p = el("p", "step-why"); p.innerHTML = svg("why"); p.append(rich(el("span"), s.why)); li.append(p); }
  if (s.clicks?.length) li.append(el("ol", "clicks")), li.lastChild.replaceChildren(...s.clicks.map((c) => rich(el("li"), c)));
  if (s.check) { const p = el("p", "step-ok"); p.innerHTML = svg("ok"); p.append(rich(el("span"), s.check)); li.append(p); }
  return li;
}
for (const s of document.querySelectorAll("[data-icon]")) s.outerHTML = icon(s.dataset.icon);

const cur = () => task(state.open);
$("#s-close").onclick = () => closeSheet();
sheet.addEventListener("cancel", (e) => { e.preventDefault(); if (!$("#s-snooze-menu").hidden) { $("#s-snooze-menu").hidden = true; $("#s-snooze").setAttribute("aria-expanded", false); return; } closeSheet(); });
sheet.addEventListener("click", (e) => {
  if (e.target === sheet) return closeSheet();   // the dimmed backdrop
  if (!e.target.closest(".menu-wrap")) { $("#s-snooze-menu").hidden = true; $("#s-snooze").setAttribute("aria-expanded", false); }
});
// links inside the sheet and its context file: another task opens in the sheet; any other page closes it first
sheet.addEventListener("click", (e) => {
  const a = e.target.closest('a[href^="#"]');
  if (!a || e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  const h = a.getAttribute("href"), m = h.match(/^#task=(.+)$/);
  if (m) { const id = decodeURIComponent(m[1]); if (task(id)) { openSheet(id); $("#s-close").focus({ preventScroll: true }); } return; }
  closeSheet(); setTimeout(() => (location.hash = h.slice(1)), 200);
});
$("#s-claim").onclick = () => { const t = cur(); act(t, t.claimed_by === state.me ? "unclaim" : "claim"); };
const showDoneForm = (on) => { $("#s-done-form").hidden = !on; $("#s-buttons").hidden = on; };
$("#s-done").onclick = () => { const t = cur(); if (t.done) return act(t, "undone").then((ok) => ok && syncStep(t, false)); showDoneForm(true); $("#s-done-what").focus(); };
$("#s-done-cancel").onclick = () => { showDoneForm(false); $("#s-done").focus(); };
$("#s-done-form").onsubmit = (e) => {
  e.preventDefault(); const what = $("#s-done-what").value.trim(); if (!what) return;
  $("#s-done-what").value = ""; showDoneForm(false); const t = cur(); act(t, "done", { what }).then((ok) => ok && syncStep(t, true));
};
$("#s-snooze").onclick = () => { const m = $("#s-snooze-menu"); m.hidden = !m.hidden; $("#s-snooze").setAttribute("aria-expanded", !m.hidden); if (!m.hidden) m.querySelector("button").focus(); };
for (const b of $("#s-snooze-menu").querySelectorAll("button")) b.onclick = () => {
  $("#s-snooze-menu").hidden = true;
  act(cur(), "snooze", { until: b.dataset.d === "mon" ? nextMonday(day0()) : addDays(day0(), 1) });
};
$("#s-snooze-date").onchange = (e) => { if (e.target.value) { $("#s-snooze-menu").hidden = true; act(cur(), "snooze", { until: e.target.value }); e.target.value = ""; } };
$("#s-pin").onclick = () => { const t = cur(); act(t, t.pinned ? "unpin" : "pin"); };
$("#s-note-form").onsubmit = (e) => { e.preventDefault(); const text = $("#s-note").value.trim(); if (!text) return; $("#s-note").value = ""; act(cur(), "note", { text }); };
$("#s-note").onkeydown = (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) $("#s-note-form").requestSubmit(); };
addEventListener("popstate", () => { const id = hashId(); id ? openSheet(id, false) : closeSheet(true); });

// ---------------- actions ----------------
const WORDS = { claim: "Claimed", unclaim: "Unclaimed", done: "Marked done", undone: "Marked not done", snooze: "Snoozed", pin: "Pinned to the top", unpin: "Unpinned", note: "Note added" };

const UNDOABLE = ["claimed_by", "pinned", "snoozed_until", "done"];   // notes are never undone

async function act(t, action, extra = {}) {
  if (!t) return;
  const prev = structuredClone({ claimed_by: t.claimed_by, notes: t.notes, pinned: t.pinned, snoozed_until: t.snoozed_until, done: t.done });
  const now = new Date().toISOString();
  if (action === "claim") t.claimed_by = state.me;
  if (action === "unclaim") t.claimed_by = null;
  if (action === "pin") t.pinned = true;
  if (action === "unpin") t.pinned = false;
  if (action === "note") t.notes = [...t.notes, { by: state.me, at: now, text: extra.text }];
  if (action === "done") { t.done = { by: state.me, at: now, what: extra.what }; t.claimed_by ||= state.me; }
  if (action === "undone") t.done = null;
  if (action === "snooze") t.snoozed_until = extra.until;
  if ((action === "done" || action === "snooze") && state.open === t.id) closeSheet();
  const changed = UNDOABLE.filter((k) => JSON.stringify(prev[k] ?? null) !== JSON.stringify(t[k] ?? null));
  render();
  let saved;
  try { saved = await store.act(t, action, { ...extra, by: state.me }); }
  catch (err) { Object.assign(t, prev); render(); toast(err.message); return false; }
  for (const k of changed) if (saved && k in saved) t[k] = saved[k];   // live: what the Worker saved, its times too
  // Undo puts back only what this action changed, and only if nobody has changed those fields since.
  const back = Object.fromEntries(changed.map((k) => [k, prev[k] ?? null]));
  const expect = structuredClone(Object.fromEntries(changed.map((k) => [k, t[k] ?? null])));
  const label = action === "snooze" ? `Snoozed until ${shortDay(extra.until)}` : WORDS[action];
  toast(`${label}: ${t.title}`, action === "note" || !changed.length ? null : async () => {
    Object.assign(t, back); render();
    try { await store.act(t, "restore", { ...back, expect }); if (action === "done") await syncStep(t, false); }
    catch (err) { Object.assign(t, expect); render(); toast(err.message); }
  });
  return true;
}

let toastTimer;
function toast(text, undo) {
  const t = $("#toast"); $("#toast-text").textContent = text;
  state.undo = undo || null; $("#toast-undo").hidden = !undo;
  t.hidden = false; t.style.animation = "none"; t.offsetHeight; t.style.animation = "";
  clearTimeout(toastTimer); toastTimer = setTimeout(() => (t.hidden = true), 5000);
}

// ---------------- wiring ----------------
async function load() {
  try { state.board = await store.load(); }
  catch (err) {
    $("#empty").hidden = false; $("#empty").textContent = err.message;   // on Today's board, so hidden on Leads:
    if (state.board && state.view === "leads") refreshLeads();           // the leads read says if that list is out of date
    return;
  }
  state.me ||= state.board.me;
  $("#demo").hidden = !state.board.demo;
  const me = $("#me");
  if (!me.options.length) {
    me.append(...state.board.team.map((p) => new Option(p.name, p.name)));
    me.disabled = !state.board.demo;   // live: who you are comes from your Microsoft sign-in
  }
  me.value = state.me;
  if (API && state.view === "day" && jobsCache && !asking() && !$("#day-view").contains(document.activeElement?.closest?.("select"))) {
    loadTodos().then(() => { if (state.view === "day" && !asking()) { shownReports = null; render(); } }).catch(() => {});   // a task someone just gave you
  }
  render();
  refreshLeads();   // not waited for: the board never waits on the leads
  waitingCount(agreements).then(showSignCount).catch(() => {});   // e-signing may not be set up yet: no count then
  if (!autoSaved) { autoSaved = true; setTimeout(saveSigned, 0); }
}
// once per page load, after the board shows: signed agreements to their job folders (never blocks, never asks)
let autoSaved = false;
function saveSigned() {
  autoSaveSigned(agreements).then((changed) => {
    if (!changed.length) return;
    waitingCount(agreements).then(showSignCount).catch(() => {});
    if (state.view === "sign" && $("#ag-form-sign")?.hidden !== false) drawSign();   // never while someone is filling in the form
  }).catch(() => {});
}

$("#me").onchange = (e) => {
  state.me = e.target.value; localStorage.setItem("banks-board-me", state.me);
  todosLoaded = null; shownReports = null;
  els.clear(); $("#cards").replaceChildren(); $("#cards-done").replaceChildren(); render();
};
$("#tabs").onclick = (e) => {
  const b = e.target.closest("button"); if (!b) return;
  state.filter = b.dataset.f;
  for (const x of $("#tabs").children) x.setAttribute("aria-selected", x === b);
  render();
};
$("#q").oninput = (e) => { state.q = e.target.value.trim(); render(); };
$("#snoozed-toggle").onclick = () => { state.showSnoozed = !state.showSnoozed; render(); };
$("#toast-undo").onclick = () => { $("#toast").hidden = true; state.undo?.(); };
document.addEventListener("keydown", (e) => {
  if (sheet.open || asking()) return;
  if (e.target.matches("input, textarea, select")) { if (e.key === "Escape") e.target.blur(); return; }
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  const opens = [...document.querySelectorAll(".card-open")], i = opens.indexOf(document.activeElement);
  if (e.key === "j") { e.preventDefault(); opens[Math.min(i + 1, opens.length - 1)]?.focus(); }
  if (e.key === "k") { e.preventDefault(); opens[Math.max(i - 1, 0)]?.focus(); }
  if (e.key === "/") { e.preventDefault(); $("#q").focus(); }
});
if (API) setInterval(() => { if (!document.hidden) load(); }, POLL_MS);
route();
load().then(() => { const id = hashId(); if (id) openSheet(id, false); });

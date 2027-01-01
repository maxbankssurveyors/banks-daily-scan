// Banks job board: the page itself. My day (work.js) is one list to claim from and tick off; each task opens in a sheet that
// explains it for someone new.
// Two modes:
//   demo (default): reads demo-board.json, keeps claims, notes, tasks and ticks in this browser only.
//   live: <meta name="board-api"> (or ?api=/api, on this computer only). GET {api}/board, POST {api}/tasks/{id}
//         {action, ...}. The desk Worker (desk/worker) answers both from the SharePoint "Job board" List.

import { icon } from "./icons.js";
import { renderPack, packProgress, drafting, progressMeter } from "./pack.js";
import { speechBusy, SIGNED_OUT } from "./speech.js";
import { renderJobs, renderJob } from "./jobs.js";
import { renderDebtors, debtLines } from "./debtors.js";
import { renderLeads, leadsBusy, closeReasons, countLeads } from "./leads.js";
import { withState, inArchive, completed, claimer, parked, lookAgain, looseCards, jobItem, cardItem } from "./day.js";
import { renderDay, daySummary, myDay, holder, claimItem, unclaimItem, keepFocus, renderArchive, manageBox } from "./work.js";
import { changeJob, newTodos, changeTodo } from "./job-state.js";
import { asking } from "./ask.js";
import { agreementStore, signPage, waitingCount, autoSaveSigned } from "./agreements.js";

const $ = (s, el = document) => el.querySelector(s);
// The Worker sets the meta tag when it serves the page, and then ?api= is ignored. Otherwise ?api= is only for
// trying the page against a Worker on this computer.
const LOCAL = ["localhost", "127.0.0.1", "[::1]", ""].includes(location.hostname);
const API = $('meta[name="board-api"]')?.content || (LOCAL && new URLSearchParams(location.search).get("api")) || "";
const POLL_MS = 30_000;
const KIND = { priority: "Priority", reply: "Reply", chase: "Chase", bill: "Bill", check: "Check", review: "Check a draft", draft: "Write", setup: "Set up", admin: "Admin" };

const state = { board: null, me: "", open: null, undo: null, view: "day", report: null, leads: null, leadsError: "" };

// ---------------- data ----------------
const store = API ? liveStore() : demoStore();
// e-signing on each job's page and Banks-E-Sign (agreements.js); the job lookup fills in the client on the send form
const agreements = agreementStore(API, () => state.me, { job: (ref) => store.job(ref), jobs: () => loadJobs() });

const demoCtx = () => ({ me: state.me, now: `${state.board.date}T${new Date().toISOString().slice(11)}`, names: state.board.team.map((p) => p.name), director: state.board.director });
function demoKept(what, put, none = {}) {      // the demo keeps changes in this browser only
  const k = `banks-board-demo-${state.board.date}-${what}`;
  if (put) localStorage.setItem(k, JSON.stringify(put));
  return JSON.parse(localStorage.getItem(k) || JSON.stringify(none));
}
function demoStore() {
  // on this computer only, to try Speak in the demo. ?speech=demo: a real recording, made-up words back.
  // ?speech=live: the real words, from a speech service run beside the page at /api/speech
  const how = LOCAL && new URLSearchParams(location.search).get("speech");
  const pretend = ["demo", "live"].includes(how) && {
    async speechOn() { return true; },
    async speech(wav) {
      if (how === "live") {
        const r = await fetch("/api/speech", { method: "POST", headers: { "Content-Type": "audio/wav" }, body: wav }), b = await r.json().catch(() => null);
        if (typeof b?.text !== "string") throw new Error(b?.error || "That could not be typed up.");
        return b.text;
      }
      await new Promise((done) => setTimeout(done, 1500)); return "Barn in good order, roof replaced in 2019.";
    },
  };
  const key = (b) => `banks-board-demo-${b.date}`;
  // demo leads: the made-up ones plus those added here and what was pressed, all kept in this browser
  const heldLeads = () => JSON.parse(localStorage.getItem(`${key(state.board)}-leads`) || "null") || structuredClone(state.board.leads || []);
  const keepLeads = (all) => localStorage.setItem(`${key(state.board)}-leads`, JSON.stringify(all));
  const shownLead = (l) => ({ ...l, state: l.state || {},
    group: l.state?.lost ? "lost" : l.state?.not_lead ? "hidden" : !l.needs_reply ? "alerts" : l.auto?.status || "to_reply" });
  // the demo's job states: the made-up ones, with what was changed here laid over them
  const heldStates = (b) => ({ ...b.states, ...JSON.parse(localStorage.getItem(`${key(b)}-states`) || "{}") });
  return {
    ...pretend,
    async load() {
      const b = await (await fetch("demo-board.json", { cache: "no-store" })).json();
      const saved = JSON.parse(localStorage.getItem(key(b)) || "{}");
      for (const t of b.tasks) Object.assign(t, saved[t.id] || {});
      const packs = JSON.parse(localStorage.getItem(`${key(b)}-reports`) || "{}");
      for (const r of b.reports || []) if (packs[r.id]) r.pack_state = packs[r.id];
      const forms = JSON.parse(localStorage.getItem(`${key(b)}-forms`) || "{}");
      for (const r of b.reports || []) if (forms[r.id]) r.client_form = forms[r.id];
      b.reports_planning ||= 0;   // packs still being prepared, not on the page yet
      b.me = localStorage.getItem("banks-board-me") || b.team[0]?.name || "";
      // as the Worker does: a Director only job is left out for anyone who is not a director
      b.director = (b.directors || []).includes(b.me);
      const states = heldStates(b), hidden = new Set(b.director ? [] : Object.keys(states).filter((ref) => states[ref].director));
      b.tasks = b.tasks.filter((t) => !hidden.has(t.job_ref));
      b.reports = (b.reports || []).filter((r) => !hidden.has(r.job_ref));
      b.jobs = (b.jobs || []).filter((r) => !hidden.has(r["Job ref"]));
      b.hidden = [...hidden];
      return b;
    },
    async jobs() { return { jobs: state.board.jobs || [], states: heldStates(state.board) }; },
    async change(ref, body) {
      const all = demoKept("states"), row = (state.board.jobs || []).find((x) => x["Job ref"] === ref);
      all[ref] = changeJob(heldStates(state.board)[ref] || {}, body, { ...demoCtx(), row, card: task(row?.Plan?.task)?.claimed_by || "" });
      demoKept("states", all); return all[ref];
    },
    async todos() { const all = demoKept("todos", null, []).filter((t) => !t.done && (!state.board.hidden.includes(t.job) || t.who === state.me || t.by === state.me)); return { todos: all.filter((t) => !t.private), mine_private: all.filter((t) => t.private && t.by === state.me) }; },
    async addTodo(body) {
      const ts = newTodos(body, demoCtx()).map((t) => ({ ...t, id: crypto.randomUUID(), private: body.private === true }));
      demoKept("todos", [...demoKept("todos", null, []), ...ts]); return ts;
    },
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
      return j ? { ...j, _notes: demoNotes[ref] || [], _state: heldStates(state.board)[ref] || {} } : null;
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
    async act(t) {
      const all = JSON.parse(localStorage.getItem(key(state.board)) || "{}");
      all[t.id] = { claimed_by: t.claimed_by, notes: t.notes, snoozed_until: t.snoozed_until, done: t.done };
      localStorage.setItem(key(state.board), JSON.stringify(all));
    },
  };
}

function liveStore() {
  // signed out (the 12-hour sign-in ran out): go through Microsoft sign-in and come back here
  const signIn = (r) => {
    if (r.status !== 401) return;
    if (speechBusy("")) throw new Error(SIGNED_OUT);   // leaving the page now would lose what was said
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
    if (!r.ok || !out) throw Object.assign(new Error(out?.error || `That was not saved (${r.status}). Try again.`), { status: r.status });
    return out;
  };
  let speechIs;   // asked once: whether the Worker has the speech service set up
  return {
    async speechOn() {
      // only a real answer is remembered: after a failure it is asked again
      return (speechIs ||= fetch(`${API}/speech`, { credentials: "include", cache: "no-store" })
        .then(async (r) => { const b = await r.json(); if (!r.ok || typeof b.on !== "boolean") throw new Error(); return b.on; })
        .catch(() => { speechIs = null; return false; }));
    },
    async speech(wav) {   // one clip -> the words ("" when nothing was heard); the sound is not kept anywhere
      const r = await fetch(`${API}/speech`, { method: "POST", credentials: "include", headers: { "Content-Type": "audio/wav" }, body: wav,
        signal: AbortSignal.timeout?.(60_000) }).catch(() => { throw new Error("The connection was lost. Check it, then press Try again."); });
      if (r.status === 401) throw new Error(SIGNED_OUT);   // the clip is kept for Try again
      const body = await r.json().catch(() => null);
      if (!r.ok || typeof body?.text !== "string") throw new Error(body?.error || `That could not be typed up (${r.status}).`);
      return body.text;
    },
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
      if (!r.ok) throw Object.assign(new Error(body?.error || `That change was not saved (${r.status}). Try again.`), { status: r.status });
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
    async addTodo(body) { const r = await send("/todos", body); return r.todos || [r.todo]; },
    async todo(id, body) { return (await send(`/todos/${encodeURIComponent(id)}`, body)).todo; },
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
function lastWorkday(s) { const x = d(s); while (!(x.getDay() % 6)) x.setDate(x.getDate() - 1); return x.toISOString().slice(0, 10); }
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

// ---------------- drawing the page ----------------
let shownReports = null;
function render() {
  countViews();
  for (const a of document.querySelectorAll(".side-nav a")) {
    if (a.dataset.v === state.view) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  const onReports = state.view === "reports", onJobs = state.view === "jobs", onSign = state.view === "sign", onDebtors = state.view === "debtors", onLeads = state.view === "leads";
  const onDay = state.view === "day", onArchive = state.view === "archive";
  $("#day-view").hidden = !onDay; $("#archive-view").hidden = !onArchive; $("#reports-view").hidden = !onReports; $("#jobs-view").hidden = !onJobs;
  $("#sign-view").hidden = !onSign; $("#debtors-view").hidden = !onDebtors; $("#leads-view").hidden = !onLeads;
  $("#hello-date").textContent = dayName(state.board.date);
  $("#hello").textContent = onDay ? `${greeting()}, ${state.me}.` : onArchive ? "Archive" : onReports ? "Reports" : onSign ? "Banks-E-Sign" : onDebtors ? "Debtors list" : onLeads ? "Leads" : "All jobs";
  $("#hello-sum").textContent = onDay ? (jobsCache ? daySummary(workCtx()) : "Loading your day…")
      : onArchive ? "Finished jobs. Nothing is deleted: open one to see it as it was."
      : onReports
      ? "Answer the questions and add the photos for each report. Once everything is in, press Draft report."
      : onDebtors ? "Every invoice still to be paid, as Xero shows it. Open one to see its job card."
      : onLeads ? "Everyone who has shown an interest, the longest waiting first. Open one to see how to reach them."
      : onSign ? "Send any agreement to be signed online. Each person signs in turn: Banks-E-Sign emails them their link from your Outlook when it's their turn."
      : "Every job on the master. Search for anything, then open a job to see its job card.";
  const last = lastWorkday(today()), stale = onDay && !state.board.demo && state.board.date < last;
  $("#stale").hidden = !stale;
  if (stale) $("#stale").textContent = `The list was not refreshed this morning. It is from ${dayName(state.board.date)}. What you change still saves.`;
  $("#me-avatar").textContent = initials(state.me || "?");
  const k = `${state.view}|${state.report}|${state.job}`;
  if (shownReports !== k) { shownReports = k; onReports ? renderReports() : onSign ? drawSign() : onDebtors ? drawDebtors() : onLeads ? openLeads() : onDay || onArchive ? drawWork() : drawJobs(); }
  if (state.open) { const t = task(state.open); t ? fillSheet(t) : closeSheet(); }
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
      ...(store.uploadPhoto ? { uploadPhoto: (...a) => store.uploadPhoto(...a), photoUrl: (...a) => store.photoUrl(...a) } : {}),
      ...(store.speech ? { speech: (wav) => store.speech(wav), speechOn: () => store.speechOn() } : {}) });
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

// ---------------- views ----------------
const onToday = (t) => t.on_board !== false;
function countViews() {
  if (!state.board) return;
  const js = jobsCache || (state.board.jobs || []).map((j) => withState(j));
  $("#n-jobs").textContent = js.filter((j) => j["Job status"] === "Active" && !completed(j)).length || "";
  $("#n-archive").textContent = js.filter(inArchive).length || "";
  $("#n-day").textContent = jobsCache ? myDay(workCtx()).day.length || "" : "";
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
  state.view = m ? "reports" : j || h === "jobs" || h === "all" ? "jobs" : h === "reports" ? "reports" : h === "sign" ? "sign" : h === "debtors" ? "debtors" : h === "leads" ? "leads" : h === "archive" ? "archive" : "day";
  state.report = m ? m[1] : null;
  state.job = j ? j[1] : null;
  if (state.view === "leads") closeReasons();   // here, not on a redraw, so saving a task leaves an open one alone
  if (state.board) { render(); scrollTo(0, 0); }
}
addEventListener("hashchange", route);

// Banks-E-Sign: every agreement, read fresh each time the page is opened; the menu shows how many wait for signatures
let signWaiting = "";
const showSignCount = (n) => { signWaiting = n || ""; $("#n-sign").textContent = signWaiting; showCurrentLink(); };
function drawSign() {
  signPage($("#sign-view"), agreements, { jobs: () => loadJobs(), onCount: showSignCount });
}

// Claim, on All jobs and a job's page: the job's next step goes in the day of whoever presses it, and the page stays put
function claiming() {
  const c = workCtx(), mine = new Set(myDay(c).day.map((t) => t.id)), find = (ref) => c.jobs.find((j) => j["Job ref"] === ref);
  // a job with no step of its own: its first open card is the work to claim
  const itemFor = (r) => { const card = !r.Plan?.step && !claimer(r) && c.cards.find((t) => t.job_ref === r["Job ref"]); return card ? cardItem(card) : jobItem(r, c.today); };
  return { note: (ref) => { const r = find(ref) || {}, off = parked(r, c.today); return mine.has(ref) || mine.has(itemFor(r).id) ? "In my day" : !off && !completed(r) && task(r.Plan?.task)?.done ? "Done today" : off ? `Back on ${shortDay(off.chase)}` : ""; },
    claim: (ref) => { const t = itemFor(find(ref)); return claimItem(t, c, (t.job ? claimer(t.job) : t.card.claimed_by) || holder(t.id, c)); } };
}

// the jobs list is kept for 10 minutes, and read again with every refresh of My day, where a claim someone else makes must show;
// a job's card is read each time it is opened
const demoNotes = {};
let jobsCache = null, jobsAt = 0, changes = 0;
async function loadJobs(fresh = false) {
  if (!fresh && jobsCache && Date.now() - jobsAt <= 6e5) return jobsCache;
  const n = changes, r = await store.jobs();
  if (jobsCache && n !== changes) return jobsCache;      // something was saved while this was being read: it may be out of date
  state.rawJobs = new Map(r.jobs.map((j) => [j["Job ref"], j])); jobsCache = r.jobs.map((j) => withState(j, r.states[j["Job ref"]], day0())); jobsAt = Date.now(); countViews();
  return jobsCache;
}
async function saveState(ref, body) {
  changes++;
  try {
    const st = await store.change(ref, body);
    jobsCache = (jobsCache || []).map((j) => (j["Job ref"] === ref ? withState(state.rawJobs.get(ref) || j, st, day0()) : j));
  } finally { changes++; }
}
// the jobs, each with who claimed its step's card on the board (a claim on the job itself beats it: day.js claimer)
function jobsNow() {
  const by = new Map(state.board.tasks.map((t) => [t.id, t.claimed_by]));
  for (const r of jobsCache || []) r._card_claim = by.get(r.Plan?.task) || "";
  return jobsCache || [];
}
// the job whose next step a card is, or null: that card is claimed on the job
const stepJob = (t) => jobsNow().find((r) => r.Plan?.task === t.id && !completed(r)) || null;
const itemOf = (t) => { const r = stepJob(t); return r ? jobItem(r, day0()) : cardItem(t); };

// ---------------- My day, the Archive, and changes to jobs and tasks (work.js) ----------------
const todos = { shared: [], secret: null };
async function loadTodos() { const r = await store.todos(); todos.shared = r.todos || []; todos.secret = r.mine_private; }
// cards and steps finished today, newest first; a card and its step are one line
function doneToday(jobs) {
  const now = day0(), is = (at) => state.board.demo || String(at || "").slice(0, 10) === now, out = [];
  const ticked = jobs.filter((r) => parked(r, now) && r._st.step_done.at?.slice(0, 10) === now), step = (r) => r._st.step_done;
  for (const t of state.board.tasks.filter((t) => t.done && is(t.done.at))) {
    const r = ticked.find((r) => step(r).task === t.id);
    out.push({ id: t.id, title: t.title, brief: t.id, ref: t.job_ref, client: t.client?.name, by: t.done.by, at: t.done.at, job: r?.["Job ref"],
      undo: t.done.what === CLOSED ? null : () => act(task(t.id), "undone").then((ok) => ok && syncStep(t, false)) });
  }
  for (const r of ticked) if (!out.some((d) => d.job === r["Job ref"])) out.push({ id: r["Job ref"], title: step(r).step || "The next step", ref: r["Job ref"], client: r.Client, by: step(r).by, at: step(r).at, job: r["Job ref"],
    undo: () => workCtx().change(r["Job ref"], { action: "step_undo" }) });
  return out.sort((a, b) => String(b.at).localeCompare(String(a.at)));
}
const FROM_DAY = "Done from My day", CLOSED = "Job completed";      // shared/board_list.py _PAGE_DONE
const people = () => state.board.people || state.board.team.map((p) => p.name);
function workCtx() {
  const redraw = () => { shownReports = null; render(); };
  // quiet: a form is open and shows the error itself
  const tried = async (fn, quiet) => {
    try { return await fn(); } catch (err) {
      if (err.status === 409) await Promise.all([loadJobs(true), loadTodos()]).catch(() => {});      // someone got there first: show what they did
      redraw(); if (quiet) throw err; toast(err.message); return null;
    }
  };
  const jobs = jobsNow(), tasks = state.board.tasks;
  // a card whose job's claim was let go is nobody's, whatever the card itself says
  const cards = looseCards(tasks, jobs, day0()).map((t) => { const r = stepJob(t); return r ? { ...t, claimed_by: claimer(r) || null } : t; });
  return {
    jobs, tasks, cards, putOff: tasks.filter((t) => isSnoozed(t) && (onToday(t) || stepJob(t))), done: doneToday(jobs), todos: todos.shared, secret: todos.secret, team: state.board.team, people: people(), me: state.me, director: state.board.director, today: day0(), toast, redraw,
    head: () => { $("#hello-sum").textContent = daySummary(workCtx()); }, brief: (id) => !!id && !!task(id),
    card: async (id, action, extra, undone) => {
      const t = task(id), r = t && stepJob(t);
      // Done on a card that stands for its job's step finishes the step too
      return action === "done" && r ? finish(t, extra.what) : act(t, action, extra, undone);
    },
    // undone(): what else the toast's Undo puts back
    change: (ref, body, quiet, undone) => tried(async () => {
      const step = jobsNow().find((j) => j["Job ref"] === ref)?._st?.step_done?.task;       // before it is put back
      await saveState(ref, body);
      // the step's card is ticked off too, so it is not done twice
      const t = body.action === "step_done" && task(body.task);
      if (t && !t.done) await act(t, "done", { what: FROM_DAY });
      const back = body.action === "step_undo" && state.board.tasks.find((x) => x.job_ref === ref && x.done && (x.id === step || x.done.what === FROM_DAY));
      if (back) await act(back, "undone");
      // a completed job's cards leave My day for everyone (its bill stays if there is one to raise); reopened, they come back
      if (body.action === "complete") for (const x of state.board.tasks.filter((x) => x.job_ref === ref && !x.done && !(x.kind === "bill" && body.invoiced === "no"))) await act(x, "done", { what: CLOSED });
      if (body.action === "reopen") for (const x of state.board.tasks.filter((x) => x.job_ref === ref && x.done?.what === CLOSED)) await act(x, "undone");
      ctxJobs.delete(ref); redraw();
      const has = claimer(jobsNow().find((j) => j["Job ref"] === ref) || {});
      toast({ stage: "Stage saved", deadline: "Deadline saved", owner: body.name ? `Owner: ${body.name}` : "Owner removed", hours: "Time saved", step_done: `Done. It comes back on ${shortDay(body.chase || day0())}`,
        complete: "Completed", reopen: "Reopened", help: "Flagged for help", claim: `Claimed: it is in your day until it is done`, unclaim: has ? `Back with ${has}` : "Unclaimed", step_undo: "Put back", confirm_stage: "Stage confirmed", confirm_undo: "Put back", director: body.on ? "Director only: only directors see it now" : "Everyone can see it now" }[body.action] || "Saved",
        { step_done: () => workCtx().change(ref, { action: "step_undo" }), complete: () => workCtx().change(ref, { action: "reopen" }),
          claim: async () => { if (await workCtx().change(ref, { ...body, action: "unclaim", back: true })) await undone?.(); },
          unclaim: () => workCtx().change(ref, { ...body, action: "claim", expect: has }),
          confirm_stage: () => workCtx().change(ref, { action: "confirm_undo" }), director: () => workCtx().change(ref, { action: "director", on: !body.on }) }[body.action]);
      return jobsCache;
    }, quiet),
    todo: (id, body, quiet) => tried(async () => {
      await store.todo(id, body); await loadTodos(); redraw();
      toast(body.action === "pass" ? `Passed to ${body.who}` : body.action === "done" ? "Task done" : "Saved", body.action === "done" ? () => workCtx().todo(id, { action: "undone" }) : null);
    }, quiet),
    add: async (body) => {
      let ts; try { ts = await store.addTodo(body); } catch (err) { loadTodos().then(redraw, () => {}); throw err; }      // some copies may have been saved
      const t = ts[0]; await loadTodos(); redraw(); toast(t.group ? "Task given to everyone" : t.private ? "Added to your private list" : t.who === state.me ? "Task added" : `Task given to ${t.who}`);
    },
  };
}
// a card ticked (or unticked) in its sheet is the same step as on My day: the job waits, or comes back
async function syncStep(t, done) {
  try {
    const r = (await loadJobs()).find((j) => j["Job ref"] === t.job_ref), last = r?._st?.step_done;
    if (!r || completed(r)) return true;
    let body = null;
    if (done && r.Plan?.task === t.id && !parked(r, day0())) body = { action: "step_done", step: r.Plan.step || "", task: t.id, chase: lookAgain(r, day0()) };
    if (!done && last && last.task === t.id) body = { action: "step_undo" };
    if (body) { await saveState(t.job_ref, body); shownReports = null; render(); }
    return true;
  } catch (err) { toast(done ? err.message : `The task was put back, but its job was not. ${err.message}`); return false; }
}
// the step first: if the job cannot be saved, the card is left alone
const finish = async (t, what) => (await syncStep(t, true)) && act(task(t.id) || t, "done", { what });
async function drawWork() {
  const view = state.view, root = $(view === "day" ? "#day-view" : "#archive-view");
  if (!jobsCache) root.replaceChildren(el("p", "jobs-count", "Loading…"));
  try { await Promise.all([loadJobs(), todosLoaded ||= loadTodos()]); }
  catch (err) { todosLoaded = null; root.replaceChildren(el("p", "jobs-count", err.message)); return; }
  if (state.view !== view) return;
  const c = workCtx(), y = scrollY;
  view === "day" ? renderDay(root, c) : renderArchive(root, c);
  if (view === "day") c.head();
  if (state.open && task(state.open)) fillSheet(task(state.open));       // whose it is, now the jobs are in
  countViews(); scrollTo(0, y);
}
let todosLoaded = null;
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
    const y = scrollY, was = $(".jobs-table-wrap", root), x = was?.scrollLeft;         // drawn again after a claim: the page stays put
    keepFocus(root, () => renderJobs(root, jobs, (ref) => (location.hash = `job=${encodeURIComponent(ref)}`), undefined, claiming()));
    if (was) { $(".jobs-table-wrap", root).scrollLeft = x; scrollTo(0, y); }
    if (state.job) root.prepend(Object.assign(document.createElement("p"), { className: "jobs-count", textContent: `There is no job ${state.job}.` }));
    return;
  }
  renderJob(root, r, {
    reports: reports().filter((x) => x.job_ref === r["Job ref"]),
    tasks: state.board.tasks.filter((t) => t.job_ref === r["Job ref"] && !t.done),
    notes: r._notes || [],
    addNote: (text) => store.addNote(r["Job ref"], text),
    ...(completed(r) ? {} : claiming()),
    agreements, manage: manageBox(r, workCtx()),
  });
  if (typed) $("#jc-note-new").value = typed;
  if (same) scrollTo(0, y);
}

function closeSheet(fromHistory = false) {
  if (!sheet.open || sheet.classList.contains("closing")) { state.open = null; return; }
  const id = state.open; state.open = null;
  $("#s-snooze-menu").hidden = true;
  const finish = () => { sheet.classList.remove("closing"); sheet.close(); document.body.append($("#toast")); $(`[data-k="${CSS.escape(`open|${id}`)}"]`)?.focus({ preventScroll: true }); };
  if (reduced()) finish(); else { sheet.classList.add("closing"); closeTimer = setTimeout(finish, 180); }
  if (!fromHistory) {
    if (history.state?.task) history.back();
    else if (location.hash) history.replaceState(null, "", location.pathname + location.search);
  }
}

function fillSheet(t) {
  const r = stepJob(t), by = (r ? claimer(r) : t.claimed_by) || "", mine = by === state.me;
  const tag = $("#s-tag"); tag.className = `tag t-${t.kind}`; tag.textContent = KIND[t.kind] || t.kind;
  const sref = $("#s-ref"); sref.replaceChildren();
  if (t.job_ref) { const a = el("a", null, t.job_ref); a.href = `#job=${encodeURIComponent(t.job_ref)}`; a.title = `Open the job page for ${t.job_ref}`; sref.append(a); }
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
  const claim = $("#s-claim"), onClaim = document.activeElement === claim;
  claim.hidden = !!t.done;
  const has = by || (jobsCache && holder(itemOf(t).id, workCtx()));
  if (!mine && has === state.me) claim.hidden = true;         // already in your day: there is nothing to claim
  claim.textContent = mine ? "Unclaim" : has && has !== state.me ? `Take over from ${has}` : "Claim";
  claim.classList.toggle("is-mine", mine);
  if (onClaim && claim.hidden) $("#s-done").focus();
  $("#s-done").textContent = t.done ? "Not done after all" : "Mark done";
  $("#s-done").classList.toggle("btn-go", !t.done && mine);
  $(".menu-wrap", sheet).hidden = !!t.done || isSnoozed(t);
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
$("#s-claim").onclick = async () => {        // the same as Claim on its row
  try { await Promise.all([loadJobs(), todosLoaded ||= loadTodos()]); } catch (err) { todosLoaded = null; return toast(err.message); }
  const t = cur(); if (!t) return;
  const c = workCtx(), x = itemOf(t), by = (x.job ? claimer(x.job) : t.claimed_by) || "";
  by === state.me ? unclaimItem(x, c) : claimItem(x, c, by || holder(x.id, c));
};
const showDoneForm = (on) => { $("#s-done-form").hidden = !on; $("#s-buttons").hidden = on; };
$("#s-done").onclick = () => { const t = cur(); if (t.done) return act(t, "undone").then((ok) => ok && syncStep(t, false)); showDoneForm(true); $("#s-done-what").focus(); };
$("#s-done-cancel").onclick = () => { showDoneForm(false); $("#s-done").focus(); };
$("#s-done-form").onsubmit = (e) => {
  e.preventDefault(); const what = $("#s-done-what").value.trim(); if (!what) return;
  $("#s-done-what").value = ""; showDoneForm(false); const id = state.open, view = state.view;
  finish(cur(), what).then((ok) => { if (ok === false) setTimeout(() => {      // not saved: the sheet comes back with what was typed, once it has finished closing
    if (state.view !== view || (state.open && state.open !== id) || !task(id)) return;
    openSheet(id); showDoneForm(true); $("#s-done-what").value ||= what;
  }, 250); });
};
$("#s-snooze").onclick = () => { const m = $("#s-snooze-menu"); m.hidden = !m.hidden; $("#s-snooze").setAttribute("aria-expanded", !m.hidden); if (!m.hidden) m.querySelector("button").focus(); };
for (const b of $("#s-snooze-menu").querySelectorAll("button")) b.onclick = () => {
  $("#s-snooze-menu").hidden = true;
  act(cur(), "snooze", { until: b.dataset.d === "mon" ? nextMonday(day0()) : addDays(day0(), 1) });
};
$("#s-snooze-date").onchange = (e) => { if (e.target.value) { $("#s-snooze-menu").hidden = true; act(cur(), "snooze", { until: e.target.value }); e.target.value = ""; } };
$("#s-note-form").onsubmit = (e) => { e.preventDefault(); const text = $("#s-note").value.trim(); if (!text) return; $("#s-note").value = "";
  const id = state.open; act(cur(), "note", { text }).then((ok) => { if (ok === false && state.open === id) $("#s-note").value ||= text; });      // not saved: nothing typed is lost
};
$("#s-note").onkeydown = (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) $("#s-note-form").requestSubmit(); };
addEventListener("popstate", () => { const id = hashId(); id ? openSheet(id, false) : closeSheet(true); });

// ---------------- actions ----------------
const WORDS = { claim: "Claimed", unclaim: "Unclaimed", done: "Marked done", undone: "Marked not done", note: "Note added" };

const UNDOABLE = ["claimed_by", "snoozed_until", "done"];   // notes are never undone

async function act(t, action, extra = {}, undone = null) {
  if (!t) return;
  // a claim shows on All jobs and the job's page too
  const repaint = () => { if (state.view === "day" || (state.view === "jobs" && /claim$/.test(action))) shownReports = null; render(); };
  const prev = structuredClone({ claimed_by: t.claimed_by, notes: t.notes, snoozed_until: t.snoozed_until, done: t.done });
  const now = new Date().toISOString();
  if (action === "claim") t.claimed_by = state.me;
  if (action === "unclaim") t.claimed_by = null;
  if (action === "note") t.notes = [...t.notes, { by: state.me, at: now, text: extra.text }];
  if (action === "done") { t.done = { by: state.me, at: now, what: extra.what }; t.claimed_by ||= state.me; }
  if (action === "undone") t.done = null;
  if (action === "snooze") t.snoozed_until = extra.until;
  if ((action === "done" || (action === "snooze" && extra.until > day0())) && state.open === t.id) closeSheet();
  const changed = UNDOABLE.filter((k) => JSON.stringify(prev[k] ?? null) !== JSON.stringify(t[k] ?? null));
  repaint();
  let saved;
  try { saved = await store.act(t, action, { ...extra, ...(/claim$/.test(action) ? { expect: prev.claimed_by || "" } : {}), by: state.me }); }
  catch (err) { Object.assign(t, prev); repaint(); toast(err.message); if (err.status === 409) load(); return false; }
  for (const k of changed) if (saved && k in saved) t[k] = saved[k];   // live: what the Worker saved, its times too
  // Undo puts back only what this action changed, and only if nobody has changed those fields since.
  const back = Object.fromEntries(changed.map((k) => [k, prev[k] ?? null]));
  const expect = structuredClone(Object.fromEntries(changed.map((k) => [k, t[k] ?? null])));
  const label = action === "snooze" ? (extra.until > day0() ? `Put off until ${shortDay(extra.until)}` : "Brought back") : WORDS[action];
  toast(`${label}: ${t.title}`, action === "note" || !changed.length ? null : async () => {
    Object.assign(t, back); repaint();
    try { await store.act(t, "restore", { ...back, expect }); if (action === "done") await syncStep(t, false); await undone?.(); }
    catch (err) { Object.assign(t, expect); repaint(); toast(err.message); }
  });
  return true;
}

let toastTimer;
function toast(text, undo) {
  const t = $("#toast"); (sheet.open ? sheet : document.body).append(t); $("#toast-text").textContent = text;      // in the open sheet, or its Undo could not be pressed
  state.undo = undo || null; $("#toast-undo").hidden = !undo;
  t.hidden = false; t.style.animation = "none"; t.offsetHeight; t.style.animation = "";
  clearTimeout(toastTimer); toastTimer = setTimeout(() => (t.hidden = true), 5000);
}

// ---------------- wiring ----------------
async function load() {
  try { state.board = await store.load(); }
  catch (err) {
    if (state.board && state.view === "leads") return void refreshLeads();   // the leads read says if that list is out of date
    $("#stale").hidden = false; $("#stale").textContent = err.message; return;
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
    Promise.all([loadTodos(), loadJobs(true)]).then(() => { if (state.view === "day" && !asking()) { shownReports = null; render(); } }).catch(() => {});   // a task someone just gave you, or a claim someone just made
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
  if (!API) { jobsCache = null; ctxJobs.clear(); ctxKey = ctxRef = null; return void load(); }      // demo: who sees which jobs changes with the person
  render();
};
$("#toast-undo").onclick = () => { $("#toast").hidden = true; state.undo?.(); };
document.addEventListener("keydown", (e) => {
  if (sheet.open || asking()) return;
  if (e.target.matches("input, textarea, select")) { if (e.key === "Escape") e.target.blur(); return; }
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  const opens = [...document.querySelectorAll("a.day-title")].filter((a) => a.checkVisibility()), i = opens.indexOf(document.activeElement);
  if (e.key === "j") { e.preventDefault(); opens[Math.min(i + 1, opens.length - 1)]?.focus(); }
  if (e.key === "k") { e.preventDefault(); opens[Math.max(i - 1, 0)]?.focus(); }
  if (e.key === "/") { e.preventDefault(); [...document.querySelectorAll('main input[type="search"]')].find((i) => i.checkVisibility())?.focus(); }
});
if (API) setInterval(() => { if (!document.hidden) load(); }, POLL_MS);
route();
load().then(() => { const id = hashId(); if (id) openSheet(id, false); });

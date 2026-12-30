// The report pack: everything the drafter needs before it writes a report, on the task's sheet.
// The agent lists the questions for this job and report (pre-filling what it found, with the source) and the
// photos it needs (one named slot per shot). Staff tick each answer, fill the rest, and drop photos into slots.
// The report is drafted only when every question is ticked (or N/A) and every photo slot is filled (or can't be got).
//
// task.pack:       { report, visit: {date, lat, lng, radius_m}, questions: [{id, group, q, hint, answer, source}],
//                    photos: [{id, area, shot, why}] }   written by the agent
//                  a question may also have options (up to 9 short strings), pick ("one", the default, or "many", saved
//                  joined with "; ") and later: true (waits on work not done yet, so it is not asked but still counts).
//                  reason: true (with judgement, options and pick "many"): a reasoning question, where the surveyor taps
//                  his reasons and may add one short point; saved as "A; B; Also: point". evidence: [{o, fact, source}]
//                  shows under option o what the job's files say. only: {other id: [options]}: asked only if that
//                  question's ticked answer includes one of them (or it is not applicable, or not in the pack); until
//                  then, or otherwise, it is left out of the counts, the lists and the draft gate (one level only).
//                  planned packs also carry, per question: status (found | check | ask), who (office | surveyor | client),
//                  judgement (surveyor to decide), tried ([why each source gave nothing], on asks); and
//                  plan: {at, found, check, ask: {office, surveyor, client}, done}. Old packs have only group.
// task.pack_state: { answers: {qid: {answer, ticked, na, from?, at?, agent?: {answer, status}}}, photos: {slotId: photo|{na, reason}}, tray: [photo],
//                    visit_notes: "..." }
//                  what the team has done. photo = {key, name, thumb, ref, taken, lat, lng, dir, warn: [..]}
//                  ref: the reading copy (longest side 2000 px) saved on the board (POST /api/reports/{id}/photos), which
//                  the overnight research and the drafter read; thumb: a 200 px preview, kept in this page (and the demo)
//                  only, as live packs show the saved preview (GET .../photos/{ref}/thumb). Old photos have a thumb, no ref.
//                  from "client form": the client typed it on the client form (the Worker merges it in, unticked)
// task.client_form: {status, created_by, created_at, submitted_at, closed_at, questions, answered} or null: the
//                  newest client form (a private link staff copy and send; POST /api/reports/{id}/form)

import { speakControl, speechBusy, speechWaiting, sweepSpeech } from "./speech.js";

// The three blocks of the full list. Planned packs say who answers; old packs keep their old office wording.
const BLOCKS = [
  ["found", "Found by the agent: check and tick", "The agent found these in the job's files and public records. Check each one; correct it if it's wrong, then tick."],
  ["people", "For the office and surveyor: fill in what you know", "Things the team usually knows from the visit, the drawings or the client file. The agent says what it tried."],
  ["client", "For the client: ask them", "Only the client can answer these. Copy the list into an email or ask on the phone, then fill in the answers."],
];
const OLD_PEOPLE = ["For the office: fill in what you know", "Things the team usually knows from the visit, the drawings or the client file."];

// which block a question sits in: by status and who when planned, else by its old group
export function blockOf(q) {
  if (q.status === "found" || q.status === "check") return "found";
  if (q.status === "ask") return q.who === "client" ? "client" : "people";
  return q.group === "agent" ? "found" : q.group === "client" ? "client" : "people";
}

const planned = (qs) => qs.some((q) => q.status);

// "The agent found X of N. Y for the office or surveyor, Z for the client."
export function planSummary(t) {
  const qs = live(t);
  const n = { found: 0, people: 0, client: 0 };
  for (const q of qs) n[blockOf(q)]++;
  return `The agent found ${n.found} of ${qs.length}. ${n.people} for the office or surveyor, ${n.client} for the client.`;
}

const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const fmtDay = (s) => new Date(`${s}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

// A report keeps its questions and photos itself; a task used to keep them under .pack
const spec = (t) => t.pack || (t.questions && t.photos ? t : null);

export function packState(t) {
  const s = (t.pack_state ||= {});
  s.answers ||= {}; s.photos ||= {}; s.tray ||= [];
  return s;
}

function answerOf(t, q) {
  const a = packState(t).answers[q.id];
  return { answer: a?.answer ?? q.answer ?? "", ticked: !!a?.ticked, na: !!a?.na };
}

// drafting asked for: it stands until someone cancels it, even if new questions are added overnight
export function drafting(t) { const pr = packProgress(t); return !!(pr && packState(t).draft); }

export function packProgress(t) {
  if (!spec(t)) return null;
  const s = packState(t);
  const done = (q) => { const a = answerOf(t, q); return a.na || (a.ticked && a.answer.trim()); };
  const qs = live(t);
  const qDone = qs.filter(done).length;
  // answered by the agent (or the master) and not ticked yet: staff still check and tick these
  const qAgent = qs.filter((q) => !done(q) && String(q.answer || "").trim() && answerOf(t, q).answer.trim()).length;
  const pDone = spec(t).photos.filter((p) => s.photos[p.id]).length;
  const qAll = qs.length, pAll = spec(t).photos.length;
  return { qDone, qAgent, qAll, pDone, pAll, ready: qDone === qAll && pDone === pAll };
}

// ---------------- one question at a time: which pile, what is next ----------------
export const pile = (q) => (q.judgement || q.who === "surveyor" ? "surveyor" : "office");
export const cleanAnswer = (s) => String(s || "").replace(/^\s*\[check\]\s*/i, "");
export const optionsOf = (q) => (Array.isArray(q.options) ? q.options.filter((o) => typeof o === "string" && o.trim()).slice(0, 9) : []);
export const joinChosen = (options, chosen) => options.filter((o) => chosen.includes(o)).join("; ");
export function chosenIn(options, answer) {
  const parts = cleanAnswer(answer).split(";").map((x) => x.trim());
  return options.filter((o) => parts.includes(o.trim()));
}
export function isOpen(t, q) {
  const a = answerOf(t, q);
  return !(a.na || (a.ticked && a.answer.trim()));
}
const partsOf = (answer) => cleanAnswer(answer).split(";").map((x) => x.trim()).filter(Boolean);
// is this question asked at all, given its `only`? Looks one question back and no further, so it cannot loop.
export function applies(t, q) {
  const only = q.only;
  if (!only || typeof only !== "object" || Array.isArray(only)) return true;
  const all = (spec(t) || t).questions || [];
  return Object.entries(only).every(([id, wanted]) => {
    const other = id !== q.id && all.find((x) => x.id === id);
    if (!other || !Array.isArray(wanted) || !wanted.length) return true;
    const a = answerOf(t, other);
    if (a.na) return true;
    if (isOpen(t, other)) return false;
    const parts = partsOf(a.answer), has = (o) => parts.includes(String(o).trim());
    if (wanted.some(has)) return true;
    // words that match no button: an answer from before the buttons (it has no `agent` record) hides nothing; one typed
    // since hides only questions with no answer yet, so nothing already gathered goes missing
    return !optionsOf(other).some(has) && (!packState(t).answers[id]?.agent || !!answerOf(t, q).answer.trim());
  });
}
const live = (t) => ((spec(t) || t).questions || []).filter((q) => applies(t, q));

// a reasoning answer, "A; B; Also: point", to and from its parts. Words that are not an option (typed under "See all
// questions", say) are kept as the point, so saving again loses nothing.
export function splitReason(options, answer) {
  const parts = partsOf(answer), known = options.map((o) => o.trim());
  const also = parts.filter((p) => !known.includes(p)).map((p) => p.replace(/^Also:\s*/i, "")).filter(Boolean).join(", ");
  return { chosen: options.filter((o) => parts.includes(o.trim())), also };
}
export function joinReason(options, chosen, also) {
  const point = String(also || "").replace(/;/g, ",").trim();
  return [...options.filter((o) => chosen.includes(o)), ...(point ? [`Also: ${point}`] : [])].join("; ");
}

// the questions a pile asks (answered or not), leaving out the ones that wait for later or do not apply
export const askable = (t, which) => live(t).filter((q) => pile(q) === which && !q.later);
// still to ask, in pack order, with skipped ones at the back in the order they were skipped
export function queue(t, which, skipped = []) {
  const open = askable(t, which).filter((q) => isOpen(t, q));
  return [...open.filter((q) => !skipped.includes(q.id)), ...skipped.map((id) => open.find((q) => q.id === id)).filter(Boolean)];
}
export const laterCount = (t, which) => live(t).filter((q) => q.later && pile(q) === which && isOpen(t, q)).length;
export const laterLine = (n) => `${n} more will be asked later, once the work is done`;
// save one answer; where it came from stays with it while the words are unchanged (a tick keeps "From the client form")
export function setAnswer(t, q, patch) {
  const s = packState(t), was = s.answers[q.id], next = { ...answerOf(t, q), ...patch };
  if (was?.from && cleanAnswer(next.answer) === cleanAnswer(was.answer)) { next.from = was.from; if (was.at) next.at = was.at; }
  // what the agent had when staff last settled this (ticked or not applicable), kept through later edits
  // (its words are left out while they are the same as the saved answer: the saved pack has a size limit)
  if (patch.ticked === true || patch.na === true) next.agent = { answer: String(q.answer ?? ""), status: q.status || "" };
  else if (was?.agent) next.agent = { answer: was.answer, ...was.agent };
  const same = (x) => x.answer === next.answer || (x.status && cleanAnswer(x.answer) === cleanAnswer(next.answer));
  if (next.agent && same(next.agent)) next.agent = { status: next.agent.status };
  s.answers[q.id] = next;
}

// ---------------- photo facts: EXIF date, place and direction, read in the browser ----------------
async function readExif(file) {
  try {
    const v = new DataView(await file.slice(0, 256 * 1024).arrayBuffer());
    if (v.getUint16(0) !== 0xffd8) return {};
    let o = 2;
    while (o < v.byteLength - 4) {
      const mark = v.getUint16(o), len = v.getUint16(o + 2);
      if (mark === 0xffe1 && v.getUint32(o + 4) === 0x45786966) return tiff(v, o + 10);
      if ((mark & 0xff00) !== 0xff00) break;
      o += 2 + len;
    }
  } catch { /* not a JPEG we can read */ }
  return {};
}
function tiff(v, start) {
  const le = v.getUint16(start) === 0x4949;
  const u16 = (o) => v.getUint16(start + o, le), u32 = (o) => v.getUint32(start + o, le);
  const ifd = (o) => { const n = u16(o), m = {}; for (let i = 0; i < n; i++) { const e = o + 2 + i * 12; m[u16(e)] = e; } return m; };
  const str = (e) => { const n = u32(e + 4), off = n > 4 ? u32(e + 8) : e + 8; let s = ""; for (let i = 0; i < n - 1; i++) s += String.fromCharCode(v.getUint8(start + off + i)); return s; };
  const rat = (off, i = 0) => u32(off + i * 8) / (u32(off + i * 8 + 4) || 1);
  const out = {}, ifd0 = ifd(u32(4));
  if (ifd0[0x8769]) {
    const ex = ifd(u32(ifd0[0x8769] + 8));
    const dt = ex[0x9003] ? str(ex[0x9003]) : ifd0[0x0132] ? str(ifd0[0x0132]) : "";
    const m = dt.match(/^(\d{4}):(\d\d):(\d\d)/); if (m) out.taken = `${m[1]}-${m[2]}-${m[3]}`;
  }
  if (ifd0[0x8825]) {
    const g = ifd(u32(ifd0[0x8825] + 8));
    const dms = (e) => { const off = u32(e + 8); return rat(off) + rat(off, 1) / 60 + rat(off, 2) / 3600; };
    if (g[2] && g[4]) {
      out.lat = dms(g[2]) * (g[1] && String.fromCharCode(v.getUint8(start + g[1] + 8)) === "S" ? -1 : 1);
      out.lng = dms(g[4]) * (g[3] && String.fromCharCode(v.getUint8(start + g[3] + 8)) === "W" ? -1 : 1);
    }
    if (g[0x11]) out.dir = Math.round(rat(u32(g[0x11] + 8)));
  }
  return out;
}
const metres = (a, b) => {
  const r = Math.PI / 180, dLat = (b.lat - a.lat) * r, dLng = (b.lng - a.lng) * r;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin(dLng / 2) ** 2;
  return 2 * 6371000 * Math.asin(Math.sqrt(h));
};
// A reading copy (longest side 2000 px, JPEG 0.82, smaller if it would pass COPY_BYTES) to save on the board, and a
// 200 px preview (JPEG 0.7) as a data URL for this page and as a JPEG to save with it.
const COPY_BYTES = 1_450_000;   // under the research's 1.5 MB per photo, and the Worker's 2 MB
async function copiesOf(file) {
  try {
    const img = await createImageBitmap(file);
    const draw = (edge) => {
      const k = Math.min(1, edge / Math.max(img.width, img.height));
      const c = document.createElement("canvas"); c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      return c;
    };
    const blob = (c, q) => new Promise((done) => c.toBlob(done, "image/jpeg", q));
    let copy = null;
    const big = draw(2000);
    for (const [c, q] of [[big, 0.82], [big, 0.7], [draw(1600), 0.7], [draw(1200), 0.7]]) {
      const b = await blob(c, q);
      if (b && b.size <= COPY_BYTES) { copy = b; break; }
    }
    const small = draw(200);
    const out = { copy, thumb: small.toDataURL("image/jpeg", 0.7), thumbJpeg: await blob(small, 0.7) };
    img.close?.();
    return out;
  } catch { return {}; }   // HEIC and the like: no preview in this browser, the file still counts
}
const photoKey = (file) => `${file.name}|${file.size}|${file.lastModified}`;
// upload(copy, thumbJpeg, name) -> ref saves the reading copy on the board (live only; the demo keeps the preview)
async function photoFrom(file, visit, upload = null) {
  const [x, c] = await Promise.all([readExif(file), copiesOf(file)]);
  const warn = [];
  if (!x.taken) warn.push("No date in the photo, so we can't tell it's from the visit.");
  else if (visit?.date && x.taken !== visit.date) warn.push(`Taken ${fmtDay(x.taken)}, but the visit was ${fmtDay(visit.date)}.`);
  if (x.lat == null) warn.push("No location in the photo. Turn on location for the camera.");
  else if (visit?.lat != null) {
    const m = metres(x, visit);
    if (m > (visit.radius_m || 500)) warn.push(`Taken ${m < 2000 ? Math.round(m) + " m" : (m / 1000).toFixed(1) + " km"} from the site.`);
  }
  const p = { key: photoKey(file), name: file.name, thumb: c.thumb || null, ...x, warn };
  if (upload) {
    if (!c.copy) warn.push("This browser could not open the picture, so it was not saved. Save it as a JPEG and add it again.");
    else {
      try { const ref = await upload(c.copy, c.thumbJpeg, file.name); if (ref) p.ref = ref; } catch { /* said below */ }
      if (!p.ref) warn.push("The photo was not saved on the board, so the drafter cannot read it. Add it again.");
    }
  }
  return p;
}

// ---------------- rendering ----------------
let picked = null;   // a tray photo chosen by click or keyboard, waiting to be placed in a slot
let uncopied = null; // {id, link}: a client form link the browser would not copy, shown in a box to copy by hand

// A Speak button for one typed box (speech.js). id names the answer within this report, so words still being typed
// up follow it to the box that replaces this one. null on a locked pack, or where the board cannot do speech.
const speechKey = (t, id) => `${t.id || t.job_ref}|${id}`;
const named = (q) => `“${q.q.length > 48 ? `${q.q.slice(0, 45).trim()}…` : q.q}”`;   // a question, short, for messages
const speak = (t, actions, id, box, opts) => (actions.speech && !packState(t).draft
  ? speakControl({ key: speechKey(t, id), box, send: actions.speech, on: actions.speechOn?.(), ...opts }) : null);

// save() saves the pack (and may answer a promise of true/false once saved); actions.clientForm(t, action) makes,
// reuses ("open") or closes ("close") the client form -> {form, link}; actions.speech(wav) -> the words, and
// actions.speechOn() -> whether the board can do speech
export function renderPack(t, root, saveIt, toast, me = "", actions = {}) {
  if (!spec(t)) { root.hidden = true; root.replaceChildren(); return; }
  const again = () => renderPack(t, root, saveIt, toast, me, actions);
  // a save that fails says so at the top, and stays there until one works (the page keeps the answers meanwhile)
  const unsaved = el("div", "pack-unsaved"); unsaved.setAttribute("role", "alert");
  const count = () => {   // the Questions tab's count, without a redraw: typing or speaking unticks an answer
    const n = root.querySelector(".pack-tabs .n"), p = n && packProgress(t);
    if (n) n.textContent = `${p.qDone}/${p.qAll}`;
  };
  const save = () => (count(), Promise.resolve(saveIt())).then((ok) => {
    uiFor(t).unsaved = ok === false;
    root.querySelectorAll(".pack-unsaved").forEach((x) => (x.hidden = ok !== false));
    root.querySelectorAll(".pq-saved").forEach((x) => (x.textContent = ok === false ? "Not saved yet" : "✓ Saved"));
    return ok;
  });
  root.hidden = false;
  const s = packState(t), ui = uiFor(t);
  const tab = root.dataset.tab || "questions";
  const retry = el("button", "btn", "Save again"); retry.type = "button"; retry.onclick = () => save();
  unsaved.append(el("p", null, "Your last answers are not saved yet. Keep this page open."), retry);
  unsaved.hidden = !ui.unsaved;
  root.replaceChildren(unsaved);
  sweepSpeech();   // a recording whose box has just gone stops; what it heard is still typed up
  picked = picked && s.tray.some((p) => p.key === picked) ? picked : null;

  const pr = packProgress(t);
  const draft = draftBar(t, pr, save, again, toast, me);

  const tabs = el("div", "pack-tabs"); tabs.setAttribute("role", "tablist");
  for (const [k, label, n] of [["questions", "Questions", `${pr.qDone}/${pr.qAll}`], ["photos", "Photos", `${pr.pDone}/${pr.pAll}`]]) {
    const b = el("button", null, label); b.type = "button"; b.setAttribute("role", "tab"); b.setAttribute("aria-selected", tab === k);
    b.append(el("span", "n", n));
    b.onclick = () => { root.dataset.tab = k; again(); };
    tabs.append(b);
  }
  const redraw = () => { save(); again(); };
  // once drafting is asked for, the pack is locked so the draft matches what was sent
  const body = el("fieldset", "pack-body"); body.disabled = !!s.draft;
  if (s.draft) body.classList.add("is-locked");

  if (pr.ready || s.draft) root.append(draft);
  root.append(tabs);
  // moving between views stays outside the locked part, so a locked pack can still be read
  const view = (full, label) => {
    const b = el("button", "link-btn pq-view", label); b.type = "button";
    b.onclick = () => { ui.full = full; ui.focus = !full; again(); if (full) root.querySelector(".pq-view")?.focus(); };
    return b;
  };
  if (tab === "photos") body.append(photos(t, redraw, toast, actions));
  else if (ui.full) { root.append(view(false, "Back to one at a time")); body.append(questions(t, redraw, save, toast, again, actions)); }
  else { root.append(piles(t, ui, again)); body.append(oneAtATime(t, ui, redraw, toast, again, actions, root)); }
  root.append(body);
  if (tab !== "photos" && !ui.full) root.append(view(true, "See all questions"));
  if (!pr.ready && !s.draft) root.append(draft);
  root.append(more(t, ui, save, toast, me, actions));
  if (ui.focus) { ui.focus = false; requestAnimationFrame(() => root.querySelector(ui.mode && root.querySelector(".pq-text") ? ".pq-text" : ".pq-heading")?.focus()); }
}

// ---------------- the Questions tab: one question at a time ----------------
const uis = new Map();   // report id -> where this person is in it (kept in the page only)
const fresh = () => ({ mode: null, text: null, chosen: null, also: null, addPoint: false, from: null });   // mode: null | "change" | "other"
function uiFor(t) {
  const key = t.id || t.job_ref;
  if (!uis.has(key)) uis.set(key, { current: null, revisit: false, history: [], skipped: [], full: false, more: false, focus: false, ...fresh() });
  return uis.get(key);
}
const PILES = [["surveyor", "Surveyor"], ["office", "Office"]];
let chosenPile = null;
function currentPile() {
  if (!chosenPile) { try { chosenPile = localStorage.getItem("banks-pack-pile"); } catch { /* storage is off */ } }
  return chosenPile === "office" ? "office" : "surveyor";
}
function moveTo(ui, id, revisit = false) { Object.assign(ui, fresh(), { current: id, revisit, focus: true }); }
function choosePile(ui, which, again) {
  chosenPile = which;
  try { localStorage.setItem("banks-pack-pile", which); } catch { /* still works for this visit */ }
  ui.history = []; moveTo(ui, null); again();
}

function piles(t, ui, again) {
  const wrap = el("div", "pq-piles"); wrap.setAttribute("role", "group"); wrap.setAttribute("aria-label", "Whose questions");
  for (const [k, label] of PILES) {
    const n = queue(t, k).length, on = currentPile() === k;
    const b = el("button", "pq-pile"); b.type = "button"; b.setAttribute("aria-pressed", on);
    b.append(el("strong", null, label), el("span", null, n ? `${n} to answer` : "All done"));
    b.onclick = () => choosePile(ui, k, again);
    wrap.append(b);
  }
  return wrap;
}

const bigButton = (label, onclick, cls = "") => { const b = el("button", `btn pq-big ${cls}`.trim(), label); b.type = "button"; b.onclick = onclick; return b; };

function oneAtATime(t, ui, redraw, toast, again, actions, root) {
  const which = currentPile(), list = askable(t, which), todo = queue(t, which, ui.skipped);
  let q = list.find((x) => x.id === ui.current);
  if (!q || (!ui.revisit && !isOpen(t, q))) { q = todo[0]; Object.assign(ui, fresh(), { current: q?.id ?? null, revisit: false }); }

  const wrap = el("div", "pq-wrap");
  const card = el("div", "pq-card");
  const later = laterCount(t, which);
  ui.history = ui.history.filter((id) => list.some((x) => x.id === id));   // Back never lands on one that has gone
  const move = (label, off, onclick) => { const b = el("button", "btn btn-quiet pq-second", label); b.type = "button"; b.disabled = off; b.onclick = onclick; return b; };
  const back = move("Back", !ui.mode && !ui.history.length, () => {
    if (ui.mode) moveTo(ui, ui.current, ui.revisit);   // first close the box or the buttons that "No, change it" opened
    else moveTo(ui, ui.history.pop(), true);
    again();
  });
  const seconds = el("div", "pq-seconds");
  // while spoken words are still to come, nothing here that would leave the question (or lose them) can be pressed
  const hold = (on) => {
    for (const b of seconds.children) b.disabled = on || (b === back && !ui.mode && !ui.history.length);
    for (const b of root.querySelectorAll(".pq-pile, .pq-view")) b.disabled = on;
  };

  if (!q) {
    const [other, label] = PILES.find(([k]) => k !== which);
    const n = queue(t, other).length;
    const h = el("h3", "pq-heading", "All done"); h.tabIndex = -1;
    card.append(h, el("p", "pq-from", n ? `${n} left for the ${label.toLowerCase()}.` : "Nothing left to ask."));
    if (n) card.append(bigButton(`See the ${label.toLowerCase()} questions`, () => choosePile(ui, other, again), "btn-primary"));
    seconds.append(back);
  } else {
    const a = answerOf(t, q), answer = cleanAnswer(a.answer).trim(), options = optionsOf(q), many = q.pick === "many";
    const reasoned = q.reason === true && options.length > 0;
    const next = () => { ui.history.push(q.id); moveTo(ui, null); };
    const keep = (value) => {
      setAnswer(t, q, { answer: value, ticked: true, na: false });
      ui.skipped = ui.skipped.filter((id) => id !== q.id);
      next(); redraw();
    };
    const count = el("p", "pq-count", [`${list.indexOf(q) + 1} of ${list.length}`, q.judgement ? "Your call" : q.who === "client" || (!q.status && q.group === "client") ? "Ask the client" : ""].filter(Boolean).join(" · "));
    count.id = "pq-count";
    const h = el("h3", "pq-heading", q.q); h.id = "pq-heading"; h.tabIndex = -1; h.setAttribute("aria-describedby", "pq-count");
    card.append(count, h);
    if (a.na) card.append(el("p", "pq-note", "Marked as doesn't apply."));
    else if (!isOpen(t, q)) card.append(el("p", "pq-note pq-saved", ui.unsaved ? "Not saved yet" : "✓ Saved"));

    // the saved answer has changed since this card was drawn (in the full list, say): start again from the new one
    if (ui.from !== null && ui.from !== answer) Object.assign(ui, fresh());
    ui.from = answer;
    // words still on their way to this question: open the box they go in
    if (reasoned) ui.addPoint ||= speechWaiting(speechKey(t, `p:${q.id}`));
    else if (speechWaiting(speechKey(t, `q:${q.id}`)) && (options.length ? ui.mode !== "other" : ui.mode === null)) {
      ui.mode = answer && !options.length ? "change" : "other";   // with buttons, only "other" shows a box
    }

    const found = !!answer && ui.mode === null && !reasoned;
    const typing = !reasoned && (ui.mode === "other" || (!options.length && !found));
    if (reasoned) {
      if (q.hint && !answer) card.append(el("p", "pq-from", q.hint));
      if (q.status === "check" && isOpen(t, q)) card.append(el("p", "pq-note", "Please check this one."));
      reasonParts(card, q, options, answer, ui, keep, (input, busyChange) => speak(t, actions, `p:${q.id}`, input,
        { toast, label: named(q), busyChange: (on) => { busyChange(on); hold(on); } }));
    } else if (found) {
      card.append(el("p", "pq-answer", answer));
      const saved = packState(t).answers[q.id];
      const from = saved?.from === "client form" ? "the client form" : q.source && answer === cleanAnswer(q.answer).trim() ? q.source : "";
      if (from) card.append(el("p", "pq-from", `From: ${from}`));
      if (/^\s*\[check\]/i.test(a.answer) || (q.status === "check" && isOpen(t, q))) {
        card.append(el("p", "pq-note", typeof q.note === "string" && q.note.trim() ? `Please check: ${q.note.trim()}` : "Please check this one."));
      }
      card.append(bigButton("Yes, that's right", () => keep(answer), "btn-primary"),
        bigButton("No, change it", () => { Object.assign(ui, fresh(), { mode: "change", focus: true }); again(); }));
    } else {
      if (q.hint && !answer) card.append(el("p", "pq-from", q.hint));
      if (typing) {
        const box = el("textarea", "pq-text"); box.rows = 3; box.setAttribute("aria-labelledby", "pq-heading");
        box.value = ui.text ?? (ui.mode === "change" ? answer : "");
        box.oninput = () => { ui.text = box.value; box.removeAttribute("aria-invalid"); };
        const ok = bigButton("Save", () => {
          const value = box.value.trim();
          if (!value) { box.setAttribute("aria-invalid", "true"); box.focus(); return toast("Type an answer first."); }
          keep(value);
        }, "btn-primary");
        const mic = speak(t, actions, `q:${q.id}`, box, { toast, label: named(q), busyChange: (on) => { ok.disabled = on; hold(on); } });
        card.append(box, ...(mic ? [mic] : []), ok);
      } else if (many) {
        ui.chosen ||= chosenIn(options, answer);
        const done = bigButton("Done", () => keep(joinChosen(options, ui.chosen)), "btn-primary");
        card.append(el("p", "pq-from", "Choose all that apply, then press Done."));
        for (const o of options) {
          const b = bigButton("", () => {
            ui.chosen = ui.chosen.includes(o) ? ui.chosen.filter((x) => x !== o) : [...ui.chosen, o];
            mark();
          }, "pq-option");
          const mark = () => { const on = ui.chosen.includes(o); b.setAttribute("aria-pressed", on); b.textContent = on ? `✓ ${o}` : o; done.disabled = !ui.chosen.length; };
          mark(); card.append(b);
        }
        card.append(done);
      } else {
        for (const o of options) {
          const on = o === answer;
          const b = bigButton(on ? `✓ ${o}` : o, () => keep(o), "pq-option");
          if (on) b.setAttribute("aria-current", "true");
          card.append(b);
        }
      }
    }
    seconds.append(back,
      move("Skip for now", false, () => {
        ui.skipped = ui.skipped.filter((id) => id !== q.id).concat(q.id);
        if (todo.length === 1 && todo[0] === q) toast("This is the only one left.");
        next(); again();
      }),
      move("Doesn't apply", false, () => { setAnswer(t, q, { na: true, ticked: false }); next(); redraw(); }));
    if (options.length && !found && !typing && !reasoned) seconds.append(move("Something else", false, () => { Object.assign(ui, fresh(), { mode: "other", focus: true }); again(); }));
  }
  wrap.append(card, seconds);
  if (later) wrap.append(el("p", "pq-later", laterLine(later)));

  // the client questions can be sent from here; the whole list of them is under "See all questions"
  const open = clientOpen(t, live(t).filter((x) => blockOf(x) === "client"));
  if (which === "office" && open.length) {
    const client = el("div", "pq-client");
    client.append(actions.clientForm ? formButton(t, toast, again, actions) : copyButton(t, open, toast));
    if (uncopied && uncopied.id === t.id) client.append(formLine(t, toast, again, actions));
    wrap.append(client);
  }
  return wrap;
}

// a reasoning question: the reasons with something in the job's files first, then the rest, one short point, Done
function reasonParts(card, q, options, answer, ui, keep, mic) {
  const saved = splitReason(options, answer);
  ui.chosen ||= saved.chosen;
  ui.also ??= saved.also;
  const facts = (o) => (Array.isArray(q.evidence) ? q.evidence : []).filter((e) => e && e.o === o && typeof e.fact === "string" && e.fact.trim());
  const done = bigButton("Done", () => keep(joinReason(options, ui.chosen, ui.also)), "btn-primary");
  let waiting = false;   // spoken words still to come
  const check = () => { done.disabled = waiting || !joinReason(options, ui.chosen, ui.also); };
  const option = (o) => {
    const b = bigButton("", () => {
      ui.chosen = ui.chosen.includes(o) ? ui.chosen.filter((x) => x !== o) : [...ui.chosen, o];
      mark(); check();
    }, "pq-option pq-reason");
    const label = el("span");
    const mark = () => { const on = ui.chosen.includes(o); b.setAttribute("aria-pressed", on); label.textContent = on ? `✓ ${o}` : o; };
    mark();
    b.append(label, ...facts(o).map((e) => el("span", "pq-fact",
      typeof e.source === "string" && e.source.trim() ? `${e.fact.trim()} (${e.source.trim()})` : e.fact.trim())));
    return b;
  };
  const found = options.filter((o) => facts(o).length), rest = options.filter((o) => !facts(o).length);
  card.append(el("p", "pq-from", "Choose all that apply, then press Done."));
  for (const [title, list] of [["Found in the job's files", found], ["Not found in the files: choose only if you know it's true", rest]]) {
    if (!list.length) continue;
    const part = el("div", "pq-options"); part.setAttribute("role", "group");
    part.setAttribute("aria-label", found.length ? title : "Reasons");
    if (found.length) part.append(el("p", "pq-part", title));
    part.append(...list.map(option));
    card.append(part);
  }
  const point = () => {
    const wrap = el("div", "pq-point");
    const lab = el("label", "pq-part", "A short point, in your words"); lab.htmlFor = "pq-point";
    const input = el("input"); input.id = "pq-point"; input.type = "text"; input.maxLength = 200; input.value = ui.also;
    input.oninput = () => { ui.also = input.value; check(); };
    input.onkeydown = (e) => { if (e.key === "Enter" && !done.disabled) { e.preventDefault(); done.click(); } };
    const speakHere = mic(input, (on) => { waiting = on; check(); });
    wrap.append(lab, input, ...(speakHere ? [speakHere] : []));
    return { wrap, input };
  };
  if (ui.also) ui.addPoint = true;
  if (ui.addPoint) card.append(point().wrap);
  else {
    const add = el("button", "btn btn-quiet pq-add", "Add a short point"); add.type = "button";
    add.onclick = () => { ui.addPoint = true; const p = point(); add.replaceWith(p.wrap); p.input.focus(); };
    card.append(add);
  }
  check();
  card.append(done);
}

// ---------------- tucked away: the surveyor's site visit notes (read by the agent overnight) and "Not needed" ----------------
export const MAX_VISIT_NOTES = 20000;
function more(t, ui, save, toast, me, actions) {
  const d = el("details", "pack-more"); d.open = ui.more;
  d.append(el("summary", null, "More"), visitNotes(t, save, toast, actions));
  d.ontoggle = () => { ui.more = d.open; if (d.open) d.querySelector("textarea").dispatchEvent(new Event("grow")); };
  // already written, or not needed for this job: it leaves the Reports page (the morning run will not bring it back)
  const s = packState(t);
  if (!s.draft) {
    const skip = el("button", "btn pack-skip", "Not needed: already written or not for this job"); skip.type = "button";
    skip.onclick = () => {
      if (!confirm(`Take the ${spec(t).report} for ${t.job_ref} off the Reports page? It will not come back.`)) return;
      s.dismissed = { by: me, at: new Date().toISOString() }; save(); toast(`${spec(t).report}, ${t.job_ref}: taken off the Reports page.`);
      location.hash = "reports";
    };
    d.append(skip);
  }
  return d;
}
function visitNotes(t, save, toast, actions) {
  const s = packState(t);
  const box = el("section", "pack-visit");
  const head = el("div", "pack-visit-head");
  const lab = el("label", "pack-visit-lab", "Site visit notes"); lab.htmlFor = "pack-visit-notes";
  const status = el("span", "pack-saved"); status.setAttribute("aria-live", "polite");
  head.append(lab, status);
  const help = el("p", "pack-help", "Type what you saw and were told on site. The agent reads these overnight and fills in what it can.");
  help.id = "pack-visit-help";
  const ta = el("textarea"); ta.id = "pack-visit-notes"; ta.rows = 4; ta.maxLength = MAX_VISIT_NOTES;
  ta.value = s.visit_notes || ""; ta.disabled = !!s.draft; ta.setAttribute("aria-describedby", "pack-visit-help");
  ta.placeholder = "For example: barn in good order, roof replaced 2019. Owner says used for lambing until 2021.";
  const grow = () => { if (!ta.scrollHeight) return; ta.style.height = "auto"; ta.style.height = `${Math.min(ta.scrollHeight + ta.offsetHeight - ta.clientHeight, 480)}px`; };
  ta.addEventListener("grow", grow);
  requestAnimationFrame(grow);
  ta.oninput = () => {
    s.visit_notes = ta.value; grow();
    status.textContent = "Saving…"; status.className = "pack-saved";
    Promise.resolve(save()).then((ok) => {
      if (s.visit_notes !== ta.value) return;   // still typing: the next save says
      status.textContent = ok === false ? "Not saved" : "Saved";
      status.className = "pack-saved" + (ok === false ? " is-error" : " is-ok");
    });
  };
  box.append(head, help, ta);
  const mic = speak(t, actions, "visit", ta, { toast, label: "Site visit notes" });
  if (mic) box.append(mic);
  return box;
}

// ---------------- the Draft report button: manual, only when everything is in ----------------
const when = (iso) => new Date(iso).toLocaleString("en-GB", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
function draftBar(t, pr, save, again, toast, me) {
  const s = packState(t), left = pr.qAll - pr.qDone + pr.pAll - pr.pDone;
  const wrap = el("div", "pack-draft" + (s.draft ? " is-asked" : pr.ready ? " is-ready" : ""));
  const text = el("p", "pack-status");
  const btn = el("button", "btn btn-go", "Draft report"); btn.type = "button";

  if (s.draft) {
    text.textContent = `Drafting asked for by ${s.draft.by || "someone"} on ${when(s.draft.at)}. The draft is saved to the job folder as "${t.job_ref} - ${spec(t).report} - DRAFT.docx", with the handover sheet. The pack is locked until then.`
      + (left ? ` ${left} new ${left === 1 ? "question or photo has" : "questions or photos have"} been added since. To answer, press Cancel the request, then ask again.` : "");
    const cancel = el("button", "btn", "Cancel the request"); cancel.type = "button";
    cancel.onclick = () => { delete s.draft; save(); again(); toast("Drafting request cancelled. The pack can be changed again."); };
    wrap.append(text, cancel);
    return wrap;
  }
  btn.disabled = !pr.ready;
  text.textContent = pr.ready
    ? "Everything is in: every question is answered or not applicable, and every photo is in or marked as can't get."
    : `${left} to go before you can draft.`;
  if (!pr.ready) btn.title = `${left} still to do`;

  const confirmBox = el("div", "pack-confirm"); confirmBox.hidden = true; confirmBox.setAttribute("role", "alertdialog");
  const na = live(t).filter((q) => packState(t).answers[q.id]?.na).length;
  const cant = Object.values(s.photos).filter((p) => p.na).length;
  confirmBox.append(el("strong", null, `Are you sure you want to draft the ${spec(t).report} now?`),
    el("p", null, `The drafter uses the answers and photos exactly as they are${na || cant ? ` (${[na && `${na} questions not applicable`, cant && `${cant} photos can't get`].filter(Boolean).join(", ")})` : ""}. The pack is locked while it drafts. It runs tonight after the daily scan.`));
  const yes = el("button", "btn btn-go", "Yes, draft it"); yes.type = "button";
  const no = el("button", "btn btn-quiet", "Not yet"); no.type = "button";
  const row = el("div", "pack-confirm-btns"); row.append(yes, no); confirmBox.append(row);

  btn.onclick = () => { if (!pr.ready) return; confirmBox.hidden = false; btn.hidden = true; yes.focus(); };
  no.onclick = () => { confirmBox.hidden = true; btn.hidden = false; btn.focus(); };
  yes.onclick = () => {
    const ids = ["visit", ...live(t).flatMap((q) => [`q:${q.id}`, `p:${q.id}`])];   // a question no longer asked cannot hold this up
    const waiting = ids.map((id) => speechBusy(speechKey(t, id))).find(Boolean);
    if (waiting) return toast(`What you said for ${waiting} is not in its box yet. Finish that first.`);
    if (!packProgress(t).ready) { again(); return toast("Something has changed. Check the answers, then draft."); }
    s.draft = { by: me, at: new Date().toISOString(), status: "asked" }; save(); again(); toast(`Drafting asked for: ${spec(t).report}, ${t.job_ref}.`);
  };
  wrap.append(text, btn, confirmBox);
  return wrap;
}

// A progress bar: ticked in the firm's colour (green when all done), then answered by the agent but not yet ticked
// in orange, with a line saying how many the agent filled in
export function progressMeter(label, done, all, agent = 0, tag = "div") {
  const pct = (n) => `${all ? (n / all) * 100 : 0}%`;
  const m = el(tag, "pack-meter" + (done === all ? " full" : ""));
  const track = el("span", "track"), fill = el("span", "fill"); fill.style.width = pct(done); track.append(fill);
  if (agent) { const a = el("span", "fill fill-agent"); a.style.width = pct(agent); track.append(a); }
  m.append(el("span", "lbl", `${label} ${done}/${all}`), track);
  if (agent) m.append(el("span", "lbl-agent", `${agent}/${all} filled in by the agent: check and tick`));
  return m;
}

function questions(t, redraw, save, toast, again, actions = {}) {
  const wrap = el("div", "pack-q");
  const all = live(t), isPlanned = planned(all);
  if (isPlanned) wrap.append(el("p", "pack-summary", planSummary(t)));
  for (const [g, blockTitle, blockHelp] of BLOCKS) {
    const [title, help] = g === "people" && !isPlanned ? OLD_PEOPLE : [blockTitle, blockHelp];
    const qs = all.filter((q) => blockOf(q) === g);
    if (!qs.length) continue;
    const sec = el("section", "pack-group");
    const head = el("div", "pack-group-head");
    head.append(el("h4", null, title));
    if (g === "client") {
      head.append(copyButton(t, qs, toast));
      if (actions.clientForm) head.append(formButton(t, toast, again, actions));
    }
    sec.append(head, el("p", "pack-help", help));
    if (g === "client") {
      const line = formLine(t, toast, again, actions);
      if (line) sec.append(line);
    }
    const list = el("ol", "pack-list");
    for (const q of qs) list.append(questionRow(t, q, redraw, save, toast, actions));
    sec.append(list);
    wrap.append(sec);
  }
  return wrap;
}

// client questions still to be answered now (ones that wait for later are not sent)
const clientOpen = (t, qs) => qs.filter((q) => !q.later && applies(t, q) && isOpen(t, q));
// the first unanswered question that decides which client questions are asked: until it is answered the client would be
// sent a list with some missing, so it is answered before the questions or the link are copied
export function clientWaitsOn(t) {
  const all = (spec(t) || t).questions || [];
  const asked = (q) => q.who === "client" || (q.get || []).some?.((s) => s?.from === "client_form");
  for (const q of all) {
    if (q.judgement || q.later || !asked(q) || !q.only || typeof q.only !== "object") continue;
    const other = all.find((x) => x.id !== q.id && Object.keys(q.only).includes(x.id) && applies(t, x) && isOpen(t, x));
    if (other) return other;
  }
  return null;
}
const waitText = (q) => `First answer "${q.q}". It decides what the client is asked.`;
function copyButton(t, qs, toast) {
  const copy = el("button", "btn btn-small", "Copy the questions to ask"); copy.type = "button";
  copy.onclick = async () => {
    const wait = clientWaitsOn(t);
    if (wait) return toast(waitText(wait));
    const open = clientOpen(t, qs);
    if (!open.length) return toast("No client questions to ask at the moment.");
    const text = open.map((q, i) => `${i + 1}. ${q.q}`).join("\n");
    try { await navigator.clipboard.writeText(text); toast(`${open.length} questions copied. Paste them into your email.`); }
    catch { toast("Couldn't copy. Select the questions and copy them by hand."); }
  };
  return copy;
}

// ---------------- the client form: a private link the client opens to answer the client questions ----------------
const dayOf = (iso) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

// "Client form: sent 12 Dec 2026 by Jessica, answered 14 Dec 2026", or null when there is no form
export function formSummary(f) {
  if (!f) return null;
  const parts = [`Client form: sent ${dayOf(f.created_at)} by ${f.created_by || "someone"}`];
  parts.push(f.submitted_at ? `answered ${dayOf(f.submitted_at)}` : "not answered yet");
  if (f.status === "closed") parts.push(`closed${f.closed_at ? ` ${dayOf(f.closed_at)}` : ""}`);
  return parts.join(", ");
}

function formButton(t, toast, again, actions) {
  const b = el("button", "btn btn-small", "Copy client form link"); b.type = "button";
  b.disabled = !!packState(t).draft;
  b.title = "A private page where the client answers these questions themselves. Nothing is emailed.";
  b.onclick = async () => {
    const wait = t.client_form?.status !== "open" && clientWaitsOn(t);   // a form already out keeps its questions
    if (wait) return toast(waitText(wait));
    b.disabled = true;
    try {
      const { form, link } = await actions.clientForm(t, "open");
      if (form) t.client_form = form;
      try { await navigator.clipboard.writeText(link); uncopied = null; toast("Link copied: send it to the client yourself"); }
      catch { uncopied = { id: t.id, link }; toast("Couldn't copy. Copy the link from the box below."); }
      again();
    } catch (err) { toast(err.message || "The client form could not be made. Try again."); b.disabled = false; }
  };
  return b;
}

function formLine(t, toast, again, actions) {
  const f = t.client_form, text = formSummary(f);
  if (!text && !(uncopied && uncopied.id === t.id)) return null;
  const p = el("p", "pack-form");
  if (text) p.append(el("span", null, `${text}.`));
  if (f && f.status === "open" && actions.clientForm) {
    const close = el("button", "link-btn", "Close the form"); close.type = "button";
    close.title = "The client can no longer change their answers. Answers already in stay.";
    close.onclick = async () => {
      if (!confirm("Close the client form? The client will no longer be able to change their answers.")) return;
      try { const { form } = await actions.clientForm(t, "close"); t.client_form = form || { ...f, status: "closed" }; toast("Client form closed."); again(); }
      catch (err) { toast(err.message || "The client form could not be closed. Try again."); }
    };
    p.append(" ", close);
  }
  if (uncopied && uncopied.id === t.id) {
    const box = el("input", "pack-form-link"); box.type = "text"; box.readOnly = true; box.value = uncopied.link;
    box.setAttribute("aria-label", "The client form link: copy it and send it to the client yourself");
    box.onfocus = () => box.select();
    p.append(box);
  }
  return p;
}

function questionRow(t, q, redraw, save, toast, actions) {
  const s = packState(t), a = answerOf(t, q);
  const set = (patch) => setAnswer(t, q, patch);
  const li = el("li", "pack-row" + (a.na ? " is-na" : a.ticked && a.answer.trim() ? " is-done" : ""));
  const box = el("input"); box.type = "checkbox"; box.checked = a.ticked; box.disabled = a.na;
  box.id = `pq-${q.id}`; box.setAttribute("aria-label", `Confirm: ${q.q}`);
  const body = el("div", "pack-row-body");
  const lab = el("label", "pack-q-text", q.q); lab.htmlFor = `pq-${q.id}-a`;
  const input = el("textarea"); input.id = `pq-${q.id}-a`; input.rows = 1; input.value = a.answer; input.disabled = a.na;
  input.placeholder = q.hint || "Answer";
  const grow = () => { input.style.height = "auto"; input.style.height = `${input.scrollHeight}px`; };
  requestAnimationFrame(grow);
  input.oninput = () => { set({ answer: input.value, ticked: false }); box.checked = false; li.classList.remove("is-done"); grow(); save(); };
  body.append(lab, input);
  const meta = el("div", "pack-row-meta");
  if (q.later) meta.append(el("span", "pack-who", "Asked later"));
  if (q.judgement) meta.append(el("span", "pack-who", "Surveyor to decide"));
  else if (q.who === "surveyor" && q.status === "ask") meta.append(el("span", "pack-who", "Surveyor"));
  if (s.answers[q.id]?.from === "client form" && s.answers[q.id].answer === a.answer) {
    const tag = el("span", "pack-from", "From the client form");
    if (s.answers[q.id].at) tag.title = `The client answered on ${dayOf(s.answers[q.id].at)}`;
    meta.append(tag);
  } else if (q.source) meta.append(el("span", "pack-src", `Source: ${q.source}`));
  const na = el("button", "link-btn", a.na ? "Needed after all" : "Not applicable"); na.type = "button";
  na.onclick = () => { set({ na: !a.na, ticked: false }); redraw(); };
  meta.append(na);
  const mic = !a.na && speak(t, actions, `q:${q.id}`, input,
    { toast, label: named(q), small: true, busyChange: (on) => { box.disabled = on; na.disabled = on; } });
  // leaving an edited box redraws the list, but not on the way to its own Speak button, which would be replaced
  input.onchange = !mic ? () => redraw() : () => setTimeout(() => { if (!mic.contains(document.activeElement)) redraw(); });
  if (mic) body.append(mic);
  body.append(meta);
  // the agent's research note is for staff only (the client form never gets it); older packs had it in the hint
  if (typeof q.note === "string" && q.note.trim()) body.append(el("p", "pack-tried pack-note", `Agent note: ${q.note.trim()}`));
  // what the agent tried before asking a person
  if (q.status === "ask" && q.tried?.length) body.append(el("p", "pack-tried", `Tried: ${q.tried.join("; ")}`));
  box.onchange = () => {
    if (box.checked && !input.value.trim()) { box.checked = false; input.focus(); input.placeholder = "Fill this in first, then tick"; return; }
    set({ ticked: box.checked, answer: input.value }); redraw();
    requestAnimationFrame(() => document.getElementById(`pq-${q.id}`)?.focus());
  };
  li.append(box, body);
  return li;
}

// actions.uploadPhoto(t, copy, thumbJpeg, name) -> ref and actions.photoUrl(t, ref, thumb) -> address (live only)
function photos(t, redraw, toast, actions = {}) {
  const s = packState(t), visit = spec(t).visit || {};
  const upload = actions.uploadPhoto ? (copy, small, name) => actions.uploadPhoto(t, copy, small, name) : null;
  const wrap = el("div", "pack-p");
  const intro = el("p", "pack-help");
  intro.textContent = `Drop all the visit photos in the tray, then drag each one into its slot, or drop a photo straight onto a slot. ${visit.date ? `The visit was on ${fmtDay(visit.date)}. ` : ""}Each photo's date and place are checked against the visit.`;
  wrap.append(intro);

  // the tray: every photo dropped in but not yet placed
  const tray = el("div", "pack-tray");
  const trayIn = el("input"); trayIn.type = "file"; trayIn.accept = "image/*"; trayIn.multiple = true; trayIn.hidden = true;
  const add = async (files) => {
    const imgs = [...files].filter((f) => f.type.startsWith("image/") || /\.(heic|heif|jpe?g|png)$/i.test(f.name));
    if (!imgs.length) return;
    toast(`${upload ? "Reading and saving" : "Reading"} ${imgs.length} ${imgs.length === 1 ? "photo" : "photos"}…`);
    for (const f of imgs) {
      // already in the tray: not read or saved again, unless saving it on the board failed last time
      const had = s.tray.find((x) => x.key === photoKey(f));
      if (had && (had.ref || !upload)) continue;
      const p = await photoFrom(f, visit, upload);
      s.tray = s.tray.filter((x) => x !== had).concat(p);
    }
    redraw();
  };
  trayIn.onchange = () => add(trayIn.files);
  dropTarget(tray, (e) => add(e.dataTransfer.files));
  const trayHead = el("div", "pack-tray-head");
  const pick = el("button", "btn btn-small", "Add photos"); pick.type = "button"; pick.onclick = () => trayIn.click();
  trayHead.append(el("strong", null, s.tray.length ? `${s.tray.length} not placed yet` : "Drop the visit photos here"), pick);
  tray.append(trayHead, trayIn);
  if (s.tray.length) {
    const strip = el("ul", "pack-strip");
    for (const p of s.tray) {
      const li = el("li");
      const b = el("button", "pack-thumb" + (picked === p.key ? " is-picked" : "")); b.type = "button"; b.draggable = true;
      b.setAttribute("aria-pressed", picked === p.key); b.setAttribute("aria-label", `${p.name}. Choose, then choose a slot to place it.`);
      b.append(img(p, t, actions));
      if (p.warn.length) b.append(el("span", "pack-warn-dot", "!"));
      b.title = [p.name, ...p.warn].join("\n");
      b.onclick = () => { picked = picked === p.key ? null : p.key; redraw(); };
      b.ondragstart = (e) => { e.dataTransfer.setData("text/x-pack-photo", p.key); e.dataTransfer.effectAllowed = "move"; };
      li.append(b); strip.append(li);
    }
    tray.append(strip);
    if (picked) tray.append(el("p", "pack-help", "Now choose the slot this photo belongs in."));
  }
  wrap.append(tray);

  // the slots, grouped by area
  const areas = [...new Set(spec(t).photos.map((p) => p.area))];
  for (const area of areas) {
    const sec = el("section", "pack-group");
    sec.append(el("h4", null, area));
    const grid = el("ul", "pack-slots");
    for (const slot of spec(t).photos.filter((p) => p.area === area)) grid.append(slotItem(t, slot, redraw, upload, actions));
    sec.append(grid); wrap.append(sec);
  }
  return wrap;
}

function slotItem(t, slot, redraw, upload, actions) {
  const s = packState(t), have = s.photos[slot.id];
  const li = el("li", "pack-slot" + (have?.na ? " is-na" : have?.warn?.length ? " has-warn" : have ? " is-done" : ""));
  const fileIn = el("input"); fileIn.type = "file"; fileIn.accept = "image/*"; fileIn.setAttribute("capture", "environment"); fileIn.hidden = true;
  const place = (p) => { if (s.photos[slot.id] && !s.photos[slot.id].na) s.tray.push(s.photos[slot.id]); s.photos[slot.id] = p; s.tray = s.tray.filter((x) => x.key !== p.key); picked = null; redraw(); };
  fileIn.onchange = async () => { if (fileIn.files[0]) place(await photoFrom(fileIn.files[0], spec(t).visit, upload)); };

  const drop = el("button", "pack-drop"); drop.type = "button";
  if (have && !have.na) {
    drop.append(img(have, t, actions));
    drop.setAttribute("aria-label", `${slot.shot}: ${have.name}. Choose to replace it.`);
  } else {
    drop.append(el("span", "pack-drop-hint", have?.na ? "Can't get" : picked ? "Place the chosen photo here" : "Drop a photo, or choose"));
    drop.setAttribute("aria-label", `${slot.shot}: no photo yet.`);
  }
  drop.onclick = () => {
    const p = picked && s.tray.find((x) => x.key === picked);
    if (p) place(p); else fileIn.click();
  };
  dropTarget(drop, async (e) => {
    const key = e.dataTransfer.getData("text/x-pack-photo");
    const p = key && s.tray.find((x) => x.key === key);
    if (p) return place(p);
    const f = [...e.dataTransfer.files][0];
    if (f) place(await photoFrom(f, spec(t).visit, upload));
  });

  const body = el("div", "pack-slot-body");
  body.append(el("strong", null, slot.shot));
  if (slot.why) body.append(el("span", "pack-why", slot.why));
  if (have && !have.na) {
    body.append(el("span", "pack-file", have.name + (have.taken ? `, ${fmtDay(have.taken)}` : "") + (have.dir != null ? `, facing ${compass(have.dir)}` : "")));
    for (const w of have.warn) body.append(el("span", "pack-warn", w));
  }
  if (have?.na) body.append(el("span", "pack-warn", `Can't get: ${have.reason}`));
  const acts = el("div", "pack-slot-acts");
  if (have) {
    const undo = el("button", "link-btn", have.na ? "We can get it after all" : "Take it out"); undo.type = "button";
    // taking a photo out leaves its saved copy on the board (nothing there is deleted)
    undo.onclick = () => { if (!have.na) s.tray.push(have); delete s.photos[slot.id]; redraw(); };
    acts.append(undo);
    if (have.ref && actions.photoUrl) {
      const full = el("a", "link-btn", "Open full size"); full.href = actions.photoUrl(t, have.ref); full.target = "_blank"; full.rel = "noopener";
      acts.append(full);
    }
  } else {
    const cant = el("button", "link-btn", "Can't get this"); cant.type = "button";
    cant.onclick = () => {
      const reason = prompt(`Why can't we get "${slot.shot}"? The surveyor will see this.`);
      if (reason?.trim()) { s.photos[slot.id] = { na: true, reason: reason.trim() }; redraw(); }
    };
    acts.append(cant);
  }
  body.append(acts);
  li.append(drop, body, fileIn);
  return li;
}

// the preview: this page's own, else the one saved on the board (or the reading copy if the preview was not saved)
function img(p, t, actions = {}) {
  const saved = !p.thumb && p.ref && actions.photoUrl;
  if (!p.thumb && !saved) return el("span", "pack-noprev", p.name.split(".").pop().toUpperCase());
  const i = el("img"); i.alt = ""; i.loading = "lazy";
  if (saved) { i.src = actions.photoUrl(t, p.ref, true); i.onerror = () => { i.onerror = null; i.src = actions.photoUrl(t, p.ref); }; }
  else i.src = p.thumb;
  return i;
}
const compass = (d) => ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"][Math.round(((d % 360) + 360) % 360 / 45) % 8];

function dropTarget(node, onDrop) {
  node.addEventListener("dragover", (e) => { e.preventDefault(); node.classList.add("is-over"); });
  node.addEventListener("dragleave", () => node.classList.remove("is-over"));
  node.addEventListener("drop", (e) => { e.preventDefault(); node.classList.remove("is-over"); onDrop(e); });
}

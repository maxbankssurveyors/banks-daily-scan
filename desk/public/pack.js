// The report pack: everything the drafter needs before it writes a report, on the task's sheet.
// The agent lists the questions for this job and report (pre-filling what it found, with the source) and the
// photos it needs (one named slot per shot). Staff tick each answer, fill the rest, and drop photos into slots.
// The report is drafted only when every question is ticked (or N/A) and every photo slot is filled (or can't be got).
//
// task.pack:       { report, visit: {date, lat, lng, radius_m}, questions: [{id, group, q, hint, answer, source}],
//                    photos: [{id, area, shot, why}] }   written by the agent
//                  planned packs also carry, per question: status (found | check | ask), who (office | surveyor | client),
//                  judgement (surveyor to decide), tried ([why each source gave nothing], on asks); and
//                  plan: {at, found, check, ask: {office, surveyor, client}, done}. Old packs have only group.
// task.pack_state: { answers: {qid: {answer, ticked, na}}, photos: {slotId: photo|{na, reason}}, tray: [photo] }
//                  what the team has done. photo = {key, name, thumb, taken, lat, lng, dir, warn: [..]}

// The three blocks of the Questions tab. Planned packs say who answers; old packs keep their old office wording.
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
  const qs = (spec(t) || t).questions || [];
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

// drafting asked for, and still valid (everything is in)
export function drafting(t) { const pr = packProgress(t); return !!(pr && pr.ready && packState(t).draft); }

export function packProgress(t) {
  if (!spec(t)) return null;
  const s = packState(t);
  const done = (q) => { const a = answerOf(t, q); return a.na || (a.ticked && a.answer.trim()); };
  const qDone = spec(t).questions.filter(done).length;
  // answered by the agent (or the master) and not ticked yet: staff still check and tick these
  const qAgent = spec(t).questions.filter((q) => !done(q) && String(q.answer || "").trim() && answerOf(t, q).answer.trim()).length;
  const pDone = spec(t).photos.filter((p) => s.photos[p.id]).length;
  const qAll = spec(t).questions.length, pAll = spec(t).photos.length;
  return { qDone, qAgent, qAll, pDone, pAll, ready: qDone === qAll && pDone === pAll };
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
async function thumbOf(file) {
  try {
    const img = await createImageBitmap(file);
    const k = Math.min(1, 360 / Math.max(img.width, img.height));
    const c = document.createElement("canvas"); c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
    c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
    return c.toDataURL("image/jpeg", 0.72);
  } catch { return null; }   // HEIC and the like: no preview in this browser, the file still counts
}
async function photoFrom(file, visit) {
  const [x, thumb] = await Promise.all([readExif(file), thumbOf(file)]);
  const warn = [];
  if (!x.taken) warn.push("No date in the photo, so we can't tell it's from the visit.");
  else if (visit?.date && x.taken !== visit.date) warn.push(`Taken ${fmtDay(x.taken)}, but the visit was ${fmtDay(visit.date)}.`);
  if (x.lat == null) warn.push("No location in the photo. Turn on location for the camera.");
  else if (visit?.lat != null) {
    const m = metres(x, visit);
    if (m > (visit.radius_m || 500)) warn.push(`Taken ${m < 2000 ? Math.round(m) + " m" : (m / 1000).toFixed(1) + " km"} from the site.`);
  }
  return { key: `${file.name}|${file.size}|${file.lastModified}`, name: file.name, thumb, ...x, warn };
}

// ---------------- rendering ----------------
let picked = null;   // a tray photo chosen by click or keyboard, waiting to be placed in a slot

export function renderPack(t, root, save, toast, me = "") {
  if (!spec(t)) { root.hidden = true; root.replaceChildren(); return; }
  const again = () => renderPack(t, root, save, toast, me);
  root.hidden = false;
  const s = packState(t);
  const tab = root.dataset.tab || "questions";
  root.replaceChildren();
  picked = picked && s.tray.some((p) => p.key === picked) ? picked : null;

  const pr = packProgress(t);
  const head = el("div", "pack-head");
  const h = el("h3", null, `What we need before drafting the ${spec(t).report}`);
  const bar = el("div", "pack-bars");
  bar.append(progressMeter("Questions", pr.qDone, pr.qAll, pr.qAgent), progressMeter("Photos", pr.pDone, pr.pAll));
  head.append(h, bar);
  root.append(head, draftBar(t, pr, save, again, toast, me));

  const tabs = el("div", "pack-tabs"); tabs.setAttribute("role", "tablist");
  for (const [k, label, n] of [["questions", "Questions", `${pr.qDone}/${pr.qAll}`], ["photos", "Photos", `${pr.pDone}/${pr.pAll}`]]) {
    const b = el("button", null, label); b.type = "button"; b.setAttribute("role", "tab"); b.setAttribute("aria-selected", tab === k);
    b.append(el("span", "n", n));
    b.onclick = () => { root.dataset.tab = k; again(); };
    tabs.append(b);
  }
  root.append(tabs);
  const redraw = () => { save(); again(); };
  // once drafting is asked for, the pack is locked so the draft matches what was sent
  const body = el("fieldset", "pack-body"); body.disabled = !!s.draft;
  if (s.draft) body.classList.add("is-locked");
  body.append(tab === "questions" ? questions(t, redraw, save, toast) : photos(t, redraw, toast));
  root.append(body);
}

// ---------------- the Draft report button: manual, only when everything is in ----------------
const when = (iso) => new Date(iso).toLocaleString("en-GB", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
function draftBar(t, pr, save, again, toast, me) {
  const s = packState(t), left = pr.qAll - pr.qDone + pr.pAll - pr.pDone;
  if (s.draft && !pr.ready) { delete s.draft; save(); }   // a request only stands while everything is in
  const wrap = el("div", "pack-draft" + (s.draft ? " is-asked" : pr.ready ? " is-ready" : ""));
  const text = el("p", "pack-status");
  const btn = el("button", "btn btn-go", "Draft report"); btn.type = "button";

  if (s.draft) {
    text.textContent = `Drafting asked for by ${s.draft.by || "someone"} on ${when(s.draft.at)}. The draft is saved to the job folder as "${t.job_ref} - ${spec(t).report} - DRAFT.docx", with the handover sheet. The pack is locked until then.`;
    const cancel = el("button", "btn", "Cancel the request"); cancel.type = "button";
    cancel.onclick = () => { delete s.draft; save(); again(); toast("Drafting request cancelled. The pack can be changed again."); };
    wrap.append(text, cancel);
    return wrap;
  }
  btn.disabled = !pr.ready;
  text.textContent = pr.ready
    ? "Everything is in: every question is answered or not applicable, and every photo is in or marked as can't get."
    : `Draft report unlocks once every question is ticked (or marked not applicable) and every photo is in (or marked can't get). ${left} to go.`;
  if (!pr.ready) btn.title = `${left} still to do`;

  const confirmBox = el("div", "pack-confirm"); confirmBox.hidden = true; confirmBox.setAttribute("role", "alertdialog");
  const na = spec(t).questions.filter((q) => packState(t).answers[q.id]?.na).length;
  const cant = Object.values(s.photos).filter((p) => p.na).length;
  confirmBox.append(el("strong", null, `Are you sure you want to draft the ${spec(t).report} now?`),
    el("p", null, `The drafter uses the answers and photos exactly as they are${na || cant ? ` (${[na && `${na} questions not applicable`, cant && `${cant} photos can't get`].filter(Boolean).join(", ")})` : ""}. The pack is locked while it drafts. It runs tonight after the daily scan.`));
  const yes = el("button", "btn btn-go", "Yes, draft it"); yes.type = "button";
  const no = el("button", "btn btn-quiet", "Not yet"); no.type = "button";
  const row = el("div", "pack-confirm-btns"); row.append(yes, no); confirmBox.append(row);

  // already written, or not needed for this job: it leaves the Reports page (the morning run will not bring it back)
  const skip = el("button", "btn btn-quiet pack-skip", "Not needed: already written or not for this job"); skip.type = "button";
  skip.onclick = () => {
    if (!confirm(`Take the ${spec(t).report} for ${t.job_ref} off the Reports page? It will not come back.`)) return;
    s.dismissed = { by: me, at: new Date().toISOString() }; save(); toast(`${spec(t).report}, ${t.job_ref}: taken off the Reports page.`);
    location.hash = "reports";
  };
  btn.onclick = () => { if (!pr.ready) return; confirmBox.hidden = false; btn.hidden = true; yes.focus(); };
  no.onclick = () => { confirmBox.hidden = true; btn.hidden = false; btn.focus(); };
  yes.onclick = () => { s.draft = { by: me, at: new Date().toISOString(), status: "asked" }; save(); again(); toast(`Drafting asked for: ${spec(t).report}, ${t.job_ref}.`); };
  wrap.append(text, btn, confirmBox, skip);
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

function questions(t, redraw, save, toast) {
  const wrap = el("div", "pack-q");
  const all = spec(t).questions, isPlanned = planned(all);
  if (isPlanned) wrap.append(el("p", "pack-summary", planSummary(t)));
  for (const [g, blockTitle, blockHelp] of BLOCKS) {
    const [title, help] = g === "people" && !isPlanned ? OLD_PEOPLE : [blockTitle, blockHelp];
    const qs = all.filter((q) => blockOf(q) === g);
    if (!qs.length) continue;
    const sec = el("section", "pack-group");
    const head = el("div", "pack-group-head");
    head.append(el("h4", null, title));
    if (g === "client") {
      const copy = el("button", "btn btn-small", "Copy the questions to ask"); copy.type = "button";
      copy.onclick = async () => {
        const open = qs.filter((q) => { const a = answerOf(t, q); return !a.na && !(a.ticked && a.answer.trim()); });
        if (!open.length) return toast("Every client question is answered.");
        const text = open.map((q, i) => `${i + 1}. ${q.q}`).join("\n");
        try { await navigator.clipboard.writeText(text); toast(`${open.length} questions copied. Paste them into your email.`); }
        catch { toast("Couldn't copy. Select the questions and copy them by hand."); }
      };
      head.append(copy);
    }
    sec.append(head, el("p", "pack-help", help));
    const list = el("ol", "pack-list");
    for (const q of qs) list.append(questionRow(t, q, redraw, save));
    sec.append(list);
    wrap.append(sec);
  }
  return wrap;
}

function questionRow(t, q, redraw, save) {
  const s = packState(t), a = answerOf(t, q);
  const set = (patch) => { s.answers[q.id] = { ...answerOf(t, q), ...patch }; };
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
  input.onchange = () => redraw();
  body.append(lab, input);
  const meta = el("div", "pack-row-meta");
  if (q.judgement) meta.append(el("span", "pack-who", "Surveyor to decide"));
  else if (q.who === "surveyor" && q.status === "ask") meta.append(el("span", "pack-who", "Surveyor"));
  if (q.source) meta.append(el("span", "pack-src", `Source: ${q.source}`));
  const na = el("button", "link-btn", a.na ? "Needed after all" : "Not applicable"); na.type = "button";
  na.onclick = () => { set({ na: !a.na, ticked: false }); redraw(); };
  meta.append(na);
  body.append(meta);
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

function photos(t, redraw, toast) {
  const s = packState(t), visit = spec(t).visit || {};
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
    toast(`Reading ${imgs.length} ${imgs.length === 1 ? "photo" : "photos"}…`);
    for (const f of imgs) { const p = await photoFrom(f, visit); if (!s.tray.some((x) => x.key === p.key)) s.tray.push(p); }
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
      b.append(img(p));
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
    for (const slot of spec(t).photos.filter((p) => p.area === area)) grid.append(slotItem(t, slot, redraw));
    sec.append(grid); wrap.append(sec);
  }
  return wrap;
}

function slotItem(t, slot, redraw) {
  const s = packState(t), have = s.photos[slot.id];
  const li = el("li", "pack-slot" + (have?.na ? " is-na" : have?.warn?.length ? " has-warn" : have ? " is-done" : ""));
  const fileIn = el("input"); fileIn.type = "file"; fileIn.accept = "image/*"; fileIn.setAttribute("capture", "environment"); fileIn.hidden = true;
  const place = (p) => { if (s.photos[slot.id] && !s.photos[slot.id].na) s.tray.push(s.photos[slot.id]); s.photos[slot.id] = p; s.tray = s.tray.filter((x) => x.key !== p.key); picked = null; redraw(); };
  fileIn.onchange = async () => { if (fileIn.files[0]) place(await photoFrom(fileIn.files[0], spec(t).visit)); };

  const drop = el("button", "pack-drop"); drop.type = "button";
  if (have && !have.na) {
    drop.append(img(have));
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
    if (f) place(await photoFrom(f, spec(t).visit));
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
    undo.onclick = () => { if (!have.na) s.tray.push(have); delete s.photos[slot.id]; redraw(); };
    acts.append(undo);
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

function img(p) {
  if (!p.thumb) return el("span", "pack-noprev", p.name.split(".").pop().toUpperCase());
  const i = el("img"); i.src = p.thumb; i.alt = ""; i.loading = "lazy"; return i;
}
const compass = (d) => ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"][Math.round(((d % 360) + 360) % 360 / 45) % 8];

function dropTarget(node, onDrop) {
  node.addEventListener("dragover", (e) => { e.preventDefault(); node.classList.add("is-over"); });
  node.addEventListener("dragleave", () => node.classList.remove("is-over"));
  node.addEventListener("drop", (e) => { e.preventDefault(); node.classList.remove("is-over"); onDrop(e); });
}

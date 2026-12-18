// All jobs: the master's Job cards tab as a searchable table, and each job's page laid out like its
// "00 Job card - <ref>.pdf" (the job context file in the job folder, cards/render.py). Rows use the master's own
// column names, so the live Worker can pass the Job cards row through unchanged.

import { agreementsSection } from "./agreements.js";

const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const lines = (v) => String(v || "").split("\n").map((l) => l.trim()).filter(Boolean);
// a YYYY-MM-DD date (or a date-time) -> a Date; anything else (the timeline's "Mar 2026", "early 2025") -> null
const day = (s) => { const m = /^\d{4}-\d{2}-\d{2}/.exec(String(s || "")); const x = m && new Date(`${m[0]}T12:00:00`); return x && !isNaN(x) ? x : null; };
// shown as on the PDF: "3 Dec 2026"; a date written another way is shown as written
const uk = (s) => (day(s) ? day(s).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : String(s || ""));
const money = (n) => (n == null || n === "" ? "" : "£" + Math.round(+n).toLocaleString("en-GB"));
const safeHref = (h) => { try { const u = new URL(h); return u.protocol === "https:" ? u.href : null; } catch { return null; } };

// the same kinds and colours as the PDF's timeline pills
const KIND = { CALL: ["Call", "#0F6E66"], EMAIL: ["Email", "#141D77"], FILE: ["File", "#6F6350"], MONDAY: ["Monday", "#6B2E8F"],
  TRACKER: ["Council", "#9A4A00"], INVOICE: ["Invoice", "#1E6B34"], VISIT: ["Visit", "#8A1C4A"], NOTE: ["Note", "#5B5068"] };
const ALIAS = { LUKE: "EMAIL", JESS: "EMAIL", MAIL: "EMAIL", PLANNING: "TRACKER", COUNCIL: "TRACKER", MEETING: "VISIT" };
const kind = (s) => { const k = ALIAS[String(s || "NOTE").toUpperCase()] || String(s || "NOTE").toUpperCase(); return KIND[k] ? k : "NOTE"; };
const CONFIDENCE = { high: "The evidence is clear and recent.", medium: "Check dates before acting on them.", low: "There is little evidence: check with the surveyor before acting." };

// ---------------- where each job is up to: one colour ----------------
// green done · gold waiting for the invoice to be paid (Xero shows money still due, or a bill from before Xero not
// yet confirmed paid) · red urgent (deadline in 7 days or passed) · orange in progress · grey on hold. Order matters:
// a job waiting to be paid is never "urgent". A bill still to send is work to do: in progress (or urgent).
export const PHASES = {
  urgent: { label: "Urgent", col: "#B42318" },
  doing: { label: "In progress", col: "#D9730D" },
  invoice: { label: "Waiting for invoice to be paid", col: "#B08D2E" },
  done: { label: "Done", col: "#1E7B3A" },
  hold: { label: "Quiet / on hold", col: "#7A7287" },
};
export function phaseOf(r, today) {
  const st = String(r["Job status"] || "").toLowerCase();
  if (st === "complete" || st === "completed") return "done";
  if (owes(r) || st === "awaiting payment" || st === "payment not confirmed") return "invoice";
  if (/^(on hold|paused|quiet|dormant)/.test(st)) return "hold";
  const dl = day(r.Deadline), now = today ? day(today) : new Date();   // today by default, so "urgent" is always current
  if (dl && (dl - now) / 864e5 <= 7) return "urgent";
  return "doing";
}
// money still owed on a job, as Xero shows it (the pipeline adds "Owed £" and "Unpaid invoices" to the row)
export const owes = (r) => +r["Owed £"] > 0 || (r["Unpaid invoices"] || []).length > 0;
const phasePill = (k) => { const p = PHASES[k], s = el("span", `phase phase-${k}`); s.append(el("i"), p.label); return s; };

// ---------------- the table ----------------
const ORDER = ["urgent", "doing", "invoice", "hold", "done"];
const COLS = [
  ["Job ref", "Job", (r) => r["Job ref"]],
  ["phase", "Up to", (r) => ORDER.indexOf(r._phase)],
  ["Client", "Client", (r) => r.Client],
  ["Job in short", "What", (r) => r["Job in short"]],
  ["Service", "Service", (r) => r.Service],
  ["Stage", "Stage", (r) => r.Stage],
  ["Surveyor", "Who", (r) => r.Surveyor],
  ["Fee £", "Fee", (r) => +r["Fee £"] || 0],
  ["Deadline", "Deadline", (r) => r.Deadline || "9999"],
  ["Updated", "Latest update", (r) => r.Updated || r["Last activity"] || ""],
];
// the Sort picker: the same keys as the column headings, plus the order each starts in (-1 newest or biggest first)
const SORTS = [["phase", "Where it's up to", 1], ["Updated", "Recently updated", -1], ["Deadline", "Deadline", 1], ["Job ref", "Job ref", 1]];
const refKey = (r) => { const m = String(r["Job ref"]).match(/^C(\d+)-(\d+)/); return m ? +m[1] * 1000 + +m[2] : 0; };

export const jobsUI = { q: "", status: "Active", service: "", who: "", phase: "", sort: "phase", dir: 1 };

// opts.onBoard(ref): the job's card on today's board or null; opts.priority(ref): make the job today's priority
export function renderJobs(root, jobs, open, today, opts = {}) {
  root.replaceChildren();
  for (const j of jobs) Object.defineProperty(j, "_phase", { value: phaseOf(j, today), configurable: true, enumerable: false });
  const ui = jobsUI;
  const bar = el("div", "jobs-bar");
  const search = el("label", "search jobs-search");
  const q = el("input"); q.type = "search"; q.placeholder = "Search every job: ref, client, place, stage, anything"; q.value = ui.q; q.autocomplete = "off";
  search.append(el("span", "sr", "Search jobs"), q);
  const pick = (label, key, values) => {
    const l = el("label", "jobs-pick"); l.append(el("span", null, label));
    const s = el("select"); s.append(new Option("All", ""), ...values.map((v) => new Option(v, v))); s.value = ui[key];
    s.onchange = () => { ui[key] = s.value; draw(); };
    l.append(s); return l;
  };
  const uniq = (k) => [...new Set(jobs.map((j) => j[k]).filter(Boolean))].sort();
  const sortBox = el("label", "jobs-pick"); sortBox.append(el("span", null, "Sort"));
  const sortSel = el("select"); sortSel.append(...SORTS.map(([k, label]) => new Option(label, k)));
  sortSel.onchange = () => { const s = SORTS.find((x) => x[0] === sortSel.value); ui.sort = s[0]; ui.dir = s[2]; draw(); };
  sortBox.append(sortSel);
  bar.append(search, pick("Status", "status", uniq("Job status")), pick("Service", "service", uniq("Service")), pick("Who", "who", uniq("Surveyor")), sortBox);
  // the colour key doubles as a filter: click a colour to show only those jobs
  const key = el("div", "phase-key"); key.setAttribute("role", "group"); key.setAttribute("aria-label", "Show jobs by where they're up to");
  const count = el("p", "jobs-count");
  const wrap = el("div", "jobs-table-wrap");
  const table = el("table", "jobs-table");
  const thead = el("thead"), tr = el("tr");
  for (const [key, label] of COLS) {
    const th = el("th"); th.scope = "col";
    const b = el("button", null, label); b.type = "button";
    b.onclick = () => { ui.dir = ui.sort === key ? -ui.dir : key === "Updated" || key === "Fee £" ? -1 : 1; ui.sort = key; draw(); };
    th.append(b); tr.append(th);
  }
  if (opts.priority) { const th = el("th", null, "Today"); th.scope = "col"; tr.append(th); }
  thead.append(tr);
  const tbody = el("tbody");
  table.append(thead, tbody); wrap.append(table);
  root.append(bar, key, count, wrap);

  let t;
  q.oninput = () => { clearTimeout(t); t = setTimeout(() => { ui.q = q.value.trim(); draw(); }, 120); };

  function draw() {
    const words = ui.q.toLowerCase().split(/\s+/).filter(Boolean);
    const base = jobs.filter((r) => (!ui.status || r["Job status"] === ui.status) && (!ui.service || r.Service === ui.service) && (!ui.who || r.Surveyor === ui.who)
      && (!words.length || words.every((w) => JSON.stringify(r).toLowerCase().includes(w))));
    const rows = base.filter((r) => !ui.phase || r._phase === ui.phase);
    key.replaceChildren(...ORDER.map((k) => {
      const b = el("button", null); b.type = "button"; b.append(phasePill(k), el("b", null, String(base.filter((r) => r._phase === k).length)));
      b.setAttribute("aria-pressed", String(ui.phase === k));
      b.onclick = () => { ui.phase = ui.phase === k ? "" : k; draw(); };
      return b;
    }));
    const col = COLS.find((c) => c[0] === ui.sort);
    rows.sort((a, b) => {
      if (ui.sort === "Job ref") return (refKey(a) - refKey(b)) * ui.dir;
      const x = col[2](a), y = col[2](b);
      return (typeof x === "number" ? x - y : String(x || "").localeCompare(String(y || ""))) * ui.dir;
    });
    sortSel.value = SORTS.some((x) => x[0] === ui.sort) ? ui.sort : "";   // a heading sort not in the picker shows blank
    for (const th of thead.querySelectorAll("th")) {
      if (!COLS[th.cellIndex]) continue;   // the Today column does not sort
      const k = COLS[th.cellIndex][0];
      th.setAttribute("aria-sort", k === ui.sort ? (ui.dir > 0 ? "ascending" : "descending") : "none");
    }
    count.textContent = `${rows.length} of ${jobs.length} jobs` + (ui.status ? ` (${ui.status.toLowerCase()} only)` : "") + (ui.phase ? `, ${PHASES[ui.phase].label.toLowerCase()} only: click the colour again to show all` : "");
    tbody.replaceChildren(...rows.map((r) => {
      const row = el("tr"); row.tabIndex = 0;
      row.onclick = () => open(r["Job ref"]);
      row.onkeydown = (e) => { if (e.key === "Enter") open(r["Job ref"]); };
      const cells = [
        el("strong", null, r["Job ref"]), phasePill(r._phase), r.Client, r["Job in short"], r.Service, r.Stage, r.Surveyor,
        money(r["Fee £"]), uk(r.Deadline), latestCell(r),
      ];
      cells.forEach((c, i) => { const td = el("td"); td.dataset.col = COLS[i][1]; c instanceof Node ? td.append(c) : (td.textContent = c || ""); row.append(td); });
      if (opts.priority) row.append(todayCell(r["Job ref"], opts));
      row.style.setProperty("--phase", PHASES[r._phase].col);
      if (r._phase === "done" || r._phase === "hold") row.classList.add("is-quiet");
      return row;
    }));
    if (!rows.length) { const e = el("tr"), td = el("td", "jobs-empty", "No job matches. Try fewer words, or set Status to All."); td.colSpan = COLS.length + (opts.priority ? 1 : 0); e.append(td); tbody.append(e); }
  }
  draw();
  if (ui.q) q.focus();
}

// the Latest update cell: the day in bold, then what changed (from the Timeline); older jobs show their last activity
function latestCell(r) {
  const s = el("span", "jobs-upd");
  const d = r.Updated || r["Last activity"];
  if (d) s.append(el("b", null, uk(d)));
  if (r["Latest update"]) s.append(" ", el("span", "jobs-upd-what", r["Latest update"]));
  return s;
}

// the Today cell: open the job's card on today's board, or make the job today's priority
function todayCell(ref, opts) {
  const td = el("td", "jobs-today"); td.dataset.col = "Today";
  const t = opts.onBoard?.(ref);
  td.append(priorityButton(ref, t, opts.priority, true));
  td.onclick = (e) => e.stopPropagation();   // the button, not the row
  td.onkeydown = (e) => e.stopPropagation();
  return td;
}
function priorityButton(ref, t, make, small) {
  const b = el("button", "btn" + (small ? " btn-small" : "") + (t?.pinned ? "" : " btn-priority"), t?.pinned ? "Today's priority" : t ? "On today's board" : "Make today's priority");
  b.type = "button";
  b.title = t ? `Open it on today's board${t.pinned ? "" : ", pinned to the top"}` : "Put this job at the top of today's board, claimed by you";
  b.onclick = async () => {
    if (t && !t.pinned) b.textContent = "Pinning…"; else if (!t) b.textContent = "Adding…";
    b.disabled = true;
    try { if (t?.pinned) location.hash = `task=${encodeURIComponent(t.id)}`; else await make(ref); }
    catch (err) { b.disabled = false; b.textContent = "Try again"; b.title = err.message; alert(err.message); }
  };
  return b;
}

// ---------------- one job: the job card, as on the PDF ----------------
// extra.compact: the card beside a task on the board. No back link, no agreements, and the notes read only;
// "Open full job page" leads to the job's own page instead.
export function renderJob(root, r, extra = {}, today) {
  root.replaceChildren();
  const ref = r["Job ref"];
  if (!extra.compact) { const back = el("a", "back-link", "All jobs"); back.href = "#jobs"; root.append(back); }

  // 1. the job reference, big; what the job is beside it; client details small
  const top = el("header", "jc-top");
  const right = el("div", "jc-title");
  right.append(el("h2", null, r["Job in short"] || ref));
  const meta = [r.Client, r["Fee £"] ? `Fee ${money(r["Fee £"])}` : "", r.Deadline ? `Deadline ${uk(r.Deadline)}` : ""].filter(Boolean).join("  ·  ");
  right.append(el("p", "jc-meta", meta));
  const c = r.client_contact || {};
  const contact = [[c.Phone, c.Email].filter(Boolean).join("  ·  "), c.Address].filter(Boolean);
  if (contact.length) right.append(el("p", "jc-contact", contact.join("\n")));
  const status = el("p", "jc-status"); status.append(phasePill(phaseOf(r, today)), ` ${r.Service || ""}${r.Surveyor ? ` · ${r.Surveyor}` : ""}`);
  right.append(status);
  top.append(el("p", "jc-ref", ref), right);
  root.append(top);

  // links: the PDF itself, the folder, the board's tasks and any report pack for this job
  const links = el("div", "jc-links");
  if (extra.compact) { const a = el("a", "btn btn-primary", "Open full job page"); a.href = `#job=${encodeURIComponent(ref)}`; links.append(a); }
  const fold = safeHref(r.folder);
  const pdf = safeHref(r.pdf);
  if (pdf) { const a = el("a", "btn", "Open the job card PDF"); a.href = pdf; a.target = "_blank"; a.rel = "noopener"; links.append(a); }
  if (fold) { const a = el("a", "btn", "Open the client folder"); a.href = fold; a.target = "_blank"; a.rel = "noopener"; links.append(a); }
  for (const rep of extra.reports || []) { const a = el("a", "btn btn-primary", `Report pack: ${rep.report}`); a.href = `#report=${encodeURIComponent(rep.id)}`; links.append(a); }
  if (extra.priority && !extra.compact) links.prepend(priorityButton(ref, extra.onBoard, extra.priority, false));
  for (const t of extra.tasks || []) { const a = el("a", "btn", `On the board: ${t.title}`); a.href = `#task=${encodeURIComponent(t.id)}`; links.append(a); }
  root.append(links);

  if (r["Human note"]) root.append(el("p", "jc-note", `Note from staff: ${r["Human note"]}`));
  if (extra.addNote || (extra.compact && extra.notes?.length)) root.append(notesBox(extra.notes || [], extra.addNote));

  // 2. where we are: every stage, done / now / still to come
  const steps = lines(r.Steps).map((l) => {
    const [st, ...rest] = l.split(": "); const s = st.trim().toLowerCase();
    return { s: ["done", "now"].includes(s) ? s : "next", text: rest.join(": ") || l };
  });
  if (steps.length) {
    root.append(head("Where we are"));
    const ol = el("ol", "jc-stages");
    for (const st of steps) {
      const m = st.text.match(/^(.*?)\s*\(([^()]*)\)\s*$/);
      const li = el("li", `is-${st.s}`); li.append(el("span", "jc-dot", st.s === "done" ? "✓" : ""), el("strong", null, m ? m[1] : st.text));
      if (m) li.append(el("small", null, m[2]));
      ol.append(li);
    }
    root.append(ol);
    if (r["Where it's at"]) root.append(el("p", "jc-ctx", r["Where it's at"]));
  }

  // 3. WHAT WE NEED TO DO NEXT
  const nx = nextStep(r);
  const card = el("section", "jc-next");
  const hero = el("div", "jc-hero");
  const heroL = el("div"); heroL.append(el("p", "jc-kicker", "What we need to do next"), el("p", "jc-action", nx ? nx.action : "Nothing is written down yet: check the job folder and the latest emails."));
  hero.append(heroL);
  if (nx) { const due = el("div", "jc-due"); due.append(el("small", null, "DUE"), el("strong", null, nx.by || "Now")); hero.append(due); }
  card.append(hero);
  if (nx) {
    const mid = el("div", "jc-mid");
    const why = el("div"); why.append(el("p", "jc-kicker2", "Why now"), el("p", null, nx.why || "–"));
    const how = el("div"); how.append(el("p", "jc-kicker2", "How"));
    const ol = el("ol", "jc-how"); for (const h of nx.how) ol.append(el("li", null, h)); how.append(ol);
    mid.append(why, how);
    const foot = el("div", "jc-foot");
    const done = el("div"); done.append(el("p", "jc-kicker2", "✓ Done when"), el("p", null, nx.doneWhen || "–"));
    foot.append(done);
    if (r["Deadline note"]) { const k = el("div", "jc-key"); k.append(el("p", "jc-kicker2", "Key date"), el("p", null, r["Deadline note"])); foot.append(k); }
    card.append(mid, foot);
  }
  root.append(card);

  // agreements sent for signing from this job (agreements.js)
  if (extra.agreements && !extra.compact) root.append(agreementsSection(ref, extra.agreements));

  // the latest updates from the Timeline: what changed on the job, newest first
  if (r.Updates?.length) {
    root.append(head("Latest updates"));
    const ul = el("ul", "jc-updates");
    for (const u of r.Updates) { const li = el("li"); li.append(el("time", null, uk(u.date)), el("span", null, u.what)); ul.append(li); }
    root.append(ul);
  }

  // 4. the timeline, every point of contact
  const tl = lines(r["Card timeline"]).map((l) => { const p = l.split(" · "); return p.length >= 3 ? { d: p[0], k: kind(p[1]), t: p.slice(2).join(" · ") } : { d: "", k: "NOTE", t: l }; });
  if (tl.length) {
    root.append(head("Timeline"));
    const ul = el("ul", "jc-timeline");
    for (const x of tl) {
      const li = el("li"), pill = el("span", "jc-pill", KIND[x.k][0]); pill.style.background = KIND[x.k][1];
      li.append(el("time", null, uk(x.d)), pill, el("span", null, x.t)); ul.append(li);
    }
    root.append(ul);
  }

  // 5. in plain English: the client's story
  const story = r["Client story"] || r["In plain English"];
  if (story) { root.append(head("In plain English"), el("p", "jc-story", story)); }

  // page 2 of the PDF: more context
  const more = el("section", "jc-more");
  more.append(el("h3", "jc-more-h", `${ref} – more context`));
  if (r["Client story"] && r["In plain English"]) more.append(el("h4", null, "What this job is"), el("p", null, r["In plain English"]));
  const watch = lines(r["Watch out"]).concat(r["Register correction"] ? [r["Register correction"]] : []);
  if (watch.length) { more.append(el("h4", null, "Watch out")); const ul = el("ul", "jc-watch"); for (const w of watch) ul.append(el("li", null, w)); more.append(ul); }
  const whos = lines(r["Who's who"]);
  if (whos.length) {
    more.append(el("h4", null, "Who's who"));
    const dl = el("dl", "jc-who");
    for (const l of whos) { const [n, ...rest] = l.split(" – "); dl.append(el("dt", null, n), el("dd", null, rest.join(" – "))); }
    more.append(dl);
  }
  const terms = lines(r["Terms explained"]);
  if (terms.length) {
    more.append(el("h4", null, "Words in this file"));
    const dl = el("dl", "jc-who");
    for (const l of terms) { const i = l.indexOf(": "); dl.append(el("dt", null, i > 0 ? l.slice(0, i) : l), el("dd", null, i > 0 ? l.slice(i + 2) : "")); }
    more.append(dl);
  }
  const refs = lines(r["Reference numbers"]);
  const cl = [c.Address, c.Phone, c.Email].filter(Boolean).join(" · ");
  if (refs.length || cl) {
    more.append(el("h4", null, "Reference numbers and contact details"));
    for (const l of refs.concat(cl ? [`Client: ${cl}`] : [])) more.append(el("p", "jc-small", l));
  }
  const conf = String(r.Confidence || "").toLowerCase();
  more.append(el("p", "jc-foot-note", `Written ${uk(r["Card updated"])} from the job's emails, calls, files and Monday.com. ${CONFIDENCE[conf] || ""} `
    + (extra.compact ? "To correct it, add a note on the full job page." : "To correct it, add a note at the top of this page.")));
  const checks = lines(r.Checks).filter((l) => !l.startsWith("wording:"));
  if (checks.length) more.append(el("p", "jc-foot-note", `Points for staff to double-check: ${checks.join("; ")}`));
  root.append(more);
}

// Notes on this job's context file: anyone signed in can add one; they are never edited or removed here.
// The morning run reads them into the job card, so the next step is rewritten with them.
// Without addNote (the card beside a task) the notes are shown, with no form.
function notesBox(notes, addNote) {
  const box = el("section", "jc-notes");
  box.append(head("Notes"));
  const list = el("ol", "jc-notes-list");
  const draw = (ns) => {
    list.replaceChildren();
    for (const n of [...ns].reverse()) {
      const li = el("li");
      const when = /^\d{4}-\d{2}-\d{2}T/.test(n.at || "") ? new Date(n.at).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "";
      li.append(el("p", "jc-notes-who", [n.by, when].filter(Boolean).join(", ")), el("p", "jc-notes-text", n.text));
      list.append(li);
    }
    list.hidden = !ns.length;
  };
  draw(notes);
  if (!addNote) { box.append(list); return box; }
  const form = el("form", "jc-notes-form");
  const lab = el("label", "sr", "New note"); lab.htmlFor = "jc-note-new";
  const ta = el("textarea"); ta.id = "jc-note-new"; ta.rows = 3; ta.maxLength = 2000;
  ta.placeholder = "What has changed? For example: client rang, visit moved to Friday 9am.";
  const add = el("button", "btn btn-primary", "Add note"); add.type = "submit";
  const msg = el("p", "jc-notes-msg", "Tomorrow morning's run reads new notes and updates the next step.");
  msg.setAttribute("role", "status");
  form.append(lab, ta, add, msg);
  form.onsubmit = async (e) => {
    e.preventDefault();
    const text = ta.value.trim();
    if (!text) { ta.focus(); return; }
    add.disabled = true; msg.textContent = "Saving…";
    try {
      draw(await addNote(text)); ta.value = "";
      msg.textContent = "Note added. Tomorrow morning's run updates the next step from it.";
    } catch (err) { msg.textContent = err.message; }
    add.disabled = false;
  };
  box.append(form, list);
  return box;
}

function head(t) { const h = el("h3", "jc-h", t); return h; }

// the ONE next step: "action ¦ why ¦ by ¦ how · how ¦ done when"; a staff override wins (as on the PDF)
function nextStep(r) {
  if (r["Override: next action"]) return { action: r["Override: next action"], why: "Set by staff on the master spreadsheet.", by: "", how: [], doneWhen: "" };
  const d = lines(r["Next steps (Context File)"])[0];
  if (d) {
    const [action, why, by, how, dw] = (d.split(" ¦ ").concat(["", "", "", "", ""])).slice(0, 5);
    const doneWhen = dw.trim().replace(/^done when\s*/i, "");
    return { action, why, by, how: how.split(" · ").map((x) => x.trim()).filter(Boolean), doneWhen: doneWhen.charAt(0).toUpperCase() + doneWhen.slice(1) };
  }
  const l = lines(r["Next step"])[0];
  return l ? { action: l, why: "", by: "", how: [], doneWhen: "" } : null;
}

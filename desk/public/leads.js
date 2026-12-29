// Leads page: everyone who has shown an interest and whether they have had a reply, oldest first. Staff only press
// buttons; the one place to type is Add lead. Everything a lead holds came from outside, so it is only ever shown
// with textContent. board.js owns the data (demo or live) and calls renderLeads again whenever it changes.

const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };

export const TABS = [
  { key: "to_reply", label: "To reply", empty: "No leads waiting for a reply." },
  { key: "replied", label: "Replied", empty: "No leads replied to yet." },
  { key: "alerts", label: "Property alerts", empty: "No property alert sign-ups." },
  { key: "lost", label: "Lost", empty: "No lost leads." },
];
export const WAYS = { website: "Website form", email: "Email", phone: "Phone call", portal: "Property website", social: "Social media", in_person: "In person" };
export const REASONS = { price: "Price", no_reply: "No reply", elsewhere: "Went elsewhere", not_for_us: "Not for us" };
export const SERVICES = ["Planning", "Farm grants", "Valuation", "Sales and lettings", "Something else"];

export function sortLeads(leads) {
  return [...leads].sort((a, b) => (Date.parse(a.at) || 0) - (Date.parse(b.at) || 0));
}

// the leads counted on a tab and in the menu: dry-run ones are shown to their checker but never counted
export const countLeads = (leads, group) => leads.filter((l) => l.group === group && !l.dry).length;

// "+44 (0)7700 ..." cannot be dialled with the 0 left in
export function telHref(phone) {
  let s = String(phone || "").trim();
  if (s.startsWith("+")) s = s.replace(/\(\s*0\s*\)/g, "");
  s = s.replace(/[^\d+]/g, "");
  return s ? `tel:${s}` : "";
}

// how long ago, in calendar days as the UK counts them
const ukDay = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/London", year: "numeric", month: "2-digit", day: "2-digit" });
export function waited(at, now) {
  const from = new Date(at), to = new Date(now);
  if (!at || isNaN(from) || isNaN(to)) return "";
  const n = Math.round((Date.parse(ukDay.format(to)) - Date.parse(ukDay.format(from))) / 864e5);
  return n <= 0 ? "today" : n === 1 ? "1 day ago" : `${n} days ago`;
}
const when = (at) => (isNaN(new Date(at)) || !at ? "" : new Date(at).toLocaleString("en-GB",
  { timeZone: "Europe/London", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }));
const wayName = (w) => WAYS[w] || w || "";
const sentence = (s) => (s ? s[0].toUpperCase() + s.slice(1) : "");

const blankDraft = () => ({ name: "", phone: "", service: "", word_of_mouth: false });
const ui = { tab: "to_reply", open: new Set(), losing: null, adding: false, saving: false, draft: blankDraft(), error: "" };
// while Add lead or the reasons for a lost lead are open, board.js does not refresh the list under the person's hands
export const leadsBusy = () => ui.adding || !!ui.losing;
export const closeReasons = () => { ui.losing = null; };   // for when the page is opened again

const NOT_SURE = "Claude was not sure this is a lead.";

let view = null;   // {root, leads, actions, now, stale}: what to draw, the latest from board.js

export function renderLeads(root, leads, actions, now = new Date().toISOString(), stale = false) {
  view = { root, leads, actions, now, stale };
  draw();
}

// draw the page again; keyboard focus stays on the same control, or moves to `focus`
function draw(focus) {
  const { root, leads } = view;
  const held = focus || (root.contains(document.activeElement) ? document.activeElement.dataset.key : null);
  root.replaceChildren();

  const top = el("div", "lead-top");
  if (ui.adding) top.append(addForm());
  else top.append(button("add", "btn btn-primary lead-add", "Add lead", () => { ui.adding = true; ui.losing = null; ui.error = ""; draw("name"); }));

  const tabs = el("div", "pills lead-tabs"); tabs.setAttribute("role", "tablist"); tabs.setAttribute("aria-label", "Show leads");
  for (const t of TABS) {
    const b = button(`tab-${t.key}`, "", t.label, () => { ui.tab = t.key; ui.losing = null; draw(); });
    b.setAttribute("role", "tab"); b.setAttribute("aria-selected", String(ui.tab === t.key));
    b.append(" ", el("span", "n", String(countLeads(leads, t.key))));
    tabs.append(b);
  }

  const shown = sortLeads(leads.filter((l) => l.group === ui.tab));
  const list = el("ul", "lead-list");
  list.append(...shown.map(row));
  root.append(top, tabs);
  if (view.stale) { const s = el("p", "stale", "This list could not be refreshed. It may be out of date."); s.setAttribute("role", "status"); root.append(s); }
  root.append(shown.length ? list : el("p", "empty", TABS.find((t) => t.key === ui.tab).empty));

  if (held) (root.querySelector(`[data-key="${CSS.escape(held)}"]`) || root.querySelector('[role="tab"][aria-selected="true"]'))?.focus();
}

function button(key, cls, text, press) {
  const b = el("button", cls, text); b.type = "button"; b.dataset.key = key;
  if (press) b.onclick = press;
  return b;
}

// run one of the row's actions once: its buttons wait, so a double press cannot send it twice
async function send(row, action) {
  for (const b of row.querySelectorAll(".lead-actions button")) b.disabled = true;
  ui.losing = null;   // first, so a failed save can read the list again
  await action();     // board.js shows any error and draws the new list
  draw(`lead-${row.dataset.id}`);
}

function row(l) {
  const li = el("li", "lead"); li.dataset.id = l.id;
  const open = ui.open.has(l.id);
  const head = button(`lead-${l.id}`, "lead-open", null, () => { open ? ui.open.delete(l.id) : ui.open.add(l.id); draw(); });
  head.setAttribute("aria-expanded", String(open));
  const name = el("span", "lead-name", l.name || "No name given");
  if (l.check) { const c = el("mark", "check", "check"); c.title = NOT_SURE; name.append(" ", c); }
  if (l.dry) name.append(" ", el("span", "tag", "Dry run"));
  const meta = [wayName(l.way), sentence(l.source), waited(l.at, view.now)].filter(Boolean).join(" · ");
  head.append(name);
  const wants = l.wants || l.service;
  if (wants) head.append(el("span", "lead-wants", wants));
  head.append(el("span", "lead-meta", meta));
  li.append(head);
  if (l.group === "lost" && l.state?.lost) {
    const { reason, by } = l.state.lost;
    li.append(el("p", "lead-lost", `Lost: ${REASONS[reason] || "no reason given"}${by ? `, marked by ${by}` : ""}`));
  }
  if (open) li.append(details(l));
  li.append(buttons(l, li));
  return li;
}

function details(l) {
  const box = el("div", "lead-more");
  const dl = el("dl", "lead-facts");
  const add = (term, value) => { const dd = el("dd"); dd.append(value || "Not known"); dl.append(el("dt", null, term), dd); };
  const href = telHref(l.phone);
  let phone = "";
  if (href) { phone = el("a", "lead-tel", l.phone); phone.href = href; phone.dataset.key = `tel-${l.id}`; }
  if (l.check) box.append(el("p", "lead-unsure", NOT_SURE));
  add("Phone", phone);
  add("Email", l.email);
  add("Postcode", l.postcode);
  add("Service", l.service);
  add("Heard of us", sentence(l.source));
  const touches = el("ul", "lead-touches");
  for (const t of l.touches || []) {
    const li = el("li");
    li.append(el("strong", null, [when(t.at), wayName(t.way)].filter(Boolean).join(" · ")));
    if (t.wants) li.append(el("span", null, t.wants));
    // a touch carries its own name, phone or email only when they differ from the lead's
    const from = [t.name, t.phone, t.email].filter(Boolean).join(" · ");
    if (from) li.append(el("span", "lead-from", `From ${from}`));
    touches.append(li);
  }
  box.append(dl, el("h3", null, "Every time they got in touch"), touches);
  return box;
}

function buttons(l, li) {
  const { actions } = view;
  const bar = el("div", "lead-actions");
  const about = (b) => { b.setAttribute("aria-label", `${b.textContent}: ${l.name || "this lead"}`); return b; };
  if (ui.losing === l.id) {
    bar.setAttribute("role", "group"); bar.setAttribute("aria-label", "Why was it lost?");
    bar.append(el("span", "lead-ask", "Why was it lost?"));
    for (const [key, label] of Object.entries(REASONS)) bar.append(button(`reason-${l.id}-${key}`, "btn", label, () => send(li, () => actions.lost(l.id, key))));
    bar.append(button(`cancel-${l.id}`, "btn btn-quiet", "Cancel", () => { ui.losing = null; draw(`lost-${l.id}`); }));
    bar.onkeydown = (e) => { if (e.key === "Escape") { ui.losing = null; draw(`lost-${l.id}`); } };
  } else if (l.group === "lost") {
    bar.append(about(button(`restore-${l.id}`, "btn", "Put back", () => send(li, () => actions.restore(l.id)))));
  } else {
    bar.append(about(button(`lost-${l.id}`, "btn", "Lost", () => { ui.losing = l.id; draw(`reason-${l.id}-price`); })),
      about(button(`not-${l.id}`, "btn btn-quiet", "Not a lead", () => send(li, () => actions.notLead(l.id)))));
  }
  return bar;
}

function addForm() {
  const d = ui.draft, form = el("form", "lead-form");
  form.noValidate = true;
  form.setAttribute("aria-label", "Add lead");
  const field = (key, label, type, autocomplete) => {
    const wrap = el("label", "lead-field"); wrap.append(el("span", null, label));
    const i = el("input"); i.type = type; i.value = d[key]; i.autocomplete = autocomplete; i.maxLength = key === "name" ? 120 : 30; i.dataset.key = key;
    i.oninput = () => { d[key] = i.value; };
    wrap.append(i); return wrap;
  };
  const toggle = (key, text, on) => { const b = button(key, "btn", text); b.setAttribute("aria-pressed", String(on)); return b; };

  const services = el("div", "lead-choices"); services.setAttribute("role", "group"); services.setAttribute("aria-label", "What they want");
  for (const s of SERVICES) {
    const b = toggle(`service-${s}`, s, d.service === s);
    b.onclick = () => {   // press again to clear
      d.service = d.service === s ? "" : s;
      for (const x of services.children) x.setAttribute("aria-pressed", String(x.textContent === d.service));
    };
    services.append(b);
  }
  const mouth = toggle("mouth", "Word of mouth", d.word_of_mouth);
  mouth.onclick = () => { d.word_of_mouth = !d.word_of_mouth; mouth.setAttribute("aria-pressed", String(d.word_of_mouth)); };
  const heard = el("div", "lead-choices"); heard.append(mouth);

  const error = el("p", "lead-error", ui.error); error.setAttribute("role", "alert"); error.hidden = !ui.error;
  // not while a save is on its way: if it then fails, the form must still be there to say so
  const close = () => { if (ui.saving) return; ui.adding = false; ui.draft = blankDraft(); ui.error = ""; draw("add"); };
  const save = button("save", "btn btn-primary", "Save"); save.type = "submit"; save.disabled = ui.saving;
  const cancel = button("cancel-add", "btn btn-quiet", "Cancel", close); cancel.disabled = ui.saving;
  const bar = el("div", "lead-save"); bar.append(save, cancel);

  form.append(el("h2", null, "Add lead"), field("name", "Name", "text", "off"), field("phone", "Phone", "tel", "off"),
    el("p", "lead-label", "What do they want?"), services, el("p", "lead-label", "How did they hear of us?"), heard, error, bar);
  form.onkeydown = (e) => { if (e.key === "Escape") close(); };
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (ui.saving) return;
    ui.saving = true; save.disabled = cancel.disabled = true;
    try {
      const lead = await view.actions.add({ ...d, name: d.name.trim(), phone: d.phone.trim() });
      ui.saving = false; ui.tab = lead.group; close();
    } catch (err) {
      ui.saving = false; ui.error = err.message; draw("save");
    }
  };
  return form;
}

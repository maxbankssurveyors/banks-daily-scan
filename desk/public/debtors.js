// Debtors list: every invoice with money still to pay, as Xero shows it, oldest first until a heading is clicked. Built from the All jobs rows
// (the pipeline adds each job's "Unpaid invoices" and "Owed £" from the Xero copy, register/tasks.job_cards), so it
// needs no extra request. Read only: chasing is done from Xero, never from here.

import { owes, completed, archived } from "./day.js";

const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const day = (s) => { const m = /^\d{4}-\d{2}-\d{2}/.exec(String(s || "")); const x = m && new Date(`${m[0]}T12:00:00`); return x && !isNaN(x) ? x : null; };
const uk = (s) => (day(s) ? day(s).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : String(s || ""));
const money = (n) => (n == null || n === "" ? "Not known" : "£" + (+n).toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));

// how long since the invoice went out
export const AGES = [
  { key: "a30", label: "Up to 30 days", max: 30 },
  { key: "a60", label: "31 to 60 days", max: 60 },
  { key: "a90", label: "61 to 90 days", max: 90 },
  { key: "old", label: "Over 90 days", max: Infinity },
];
const ageOf = (days) => (days == null ? AGES[3] : AGES.find((a) => days <= a.max));

// every unpaid invoice on every job -> one line each
export function debtLines(jobs, today) {
  const now = today ? day(today) : new Date();
  const out = [];
  for (const r of jobs || []) {
    if (!owes(r)) continue;
    const invs = (r["Unpaid invoices"] || []).length ? r["Unpaid invoices"] : [{ number: "", date: "", total: null, due: r["Owed £"] }];
    for (const i of invs) {
      const d = day(i.date), days = d ? Math.max(0, Math.floor((now - d) / 864e5)) : null;
      out.push({ ref: r["Job ref"], client: r.Client || "", job: r["Job in short"] || "", who: r.Surveyor || "",
        number: i.number || "", date: i.date || "", total: i.total, due: i.due, days, age: ageOf(days).key });
    }
  }
  return out.sort((a, b) => (b.days ?? 1e9) - (a.days ?? 1e9) || a.client.localeCompare(b.client));
}

// one per table column: heading, the value it sorts on, and whether the first click puts the biggest or newest first
export const COLUMNS = [
  { key: "client", label: "Client", val: (l) => l.client },
  { key: "job", label: "Job", val: (l) => l.ref },
  { key: "number", label: "Invoice", val: (l) => l.number },
  { key: "date", label: "Sent", val: (l) => l.date, down: true },
  { key: "days", label: "Days", val: (l) => l.days, down: true },
  { key: "total", label: "Invoice total", val: (l) => l.total, down: true },
  { key: "due", label: "Still owed", val: (l) => l.due, down: true },
  { key: "who", label: "Who", val: (l) => l.who },
];

// a sorted copy; lines with nothing in that column go last whichever way round
export function sortLines(lines, key, down) {
  const { val } = COLUMNS.find((c) => c.key === key);
  const blank = (v) => v == null || v === "";
  return [...lines].sort((a, b) => {
    const x = val(a), y = val(b);
    if (blank(x) || blank(y)) return blank(x) - blank(y);
    const n = typeof x === "number" || typeof y === "number" ? x - y : String(x).localeCompare(String(y), "en-GB", { numeric: true });
    return down ? -n : n;
  });
}

export const debtorsUI = { q: "", age: "", sort: "days", down: true };

export function renderDebtors(root, jobs, open, today) {
  const ui = debtorsUI, all = debtLines(jobs, today);
  const unconfirmed = (jobs || []).filter((r) => !owes(r) && !archived(r) && (completed(r) ? completed(r).invoiced === "yes" : String(r["Job status"] || "").toLowerCase() === "payment not confirmed"));
  root.replaceChildren();

  const sum = (ls) => ls.reduce((s, l) => s + (+l.due || 0), 0);
  const head = el("div", "debt-total");
  const big = el("p", "debt-big"); big.append(el("strong", null, money(sum(all))), el("span", null, " owed to the firm"));
  const clients = new Set(all.map((l) => l.client)).size;
  head.append(big, el("p", "debt-sub", all.length
    ? `${all.length} unpaid invoice${all.length === 1 ? "" : "s"} from ${clients} client${clients === 1 ? "" : "s"}. From Xero, read each morning. Click a column heading to sort.`
    : "Nothing is owed, as far as Xero shows. Xero is read each morning."));

  const bar = el("div", "jobs-bar");
  const sl = el("label", "search jobs-search"); sl.append(el("span", "sr", "Search debtors"));
  const q = el("input"); q.type = "search"; q.placeholder = "Search client, job or invoice number"; q.autocomplete = "off"; q.value = ui.q;
  sl.append(q); bar.append(sl);

  // the age key doubles as a filter, like the colours on All jobs
  const key = el("div", "phase-key debt-key"); key.setAttribute("role", "group"); key.setAttribute("aria-label", "Show invoices by how old they are");
  const count = el("p", "jobs-count");
  const wrap = el("div", "debt-wrap");
  const table = el("table", "debt-table");
  const tr = el("tr");
  const heads = COLUMNS.map((c) => {
    const th = el("th"), b = el("button", "debt-sort", c.label); th.scope = "col"; b.type = "button";
    b.onclick = () => {                       // same heading again turns it round
      ui.down = ui.sort === c.key ? !ui.down : !!c.down;
      ui.sort = c.key; draw();
    };
    th.append(b); tr.append(th);
    return th;
  });
  const thead = el("thead"); thead.append(tr);
  const tbody = el("tbody");
  table.append(thead, tbody); wrap.append(table);
  root.append(head, bar, key, count, wrap);

  const toBill = (jobs || []).filter((r) => completed(r)?.invoiced === "no" && !archived(r) && !owes(r));
  for (const [title, hint, list] of [["Completed, still to invoice", "Marked Completed with no invoice raised yet. Each leaves this list once Xero shows its invoice paid.", toBill], ["Payment not confirmed", "Xero can't show whether these were paid: most were billed on a fee account from before Xero. If one has been paid, open it, press Completed and say so.", unconfirmed]]) {
    if (!list.length) continue;
    const sec = el("section", "debt-unconfirmed");
    sec.append(el("h2", null, title), el("p", "jobs-count", hint));
    const ul = el("ul", "debt-list");
    for (const r of list) {
      const li = el("li"), b = el("button", "link-btn", `${r["Job ref"]} · ${r.Client || ""}`); b.type = "button";
      b.onclick = () => open(r["Job ref"]);
      li.append(b, el("span", "dim", ` ${r["Job in short"] || ""}`)); ul.append(li);
    }
    sec.append(ul); root.append(sec);
  }

  let t;
  q.oninput = () => { clearTimeout(t); t = setTimeout(() => { ui.q = q.value.trim(); draw(); }, 120); };

  function draw() {
    const words = ui.q.toLowerCase().split(/\s+/).filter(Boolean);
    const base = all.filter((l) => words.every((w) => `${l.client} ${l.ref} ${l.job} ${l.number} ${l.who}`.toLowerCase().includes(w)));
    key.replaceChildren(...AGES.map((a) => {
      const ls = base.filter((l) => l.age === a.key);
      const b = el("button", `debt-age debt-${a.key}`); b.type = "button";
      b.append(el("i"), a.label, el("b", null, money(sum(ls))));
      b.setAttribute("aria-pressed", String(ui.age === a.key));
      b.onclick = () => { ui.age = ui.age === a.key ? "" : a.key; draw(); };
      return b;
    }));
    const rows = sortLines(base.filter((l) => !ui.age || l.age === ui.age), ui.sort, ui.down);
    heads.forEach((th, i) => {
      if (COLUMNS[i].key === ui.sort) th.setAttribute("aria-sort", ui.down ? "descending" : "ascending");
      else th.removeAttribute("aria-sort");
    });
    count.textContent = `${rows.length} of ${all.length} invoices, ${money(sum(rows))} still owed`
      + (ui.age ? `: ${AGES.find((a) => a.key === ui.age).label.toLowerCase()} only, click it again to show all` : "");
    tbody.replaceChildren(...rows.map((l) => {
      const row = el("tr", `debt-row debt-${l.age}`); row.tabIndex = 0;
      row.onclick = () => open(l.ref);
      row.onkeydown = (e) => { if (e.key === "Enter") open(l.ref); };
      const cells = [
        ["Client", el("strong", null, l.client)],
        ["Job", `${l.ref}${l.job ? ` · ${l.job}` : ""}`],
        ["Invoice", l.number || "Not known"],
        ["Sent", l.date ? uk(l.date) : "Not known"],
        ["Days", l.days == null ? "?" : String(l.days)],
        ["Invoice total", l.total == null ? "" : money(l.total)],
        ["Still owed", el("strong", null, money(l.due))],
        ["Who", l.who],
      ];
      for (const [k, v] of cells) { const td = el("td"); td.dataset.col = k; v instanceof Node ? td.append(v) : (td.textContent = v); row.append(td); }
      return row;
    }));
    if (!rows.length) { const e = el("tr"), td = el("td", "jobs-empty", all.length ? "No invoice matches. Try fewer words." : "No unpaid invoices."); td.colSpan = 8; e.append(td); tbody.append(e); }
  }
  draw();
  if (ui.q) q.focus();
}

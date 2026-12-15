// Debtors list: every invoice with money still to pay, as Xero shows it, oldest first. Built from the All jobs rows
// (the pipeline adds each job's "Unpaid invoices" and "Owed £" from the Xero copy, register/tasks.job_cards), so it
// needs no extra request. Read only: chasing is done from Xero, never from here.

import { owes } from "./jobs.js";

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

export const debtorsUI = { q: "", age: "" };

export function renderDebtors(root, jobs, open, today) {
  const ui = debtorsUI, all = debtLines(jobs, today);
  const unconfirmed = (jobs || []).filter((r) => String(r["Job status"] || "").toLowerCase() === "payment not confirmed" && !owes(r));
  root.replaceChildren();

  const sum = (ls) => ls.reduce((s, l) => s + (+l.due || 0), 0);
  const head = el("div", "debt-total");
  const big = el("p", "debt-big"); big.append(el("strong", null, money(sum(all))), el("span", null, " owed to the firm"));
  const clients = new Set(all.map((l) => l.client)).size;
  head.append(big, el("p", "debt-sub", all.length
    ? `${all.length} unpaid invoice${all.length === 1 ? "" : "s"} from ${clients} client${clients === 1 ? "" : "s"}, oldest first. From Xero, read each morning.`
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
  for (const h of ["Client", "Job", "Invoice", "Sent", "Days", "Invoice total", "Still owed", "Who"]) { const th = el("th", null, h); th.scope = "col"; tr.append(th); }
  const thead = el("thead"); thead.append(tr);
  const tbody = el("tbody");
  table.append(thead, tbody); wrap.append(table);
  root.append(head, bar, key, count, wrap);

  if (unconfirmed.length) {
    const sec = el("section", "debt-unconfirmed");
    sec.append(el("h2", null, "Billed before Xero: payment not confirmed"),
      el("p", "jobs-count", "These jobs were billed on a fee account from before Xero, so Xero can't show whether they were paid. Check and update the master."));
    const ul = el("ul", "debt-list");
    for (const r of unconfirmed) {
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
    const rows = base.filter((l) => !ui.age || l.age === ui.age);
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

// Agreements: e-signing on each job's page and on Banks-E-Sign, its own page in the menu. desk/sign/README.md is the contract.
// Staff send a PDF for signing. Each signer gets a private link. With notify=email (the default) the desk Worker
// emails each signer their link from the sender's own Outlook when it is their turn; "Copy link" is always there
// as the fallback. Signers sign in order. When everyone has signed, the board builds the signed copy in a staff
// browser (signed-pdf.js) and sends it to the desk Worker, which saves it in the job folder (autoSaveSigned, after
// each board load; "Save now" on the agreement). "Download signed PDF" is always there too.
// The send form fills signer 1 from the job card (Client, client_contact.Email) when a job ref is typed or picked.
// Two modes, as the rest of the page:
//   live: GET/POST {api}/agreements..., the desk Worker
//   demo: made-up agreements for job C150-4, kept in this browser only (localStorage)

import { speechBusy, SIGNED_OUT } from "./speech.js";
import { buildSignedPdf, loadPdfLib } from "./signed-pdf.js";
import { renderTemplate, longDate } from "./template-pdf.js";
import { icon } from "./icons.js";

const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const MAX_BYTES = 10 * 1024 * 1024, MAX_SIGNERS = 10;
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const TZ = "Europe/London";
const when = (iso) => (iso ? new Date(iso).toLocaleString("en-GB", { timeZone: TZ, day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "");
const dayOf = (iso) => (iso ? new Date(iso).toLocaleDateString("en-GB", { timeZone: TZ, day: "numeric", month: "short", year: "numeric" }) : "");
const expired = (a) => a.status === "out" && !!a.expires_at && new Date(a.expires_at) < new Date();
const CHIP = { out: "Out for signing", completed: "Signed", declined: "Declined", voided: "Withdrawn", expired: "Expired" };
const chipKey = (a) => (expired(a) ? "expired" : CHIP[a.status] ? a.status : "out");
const firstName = (n) => String(n || "").trim().split(/\s+/)[0] || "them";
const sizeOf = (b) => (b >= 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`);
const DEMO_NOTE = "Demo: these agreements are made up and kept in this browser only. Nothing is sent to anyone, no emails really go out, and nothing is really saved to a job folder.";
const NOT_CONNECTED = "Your Outlook is not connected yet, so emails can't be sent.";
let lastMail = null;   // the last GET {api}/mail answer: {connected, connect_url}
// the Connect Outlook link: the API's connect_url, coming back to this page afterwards
const connectHref = (url) => {
  const u = new URL(url || "/auth/login?mail=1", location.origin);
  u.searchParams.set("next", location.pathname + location.hash);
  return u.pathname + u.search;
};
function connectLink(url, text = "Connect Outlook") {
  const a = el("a", "ag-connect", text); a.href = connectHref(url);
  a.onclick = () => { a.href = connectHref(url); };   // the hash may have changed since it was drawn
  return a;
}
// why signer's email did not go, in plain words
const emailWhy = (err) => (err === "connect" ? "your Outlook is not connected" : err || "something went wrong");
// what to say once an agreement is sent: emailed, or saved without the email
function sentLine(a, demo) {
  const s = a.signers?.[0], first = firstName(s?.name);
  if (a.notify !== "email" || !s) return `Sent. Copy the link for ${first} and send it to them.`;
  if (s.emailed_at && !s.email_error) return `Sent. ${s.name} has been emailed.${demo ? " (Demo: nothing was really sent.)" : ""}`;
  return `Saved, but the email did not go: ${emailWhy(s.email_error)}. Copy the link instead, or connect your Outlook and press Email ${first} now.`;
}
const signedName = (fileName) => `${String(fileName || "Agreement").replace(/\.pdf$/i, "").replace(/[\\/:*?"<>|]+/g, "-").trim() || "Agreement"} - signed.pdf`;

// ---------------- data ----------------
// lookup: { job(ref) -> the job card or null, jobs() -> every job's short row }, from the board, for filling in the client
export function agreementStore(api, me = () => "", lookup = {}) {
  const s = api ? liveAgreements(api) : demoAgreements(me);
  const cards = new Map();   // job ref -> {at, card promise}: one read per ref for 10 minutes
  s.job = (ref) => {
    const k = String(ref || "").toUpperCase(), hit = cards.get(k);
    if (hit && Date.now() - hit.at < 6e5) return hit.card;
    const card = Promise.resolve(lookup.job ? lookup.job(k) : null).catch(() => { cards.delete(k); return null; });
    cards.set(k, { at: Date.now(), card });
    return card;
  };
  s.jobs = async () => (lookup.jobs ? lookup.jobs() : []);
  // the agreement templates (README "Templates"): the list once per page load, each template once
  let index = null;
  const tpls = new Map();
  s.templates = () => (index ||= (api ? fetch(`${api}/templates`, { credentials: "include" }).then((r) => (r.ok ? r.json() : { templates: [] }))
    : Promise.resolve(DEMO_TEMPLATES)).catch(() => { index = null; return { templates: [] }; }));
  s.template = (id) => {
    if (!tpls.has(id)) tpls.set(id, (api ? fetch(`${api}/templates/${encodeURIComponent(id)}`, { credentials: "include" })
      .then((r) => { if (!r.ok) throw new Error("That template could not be loaded."); return r.json(); }).then((j) => j.template)
      : Promise.resolve(DEMO_TEMPLATE_BODIES[id])).catch((e) => { tpls.delete(id); throw e; }));
    return tpls.get(id);
  };
  return s;
}

// the demo's one template: made up, short, for trying the form (the real ones come from the Worker)
const DEMO_FIELDS = [
  { key: "client_name", label: "Client name", from: "client.name", type: "text", required: true },
  { key: "client_address", label: "Client address", from: "client.address", type: "textarea", required: true },
  { key: "job_title", label: "The job", from: "job.title", type: "text", required: true },
  { key: "fee", label: "Fee (£, plus VAT)", from: "job.fee", type: "money", required: true },
  { key: "surveyor_name", label: "Surveyor", from: "surveyor.name", type: "text", required: true },
  { key: "date", label: "Date", from: "today", type: "text", required: true },
];
const DEMO_TEMPLATES = { staff: {}, templates: [{ id: "demo-terms", kind: "Terms of business", title: "Terms of Business (demo)",
  level: "client", new: false, fields: DEMO_FIELDS, parties: ["client|Signed by the Client"] }] };
const DEMO_TEMPLATE_BODIES = { "demo-terms": { id: "demo-terms", kind: "Terms of business", title: "Terms of Business (demo)", fields: DEMO_FIELDS, blocks: [
  { t: "h1", text: "Terms of Business (demo)" },
  { t: "p", text: "Demo wording only. These terms are between Banks Chartered Surveyors and **{{client_name}}** of {{client_address}}, dated {{date}}." },
  { t: "h2", n: "1", text: "The work" },
  { t: "li", n: "1.1", text: "We will act for you on: {{job_title}}. {{surveyor_name}} will look after the job." },
  { t: "h2", n: "2", text: "Fees" },
  { t: "li", n: "2.1", text: "Our fee is £{{fee}} plus VAT, payable within 30 days of our fee account." },
  { t: "sign", who: "client", label: "Signed by the Client" },
] } };

function liveAgreements(api) {
  const call = async (path, init = {}, base = "/agreements") => {
    const r = await fetch(`${api}${base}${path}`, { credentials: "include", cache: "no-store", ...init });
    if (r.status === 401) {   // the sign-in ran out: go through Microsoft sign-in and come back, as the board does
      if (speechBusy("")) throw new Error(SIGNED_OUT);
      location.href = "/auth/login?next=" + encodeURIComponent(location.pathname + location.search);
      throw new Error("Signing you in again.");
    }
    return r;
  };
  const json = async (r, fail) => {
    const body = await r.json().catch(() => null);
    if (!r.ok) throw new Error(body?.error || `${fail} (${r.status}). Try again.`);
    return body || {};
  };
  const post = (path, body) => call(path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  const one = (id) => `/${encodeURIComponent(id)}`;
  return {
    demo: false,
    // one job's agreements, or with no job every agreement (Banks-E-Sign)
    async list(ref) { return (await json(await call(ref ? `?job=${encodeURIComponent(ref)}` : "?status=all"), "The agreements could not be loaded")).agreements || []; },
    async detail(id) { return json(await call(one(id)), "The agreement could not be loaded"); },
    async document(id) {
      const r = await call(`${one(id)}/document.pdf`);
      if (!r.ok) await json(r, "The original PDF could not be loaded");
      return new Uint8Array(await r.arrayBuffer());
    },
    async send(form) { return (await json(await call("", { method: "POST", body: form }), "The agreement was not sent")).agreement; },
    async withdraw(id, reason) { return (await json(await post(`${one(id)}/void`, { reason }), "It was not withdrawn")).agreement; },
    async downloaded(id) { await json(await post(`${one(id)}/downloaded`, {}), "The download was not recorded"); },
    // is this person's Outlook connected, so Banks-E-Sign can email signers from it
    async mail() { return json(await call("", {}, "/mail"), "Could not check your Outlook"); },
    // (re)send the email to the signer whose turn it is
    async email(id, position) { return (await json(await post(`${one(id)}/email/${encodeURIComponent(position)}`, {}), "The email was not sent")).agreement; },
    // the signed PDF to the job folder in SharePoint: {agreement} with saved_at/saved_url, or save_error
    async save(id, blob) {
      return (await json(await call(`${one(id)}/save`, { method: "POST", headers: { "content-type": "application/pdf" }, body: blob }),
        "It was not saved to the job folder")).agreement;
    },
  };
}

// ---------------- demo: this browser only ----------------
const DEMO_JOB = "C150-4";
const DEMO_KEY = "banks-board-demo-agreements";
const DEMO_SIGN = "https://sign.banks-surveyors.co.uk";
const DEMO_BROWSER = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1";

function demoAgreements(me) {
  const files = new Map();   // envelope id -> PDF bytes, for this tab
  let all = null;
  const save = () => { try { localStorage.setItem(DEMO_KEY, JSON.stringify(all)); } catch { /* full: the demo keeps going in this tab */ } };
  const load = () => {
    if (all) return all;
    try { all = JSON.parse(localStorage.getItem(DEMO_KEY) || "null"); } catch { all = null; }
    if (!Array.isArray(all)) { all = demoSeed(); save(); }
    else {   // a demo kept from before: add any made-up agreement it does not have yet
      const extra = demoSeed().filter((x) => !all.some((e) => e.id === x.id));
      if (extra.length) { all.push(...extra); save(); }
    }
    return all;
  };
  const find = (id) => { const e = load().find((x) => x.id === id); if (!e) throw new Error("There is no such agreement."); return e; };
  const now = () => new Date().toISOString();
  const who = () => me() || "You";
  const event = (e, who, what, ip = null) => e.events.push({ at: now(), who, what, ip });

  async function pdfOf(e) {
    if (files.has(e.id)) return files.get(e.id);
    const kept = localStorage.getItem(`${DEMO_KEY}-pdf-${e.id}`);
    if (kept) { const b = fromBase64(kept); files.set(e.id, b); return b; }
    if (!e.made_up) throw new Error("The demo keeps a large PDF only until the page is reloaded. Send it again to try this.");
    // a made-up one-page agreement; the "uploaded" file's hash and size are its own
    const b = await demoPdf(e);
    files.set(e.id, b);
    e.file_sha256 = await sha256(b); e.file_size = b.length; save();
    return b;
  }

  return {
    demo: true,
    async list(ref) { return load().filter((e) => !ref || e.job_ref === ref).sort((x, y) => y.created_at.localeCompare(x.created_at)).map((e) => view(e, false)); },
    async detail(id) { const e = find(id); await pdfOf(e); return { agreement: view(e, true), events: e.events.map((x) => ({ ...x })) }; },
    async document(id) { return pdfOf(find(id)); },
    async send(form) {
      const file = form.get("file"), signers = JSON.parse(form.get("signers"));
      const bytes = new Uint8Array(await file.arrayBuffer());
      const at = now(), id = crypto.randomUUID ? crypto.randomUUID() : `demo-${Date.now().toString(16)}`;
      const notify = form.get("notify") === "none" ? "none" : "email";
      if (notify === "email" && signers.some((s) => !s.email)) throw new Error("Every signer needs an email address to be emailed their link.");
      const e = {
        id, job_ref: form.get("job"), title: form.get("title"), file_name: file.name, file_sha256: await sha256(bytes), file_size: bytes.length,
        status: "out", notify, sender_email: null, created_by: who(), created_at: at, expires_at: new Date(Date.parse(at) + 30 * 864e5).toISOString(),
        completed_at: null, voided_by: null, voided_at: null, void_reason: null, saved_at: null, saved_url: null, save_error: null, save_tried_at: null,
        signers: signers.map((s, i) => ({ position: i + 1, name: s.name, email: s.email || null, role: s.role || null, status: "waiting", emailed_at: null, email_error: null })),
        events: [{ at, who: who(), what: "created", ip: null }],
      };
      if (notify === "email") mailed(e, e.signers[0]);   // signer 1 is "emailed" straight away (demo: not really)
      files.set(id, bytes);
      if (bytes.length < 1.5e6) { try { localStorage.setItem(`${DEMO_KEY}-pdf-${id}`, toBase64(bytes)); } catch { /* this tab only */ } }
      load().push(e); save();
      return view(e, false);
    },
    async withdraw(id, reason) {
      const e = find(id);
      if (!["out", "declined"].includes(e.status)) throw new Error("Only an agreement out for signing, or declined, can be withdrawn.");
      Object.assign(e, { status: "voided", voided_by: who(), voided_at: now(), void_reason: reason });
      event(e, who(), "voided"); save();
      return view(e, false);
    },
    async downloaded(id) { event(find(id), who(), "downloaded"); save(); },
    // demo only: play the signer whose turn it is
    async demoSign(id) {
      const e = find(id), s = view(e, false).signers.find((x) => x.turn);
      if (!s) throw new Error("Nobody can sign this one now.");
      const row = e.signers.find((x) => x.position === s.position), at = now(), ip = "203.0.113.50";
      Object.assign(row, { status: "signed", viewed_at: row.viewed_at || at, signed_at: at, typed_name: row.name, ip, country: "GB", user_agent: DEMO_BROWSER });
      if (row.position === 2) row.signature = demoSignature(row.name);
      event(e, row.name, "viewed", ip); event(e, row.name, "signed", ip);
      if (e.signers.every((x) => x.status === "signed")) { e.status = "completed"; e.completed_at = at; event(e, row.name, "completed"); }
      else if (e.notify === "email") {   // the desk Worker would now email whoever's turn it is (demo: not really)
        const next = view(e, false).signers.find((x) => x.turn);
        if (next) mailed(e, e.signers.find((x) => x.position === next.position));
      }
      save();
      return view(e, false);
    },
    // demo: Outlook always "connected", and nothing is ever really sent
    async mail() { return { connected: true, connect_url: "/auth/login?mail=1" }; },
    async email(id, position) {
      const e = find(id), s = view(e, false).signers.find((x) => x.position === Number(position));
      if (!s?.turn) throw new Error("Only the person whose turn it is can be emailed.");
      if (!s.email) throw new Error(`There is no email address for ${s.name}.`);
      mailed(e, e.signers.find((x) => x.position === s.position)); save();
      return view(e, false);
    },
    // demo: "saved to the job folder" straight away; nothing is really saved anywhere
    async save(id, blob) {
      const e = find(id);
      if (e.status !== "completed") throw new Error("Only an agreement everyone has signed can be saved.");
      if (!e.job_ref) throw new Error("It has no job, so it can't be saved to a folder.");
      if (!blob?.size) throw new Error("The signed PDF is empty.");
      Object.assign(e, { saved_at: now(), saved_url: "#", save_error: null, save_tried_at: now() });
      event(e, who(), "saved"); save();
      return view(e, false);
    },
  };
  function mailed(e, row) { Object.assign(row, { emailed_at: now(), email_error: null }); event(e, who(), "emailed"); }
}

// an envelope as the API gives it: signers in order with link and turn, signature only in the detail
function view(env, withSignature) {
  const { events, made_up, ...a } = env;
  const live = a.status === "out" && !expired(a);
  let before = true;
  a.signers = [...env.signers].sort((x, y) => x.position - y.position).map((s) => {
    const x = { ...s };
    if (!withSignature) delete x.signature;
    x.link = s.status === "waiting" && a.status === "out" ? `${DEMO_SIGN}/s/${a.id}/${s.position}/demo-only-not-a-real-link` : null;
    x.turn = live && s.status === "waiting" && before;
    if (s.status !== "signed") before = false;
    return x;
  });
  return a;
}

function demoSeed() {
  const t = Date.now(), ago = (days, hours = 0) => new Date(t - days * 864e5 - hours * 36e5).toISOString();
  const plus30 = (iso) => new Date(Date.parse(iso) + 30 * 864e5).toISOString();
  const sentA = ago(3, 4), signedA = ago(2, 20), sentB = ago(12, 2), viewB = ago(11, 23), signB1 = ago(11, 22), signB2 = ago(11, 3);
  const sentC = ago(5, 3), signC = ago(4, 22), triedC = ago(0, 1);
  const ipA = "203.0.113.24", ipB = "198.51.100.7";
  return [
    {
      id: "6f1c2b9e-0d4a-4c1e-9b7a-2f3e4d5c6b01", job_ref: DEMO_JOB, made_up: true,
      title: "Terms of engagement: farm shop and café planning", file_name: "Terms of engagement - Bleasdale.pdf",
      file_sha256: "", file_size: 0, status: "out", notify: "email", created_by: "Luke", created_at: sentA, expires_at: plus30(sentA),
      completed_at: null, voided_by: null, voided_at: null, void_reason: null,
      signers: [
        { position: 1, name: "John Bleasdale", role: "Client", email: "bleasdale@example.com", status: "signed", viewed_at: signedA, signed_at: signedA, typed_name: "John Bleasdale", signature: null, ip: ipA, country: "GB", user_agent: DEMO_BROWSER, emailed_at: sentA, email_error: null },
        { position: 2, name: "Mary Bleasdale", role: "Client", email: "bleasdale@example.com", status: "waiting", emailed_at: signedA, email_error: null },
        { position: 3, name: "Luke", role: "For Banks", email: "luke@example.com", status: "waiting", emailed_at: null, email_error: null },
      ],
      events: [
        { at: sentA, who: "Luke", what: "created", ip: null },
        { at: sentA, who: "Luke", what: "emailed", ip: null },
        { at: signedA, who: "John Bleasdale", what: "viewed", ip: ipA },
        { at: signedA, who: "John Bleasdale", what: "signed", ip: ipA },
        { at: signedA, who: "Luke", what: "emailed", ip: null },
      ],
    },
    {
      id: "a83d5e10-7b2c-4f6a-8e91-3c4d5e6f7a02", job_ref: DEMO_JOB, made_up: true,
      title: "Access licence for the site survey", file_name: "Access licence - Bleasdale Farm.pdf",
      file_sha256: "", file_size: 0, status: "completed", notify: "none", created_by: "Maxwell", created_at: sentB, expires_at: plus30(sentB),
      completed_at: signB2, voided_by: null, voided_at: null, void_reason: null,
      signers: [
        { position: 1, name: "John Bleasdale", role: "Landowner", email: "bleasdale@example.com", status: "signed", viewed_at: viewB, signed_at: signB1, typed_name: "John Bleasdale", signature: demoSignature("John Bleasdale"), ip: ipA, country: "GB", user_agent: DEMO_BROWSER },
        { position: 2, name: "Luke", role: "For Banks", email: null, status: "signed", viewed_at: signB2, signed_at: signB2, typed_name: "Luke", signature: null, ip: ipB, country: "GB", user_agent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36" },
      ],
      events: [
        { at: sentB, who: "Maxwell", what: "created", ip: null },
        { at: viewB, who: "John Bleasdale", what: "viewed", ip: ipA },
        { at: signB1, who: "John Bleasdale", what: "signed", ip: ipA },
        { at: signB2, who: "Luke", what: "viewed", ip: ipB },
        { at: signB2, who: "Luke", what: "signed", ip: ipB },
        { at: signB2, who: "Luke", what: "completed", ip: null },
      ],
    },
    {   // signed, but the save to the job folder failed: shows "Not saved", Save now and Connect Outlook
      id: "c41e7a22-5d3b-4e8f-a1c6-9b0d2e3f4a03", job_ref: DEMO_JOB, made_up: true,
      title: "Fee letter: farm shop planning", file_name: "Fee letter - Bleasdale.pdf",
      file_sha256: "", file_size: 0, status: "completed", notify: "none", created_by: "Luke", created_at: sentC, expires_at: plus30(sentC),
      completed_at: signC, voided_by: null, voided_at: null, void_reason: null,
      saved_at: null, saved_url: null, save_error: "connect", save_tried_at: triedC,
      signers: [
        { position: 1, name: "John Bleasdale", role: "Client", email: "bleasdale@example.com", status: "signed", viewed_at: signC, signed_at: signC, typed_name: "John Bleasdale", signature: demoSignature("J Bleasdale"), ip: ipA, country: "GB", user_agent: DEMO_BROWSER },
      ],
      events: [
        { at: sentC, who: "Luke", what: "created", ip: null },
        { at: signC, who: "John Bleasdale", what: "viewed", ip: ipA },
        { at: signC, who: "John Bleasdale", what: "signed", ip: ipA },
        { at: signC, who: "John Bleasdale", what: "completed", ip: null },
        { at: triedC, who: "Luke", what: "save_failed", ip: null },
      ],
    },
  ];
}

// a small drawn signature: a few strokes on a see-through PNG, as the signing page makes
function demoSignature(name) {
  const c = document.createElement("canvas"); c.width = 360; c.height = 110;
  const g = c.getContext("2d");
  g.strokeStyle = "#170E45"; g.lineWidth = 3.2; g.lineCap = "round"; g.lineJoin = "round";
  let seed = [...String(name)].reduce((s, ch) => s + ch.charCodeAt(0), 7);
  const rnd = () => ((seed = (seed * 9301 + 49297) % 233280) / 233280);
  g.beginPath(); g.moveTo(18, 76);
  for (let x = 18; x < 300; x += 34) g.bezierCurveTo(x + 8, 10 + rnd() * 30, x + 22, 90 + rnd() * 10, x + 34, 50 + rnd() * 30);
  g.stroke();
  g.beginPath(); g.moveTo(40, 92); g.quadraticCurveTo(180, 80, 330, 96); g.stroke();
  return c.toDataURL("image/png");
}

// a made-up one-page agreement for the demo
async function demoPdf(e) {
  const { PDFDocument, StandardFonts, rgb } = await loadPdfLib();
  const d = await PDFDocument.create({ updateMetadata: false });
  const f = await d.embedFont(StandardFonts.Helvetica), b = await d.embedFont(StandardFonts.HelveticaBold);
  const p = d.addPage([595.28, 841.89]);
  const navy = rgb(0x17 / 255, 0x0e / 255, 0x45 / 255);
  let y = 770;
  const line = (t, size = 11, font = f, gap = 6) => { p.drawText(t, { x: 64, y, size, font, color: navy }); y -= size + gap; };
  line("Banks Chartered Surveyors", 10, b);
  line("DEMO DOCUMENT: MADE UP FOR TRYING THE JOB BOARD", 9, f, 20);
  line(e.title.replace(/[^\x20-\x7e]/g, "e"), 18, b, 18);
  for (const t of [
    "This is a made-up agreement for the demo. Nothing in it is real.",
    "1. The landowner lets Banks Chartered Surveyors and its staff onto the land at",
    "   Bleasdale Farm, Bleasdale, Preston, to survey the lambing shed and car park area.",
    "2. Visits are on weekdays between 9am and 5pm, with a day's notice by phone.",
    "3. Gates are left as found and dogs are kept on leads near stock.",
    "4. Banks Chartered Surveyors holds public liability insurance for the visits.",
    "5. This licence ends when the planning application is decided.",
  ]) line(t);
  y -= 30;
  for (const s of e.signers) { line(`Signed: ____________________________   ${s.role}: ${s.name}`, 11, f, 22); }
  return d.save();
}

async function sha256(bytes) {
  if (!crypto.subtle) return "";
  return [...new Uint8Array(await crypto.subtle.digest("SHA-256", bytes))].map((b) => b.toString(16).padStart(2, "0")).join("");
}
function toBase64(bytes) { let s = ""; for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000)); return btoa(s); }
function fromBase64(b64) { const s = atob(b64), out = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i); return out; }

// ---------------- the section on the job's page ----------------
export function agreementsSection(ref, store) {
  const box = el("section", "ag");
  box.setAttribute("aria-labelledby", "ag-h");
  const h = el("h3", "jc-h", "Agreements"); h.id = "ag-h";
  box.append(h, el("p", "ag-intro", "Send a PDF to be signed online. Each person signs in turn, from their own link, emailed to them from your Outlook when it is their turn."));
  if (store.demo) box.append(el("p", "ag-demo", DEMO_NOTE));

  const status = el("p", "ag-msg"); status.setAttribute("role", "status");
  const list = el("ol", "ag-list");
  const openBtn = el("button", "btn btn-primary", "Send an agreement for signing"); openBtn.type = "button";
  openBtn.setAttribute("aria-expanded", "false"); openBtn.setAttribute("aria-controls", `ag-form-${ref}`);
  const form = sendForm(ref, store, {
    sent: (a) => { envs.unshift(a); closeForm(); draw({ focus: `copy-${a.id}`, fresh: a.id }); status.textContent = sentLine(a, store.demo); },
    cancel: () => { closeForm(); openBtn.focus(); },
  });
  form.id = `ag-form-${ref}`; form.hidden = true;
  const closeForm = () => { form.hidden = true; openBtn.hidden = false; openBtn.setAttribute("aria-expanded", "false"); };
  openBtn.onclick = () => { form.hidden = false; openBtn.hidden = true; openBtn.setAttribute("aria-expanded", "true"); form.querySelector("input")?.focus(); form.checkMail(); };
  box.append(status, list, openBtn, form);

  let envs = [];
  const draw = ({ focus, fresh } = {}) => {
    list.replaceChildren(...envs.map((a) => envelopeItem(a, store, {
      replace: (b, f) => { envs = envs.map((x) => (x.id === b.id ? b : x)); draw({ focus: f }); },
      say: (t) => (status.textContent = t),
    }, a.id === fresh)));
    list.hidden = !envs.length;
    if (!envs.length) status.textContent = "No agreements for this job yet.";
    if (focus) list.querySelector(`[data-key="${focus}"]`)?.focus();
  };
  status.textContent = "Loading agreements…";
  store.list(ref).then((a) => { envs = a; status.textContent = ""; draw(); }).catch((err) => { status.textContent = err.message; status.classList.add("ag-err"); });
  return box;
}

function envelopeItem(a, store, { replace, say }, fresh, showJob = false) {
  const k = chipKey(a), live = k === "out";
  const li = el("li", "ag-env" + (fresh ? " is-new" : ""));
  const head = el("div", "ag-env-head");
  head.append(el("h4", null, a.title), el("span", `ag-chip ag-chip-${k}`, CHIP[k]));
  li.append(head);
  if (showJob && a.job_ref) {   // on Banks-E-Sign, which job it is for
    const j = el("a", "ag-job", a.job_ref); j.href = `#job=${encodeURIComponent(a.job_ref)}`;
    const p = el("p", "ag-meta"); p.append("Job ", j);
    li.append(p);
  }
  li.append(el("p", "ag-meta", `Sent by ${a.created_by || "someone"} on ${when(a.created_at)}${a.file_name ? `  ·  ${a.file_name}` : ""}`));
  const note = {
    out: `The links work until ${dayOf(a.expires_at)}.`,
    expired: `The links stopped working on ${dayOf(a.expires_at)}. Withdraw it and send it again.`,
    completed: `Everyone signed. Finished ${when(a.completed_at)}.`,
    declined: "Someone declined, so it cannot be finished. Withdraw it, sort out what is needed, then send it again.",
    voided: `Withdrawn by ${a.voided_by || "someone"} on ${when(a.voided_at)}${a.void_reason ? `: ${a.void_reason}` : "."}`,
  }[k];
  if (note) li.append(el("p", "ag-meta", note));

  const ol = el("ol", "ag-signers");
  ol.setAttribute("aria-label", "Who signs, in order");
  for (const s of a.signers || []) {
    const row = el("li", "ag-signer" + (s.turn ? " is-turn" : ""));
    row.append(el("span", "ag-pos", String(s.position)));
    const who = el("span", "ag-who"); who.append(el("strong", null, s.name));
    if (s.role) who.append(el("span", "ag-role", s.role));
    const ml = mailLine(a, s, store.demo);
    if (ml) who.append(ml);
    const st = s.status === "signed" ? ["signed", `Signed ${when(s.signed_at)}`]
      : s.status === "declined" ? ["declined", `Declined${s.decline_reason ? `: ${s.decline_reason}` : ""}`]
      : s.turn ? ["turn", "Their turn"] : live ? ["waiting", "Waiting"] : ["waiting", "Not signed"];
    row.append(who, el("span", `ag-state ag-state-${st[0]}`, st[1]));
    if (s.turn && s.link && live) row.append(turnTools(a, s, store, replace, say));
    ol.append(row);
  }
  li.append(ol);

  const acts = el("div", "ag-actions");
  const msg = el("p", "ag-msg"); msg.setAttribute("role", "status");
  if (a.status === "completed") {
    li.append(savedLine(a, store));
    if (a.job_ref && !a.saved_at) {
      const now = el("button", "btn btn-primary", "Save now"); now.type = "button"; now.dataset.key = `save-${a.id}`;
      now.setAttribute("aria-label", `Save ${a.title} to the ${folderOf(a)} now`);
      now.onclick = async () => {
        now.disabled = true; now.textContent = "Saving…"; msg.classList.remove("ag-err");
        msg.textContent = `Making the signed PDF and saving it to the ${folderOf(a)}…`;
        try {
          const b = await saveSigned(a, store);
          replace(b, b.saved_at ? `dl-${b.id}` : `save-${b.id}`);
          say(b.saved_at ? `Saved to the ${folderOf(b)}: ${b.title}.${store.demo ? " (Demo: nothing is really saved.)" : ""}`
            : `Not saved to the ${folderOf(b)}: ${saveWhy(b.save_error)}.`);
        } catch (err) {
          now.disabled = false; now.textContent = "Save now";
          msg.textContent = err.message; msg.classList.add("ag-err");
        }
      };
      acts.append(now);
    }
    const dl = el("button", "btn" + (a.job_ref && !a.saved_at ? "" : " btn-primary"), "Download signed PDF"); dl.type = "button"; dl.dataset.key = `dl-${a.id}`;
    dl.onclick = () => download(a, store, dl, msg);
    acts.append(dl);
  }
  if (a.status === "out" || a.status === "declined") {
    const w = el("button", "btn", "Withdraw"); w.type = "button"; w.dataset.key = `void-${a.id}`;
    const vf = voidForm(a, store, { done: (b) => { replace(b, `env-${b.id}`); say(`Withdrawn: ${b.title}. Its links no longer work.`); }, cancel: () => { vf.hidden = true; w.hidden = false; w.focus(); } });
    vf.hidden = true;
    w.onclick = () => { vf.hidden = false; w.hidden = true; vf.querySelector("textarea").focus(); };
    acts.append(w);
    li.append(acts, vf, msg);
  } else li.append(acts, msg);
  if (!acts.children.length) acts.hidden = true;
  li.tabIndex = -1; li.dataset.key = `env-${a.id}`;
  return li;
}

// under a signer's name: was their email sent? Nothing when the agreement is not emailed, or not yet their turn
function mailLine(a, s, demo) {
  if (a.notify !== "email") return null;
  if (s.email_error) {
    const p = el("span", "ag-mail ag-mail-failed");
    if (s.email_error === "connect") p.append("Email not sent: connect your Outlook first. ", connectLink(lastMail?.connect_url));
    else p.textContent = `Email not sent: ${s.email_error}`;
    return p;
  }
  if (s.emailed_at) return el("span", "ag-mail", `Emailed ${when(s.emailed_at)}${demo ? " (demo: not really sent)" : ""}`);
  return null;
}

// the signer whose turn it is: email them (again), or copy their link and send it yourself
function turnTools(a, s, store, replace, say) {
  const wrap = el("div", "ag-turn");
  const emailing = a.notify === "email" && !!s.email;
  if (emailing) {
    const first = firstName(s.name), again = !!s.emailed_at && !s.email_error;
    const send = el("button", "btn btn-small" + (again ? "" : " btn-primary"), again ? "Email again" : `Email ${first} now`);
    send.type = "button"; send.dataset.key = `email-${a.id}`;
    send.setAttribute("aria-label", again ? `Email ${s.name} their link again` : `Email ${s.name} their link now`);
    send.onclick = async () => {
      send.disabled = true; send.textContent = "Emailing…";
      try {
        const b = await store.email(a.id, s.position);
        const t = (b.signers || []).find((x) => x.position === s.position);
        replace(b, `email-${b.id}`);
        say(t?.email_error ? `The email to ${s.name} did not go: ${emailWhy(t.email_error)}. Copy the link instead.`
          : `${s.name} has been emailed.${store.demo ? " (Demo: nothing was really sent.)" : ""}`);
      } catch (err) {
        send.disabled = false; send.textContent = again ? "Email again" : `Email ${first} now`;
        say(err.message);
      }
    };
    wrap.append(send);
  }
  const copy = el("button", "btn btn-small", "Copy link"); copy.type = "button"; copy.dataset.key = `copy-${a.id}`;
  copy.setAttribute("aria-label", `Copy the signing link for ${s.name}`);
  const box = el("input", "ag-linkbox"); box.type = "text"; box.readOnly = true; box.value = s.link; box.hidden = true;
  box.setAttribute("aria-label", `Signing link for ${s.name}`);
  const done = el("span", "ag-copied"); done.setAttribute("role", "status");
  copy.onclick = async () => {
    try {
      if (!navigator.clipboard?.writeText) throw new Error("no clipboard");
      await navigator.clipboard.writeText(s.link);
      done.textContent = "Link copied.";
    } catch {
      box.hidden = false; box.focus(); box.select();
      done.textContent = "Copy the link from the box (Ctrl+C, or long-press on a phone).";
    }
  };
  const hint = !emailing ? `Send this link to ${s.name} yourself, by email or text. It works for 30 days, until ${dayOf(a.expires_at)}.`
    : s.emailed_at && !s.email_error ? `${s.name} has their link by email. If it has not arrived, copy the link and send it yourself. It works until ${dayOf(a.expires_at)}.`
    : `${s.name} has not been emailed yet. Press Email ${firstName(s.name)} now, or copy the link and send it yourself. It works until ${dayOf(a.expires_at)}.`;
  wrap.append(copy, done, box, el("p", "ag-hint", hint));
  if (store.demoSign) {
    const play = el("button", "btn btn-small btn-quiet", `Demo: sign as ${s.name}`); play.type = "button";
    play.onclick = async () => {
      try {
        const b = await store.demoSign(a.id), next = (b.signers || []).find((x) => x.turn);
        replace(b, b.status === "completed" ? `dl-${b.id}` : `copy-${b.id}`);
        say(b.status === "completed" ? `Everyone has signed ${b.title}.`
          : `${s.name} has signed (demo).${b.notify === "email" && next?.emailed_at ? ` ${next.name} has been emailed their link (demo: nothing was really sent).` : ""}`);
      }
      catch (err) { say(err.message); }
    };
    wrap.append(play);
  }
  return wrap;
}

function voidForm(a, store, { done, cancel }) {
  const f = el("form", "ag-void");
  const id = `ag-void-${a.id}`;
  const lab = el("label", null, "Why are you withdrawing it? The signers will see that it was withdrawn."); lab.htmlFor = id;
  const ta = el("textarea"); ta.id = id; ta.rows = 2; ta.maxLength = 500; ta.required = true;
  ta.placeholder = "For example: the rent was wrong, a new copy is being sent";
  const yes = el("button", "btn btn-primary", "Withdraw it"); yes.type = "submit";
  const no = el("button", "btn btn-quiet", "Keep it"); no.type = "button"; no.onclick = cancel;
  const err = el("p", "ag-msg ag-err"); err.setAttribute("role", "alert");
  const row = el("div", "ag-actions"); row.append(yes, no);
  f.append(lab, ta, row, err);
  f.onsubmit = async (e) => {
    e.preventDefault();
    const reason = ta.value.trim();
    if (!reason) { err.textContent = "Say why, so the team knows later."; ta.focus(); return; }
    yes.disabled = true; err.textContent = "";
    try { done(await store.withdraw(a.id, reason)); }
    catch (x) { err.textContent = x.message; yes.disabled = false; }
  };
  return f;
}

// ---------------- the signed PDF to the job folder (README "Saving the signed PDF to the job folder") ----------------
const SAVE_CAP = 12 * 1024 * 1024;
// terms of business belong to the client: a client ref (C379) saves in the client's own folder, a job ref in the job's
const folderOf = (a) => (/^\s*C\d+\s*$/i.test(a?.job_ref || "") ? "client folder" : "job folder");
const saveWhy = (err) => (err === "connect" ? "connect your Outlook first, so the board can save files for you" : String(err || "something went wrong").replace(/[.\s]+$/, ""));

// under a signed agreement: is it in the job folder?
function savedLine(a, store) {
  const p = el("p", "ag-save");
  if (!a.job_ref) { p.classList.add("ag-save-none"); p.textContent = "No job, so it can't be saved to a folder: download it instead."; return p; }
  if (a.saved_at) {
    p.classList.add("ag-save-ok");
    p.append(`Saved to the ${folderOf(a)} ${when(a.saved_at)}. `);
    const open = el("a", "ag-connect", "Open it"); open.href = a.saved_url || "#"; open.target = "_blank"; open.rel = "noopener";
    open.setAttribute("aria-label", `Open ${a.title} in the ${folderOf(a)}`);
    p.append(open);
    if (store.demo) {   // the demo's "file" is not real
      p.append(" ", el("span", null, "(Demo: nothing is really saved.)"));
      open.onclick = (e) => { e.preventDefault(); open.replaceWith(el("span", null, "There is no file to open in the demo.")); };
    }
    return p;
  }
  if (a.save_error) {
    p.classList.add("ag-save-failed");
    p.append(`Not saved to the ${folderOf(a)}: ${saveWhy(a.save_error)}. `);
    if (a.save_error === "connect") p.append(connectLink(lastMail?.connect_url), ". Then press Save now.");
    return p;
  }
  p.textContent = `Not saved to the ${folderOf(a)} yet. It saves by itself the next time the board opens, or press Save now.`;
  return p;
}

// the signed PDF, built here exactly as the download makes it
async function signedPdf(a, store) {
  const [{ agreement, events }, bytes] = await Promise.all([store.detail(a.id), store.document(a.id)]);
  return { out: await buildSignedPdf(bytes, agreement, events), name: signedName(agreement.file_name || a.file_name) };
}

// build and send it to the job folder; the agreement as the Worker saved it (saved_at, or save_error)
async function saveSigned(a, store) {
  if (!store.save) throw new Error("Saving to the job folder is not set up.");
  const { out } = await signedPdf(a, store);
  const blob = new Blob([out], { type: "application/pdf" });
  if (blob.size > SAVE_CAP) throw new Error(`The signed PDF is ${sizeOf(blob.size)}, over the 12 MB the job folder save takes. Download it and save it yourself.`);
  return store.save(a.id, blob);
}

// after the board loads: save signed agreements to their job folders by themselves, one at a time, at most 3,
// never asking anyone. Failures show only on the agreement. Answers the agreements it changed.
let autoSaving = false;
export async function autoSaveSigned(store) {
  if (autoSaving || !store?.save) return [];
  autoSaving = true;
  const changed = [];
  try {
    const due = (await store.list(null)).filter((a) => a.status === "completed" && a.job_ref && !a.saved_at
      && (!a.save_tried_at || Date.now() - Date.parse(a.save_tried_at) > 6 * 36e5))
      .sort((x, y) => String(x.completed_at || "").localeCompare(String(y.completed_at || ""))).slice(0, 3);
    for (const a of due) {
      try { changed.push(await saveSigned(a, store)); } catch { /* not built or not sent: tried again next load */ }
    }
  } catch { /* the list could not be read: nothing to do */ }
  finally { autoSaving = false; }
  return changed;
}

async function download(a, store, btn, msg) {
  btn.disabled = true; msg.classList.remove("ag-err");
  msg.textContent = "Making the signed PDF…";
  try {
    const { out, name } = await signedPdf(a, store);
    const url = URL.createObjectURL(new Blob([out], { type: "application/pdf" }));
    const link = el("a"); link.href = url; link.download = name; link.hidden = true;
    document.body.append(link); link.click(); link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
    msg.textContent = `Saved as "${name}" in your Downloads.${a.saved_at || !a.job_ref ? "" : ` It is not in the ${folderOf(a)} yet: press Save now.`}`;
    store.downloaded(a.id).catch(() => { /* the PDF is made; only the audit line was missed */ });
  } catch (err) {
    msg.textContent = err.message; msg.classList.add("ag-err");
  }
  btn.disabled = false;
}

// ---------------- "Send an agreement for signing" ----------------
// What needs signing: the documents Banks sends for signature, from what staff sent by DocuSign and noted on monday
// (15 Dec 2026). An option's value is its name, so one in "Most used" and in its own section is the same choice. "Something else" lets them type it. Signers see the choice, plus the optional detail after a dash.
const SIGN_KINDS = [
  // the ones sent most often (monday and DocuSign, 2025-26), first; each is also in its own section below
  ["Most used", ["Terms of business", "Terms of business and form of appointment", "Form of appointment",
    "Conditions of engagement", "Farm business tenancy", "Licence", "Undertaking for fees", "Wayleave"]],
  ["New client", ["Terms of business", "Terms of business and form of appointment", "Form of appointment", "Conditions of engagement",
    "Letter of authority to act", "Conflict of interest letter", "Fee quote acceptance"]],
  ["Lettings and land", ["Farm business tenancy", "Assured shorthold tenancy", "Grazing licence", "Licence",
    "Lease", "Heads of terms", "Rent review memorandum", "Inventory and schedule of condition"]],
  ["Sales", ["Sole agency agreement", "Agency agreement"]],
  ["Compensation and utilities", ["Wayleave", "Easement", "Option agreement", "Undertaking for fees", "Compensation claim"]],
  ["Grants", ["Grant claim declaration", "Grant application declaration"]],
];
const OTHER_KIND = "Something else";
function sendForm(ref, store, { sent, cancel }, jobs = null) {
  const formKey = ref || "sign";   // for element ids; Banks-E-Sign has no job until one is picked
  const f = el("form", "ag-form");
  f.append(el("h4", null, "Send an agreement for signing"));
  let file = null, rows = [{ name: "", role: "", email: "" }];

  // signer 1 from the job card (README "Filling in the client"): the card's Client and client_contact.Email, unless
  // the person typed signer 1 themselves. rows[i].auto marks a row we filled; typing in its name or email clears it.
  const pickBox = el("div", "ag-pick"); pickBox.hidden = true; pickBox.setAttribute("role", "group"); pickBox.setAttribute("aria-label", "Pick the job");
  let fillSeq = 0;
  const firstEmail = (v) => (String(v || "").match(/[^\s@;,<>]+@[^\s@;,<>]+\.[^\s@;,<>]+/) || [""])[0];
  // everyone on this job who could sign: the client (job card), then people seen on its emails (card.people)
  const jobPeople = () => {
    const c = cardNow || {}, out = [], seen = new Set();
    const put = (name, email, role) => {
      email = firstEmail(email).toLowerCase();
      if (!email || seen.has(email)) return;
      seen.add(email); out.push({ name: String(name || "").trim().slice(0, 120), email: email.slice(0, 200), role });
    };
    if (c.Client) put(c.Client, c.client_contact?.Email, "Client");
    for (const p of Array.isArray(c.people) ? c.people : []) put(p.name, p.email, String(p.role || "").replace(/^./, (x) => x.toUpperCase()));
    return out;
  };
  const unfill = () => { const r = rows[0]; if (r?.auto) { Object.assign(r, { name: "", email: "", auto: false }); drawRows(); } };
  const showPick = (mine) => {
    pickBox.replaceChildren(el("span", "ag-label", `Kept as ${mine[0]["Job ref"].replace(/-\d+$/, "")}, the whole client (as for terms of business), so it saves in the client folder. Or pick one job:`), ...mine.map((j) => {
      const b = el("button", "btn btn-small", [j["Job ref"], j["Job in short"]].filter(Boolean).join(" · ")); b.type = "button";
      b.onclick = () => { jobIn.value = j["Job ref"]; fillFrom(j["Job ref"]); jobIn.focus(); };
      return b;
    }));
    pickBox.hidden = false;
  };
  async function fillFrom(raw) {
    const seq = ++fillSeq;
    pickBox.hidden = true; pickBox.replaceChildren();
    const want = String(raw || "").trim().split(/\s/)[0].toUpperCase();
    let jobRef = ref || (/^C\d+-\d+$/.test(want) ? want : null);
    if (!jobRef && /^C\d+$/.test(want)) {   // a client ref: its one job, or a list to pick from
      const all = (await Promise.resolve(typeof jobs === "function" ? jobs() : jobs || store.jobs?.()).catch(() => null)) || [];
      if (seq !== fillSeq) return;
      const mine = all.filter((j) => String(j["Job ref"] || "").toUpperCase().startsWith(`${want}-`));
      if (mine.length) jobRef = mine[0]["Job ref"];   // the client's name and email are on every one of their job cards
      if (mine.length > 1) showPick(mine);
    }
    const card = jobRef && store.job ? await store.job(jobRef) : null;
    if (seq !== fillSeq) return;
    cardNow = card; cardRef = jobRef; tplPrefill(); drawRows();   // the "who" pick list follows the job
    if (!card?.Client) { unfill(); return; }
    const r = rows[0];
    if (!r || rows.some((x, i) => i > 0 && x.auto) || (!r.auto && (r.name.trim() || r.email.trim()))) return;   // the person's own
    Object.assign(r, { name: String(card.Client).trim().slice(0, 120), email: firstEmail(card.client_contact?.Email).slice(0, 200), auto: true });
    drawRows();
  }

  // which job, on Banks-E-Sign (on a job's page it is that job)
  let jobIn = null;
  if (!ref) {
    const jId = "ag-job-sign", listId = "ag-job-list";
    const jl = el("label", "ag-label", "Which job or client is it for? A job ref (C12-3), or the client ref (C12) for terms of business."); jl.htmlFor = jId;
    jobIn = el("input"); jobIn.id = jId; jobIn.type = "text"; jobIn.maxLength = 40; jobIn.required = true; jobIn.autocomplete = "off";
    jobIn.placeholder = "For example: C12-3, or C12 for the client"; jobIn.setAttribute("list", listId);
    const dl = el("datalist"); dl.id = listId;
    const fill = (all) => dl.replaceChildren(...(all || []).filter((j) => j["Job ref"]).map((j) => {
      const o = el("option"); o.value = j["Job ref"]; o.label = [j["Client"], j["Job in short"]].filter(Boolean).join(" · "); return o;
    }));
    Promise.resolve(typeof jobs === "function" ? jobs() : jobs || store.jobs?.()).then(fill).catch(() => {});
    f.append(el("div", "ag-field", null)); f.lastChild.append(jl, jobIn, dl, pickBox);
    // a job ref, or a client ref with one job, fills signer 1 (debounced: the card is read once typing stops)
    let wait = 0;
    const later = () => { clearTimeout(wait); wait = setTimeout(() => fillFrom(jobIn.value), 300); };
    jobIn.addEventListener("input", later); jobIn.addEventListener("change", later);
  }

  // what it is
  const kId = `ag-kind-${formKey}`, tId = `ag-title-${formKey}`, dId = `ag-detail-${formKey}`;
  const kl = el("label", "ag-label", "What needs signing?"); kl.htmlFor = kId;
  const kind = el("select"); kind.id = kId; kind.required = true;
  const none = el("option", null, "Choose…"); none.value = ""; none.disabled = true; none.selected = true;
  kind.append(none, ...SIGN_KINDS.map(([group, names]) => {
    const g = el("optgroup"); g.label = group;
    g.append(...names.map((n) => { const o = el("option", null, n); o.value = n; return o; }));
    return g;
  }), Object.assign(el("option", null, OTHER_KIND), { value: OTHER_KIND }));
  const tl = el("label", "ag-label", "What is it called?"); tl.htmlFor = tId;
  const title = el("input"); title.id = tId; title.type = "text"; title.maxLength = 150; title.autocomplete = "off";
  title.placeholder = "For example: Access agreement";
  const otherBox = el("div", "ag-field", null); otherBox.append(tl, title); otherBox.hidden = true;
  const dl2 = el("label", "ag-label", "Which property, field or deal? (optional)"); dl2.htmlFor = dId;
  const detail = el("input"); detail.id = dId; detail.type = "text"; detail.maxLength = 100; detail.autocomplete = "off";
  detail.placeholder = "For example: Glebe Farm";
  kind.onchange = () => { otherBox.hidden = kind.value !== OTHER_KIND; title.required = !otherBox.hidden; if (!otherBox.hidden) title.focus(); };
  f.append(el("div", "ag-field", null)); f.lastChild.append(kl, kind);
  f.append(otherBox);
  f.append(el("div", "ag-field", null)); f.lastChild.append(dl2, detail);
  // what signers see: the choice (or what was typed), then the detail after a dash
  const finalTitle = () => {
    const what = kind.value === OTHER_KIND ? title.value.trim() : kind.value;
    const more = detail.value.trim();
    return (what && more ? `${what} - ${more}` : what).slice(0, 150);
  };
  // a client ref (C379) is client-level paperwork: start on terms of business if nothing is chosen yet
  if (jobIn) jobIn.addEventListener("change", () => {
    if (!kind.value && /^\s*C\d+\s*$/i.test(jobIn.value)) kind.value = "Terms of business";
  });

  // ---- the Banks template for what needs signing (README "Templates"): its fields, pre-filled from the job card ----
  // Staff can use it (the PDF is made here, in the board's design) or upload their own PDF instead.
  let cardNow = null, cardRef = null, tplMeta = null, tplParts = null, tplSeq = 0, staffMap = {};
  const tplVals = {}, typed = new Set();
  const tplBox = el("div", "ag-tpl"); tplBox.hidden = true;
  f.append(tplBox);
  const useTpl = () => !!tplMeta && tplBox.querySelector("input[name=ag-src]:checked")?.value !== "own";
  const money = (v) => { const n = Number(String(v ?? "").replace(/[£,\s]/g, "")); return Number.isFinite(n) && String(v).trim() !== "" ? n.toLocaleString("en-GB", { minimumFractionDigits: n % 1 ? 2 : 0, maximumFractionDigits: 2 }) : String(v ?? ""); };
  // what the board knows, by the template's "from" names
  const known = () => {
    const c = cardNow || {}, cc = c.client_contact || {};
    const want = String(jobIn?.value || ref || "").trim().split(/\s/)[0].toUpperCase();
    const jobRef = /^C\d+-\d+$/.test(want) ? want : (ref || "");
    const who = staffMap[c.Surveyor] || {};
    const sbi = String(c["Reference numbers"] || "").match(/\bSBI\b[\s:#-]*([\d ]{6,14}\d)/i);
    return {
      "client.name": c.Client, "client.address": cc.Address, "client.email": firstEmail(cc.Email), "client.phone": cc.Phone,
      "client.ref": (jobRef || want).replace(/-\d+$/, "") || "", "job.ref": jobRef, "job.title": c["Job in short"], "job.service": c.Service,
      "job.fee": c["Fee £"] != null && c["Fee £"] !== "" ? money(c["Fee £"]) : "", "surveyor.name": who.name || c.Surveyor, "surveyor.quals": who.quals,
      "today": longDate(), "refs.sbi": sbi ? sbi[1].replace(/\s+/g, " ").trim() : "",
    };
  };
  function tplPrefill() {
    if (!tplMeta) return;
    const k = known();
    for (const fd of tplMeta.fields || []) {
      if (typed.has(fd.key)) continue;
      if (!fd.from) { if (fd.default != null && !tplVals[fd.key]) tplVals[fd.key] = String(fd.default); continue; }   // the template's usual wording
      const v = k[fd.from] || fd.default;
      tplVals[fd.key] = v == null ? "" : String(v);
      const input = tplBox.querySelector(`[data-key="${fd.key}"]`);
      if (input) { input.value = fd.type === "date" ? "" : tplVals[fd.key]; input.closest(".ag-tf")?.classList.toggle("is-auto", !!tplVals[fd.key]); }
    }
  }
  const drawTpl = () => {
    tplBox.replaceChildren();
    tplBox.hidden = !tplMeta;
    fileField.hidden = useTpl();
    if (!tplMeta) return;
    const srcId = `ag-src-${formKey}`;
    const radio = (value, text, on) => {
      const r = el("input"); r.type = "radio"; r.name = "ag-src"; r.value = value; r.id = `${srcId}-${value}`; r.checked = on;
      r.onchange = drawTpl;
      const l = el("label", null, text); l.htmlFor = r.id;
      const w = el("div", "ag-radio"); w.append(r, l); return w;
    };
    const on = useTpl() || !tplBox.dataset.own;
    tplBox.append(el("span", "ag-label", "The document"),
      radio("tpl", `Use our ${tplMeta.title} template, filled in for you`, on), radio("own", "Upload my own PDF instead", !on));
    tplBox.dataset.own = on ? "" : "1";
    fileField.hidden = on;
    if (!on) return;
    if (tplMeta.new) tplBox.append(el("p", "ag-hint ag-tpl-new", "New template: Luke checks the wording before it is first used."));
    tplBox.append(el("p", "ag-hint", "Filled in from the job card where we know it (marked). Check each one; change anything that is not right."));
    // required and pre-filled fields first; the optional ones (an inventory has hundreds of rows) folded away
    const grid = el("div", "ag-tgrid"), more = el("div", "ag-tgrid");
    const extra = (fd) => !fd.required && !fd.from && !tplVals[fd.key];
    for (const fd of tplMeta.fields || []) {
      const id = `ag-tf-${formKey}-${fd.key}`;
      const wrapF = el("div", "ag-tf" + (fd.type === "textarea" ? " ag-tf-wide" : "") + (tplVals[fd.key] && !typed.has(fd.key) && fd.from ? " is-auto" : ""));
      const lab = el("label", "ag-label", `${fd.label}${fd.required ? "" : " (optional)"}`); lab.htmlFor = id;
      let input;
      if (fd.type === "textarea") { input = el("textarea"); input.rows = 2; }
      else if (fd.type === "choice") {
        input = el("select");
        input.append(Object.assign(el("option", null, "Choose…"), { value: "" }), ...(fd.options || []).map((o) => Object.assign(el("option", null, o), { value: o })));
      } else { input = el("input"); input.type = fd.type === "date" ? "date" : fd.type === "email" ? "email" : "text"; input.autocomplete = "off"; }
      input.id = id; input.dataset.key = fd.key;
      if (fd.hint) input.placeholder = fd.hint;
      if (fd.type !== "date") input.value = tplVals[fd.key] || "";
      input.addEventListener("input", () => { tplVals[fd.key] = input.value; typed.add(fd.key); wrapF.classList.remove("is-auto"); });
      input.addEventListener("change", () => { tplVals[fd.key] = input.value; typed.add(fd.key); wrapF.classList.remove("is-auto"); });
      wrapF.append(lab, input);
      (extra(fd) ? more : grid).append(wrapF);
    }
    tplBox.append(grid);
    if (more.children.length) {
      const d = el("details", "ag-tmore");
      d.append(el("summary", null, `More details you can fill in (${more.children.length}), optional`), more);
      tplBox.append(d);
    }
    const pv = el("button", "btn btn-small", "Preview the PDF"); pv.type = "button";
    pv.onclick = async () => {
      pv.disabled = true; pv.textContent = "Making the PDF…";
      try { const fl = await tplFile(); const url = URL.createObjectURL(fl); window.open(url, "_blank", "noopener"); setTimeout(() => URL.revokeObjectURL(url), 120_000); }
      catch (err) { msg.textContent = err.message || String(err); msg.classList.add("ag-err"); }
      finally { pv.disabled = false; pv.textContent = "Preview the PDF"; }
    };
    tplBox.append(pv);
  };
  // the values as they go in the document: dates in words, money with commas
  const tplValues = () => {
    const out = {};
    for (const fd of tplMeta.fields || []) {
      let v = String(tplVals[fd.key] ?? "").trim();
      if (fd.type === "date" && /^\d{4}-\d{2}-\d{2}$/.test(v)) v = longDate(new Date(`${v}T12:00:00Z`));
      if (fd.type === "money" && v) v = money(v);
      out[fd.key] = v;
    }
    return out;
  };
  const tplMissing = () => (tplMeta.fields || []).filter((fd) => fd.required && !String(tplVals[fd.key] ?? "").trim());
  async function tplFile() {
    const parts = tplParts || (tplParts = await Promise.all((tplMeta.includes || [tplMeta.id]).map((id) => store.template(id))));
    const want = String(jobIn?.value || ref || "").trim().split(/\s/)[0].toUpperCase();
    const { bytes } = await renderTemplate(parts, tplValues(), { title: finalTitle() || tplMeta.title, kind: kind.value === OTHER_KIND ? "" : kind.value, ref: want });
    const name = `${(finalTitle() || tplMeta.title).replace(/["*:<>?/\\|#%]/g, "").trim()}.pdf`;
    return new File([bytes], name, { type: "application/pdf" });
  }
  // signers from the template's parties: signer 1 is the client's party; the others get a row with their role
  const tplSigners = () => {
    const parties = (tplMeta?.parties || []).map((p) => { const [who, label] = p.split("|"); return { who, role: who === "client" ? "Client" : who.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase()), label }; });
    if (!parties.length) return;
    // the client's own party first (signer 1 is the client): usually landlord, licensor, grantor or claimant
    const CLIENTISH = ["client", "landlord", "licensor", "grantor", "claimant", "vendor", "seller"];
    const rank = (p) => { const i = CLIENTISH.indexOf(p.who); return i < 0 ? 99 : i; };
    parties.sort((p, q) => rank(p) - rank(q));
    if (rows[0] && !rows[0].role.trim()) rows[0].role = parties[0].role;
    if (rows.length === 1 && parties.length > 1) {   // only while the person has not added signers themselves
      for (const p of parties.slice(1)) if (!rows.some((r) => r.role.trim().toLowerCase() === p.role.toLowerCase())) rows.push({ name: "", role: p.role, email: "" });
    }
    drawRows();
  };
  const loadTpl = async () => {
    const seq = ++tplSeq;
    tplMeta = null; tplParts = null; drawTpl();
    if (!kind.value || kind.value === OTHER_KIND || !store.templates) return;
    const idx = await store.templates();
    if (seq !== tplSeq) return;
    staffMap = idx.staff || {};
    tplMeta = (idx.templates || []).find((t) => t.kind === kind.value) || null;
    if (!tplMeta) return;
    for (const k of Object.keys(tplVals)) if (!typed.has(k)) delete tplVals[k];
    tplPrefill(); drawTpl(); tplSigners();
  };
  { const was = kind.onchange; kind.onchange = () => { was(); loadTpl(); }; }
  if (jobIn) jobIn.addEventListener("change", () => setTimeout(() => { if (kind.value && !tplMeta) loadTpl(); }, 0));

  // the PDF: picker or drop
  const pick = el("input"); pick.type = "file"; pick.accept = "application/pdf,.pdf"; pick.hidden = true; pick.id = `ag-file-${formKey}`;
  const drop = el("div", "ag-drop");
  const choose = el("button", "btn btn-small", "Choose a PDF"); choose.type = "button";
  choose.setAttribute("aria-describedby", `ag-file-help-${formKey}`);
  const fileLine = el("p", "ag-file");
  const fileHelp = el("p", "ag-hint", "Or drop it here. One PDF, up to 10 MB."); fileHelp.id = `ag-file-help-${formKey}`;
  const fileErr = el("p", "ag-msg ag-err"); fileErr.setAttribute("role", "alert");
  drop.append(choose, fileHelp, fileLine, pick);
  const fileField = el("div", "ag-field");
  fileField.append(el("span", "ag-label", "The PDF to sign"), drop, fileErr);
  f.append(fileField);
  const showFile = () => {
    fileLine.replaceChildren();
    if (!file) { choose.textContent = "Choose a PDF"; return; }
    choose.textContent = "Choose a different PDF";
    fileLine.append(el("strong", null, file.name), ` (${sizeOf(file.size)}) `);
    const rm = el("button", "ag-textbtn", "Remove"); rm.type = "button";
    rm.setAttribute("aria-label", `Remove ${file.name}`);
    rm.onclick = () => { file = null; pick.value = ""; showFile(); choose.focus(); };
    fileLine.append(rm);
  };
  const take = async (f0) => {
    fileErr.textContent = "";
    if (!f0) return;
    const why = await badPdf(f0);
    if (why) { fileErr.textContent = why; return; }
    file = f0;
    if (!kind.value) { kind.value = OTHER_KIND; kind.onchange(); title.value = f0.name.replace(/\.pdf$/i, "").slice(0, 150); }
    showFile();
  };
  choose.onclick = () => pick.click();
  pick.onchange = () => take(pick.files[0]);
  drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("is-over"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("is-over"));
  drop.addEventListener("drop", (e) => {
    e.preventDefault(); drop.classList.remove("is-over");
    const fs = [...(e.dataTransfer?.files || [])];
    if (fs.length > 1) { fileErr.textContent = "Drop one PDF at a time."; return; }
    take(fs[0]);
  });

  // email each signer their link when it is their turn (the default), from the sender's own Outlook
  const nId = `ag-notify-${formKey}`;
  const notify = el("input"); notify.type = "checkbox"; notify.id = nId; notify.checked = notify.defaultChecked = true;
  const nl = el("label", null, "Email each signer their link when it's their turn (from your Outlook)"); nl.htmlFor = nId;
  const notifyWrap = el("div", "ag-notify"); notifyWrap.append(notify, nl);
  const mailNote = el("p", "ag-mailnote"); mailNote.hidden = true; mailNote.setAttribute("role", "status");
  f.append(notifyWrap, mailNote);
  const showMailNote = () => {
    mailNote.replaceChildren();
    mailNote.hidden = !(notify.checked && lastMail && lastMail.connected === false);
    if (!mailNote.hidden) mailNote.append(`${NOT_CONNECTED} `, connectLink(lastMail.connect_url), ". You can still send it and copy each link yourself.");
  };
  // ask whether this person's Outlook is connected: on opening the form, and on Banks-E-Sign load
  f.checkMail = async () => {
    try { if (store.mail) lastMail = await store.mail(); } catch { /* not known: say nothing */ }
    showMailNote();
    return lastMail;
  };

  // who signs, in order
  const fs = el("fieldset", "ag-signers-edit");
  const rowsHint = el("p", "ag-hint");
  fs.append(el("legend", null, "Who signs, in order"), rowsHint);
  const ol = el("ol", "ag-rows");
  const add = el("button", "btn btn-small", "Add another signer"); add.type = "button";
  fs.append(ol, add);
  f.append(fs);
  const drawRows = (focus) => {
    rowsHint.textContent = "The first person signs first. The next person can sign only after them. " + (notify.checked
      ? "Each person is emailed their own link when it is their turn."
      : "Email is optional and for your notes: nothing is emailed, so you send each link yourself.");
    ol.replaceChildren(...rows.map((r, i) => {
      const li = el("li", "ag-row");
      li.append(el("span", "ag-pos", String(i + 1)));
      const field = (key, label, attrs) => {
        const id = `ag-${formKey}-${key}-${i}`;
        const w = el("div", "ag-cell");
        const l = el("label", "ag-label", label); l.htmlFor = id;
        const inp = el("input"); inp.id = id; Object.assign(inp, attrs); inp.value = r[key];
        inp.oninput = () => {
          r[key] = inp.value;
          if (r.auto && key !== "role") { r.auto = false; li.querySelector(".ag-filled")?.remove(); }   // typed by the person now
        };
        w.append(l, inp); return w;
      };
      // pick someone on this job (the client, then people seen on its emails), or type someone else
      const ppl = jobPeople();
      if (ppl.length) {
        const id = `ag-${formKey}-who-${i}`;
        const w = el("div", "ag-cell ag-cell-who");
        const l = el("label", "ag-label", `Signer ${i + 1}: who`); l.htmlFor = id;
        const sel = el("select"); sel.id = id;
        const own = el("option", null, "Someone else: type below"); own.value = "";
        sel.append(own, ...ppl.map((p, k) => {
          const o = el("option", null, [p.name || p.email, p.role, p.name ? p.email : ""].filter(Boolean).join(" · ")); o.value = String(k);
          return o;
        }));
        const at = ppl.findIndex((p) => p.email && p.email === r.email.trim().toLowerCase());
        sel.value = at < 0 ? "" : String(at);
        sel.onchange = () => {
          const p = ppl[Number(sel.value)];
          if (p) Object.assign(r, { name: p.name || r.name, email: p.email, auto: false });
          else Object.assign(r, { name: "", email: "", auto: false });
          drawRows(p && !p.name ? `name-${i}` : `who-${i}`);
        };
        w.append(l, sel); li.append(w); li.classList.add("has-who");
      }
      li.append(
        field("name", `Signer ${i + 1}: name`, { type: "text", required: true, maxLength: 120, autocomplete: "off" }),
        field("role", "Role (optional)", { type: "text", maxLength: 60, placeholder: i === 0 ? "For example: Landlord" : "", autocomplete: "off" }),
        field("email", notify.checked ? "Email" : "Email (optional)", { type: "email", required: notify.checked, maxLength: 200, autocomplete: "off" }),
      );
      const tools = el("div", "ag-row-tools");
      const mk = (label, aria, key, onClick, disabled) => {
        const b = el("button", "ag-iconbtn", label); b.type = "button"; b.setAttribute("aria-label", aria); b.title = aria;
        b.dataset.key = `${key}-${i}`; b.disabled = disabled; b.onclick = onClick; return b;
      };
      tools.append(
        mk("↑", `Move signer ${i + 1} up`, "up", () => { [rows[i - 1], rows[i]] = [rows[i], rows[i - 1]]; drawRows(i - 1 > 0 ? `up-${i - 1}` : `down-${i - 1}`); }, i === 0),
        mk("↓", `Move signer ${i + 1} down`, "down", () => { [rows[i + 1], rows[i]] = [rows[i], rows[i + 1]]; drawRows(i + 1 < rows.length - 1 ? `down-${i + 1}` : `up-${i + 1}`); }, i === rows.length - 1),
        mk("✕", `Remove signer ${i + 1}`, "rm", () => { rows.splice(i, 1); drawRows(rows.length ? `name-${Math.min(i, rows.length - 1)}` : null); }, rows.length === 1),
      );
      li.append(tools);
      if (i === 0 && r.auto) li.append(el("p", "ag-hint ag-filled", "Filled from the job card. Change it if someone else signs."));
      return li;
    }));
    add.hidden = rows.length >= MAX_SIGNERS;
    if (focus?.startsWith("name-")) document.getElementById(`ag-${formKey}-name-${focus.slice(5)}`)?.focus();
    else if (focus?.startsWith("who-")) document.getElementById(`ag-${formKey}-who-${focus.slice(4)}`)?.focus();
    else if (focus) ol.querySelector(`[data-key="${focus}"]`)?.focus();
  };
  add.onclick = () => { if (rows.length < MAX_SIGNERS) { rows.push({ name: "", role: "", email: "" }); drawRows(`name-${rows.length - 1}`); } };
  notify.onchange = () => { drawRows(); showMailNote(); };
  drawRows();

  // send
  const send = el("button", "btn btn-primary", "Send for signing"); send.type = "submit";
  const back = el("button", "btn btn-quiet", "Cancel"); back.type = "button";
  const msg = el("p", "ag-msg"); msg.setAttribute("role", "status");
  const row = el("div", "ag-actions"); row.append(send, back);
  f.append(row, msg);
  const reset = () => {
    f.reset(); file = null; pick.value = ""; rows = [{ name: "", role: "", email: "" }]; showFile(); drawRows(); showMailNote(); fileErr.textContent = ""; msg.textContent = "";
    fillFrom(ref);   // a job's page starts again with its client filled in; Banks-E-Sign's empty job field clears the pick list
  };
  back.onclick = () => { reset(); cancel(); };

  f.onsubmit = async (e) => {
    e.preventDefault();
    msg.classList.remove("ag-err"); msg.textContent = "";
    if (useTpl()) {
      const gap = tplMissing();
      if (gap.length) {
        msg.textContent = `Fill in: ${gap.map((g) => g.label).join(", ")}.`; msg.classList.add("ag-err");
        tplBox.querySelector(`[data-key="${gap[0].key}"]`)?.focus(); return;
      }
      try { file = await tplFile(); }
      catch (err) { msg.textContent = `The PDF could not be made: ${err.message || err}`; msg.classList.add("ag-err"); return; }
    }
    if (!file) { fileErr.textContent = "Choose the PDF to be signed."; choose.focus(); return; }
    if (!finalTitle()) { msg.textContent = "Say what needs signing."; msg.classList.add("ag-err"); (kind.value ? title : kind).focus(); return; }
    const job = ref || jobIn.value.trim().split(/\s/)[0];
    if (!job) { msg.textContent = "Say which job it is for."; msg.classList.add("ag-err"); jobIn.focus(); return; }
    const signers = rows.map((r) => ({ name: r.name.trim(), role: r.role.trim(), email: r.email.trim() }));
    const blank = signers.findIndex((s) => !s.name);
    if (blank >= 0) { document.getElementById(`ag-${formKey}-name-${blank}`)?.focus(); msg.textContent = `Signer ${blank + 1} needs a name.`; msg.classList.add("ag-err"); return; }
    const badEmail = signers.findIndex((s) => (notify.checked || s.email) && !EMAIL.test(s.email));
    if (badEmail >= 0) {
      document.getElementById(`ag-${formKey}-email-${badEmail}`)?.focus();
      msg.textContent = signers[badEmail].email ? `Signer ${badEmail + 1}'s email address does not look right.`
        : `Signer ${badEmail + 1} needs an email address to be emailed their link. Add it, or untick "Email each signer".`;
      msg.classList.add("ag-err"); return;
    }
    const fd = new FormData();
    fd.append("job", job);
    fd.append("title", finalTitle());
    fd.append("file", file, file.name);
    fd.append("notify", notify.checked ? "email" : "none");
    fd.append("signers", JSON.stringify(signers.map((s) => ({ name: s.name, ...(s.role ? { role: s.role } : {}), ...(s.email ? { email: s.email } : {}) }))));
    send.disabled = true; msg.textContent = "Sending…";
    try { const a = await store.send(fd); reset(); sent(a); }
    catch (err) { msg.textContent = err.message; msg.classList.add("ag-err"); }
    send.disabled = false;
  };
  if (ref) fillFrom(ref);   // a job's page: its client from the start
  return f;
}

// why a file cannot be sent, or "" if it can
async function badPdf(file) {
  if (!/\.pdf$/i.test(file.name) && file.type !== "application/pdf") return `"${file.name}" is not a PDF. Save it as a PDF first (in Word: File, Save As, PDF).`;
  if (!file.size) return `"${file.name}" is empty.`;
  if (file.size > MAX_BYTES) return `"${file.name}" is ${sizeOf(file.size)}. The most is 10 MB: save it again with a smaller file size.`;
  try { if ((await file.slice(0, 5).text()) !== "%PDF-") return `"${file.name}" does not look like a real PDF. Save it as a PDF again and choose that.`; }
  catch { return `"${file.name}" could not be read.`; }
  return "";
}

// ---------------- Banks-E-Sign: every agreement on one page ----------------
// Filters: waiting for signatures (out, in date), signed, needs a look (declined or expired), withdrawn, all.
const PAGE_FILTERS = [
  ["waiting", "Waiting", (a) => chipKey(a) === "out"],
  ["signed", "Signed", (a) => a.status === "completed"],
  ["look", "Needs a look", (a) => ["declined", "expired"].includes(chipKey(a))],
  ["withdrawn", "Withdrawn", (a) => a.status === "voided"],
  ["all", "All", () => true],
];
const hay = (a) => [a.title, a.job_ref, a.file_name, a.created_by, ...(a.signers || []).flatMap((s) => [s.name, s.role, s.email])]
  .filter(Boolean).join(" ").toLowerCase();

export function signPage(root, store, { jobs, onCount } = {}) {
  root.replaceChildren();
  if (store.demo) root.append(el("p", "ag-demo", DEMO_NOTE));
  const mailNote = el("p", "ag-mailnote"); mailNote.hidden = true;   // Outlook not connected: shown while the form is shut

  // send a new one
  const openBtn = el("button", "btn btn-primary", "Send an agreement for signing"); openBtn.type = "button";
  openBtn.setAttribute("aria-expanded", "false"); openBtn.setAttribute("aria-controls", "ag-form-sign");
  const status = el("p", "ag-msg"); status.setAttribute("role", "status");
  const form = sendForm(null, store, {
    sent: (a) => { envs.unshift(a); closeForm(); filter = "waiting"; draw({ focus: `copy-${a.id}`, fresh: a.id });
      status.textContent = sentLine(a, store.demo); },
    cancel: () => { closeForm(); openBtn.focus(); },
  }, jobs);
  form.id = "ag-form-sign"; form.hidden = true;
  const showPageNote = () => {
    mailNote.replaceChildren();
    mailNote.hidden = !form.hidden || !(lastMail && lastMail.connected === false);
    if (!mailNote.hidden) mailNote.append(`${NOT_CONNECTED} `, connectLink(lastMail.connect_url), ". Until then, copy each link and send it yourself.");
  };
  const closeForm = () => { form.hidden = true; openBtn.hidden = false; openBtn.setAttribute("aria-expanded", "false"); showPageNote(); };
  openBtn.onclick = () => { form.hidden = false; openBtn.hidden = true; openBtn.setAttribute("aria-expanded", "true"); form.querySelector("input")?.focus(); showPageNote(); form.checkMail(); };
  form.checkMail().then(showPageNote);   // on load: is this person's Outlook connected?

  // filters and search, like All jobs
  const bar = el("nav", "filters"); bar.setAttribute("aria-label", "Show");
  const pills = el("div", "pills"); pills.setAttribute("role", "tablist");
  const search = el("label", "search");
  const q = el("input"); q.type = "search"; q.placeholder = "Search agreements"; q.autocomplete = "off";
  search.insertAdjacentHTML("afterbegin", icon("search"));   // a fixed icon from icons.js, no data in it
  search.append(el("span", "sr", "Search"), q);
  bar.append(pills, search);

  const list = el("ol", "ag-list");
  root.append(mailNote, openBtn, form, bar, status, list);

  let envs = [], filter = "waiting";
  const draw = ({ focus, fresh } = {}) => {
    pills.replaceChildren(...PAGE_FILTERS.map(([k, label, test]) => {
      const b = el("button", null, label); b.type = "button"; b.setAttribute("role", "tab");
      b.setAttribute("aria-selected", String(k === filter));
      b.append(el("span", "n", String(envs.filter(test).length)));
      b.onclick = () => { filter = k; draw(); };
      return b;
    }));
    const test = PAGE_FILTERS.find(([k]) => k === filter)[2], words = q.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const shown = envs.filter((a) => test(a) && words.every((w) => hay(a).includes(w)));
    list.replaceChildren(...shown.map((a) => envelopeItem(a, store, {
      replace: (b, f) => { envs = envs.map((x) => (x.id === b.id ? b : x)); draw({ focus: f }); },
      say: (t) => (status.textContent = t),
    }, a.id === fresh, true)));
    list.hidden = !shown.length;
    if (!shown.length && !fresh) status.textContent = !envs.length ? "No agreements yet. Send one to get started."
      : words.length ? "Nothing matches that search." : "Nothing here.";
    else if (!fresh && !focus) status.textContent = "";
    if (focus) list.querySelector(`[data-key="${focus}"]`)?.focus();
    onCount?.(envs.filter(PAGE_FILTERS[0][2]).length);
  };
  q.oninput = () => draw();
  status.textContent = "Loading agreements…";
  store.list(null).then((a) => { envs = a; status.textContent = ""; draw(); })
    .catch((err) => { status.textContent = err.message; status.classList.add("ag-err"); });
}

// how many agreements are waiting for signatures, for the menu
export async function waitingCount(store) {
  return (await store.list(null)).filter(PAGE_FILTERS[0][2]).length;
}

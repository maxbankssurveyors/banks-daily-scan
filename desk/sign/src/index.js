// Banks e-signing: the public signing page at sign.banks-surveyors.co.uk (our own DocuSign).
// The full contract (links, rules, limits) is in desk/sign/README.md; the tables are in desk/sign/schema.sql.
//
//   GET  /s/{id}/{position}/{mac}                the signing page for one signer
//   GET  /s/{id}/{position}/{mac}/document.pdf   the original PDF, to read in the page or on its own
//   POST /s/{id}/{position}/{mac}/sign           JSON {typed_name, read, consent, signature}: sign it
//   POST /s/{id}/{position}/{mac}/decline        JSON {reason}: decline to sign
//   POST /s/{id}/{position}/{mac}/viewed         JSON {}: the page's script records the first view
//   GET  /f/{id}/{mac}                           a client form: the client answers a report pack's questions
//   POST /f/{id}/{mac}/save                      JSON {answers: {question id: text}}: save them (again until closed)
//   GET  /logo.svg, /fonts/*.woff2               the page's own files (desk/sign/public)
//   anything else                                "This link is not right"
//
// The private link is the only check on the signer: mac = base64url(HMAC-SHA256(LINK_KEY, "{id}/{position}"))
// cut to 32 characters. Nothing about the link is stored, and a wrong link looks the same as a missing one.
// A client form's link is checked the same way on "form/{id}" (the desk Worker makes the form and its link).
// This Worker has no access to the board's sign-in, SharePoint or the mailbox. It only reads and writes
// the D1 database "banks-sign" (DB) and reads the original PDFs from KV (FILES).
//
// The Workers free plan allows 10 ms of CPU a request, so nothing here does heavy work: the PDF is passed
// through untouched, and a drawn signature is only checked for size and the PNG signature bytes.
// No dependencies, so the same file runs in Node for desk/sign/test.mjs.

const FIRM = "Banks Chartered Surveyors";
const MAC_LEN = 32;
const MAX_BODY = 300 * 1024;           // a sign request: the drawn signature plus a little JSON
const MAX_SIGNATURE = 200 * 1024;      // the PNG data URL, in characters
const MAX_NAME = 120;
const MAX_REASON = 500;
const MAX_UA = 300;
const PNG_DATA = "data:image/png;base64,";
const PNG_MAGIC = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];
const MAX_FORM_BODY = 64 * 1024;       // a client form's answers
const MAX_ANSWER = 2000;               // one answer, in characters
const MAX_ANSWERS = 40000;             // all of a form's answers together, as JSON
const FORM_LINK = /^\/f\/([A-Za-z0-9-]{1,64})\/([A-Za-z0-9_-]{1,64})(\/save)?$/;
const LINK = /^\/s\/([A-Za-z0-9-]{1,64})\/([1-9][0-9]?)\/([A-Za-z0-9_-]{1,64})(\/document\.pdf|\/sign|\/decline|\/viewed)?$/;
const FILES = new Set(["/logo.svg", "/fonts/carlito-latin-400-normal.woff2", "/fonts/carlito-latin-700-normal.woff2"]);

// On every response. The link is a secret, so no referrer, no caching and no search engines.
const SECURITY = {
  "Cache-Control": "no-store",
  "Referrer-Policy": "no-referrer",
  "X-Robots-Tag": "noindex, nofollow",
  "X-Content-Type-Options": "nosniff",
  "Cross-Origin-Opener-Policy": "same-origin",
  "Cross-Origin-Resource-Policy": "same-origin",
};
// Pages: only our own inline style and script (by nonce), our own files, and the PDF in a frame.
const pageCsp = (nonce) => `default-src 'none'; script-src 'nonce-${nonce}'; style-src 'nonce-${nonce}'; `
  + "img-src 'self' data:; font-src 'self'; frame-src 'self'; connect-src 'self'; "
  + "base-uri 'none'; form-action 'none'; frame-ancestors 'none'";
const PLAIN_CSP = "default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'";
// The PDF: shown inside our own page, so it may be framed by this site only. The browser's PDF viewer
// draws it, so nothing else is let in.
const PDF_CSP = "default-src 'none'; object-src 'self'; frame-ancestors 'self'";

const NOT_RIGHT = ["This link is not right",
  "Check you used the whole link you were sent. If it still does not work, ask Banks Chartered Surveyors to send it again."];

class HttpError extends Error {
  constructor(status, message, title) { super(message); this.status = status; this.title = title; }
}
const notFound = () => new HttpError(404, NOT_RIGHT[1], NOT_RIGHT[0]);

export default {
  async fetch(request, env, ctx) {
    const api = request.method === "POST";   // the page's own calls get JSON {error}; people get a page
    let res;
    try { res = await handle(request, env, ctx); }
    catch (err) {
      if (!(err instanceof HttpError)) {
        console.error("sign worker:", err?.stack || err);
        err = new HttpError(500, "Something went wrong on our side. Try again in a minute.", "Something went wrong");
      }
      res = api ? json({ error: err.message }, err.status) : plainPage(err.status, err.title || "Sorry", err.message);
      if (err.status === 503) res.headers.set("Retry-After", "60");
    }
    const out = new Response(res.body, res);   // responses from fetch have fixed headers, so copy first
    for (const [k, v] of Object.entries(SECURITY)) out.headers.set(k, v);
    if (!out.headers.has("Content-Security-Policy")) out.headers.set("Content-Security-Policy", PLAIN_CSP);
    if (!out.headers.has("X-Frame-Options")) out.headers.set("X-Frame-Options", "DENY");
    return out;
  },
};

async function handle(request, env, ctx) {
  const url = new URL(request.url);
  const path = url.pathname;
  if (FILES.has(path) && request.method === "GET" && env.ASSETS) return env.ASSETS.fetch(request);
  checkConfig(env);

  const f = FORM_LINK.exec(path);
  if (f) return clientForm(request, env, url, f);
  const m = LINK.exec(path);
  if (!m) throw notFound();
  const [, id, pos, mac, what = ""] = m;
  const position = Number(pos);
  // The link is checked before anything is looked up, so a guessed link learns nothing.
  if (!sameString(mac, await linkMac(env, id, pos))) throw notFound();

  if (request.method === "GET" && what === "") return signingPage(request, env, id, position, mac);
  if (request.method === "GET" && what === "/document.pdf") return documentPdf(env, id, position);
  if (request.method === "POST" && (what === "/sign" || what === "/decline" || what === "/viewed")) {
    const origin = request.headers.get("Origin");
    if (origin && origin !== url.origin) throw new HttpError(403, "That came from another website, so nothing was saved.");
    const type = (request.headers.get("Content-Type") || "").split(";")[0].trim().toLowerCase();
    if (type !== "application/json") throw new HttpError(415, "That could not be read.");
    const body = await readBody(request, MAX_BODY, "That is too big to send. If you drew a signature, press Clear and draw it again.");
    if (what === "/viewed") return viewed(request, env, id, position);
    return what === "/sign" ? sign(request, env, ctx, id, position, body) : decline(request, env, id, position, body);
  }
  throw notFound();
}

function checkConfig(env) {
  const missing = ["DB", "FILES", "LINK_KEY"].filter((k) => !env[k]);
  if (env.LINK_KEY && String(env.LINK_KEY).length < 32) missing.push("LINK_KEY (at least 32 characters)");
  if (missing.length) {
    console.error(`sign worker: not set: ${missing.join(", ")}`);
    throw new HttpError(500, "Please tell Banks Chartered Surveyors.", "Signing is not set up yet");
  }
}

// ---------------------------------------------------------------- small pieces
const enc = (s) => new TextEncoder().encode(s);
const utf8 = (bytes) => new TextDecoder().decode(bytes);
const toB64url = (buf) => {
  const bytes = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
  let bin = "";
  for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
};
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const nowIso = () => new Date().toISOString();

function json(body, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json; charset=utf-8" } });
}

let keyCache = { raw: undefined, key: null };
async function macOf(env, message) {
  if (keyCache.raw !== env.LINK_KEY) {
    const key = await crypto.subtle.importKey("raw", enc(env.LINK_KEY), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
    keyCache = { raw: env.LINK_KEY, key };
  }
  return toB64url(await crypto.subtle.sign("HMAC", keyCache.key, enc(message))).slice(0, MAC_LEN);
}
const linkMac = (env, id, position) => macOf(env, `${id}/${position}`);

// Compares every character, whatever the first difference, so the time taken says nothing about the link.
function sameString(a, b) {
  let diff = a.length ^ b.length;
  for (let i = 0; i < b.length; i++) diff |= (a.charCodeAt(i) | 0) ^ b.charCodeAt(i);
  return diff === 0;
}

// Reads at most `max` bytes, whatever Content-Length says (or if it is missing), then stops.
async function readBody(request, max, tooBigText) {
  const tooBig = () => new HttpError(413, tooBigText);
  if (Number(request.headers.get("Content-Length")) > max) throw tooBig();
  const chunks = [];
  let size = 0;
  if (request.body) {
    const reader = request.body.getReader();
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > max) { await reader.cancel().catch(() => {}); throw tooBig(); }
      chunks.push(value);
    }
  }
  const buf = new Uint8Array(size);
  let at = 0;
  for (const c of chunks) { buf.set(c, at); at += c.byteLength; }
  let body;
  try { body = JSON.parse(utf8(buf)); } catch { throw new HttpError(400, "That could not be read. Reload the page and try again."); }
  if (!body || typeof body !== "object" || Array.isArray(body)) throw new HttpError(400, "That could not be read. Reload the page and try again.");
  return body;
}

// Who sent it: kept with a signature or a decline for the audit trail.
function whoFrom(request) {
  const cap = (s, n) => (s ? String(s).slice(0, n) : null);
  return {
    ip: cap(request.headers.get("CF-Connecting-IP"), 64),
    userAgent: cap(request.headers.get("User-Agent"), MAX_UA),
    country: cap(request.cf?.country, 8),
  };
}

// A date and time as people in the UK read it, e.g. "14 December 2026 at 15:04".
function when(iso) {
  const d = new Date(iso);
  if (!iso || Number.isNaN(d.getTime())) return "";
  try {
    return new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/London", day: "numeric", month: "long", year: "numeric",
      hour: "2-digit", minute: "2-digit" }).format(d);
  } catch { return `${d.toISOString().slice(0, 16).replace("T", " ")} UTC`; }
}

// ---------------------------------------------------------------- the agreement and where it is up to
async function load(env, id, position) {
  const envelope = await env.DB.prepare("SELECT * FROM envelopes WHERE id = ?").bind(id).first();
  if (!envelope) throw notFound();
  const { results } = await env.DB.prepare(
    "SELECT position, name, role, status, viewed_at, signed_at, typed_name FROM signers WHERE envelope_id = ? ORDER BY position",
  ).bind(id).all();
  const me = results.find((s) => s.position === position);
  if (!me) throw notFound();
  return { envelope, signers: results, me };
}

const expired = (envelope) => !(Date.parse(envelope.expires_at) > Date.now());

// Where this signer is up to. The order matters: a withdrawn agreement says so, whatever else happened.
function stateOf({ envelope, signers, me }) {
  if (envelope.status === "voided") return { key: "voided" };
  if (me.status === "signed") return { key: "signed" };
  if (envelope.status === "completed") return { key: "completed" };
  if (envelope.status === "declined" || me.status === "declined") {
    return { key: "declined", by: signers.find((s) => s.status === "declined") || null };
  }
  if (envelope.status !== "out") return { key: "voided" };
  if (expired(envelope)) return { key: "expired" };
  const before = signers.find((s) => s.position < me.position && s.status !== "signed");
  if (before) return { key: "waiting", before };
  return { key: "ready" };
}

// Why a sign or decline did not count, in words for the signer (the 409 answers).
function refusal(state, me) {
  switch (state.key) {
    case "voided": return "This agreement was withdrawn, so it can no longer be signed.";
    case "signed": return "You have already signed this. Thank you.";
    case "completed": return "Everyone has already signed this.";
    case "declined": return state.by && state.by.position === me.position
      ? "You have already declined to sign this." : "This agreement was declined, so it can no longer be signed.";
    case "expired": return "This link has expired. Ask Banks Chartered Surveyors to send it again.";
    case "waiting": return `${state.before.name} needs to sign first.`;
    default: return "That did not go through. Reload the page and try again.";
  }
}

// ---------------------------------------------------------------- GET: the page and the PDF
async function signingPage(request, env, id, position, mac) {
  const data = await load(env, id, position);
  return htmlPage(200, data.envelope.title, renderSigning(data, stateOf(data), `/s/${id}/${position}/${mac}`));
}

// The first time the page's own script runs in the signer's browser: the audit trail shows when the signer
// first saw it. Not on the GET itself, because email link checkers (Microsoft Safe Links and the like) open
// links before the person does, and that would put a false "viewed" in the trail.
async function viewed(request, env, id, position) {
  const data = await load(env, id, position);
  const at = nowIso();
  const seen = await env.DB.prepare("UPDATE signers SET viewed_at = ? WHERE envelope_id = ? AND position = ? AND viewed_at IS NULL")
    .bind(at, id, position).run();
  if (seen.meta.changes === 1) {
    await env.DB.prepare("INSERT INTO events (envelope_id, at, who, what, ip) VALUES (?, ?, ?, 'viewed', ?)")
      .bind(id, at, data.me.name, whoFrom(request).ip).run();
  }
  return json({ ok: true });
}

async function documentPdf(env, id, position) {
  const { envelope } = await load(env, id, position);
  if (envelope.status === "voided") throw new HttpError(410, "Banks Chartered Surveyors withdrew it, so the document is no longer here.", "This agreement was withdrawn");
  if (expired(envelope)) throw new HttpError(410, "Ask Banks Chartered Surveyors to send it again.", "This link has expired");
  const pdf = await env.FILES.get(`pdf:${id}`, "arrayBuffer");
  // A new file can take a minute to reach every Cloudflare location.
  if (!pdf) throw new HttpError(503, "The document is still on its way. Try again in a minute.", "Try again in a minute");
  return new Response(pdf, {
    headers: {
      "Content-Type": "application/pdf",
      "Content-Disposition": `inline; filename="${safeFileName(envelope.file_name)}"`,
      "Content-Security-Policy": PDF_CSP,
      "X-Frame-Options": "SAMEORIGIN",
    },
  });
}

// Letters, numbers, spaces and a few marks only, so the name cannot break the header. Always ends in .pdf.
function safeFileName(name) {
  let base = String(name || "").replace(/\.pdf$/i, "").replace(/[^A-Za-z0-9 ._()-]+/g, " ").replace(/\s+/g, " ").trim();
  base = base.slice(0, 100).replace(/^[.\s]+|[.\s]+$/g, "");
  return `${base || "agreement"}.pdf`;
}

// ---------------------------------------------------------------- POST: sign and decline
async function sign(request, env, ctx, id, position, body) {
  const typed = typeof body.typed_name === "string" ? body.typed_name.replace(/\s+/g, " ").trim() : "";
  if (!typed) throw new HttpError(400, "Please type your full name.");
  if (typed.length > MAX_NAME) throw new HttpError(400, `Your name can be up to ${MAX_NAME} characters.`);
  if (/[\u0000-\u001f\u007f]/.test(typed)) throw new HttpError(400, "Please type your name using letters only.");
  if (body.read !== true || body.consent !== true) throw new HttpError(400, "Please tick both boxes before you sign.");
  let signature = null;
  if (body.signature !== null && body.signature !== undefined) {
    if (typeof body.signature !== "string") throw new HttpError(400, "Your drawn signature could not be read. Press Clear and draw it again.");
    signature = checkSignature(body.signature);
  }

  const data = await load(env, id, position);
  const who = whoFrom(request);
  const at = nowIso();
  // One UPDATE does the check and the change together, so two clicks (or two people) cannot both count:
  // still waiting, the agreement still out and in date, and everyone before them has signed.
  const done = await env.DB.prepare(
    "UPDATE signers SET status = 'signed', signed_at = ?, typed_name = ?, signature = ?, ip = ?, user_agent = ?, country = ? "
    + "WHERE envelope_id = ? AND position = ? AND status = 'waiting' "
    + "AND EXISTS (SELECT 1 FROM envelopes WHERE id = ? AND status = 'out' AND julianday(expires_at) > julianday(?)) "
    + "AND NOT EXISTS (SELECT 1 FROM signers WHERE envelope_id = ? AND position < ? AND status != 'signed')",
  ).bind(at, typed, signature, who.ip, who.userAgent, who.country, id, position, id, at, id, position).run();
  if (done.meta.changes !== 1) {
    const now = await load(env, id, position);
    throw new HttpError(409, refusal(stateOf(now), now.me));
  }

  // Then, together: the event; the agreement completes if nobody is left to sign; and its 'completed' event,
  // added once only.
  const [, completed] = await env.DB.batch([
    env.DB.prepare("INSERT INTO events (envelope_id, at, who, what, ip) VALUES (?, ?, ?, 'signed', ?)").bind(id, at, data.me.name, who.ip),
    env.DB.prepare("UPDATE envelopes SET status = 'completed', completed_at = ? WHERE id = ? AND status = 'out' "
      + "AND NOT EXISTS (SELECT 1 FROM signers WHERE envelope_id = ? AND status != 'signed')").bind(at, id, id),
    env.DB.prepare("INSERT INTO events (envelope_id, at, who, what, ip) SELECT ?, ?, ?, 'completed', ? "
      + "WHERE EXISTS (SELECT 1 FROM envelopes WHERE id = ? AND status = 'completed') "
      + "AND NOT EXISTS (SELECT 1 FROM events WHERE envelope_id = ? AND what = 'completed')").bind(id, at, data.me.name, who.ip, id, id),
  ]);
  const isCompleted = completed.meta.changes === 1;
  // Someone is still waiting: the desk Worker emails whoever's turn it now is (README "The next signer").
  // It runs after the answer is sent and a failure never touches the signature.
  if (!isCompleted && env.BOARD) {
    const p = nextSigner(env, id);
    if (ctx?.waitUntil) ctx.waitUntil(p);
  }
  return json({ ok: true, completed: isCompleted });
}

// Tells the desk Worker, through the BOARD service binding, that the next signer's turn has come.
// Never throws; logs only the status or the error message (never the key).
async function nextSigner(env, id) {
  try {
    const res = await env.BOARD.fetch("https://board.internal/internal/next-signer", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Internal-Key": env.LINK_KEY },
      body: JSON.stringify({ id }),
    });
    if (!res.ok) console.error(`sign worker: next-signer for ${id} answered ${res.status}`);
  } catch (err) {
    console.error(`sign worker: next-signer for ${id} failed:`, err?.message || String(err));
  }
}

// A drawn signature: a PNG data URL, at most MAX_SIGNATURE characters, that really starts with a PNG's bytes.
function checkSignature(s) {
  if (s.length > MAX_SIGNATURE) throw new HttpError(400, "Your drawn signature is too big. Press Clear and draw it again.");
  const b64 = s.startsWith(PNG_DATA) ? s.slice(PNG_DATA.length) : "";
  const bad = () => new HttpError(400, "Your drawn signature could not be read. Press Clear and draw it again.");
  if (b64.length < 12 || b64.length % 4 !== 0 || !/^[A-Za-z0-9+/]+={0,2}$/.test(b64)) throw bad();
  let head;
  try { head = atob(b64.slice(0, 12)); } catch { throw bad(); }
  if (!PNG_MAGIC.every((b, i) => head.charCodeAt(i) === b)) throw bad();
  return s;
}

async function decline(request, env, id, position, body) {
  const reason = typeof body.reason === "string"
    ? body.reason.replace(/\r\n?/g, "\n").replace(/[\u0000-\u0009\u000b-\u001f\u007f]/g, " ").trim() : "";
  if (!reason) throw new HttpError(400, "Please say why you are declining.");
  if (reason.length > MAX_REASON) throw new HttpError(400, `Please keep the reason to ${MAX_REASON} characters.`);

  const data = await load(env, id, position);
  const who = whoFrom(request);
  const at = nowIso();
  // A signer may decline while they are still to sign, even before their turn.
  const done = await env.DB.prepare(
    "UPDATE signers SET status = 'declined', decline_reason = ?, ip = ?, user_agent = ?, country = ? "
    + "WHERE envelope_id = ? AND position = ? AND status = 'waiting' "
    + "AND EXISTS (SELECT 1 FROM envelopes WHERE id = ? AND status = 'out' AND julianday(expires_at) > julianday(?))",
  ).bind(reason, who.ip, who.userAgent, who.country, id, position, id, at).run();
  if (done.meta.changes !== 1) {
    const now = await load(env, id, position);
    const state = stateOf(now);
    throw new HttpError(409, state.key === "signed" ? "You have already signed this, so it cannot be declined." : refusal(state, now.me));
  }
  await env.DB.batch([
    env.DB.prepare("INSERT INTO events (envelope_id, at, who, what, ip) VALUES (?, ?, ?, 'declined', ?)").bind(id, at, data.me.name, who.ip),
    env.DB.prepare("UPDATE envelopes SET status = 'declined' WHERE id = ? AND status = 'out'").bind(id),
  ]);
  return json({ ok: true });
}

// ---------------------------------------------------------------- client forms (/f/{id}/{mac})
// A report pack's questions for the client to answer (desk Worker: POST /api/reports/{id}/form makes the row in
// `forms`). The client may save as often as they like until staff close the form. Each save keeps when, the IP
// address and the browser, like a signature. Answers go only to questions on the form, each up to MAX_ANSWER.
async function clientForm(request, env, url, [, id, mac, what = ""]) {
  if (!sameString(mac, await macOf(env, `form/${id}`))) throw notFound();
  if (request.method === "GET" && what === "") return formPage(env, id, `/f/${id}/${mac}`);
  if (request.method === "POST" && what === "/save") {
    const origin = request.headers.get("Origin");
    if (origin && origin !== url.origin) throw new HttpError(403, "That came from another website, so nothing was saved.");
    const type = (request.headers.get("Content-Type") || "").split(";")[0].trim().toLowerCase();
    if (type !== "application/json") throw new HttpError(415, "That could not be read.");
    const body = await readBody(request, MAX_FORM_BODY, "That is too much to send in one go. Please shorten your longest answers.");
    return saveForm(request, env, id, body);
  }
  throw notFound();
}

async function loadForm(env, id) {
  const form = await env.DB.prepare("SELECT * FROM forms WHERE id = ?").bind(id).first();
  if (!form) throw notFound();
  let questions, answers;
  try { questions = JSON.parse(form.questions); } catch { questions = []; }
  try { answers = JSON.parse(form.answers || "{}"); } catch { answers = {}; }
  return { form, questions: Array.isArray(questions) ? questions : [], answers: answers && typeof answers === "object" ? answers : {} };
}

async function formPage(env, id, base) {
  const data = await loadForm(env, id);
  return htmlPage(200, data.form.report, renderForm(data, base), formClient);
}

async function saveForm(request, env, id, body) {
  const given = body.answers;
  if (!given || typeof given !== "object" || Array.isArray(given)) throw new HttpError(400, "That could not be read. Reload the page and try again.");
  const { form, questions } = await loadForm(env, id);
  const answers = {};
  for (const q of questions) {
    const v = given[q.id];
    if (v === undefined || v === null) continue;
    if (typeof v !== "string") throw new HttpError(400, "That could not be read. Reload the page and try again.");
    const text = v.replace(/\r\n?/g, "\n").replace(/[\u0000-\u0009\u000b-\u001f\u007f]/g, " ").trim();
    if (text.length > MAX_ANSWER) {
      throw new HttpError(400, `Please keep each answer to ${MAX_ANSWER.toLocaleString("en-GB")} characters. "${String(q.q).slice(0, 80)}" is too long.`);
    }
    if (text) answers[q.id] = text;
  }
  const saved = JSON.stringify(answers);
  if (saved.length > MAX_ANSWERS) throw new HttpError(400, "That is too much to send in one go. Please shorten your longest answers.");
  const who = whoFrom(request);
  const at = nowIso();
  const done = await env.DB.prepare("UPDATE forms SET answers = ?, submitted_at = ?, ip = ?, user_agent = ?, country = ? "
    + "WHERE id = ? AND status = 'open'").bind(saved, at, who.ip, who.userAgent, who.country, form.id).run();
  if (done.meta.changes !== 1) throw new HttpError(409, `This form is closed, so it can no longer be changed. If you need to tell us something, please contact ${FIRM}.`);
  return json({ ok: true, submitted_at: at });
}

function renderForm({ form, questions, answers }, base) {
  const parts = [`<p class="from">${FIRM}</p>`, `<h1>${esc(form.report)}</h1>`];
  const open = form.status === "open";
  if (form.submitted_at) {
    parts.push(`<section class="state s-done" role="status"><h2>Thank you, your answers are saved</h2><p>Saved on ${esc(when(form.submitted_at))}. `
      + (open ? "You can come back to this link and change them until we close the form.</p></section>" : "</p></section>"));
  }
  if (!open) {
    parts.push(`<section class="state s-stop" role="status"><h2>This form is closed</h2><p>${FIRM} has closed it, so it can no longer be changed. `
      + "If you need to tell us something, please get in touch.</p></section>");
    return parts.join("\n");
  }
  if (!form.submitted_at) {
    parts.push(`<section class="state s-ready"><p>${form.client_name ? `For ${esc(form.client_name)}. ` : ""}Please answer what you can. Leave anything you are not sure of blank.</p></section>`);
  }
  parts.push(`<form id="answers" class="card" novalidate data-base="${esc(base)}">
${questions.map((q, i) => {
    const value = typeof answers[q.id] === "string" ? answers[q.id] : (form.submitted_at ? "" : String(q.start || ""));
    return `<div class="q"><label class="field" for="q${i}">${i + 1}. ${esc(q.q)}</label>`
      + (q.hint ? `<p class="hint" id="h${i}">${esc(q.hint)}</p>` : "")
      + `<textarea id="q${i}" name="${esc(q.id)}" rows="3" maxlength="${MAX_ANSWER}"${q.hint ? ` aria-describedby="h${i}"` : ""}>${esc(value)}</textarea></div>`;
  }).join("\n")}
<p id="form-error" class="error" role="alert" hidden></p>
<p id="form-saved" class="ok" role="status" hidden></p>
<button type="submit" id="save" class="btn primary">Save my answers</button>
<noscript><p class="error">Please turn on JavaScript in your browser to save your answers.</p></noscript>
</form>`);
  parts.push(`<p class="small">We keep your answers with the date and time, your internet address and browser, so we know when they came in.
Only ${FIRM} sees them.</p>`);
  return parts.join("\n");
}

// The form page's script, sent inline with the page's nonce. It must not use anything from this file.
function formClient() {
  const form = document.getElementById("answers");
  if (!form) return;
  const err = document.getElementById("form-error"), ok = document.getElementById("form-saved"), btn = document.getElementById("save");
  const show = (el, text) => { el.textContent = text; el.hidden = !text; };
  form.addEventListener("input", () => show(ok, ""));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    show(err, ""); show(ok, "");
    const answers = {};
    for (const t of form.querySelectorAll("textarea")) answers[t.name] = t.value;
    btn.disabled = true;
    try {
      const r = await fetch(form.dataset.base + "/save", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ answers }), credentials: "omit" });
      const out = await r.json().catch(() => ({}));
      if (r.ok && out.ok) { location.reload(); return; }
      show(err, out.error || "That did not go through. Try again in a minute.");
    } catch {
      show(err, "We could not save your answers. Check your signal and try again.");
    }
    btn.disabled = false;
  });
}

// ---------------------------------------------------------------- HTML
function htmlPage(status, title, main, script = client) {
  const nonce = toB64url(crypto.getRandomValues(new Uint8Array(18)));
  const html = `<!DOCTYPE html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow"><meta name="referrer" content="no-referrer">
<title>${esc(title)} · ${FIRM}</title>
<style nonce="${nonce}">${CSS}</style></head>
<body><header class="band"><div class="wrap"><img class="logo" src="/logo.svg" alt="${FIRM}" width="164" height="70"></div></header>
<main class="wrap">${main}</main>
<script nonce="${nonce}">(${script.toString()})();</script>
</body></html>`;
  return new Response(html, {
    status,
    headers: { "Content-Type": "text/html; charset=utf-8", "Content-Security-Policy": pageCsp(nonce), "X-Frame-Options": "DENY" },
  });
}

function plainPage(status, title, text) {
  return htmlPage(status, title, `<h1>${esc(title)}</h1><p class="lead">${esc(text)}</p>`);
}

const STATUS_WORDS = { signed: "Signed", declined: "Declined", waiting: "Still to sign" };

function renderSigning({ envelope, signers, me }, state, base) {
  const pdf = `${base}/document.pdf`;
  const showDoc = envelope.status !== "voided" && !expired(envelope);
  const turn = envelope.status === "out" && !expired(envelope) ? signers.find((s) => s.status !== "signed") : null;
  const parts = [`<p class="from">Sent by ${FIRM}</p>`, `<h1>${esc(envelope.title)}</h1>`, banner(state, me, envelope)];

  if (showDoc) {
    parts.push(`<section class="doc" aria-label="The document">
<iframe class="pdf" src="${esc(pdf)}" title="${esc(envelope.title)}"></iframe>
<p><a class="btn ghost" href="${esc(pdf)}" target="_blank" rel="noopener noreferrer">Open the document</a></p>
</section>`);
  }

  parts.push(`<section class="card"><h2>Who signs, in this order</h2><ol class="signers">${signers.map((s) => {
    const mine = s.position === me.position;
    let status = STATUS_WORDS[s.status] || "Still to sign";
    if (s.status === "signed") status = `Signed ${esc(when(s.signed_at))}`;
    else if (turn && s.position === turn.position) status = mine ? "Your turn" : "Their turn";
    return `<li class="${mine ? "me" : ""}"><span class="who">${s.role ? `<span class="role">${esc(s.role)}</span> ` : ""}`
      + `${esc(s.name)}${mine ? " (you)" : ""}</span><span class="st st-${esc(s.status)}">${status}</span></li>`;
  }).join("")}</ol></section>`);

  if (state.key === "ready") parts.push(`<form id="sign" class="card" novalidate>
<h2>Sign</h2>
<label class="tick"><input type="checkbox" id="read"> <span>I have read the document</span></label>
<label class="tick"><input type="checkbox" id="consent"> <span>I agree to sign electronically, and that this has the same legal effect as signing on paper</span></label>
<label class="field" for="name">Type your full name</label>
<input id="name" type="text" autocomplete="name" maxlength="${MAX_NAME}" spellcheck="false">
<p class="field">Draw your signature <span class="muted">(you do not have to)</span></p>
<canvas id="pad" class="pad" aria-label="Draw your signature here with your finger or mouse"></canvas>
<p class="pad-tools"><button type="button" id="clear" class="btn small ghost">Clear</button></p>
<p id="sign-error" class="error" role="alert" hidden></p>
<button type="submit" id="go" class="btn primary">Sign</button>
<noscript><p class="error">Please turn on JavaScript in your browser to sign.</p></noscript>
</form>`);

  if (state.key === "ready" || state.key === "waiting") parts.push(`<details class="decline"><summary>Decline to sign</summary>
<form id="decline" novalidate><label class="field" for="reason">Tell us why you are not signing</label>
<textarea id="reason" rows="3" maxlength="${MAX_REASON}"></textarea>
<p id="decline-error" class="error" role="alert" hidden></p>
<button type="submit" class="btn small danger">Decline to sign</button></form></details>`);

  parts.push(`<p class="small">This is an electronic signature. When you sign or decline we keep the name you type, any signature you draw,
the date and time, and your internet address and browser. These go on the signing certificate with the agreement.</p>`);
  return parts.join("\n");
}

function banner(state, me, envelope) {
  const box = (cls, title, text) => `<section class="state ${cls}" role="status"><h2>${esc(title)}</h2>${text ? `<p>${esc(text)}</p>` : ""}</section>`;
  switch (state.key) {
    case "ready": return box("s-ready", "Please read and sign", "Read the document, tick both boxes, type your name and press Sign.");
    case "waiting": return box("s-wait", `${state.before.name} needs to sign first`,
      "You can read the document now. Come back to this link to sign once they have.");
    case "signed": return box("s-done", "Thank you, you have signed",
      `You signed on ${when(me.signed_at)}. `
      + (envelope.status === "completed" ? "Everyone has now signed." : "We are waiting for the others to sign."));
    case "completed": return box("s-done", "Everyone has signed", "There is nothing more to do.");
    case "declined": return state.by && state.by.position === me.position
      ? box("s-stop", "You declined to sign", `${FIRM} can see this and will be in touch.`)
      : box("s-stop", "This agreement was declined", `${state.by ? state.by.name : "Someone"} declined to sign, so it has stopped. ${FIRM} will be in touch.`);
    case "expired": return box("s-stop", "This link has expired", `Links last 30 days. Ask ${FIRM} to send it again.`);
    default: return box("s-stop", "This agreement was withdrawn", `${FIRM} withdrew it. If they send a new one, use the new link.`);
  }
}

// The page's script, sent inline with the page's nonce. It runs in the signer's browser, so it must not use
// anything from this file. Ticks, name and the drawn signature go to .../sign as JSON; then the page reloads.
function client() {
  const $ = (id) => document.getElementById(id);
  const base = location.pathname.replace(/\/+$/, "");
  const show = (el, text) => { el.textContent = text; el.hidden = !text; };

  async function send(path, body, errorEl, button) {
    show(errorEl, "");
    button.disabled = true;
    try {
      const r = await fetch(base + path, { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body), credentials: "omit" });
      const out = await r.json().catch(() => ({}));
      if (r.ok && out.ok) { location.reload(); return; }
      show(errorEl, out.error || "That did not go through. Try again in a minute.");
    } catch {
      show(errorEl, "We could not reach the signing page. Check your signal and try again.");
    }
    button.disabled = false;
  }

  // Tell the server a person has the page open (see viewed()). Fire and forget.
  fetch(base + "/viewed", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}",
    credentials: "omit" }).catch(() => {});

  const pad = $("pad");
  let drawn = false;
  if (pad) {
    const ctx = pad.getContext("2d");
    let last = null, width = 0;
    const setUp = () => {
      const r = pad.getBoundingClientRect();
      if (!r.width || (r.width === width && drawn)) return;
      width = r.width;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      pad.width = Math.round(r.width * dpr);
      pad.height = Math.round(r.height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.lineWidth = 2.4; ctx.lineCap = "round"; ctx.lineJoin = "round"; ctx.strokeStyle = "#141D77";
      drawn = false;
    };
    setUp();
    window.addEventListener("resize", setUp);
    const at = (e) => { const r = pad.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; };
    pad.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      pad.setPointerCapture(e.pointerId);
      last = at(e);
      ctx.beginPath(); ctx.arc(last.x, last.y, ctx.lineWidth / 2, 0, Math.PI * 2); ctx.fillStyle = ctx.strokeStyle; ctx.fill();
      drawn = true;
    });
    pad.addEventListener("pointermove", (e) => {
      if (!last) return;
      const points = e.getCoalescedEvents ? e.getCoalescedEvents() : [e];
      ctx.beginPath(); ctx.moveTo(last.x, last.y);
      for (const p of points.length ? points : [e]) { last = at(p); ctx.lineTo(last.x, last.y); }
      ctx.stroke();
    });
    const stop = () => { last = null; };
    pad.addEventListener("pointerup", stop);
    pad.addEventListener("pointercancel", stop);
    $("clear").addEventListener("click", () => { ctx.clearRect(0, 0, pad.width, pad.height); drawn = false; });
  }

  const signForm = $("sign");
  if (signForm) signForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const err = $("sign-error");
    const name = $("name").value.replace(/\s+/g, " ").trim();
    if (!$("read").checked || !$("consent").checked) return show(err, "Please tick both boxes before you sign.");
    if (!name) { $("name").focus(); return show(err, "Please type your full name."); }
    send("/sign", { typed_name: name, read: true, consent: true, signature: drawn ? pad.toDataURL("image/png") : null }, err, $("go"));
  });

  const declineForm = $("decline");
  if (declineForm) declineForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const err = $("decline-error");
    const reason = $("reason").value.trim();
    if (!reason) { $("reason").focus(); return show(err, "Please say why you are declining."); }
    send("/decline", { reason }, err, declineForm.querySelector("button"));
  });
}

// Mobile first, in the firm's colours (desk/public/board.css): a navy band with a tan rule, white cards,
// indigo headings, plum text. Calibri, falling back to Carlito (served from /fonts).
const CSS = `
@font-face{font-family:"Carlito";src:url("/fonts/carlito-latin-400-normal.woff2") format("woff2");font-weight:400;font-display:swap}
@font-face{font-family:"Carlito";src:url("/fonts/carlito-latin-700-normal.woff2") format("woff2");font-weight:700;font-display:swap}
:root{--navy:#170E45;--indigo:#141D77;--plum:#281A39;--muted:#5B5068;--tan:#867760;--tan-dark:#6F6350;--ground:#F6F6F6;
--surface:#FFFFFF;--line:#DCD8E2;--line-strong:#C3BDCD;--soft:#F1EFF4;--note:#ECE8E1;--error:#B42318;--ok:#1E6B3C;
--accent:#141D77;--on-accent:#FFFFFF;--field:#FFFFFF;--pad:#FFFFFF;
--font:Calibri,Carlito,"Segoe UI",system-ui,sans-serif;--r-card:14px;--r-ctl:10px}
@media (prefers-color-scheme:dark){:root{--plum:#ECE9F2;--muted:#B8B0C8;--tan-dark:#CDBD9F;--ground:#0F0B24;--surface:#1A1535;
--line:#332C52;--line-strong:#4D4573;--soft:#28214A;--note:#262036;--error:#FF8F85;--ok:#74D493;
--accent:#B3BAFF;--on-accent:#120C33;--field:#14102B;--pad:#E9E6F0}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;background:var(--ground);color-scheme:light dark}
body{margin:0;min-height:100dvh;background:var(--ground);color:var(--plum);font:400 18px/1.5 var(--font);-webkit-font-smoothing:antialiased}
button,input,textarea{font:inherit;color:inherit}
:focus-visible{outline:3px solid var(--accent);outline-offset:3px}
[hidden]{display:none!important}
.wrap{max-width:760px;margin:0 auto;padding:0 16px}
.band{background:var(--navy);border-bottom:4px solid var(--tan)}
.band .wrap{padding-top:12px;padding-bottom:12px}
.logo{display:block;height:52px;width:auto}
main{padding-bottom:48px}
.from{margin:20px 0 4px;color:var(--tan-dark);font-weight:700;font-size:16px}
h1{margin:0 0 16px;color:var(--accent);font-size:clamp(26px,6vw,36px);line-height:1.15;font-weight:700;overflow-wrap:anywhere}
h2{margin:0 0 8px;color:var(--accent);font-size:20px;line-height:1.25}
.lead{font-size:19px}
main>h1:first-child{margin-top:24px}
.state{border-radius:var(--r-card);padding:16px 18px;margin:0 0 16px;border:1px solid var(--line);background:var(--surface)}
.state p{margin:0}
.s-ready{border-left:6px solid var(--accent)}
.s-wait{border-left:6px solid var(--tan);background:var(--note)}
.s-done{border-left:6px solid var(--ok)}
.s-done h2{color:var(--ok)}
.s-stop{border-left:6px solid var(--error)}
.card{background:var(--surface);border:1px solid var(--line);border-radius:var(--r-card);padding:18px;margin:0 0 16px}
.doc{margin:0 0 16px}
.doc p{margin:8px 0 0}
.pdf{display:none;width:100%;height:75vh;border:1px solid var(--line-strong);border-radius:var(--r-card);background:var(--surface)}
@media (min-width:760px){.pdf{display:block}}
.btn{display:inline-flex;align-items:center;justify-content:center;min-height:48px;padding:10px 20px;border-radius:var(--r-ctl);
border:2px solid var(--accent);background:var(--surface);color:var(--accent);font-weight:700;text-decoration:none;cursor:pointer}
.btn.primary{background:var(--accent);color:var(--on-accent);width:100%;font-size:20px;margin-top:8px}
.btn.primary:disabled{opacity:.6;cursor:wait}
.btn.ghost{width:100%}
@media (min-width:760px){.btn.ghost{width:auto}}
.btn.small{min-height:40px;padding:6px 14px;font-size:16px;width:auto}
.btn.danger{border-color:var(--error);color:var(--error)}
.signers{list-style:none;margin:0;padding:0;counter-reset:n}
.signers li{counter-increment:n;display:grid;grid-template-columns:28px 1fr;column-gap:12px;align-items:start;padding:10px 0;border-top:1px solid var(--line)}
.signers li:first-child{border-top:0}
.signers li::before{content:counter(n);flex:none;width:28px;height:28px;border-radius:50%;background:var(--soft);color:var(--tan-dark);
font-weight:700;font-size:15px;display:grid;place-items:center;grid-row:span 2}
.signers li.me .who{font-weight:700}
.who{overflow-wrap:anywhere}
.role{color:var(--muted)}
.role::after{content:":"}
.st{grid-column:2;color:var(--muted);font-size:16px}
.st-signed{color:var(--ok);font-weight:700}
.st-declined{color:var(--error);font-weight:700}
.tick{display:flex;gap:12px;align-items:flex-start;padding:10px 0;cursor:pointer}
.tick input{flex:none;width:26px;height:26px;margin:2px 0 0;accent-color:var(--accent)}
.field{display:block;margin:14px 0 6px;font-weight:700}
.muted{color:var(--muted);font-weight:400}
input[type=text],textarea{width:100%;min-height:48px;padding:10px 12px;border:2px solid var(--line-strong);border-radius:var(--r-ctl);background:var(--field)}
input[type=text]:focus,textarea:focus{border-color:var(--accent);outline:none}
/* the pad stays light with dark ink in both themes: the ink is the signature image on the signed PDF */
.pad{display:block;width:100%;height:160px;border:2px dashed var(--line-strong);border-radius:var(--r-ctl);background:var(--pad);touch-action:none;cursor:crosshair}
.pad-tools{margin:6px 0 0;text-align:right}
.error{color:var(--error);font-weight:700;margin:12px 0 0}
.decline{margin:0 0 16px;color:var(--muted)}
.decline summary{cursor:pointer;padding:8px 0;font-size:16px;text-decoration:underline}
.decline form{background:var(--surface);border:1px solid var(--line);border-radius:var(--r-card);padding:14px 18px;color:var(--plum)}
.decline .btn{margin-top:10px}
.small{font-size:14px;color:var(--muted)}
.q{margin:0 0 18px}
.q .field{margin-top:0}
.hint{margin:-2px 0 6px;color:var(--muted);font-size:16px}
.q textarea{min-height:96px;resize:vertical}
.ok{color:var(--ok);font-weight:700;margin:12px 0 0}
`;

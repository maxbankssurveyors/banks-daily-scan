// Banks job board: the desk Worker.
// Serves the page (desk/public) and its API from the SharePoint List "Job board" (shared/board_list.py in
// emailsync writes the board each morning; this Worker reads it and saves what people do during the day).
//
//   GET  /auth/login       Microsoft sign-in (OpenID Connect, code flow with PKCE), then back to ?next=;
//                          ?mail=1 also asks for delegated Mail.Send and Files.ReadWrite.All (connects the person's
//                          Outlook for Banks-E-Sign: signing emails, and saving signed PDFs to job folders)
//   GET  /auth/callback    where Microsoft sends people back; sets the __Host-board_session cookie
//   GET  /auth/logout      clears the session, then shows /signed-out
//   GET  /api/board        today's board: {date, built_at, team, me, tasks}
//   GET  /api/reports      the report packs; POST /api/reports/{id} {action: "pack", pack_state} saves one
//   POST /api/reports/{id}/form  {} makes (or reuses) the pack's client form -> {form, link}; {action: "close"} closes it.
//                          The link goes to the sign Worker (/f/{form id}/{mac}); staff send it themselves
//   POST /api/reports/{id}/photos  body image/jpeg (a pack photo's reading copy, up to 2 MB): kept in KV (FILES)
//                          as "photo:{id}:{ref}" -> {ref}. POST .../photos/{ref}/thumb its small preview (up to 64 KB)
//   GET  /api/reports/{id}/photos/{ref}   the reading copy; .../thumb its preview
//   GET  /api/jobs         every job's short row, for "All jobs"; /api/jobs/{ref} one job's card and notes
//   POST /api/jobs/{ref}/notes   add a note to a job's context file {text}
//   POST /api/jobs/{ref}/priority  {}: make the job today's priority: pins its best task on today's board, or
//                          writes a "<ref>|priority|staff" task for today -> {task_id, created}
//   POST /api/jobs/{ref}/state     {action, ...}: stage, confirm_stage, deadline, owner, hours, today, claim, unclaim, step_done, help,
//                          complete, reopen, director {on} (directors only)...
//                          (desk/public/job-state.js) -> {state}. Kept in the "_state|{ref}" item, which only this Worker writes
//   GET  /api/todos        tasks people added: {todos, mine_private}; private ones come from D1, the signed-in person's only
//   POST /api/todos        add one {title, who, due, job, private} -> {todo}; who "Everyone": a copy each -> {todos}
//   POST /api/todos/{id}   {action}: done, undone, due, pass
//   POST /api/tasks/{id}   {action, ...}: claim, unclaim, note, done, undone, snooze, pin, unpin, restore.
//                          claim and unclaim may send expect: who the page last saw has it (409 if it is someone else now)
//   GET  /api/leads        {leads: [{...record, id, group, state}]}, "not a lead" ones left out (leads.js). Dry-run
//                          leads go only to LEADS_CHECKER; to anyone else they do not exist
//   POST /api/leads        Add lead: {name, phone, service, word_of_mouth} -> 201 {lead}
//   POST /api/leads/{id}   {action: "lost", reason}, {action: "not_lead"} or {action: "restore"} -> {lead}
//   GET  /api/agreements   e-signing (desk/sign/README.md): ?job={ref} one job's, ?status=all every one
//                          (Banks-E-Sign), else those out or declined
//   POST /api/agreements   send one for signing: form with job, title, file (the PDF), signers (JSON)
//   GET  /api/agreements/{id}               one agreement, its signatures and its audit trail
//   GET  /api/agreements/{id}/document.pdf  the original PDF
//   POST /api/agreements/{id}/void          withdraw it {reason}; /downloaded notes that the signed PDF was saved
//   POST /api/agreements/{id}/save          body application/pdf (the signed PDF the page built): saves it into the
//                          job's SharePoint folder with a staff member's own Microsoft token -> {agreement}
//   POST /api/agreements/{id}/email/{n}     {}: (re)send signer n's signing email, only when it is their turn
//                          (agreements are sent with notify email or none; signer rows carry emailed_at, email_error)
//   GET  /api/speech       {on}: is the Speak button set up (speech.js). POST body audio/wav (16 kHz mono 16-bit, 55
//                          seconds at most) -> {text}, typed up by Cloudflare's Workers AI. Neither is saved or logged
//   GET  /api/mail         {connected, connect_url}: has the signed-in person connected their Outlook
//   POST /internal/next-signer  from the sign Worker (service binding), X-Internal-Key = LINK_KEY, {id}: emails
//                          whoever's turn it now is -> {ok, emailed}. No session
//   POST /internal/leads   from the website Worker (service binding), X-Internal-Key = LEAD_KEY, {data: {form
//                          fields}}: puts the enquiry on the Leads page -> {ok}. No session
//   GET  /internal/photos/{id}/{ref}  for the overnight research (GitHub Actions), X-Internal-Key = PHOTO_KEY: a pack
//                          photo's reading copy. No session. Anything else under /internal, or a wrong key, is 404
//   anything else          the page's files; "/" and "/index.html" are switched to live mode
//
// A job marked Director only (state.director) does not exist for anyone who is not in env.DIRECTORS: every route that
// reads or changes it asks hiddenJobs first. The one exception is a task a person was given, or added, for it.
//
// Everything but sign-in and /internal needs a signed session cookie, and the person must still be on the STAFF list.
// Who you are comes from the session, never from the request. The Worker never writes the Task column
// (the morning run owns it), except on the staff-made "<ref>|priority|staff" items and on lead items ("_lead|<id>").
// No packages, so the same file runs in Node for desk/worker/test.mjs.

import { LOST_REASONS, leadGroup, fromForm, fromStaff, sameLead, mergeLead } from "./leads.js";
import { changeJob, newTodos, changeTodo, EVERYONE, ChangeError } from "../../public/job-state.js";
import { MAX_WAV, isSpeechWav, speechOn, transcribe } from "./speech.js";

const G = "https://graph.microsoft.com/v1.0";
const MS = "https://login.microsoftonline.com";
const SITE = "https://board.banks-surveyors.co.uk";   // the board's address; env.BOARD_ORIGIN overrides it (tests)
const SESSION = "__Host-board_session";  // __Host-: Secure, Path=/ and no Domain, so no other site can set it
const LOGIN = "__Host-board_login";
const META = "_board";                 // the header item: the board's day, when it was built, the team
const MAX_BODY = 16 * 1024;
const MAX_NOTE = 2000;
const MAX_WHAT = 500;
const MAX_NOTES_JSON = 60000;          // a SharePoint multi-line text column holds up to 63,999 characters
const TRIES = 3;                       // attempts when someone else saves the same task at the same moment
const KEYS_TTL = 60 * 60 * 1000;       // keep Microsoft's signing keys for an hour
const TOKEN_MARGIN = 2 * 60 * 1000;    // get a new Graph token 2 minutes before the old one runs out
const LEEWAY = 60;                     // seconds of clock difference allowed on sign-in times
const SESSION_S = 12 * 60 * 60;        // a sign-in lasts 12 hours
const LOGIN_S = 10 * 60;               // time allowed to finish signing in

const SECURITY = {
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "same-origin",
  "X-Frame-Options": "DENY",
  "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    + "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
};
const NOT_SET_UP = "The board is not set up yet. Ask Maxwell.";
const NO_SHAREPOINT = "The board could not reach SharePoint. Try again in a minute.";
const STAFF_ONLY = "This board is for Banks staff only.";

class HttpError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

export default {
  async fetch(request, env) {
    let res;
    try { res = await handle(request, env); }
    catch (err) {
      if (err instanceof HttpError || err instanceof ChangeError) res = json({ error: err.message }, err.status);
      else {
        console.error("desk worker:", err?.stack || err);
        res = json({ error: "Something went wrong on the board. Try again in a minute." }, 500);
      }
    }
    const out = new Response(res.body, res);   // responses from fetch have fixed headers, so copy first
    for (const [k, v] of Object.entries(SECURITY)) out.headers.set(k, v);
    return out;
  },
};

async function handle(request, env) {
  const url = new URL(request.url);
  const path = url.pathname;
  if (path === "/signed-out") return page(200, "Signed out", "You are signed out of the Job board.", "Sign in again");
  checkConfig(env);
  if (path === "/auth/login") return login(env, url);
  if (path === "/auth/callback") return callback(request, env, url);
  if (path === "/auth/logout") return redirect("/signed-out", [cookie(SESSION, "", 0)]);
  if (path === "/internal" || path.startsWith("/internal/")) return internal(request, env, path);   // never a session

  const api = path === "/api" || path.startsWith("/api/");
  const session = await unseal(env, cookieValue(request, SESSION), "session");
  if (!session) {
    if (api) throw new HttpError(401, "Please sign in again.");
    return redirect(`/auth/login?next=${encodeURIComponent(path + url.search)}`);
  }
  const me = staff(env).get(session.email);   // checked every time, so taking someone off STAFF locks them out
  if (!me) {
    if (api) throw new HttpError(403, STAFF_ONLY);
    return page(403, "Staff only", STAFF_ONLY, "Sign in with another account");
  }
  if (!api) return asset(request, env, path);

  const origin = request.headers.get("Origin");
  if (!["GET", "HEAD"].includes(request.method) && origin && origin !== url.origin) {
    throw new HttpError(403, "That change came from another site, so it was not saved.");
  }
  if (path === "/api/board") {
    if (request.method !== "GET") throw new HttpError(405, "Use GET to read the board.");
    return readBoard(env, me);
  }
  if (path.startsWith("/api/jobs/") && path.endsWith("/priority")) {
    if (request.method !== "POST") throw new HttpError(405, "Use POST to make a job today's priority.");
    return makePriority(request, env, me, path.slice("/api/jobs/".length, -"/priority".length));
  }
  if (path.startsWith("/api/jobs/") && path.endsWith("/notes")) {
    if (request.method !== "POST") throw new HttpError(405, "Use POST to add a note.");
    return addJobNote(request, env, me, path.slice("/api/jobs/".length, -"/notes".length));
  }
  if (path.startsWith("/api/jobs/") && path.endsWith("/state")) {
    if (request.method !== "POST") throw new HttpError(405, "Use POST to change a job.");
    return changeJobState(request, env, me, path.slice("/api/jobs/".length, -"/state".length));
  }
  if (path === "/api/todos" || path.startsWith("/api/todos/")) {
    const id = path.slice("/api/todos/".length);
    if (request.method === "GET" && !id) return readTodos(env, me, session.email);
    if (request.method === "POST") return id ? editTodo(request, env, me, session.email, id) : addTodo(request, env, me, session.email);
    throw new HttpError(405, "Use GET to read tasks, or POST to change one.");
  }
  if (path === "/api/jobs" || path.startsWith("/api/jobs/")) {
    if (request.method !== "GET") throw new HttpError(405, "Use GET to read jobs.");
    return path === "/api/jobs" ? readJobs(env, me) : readJob(env, me, decodeURIComponent(path.slice("/api/jobs/".length)));
  }
  if (path === "/api/templates" || path.startsWith("/api/templates/")) {
    if (request.method !== "GET") throw new HttpError(405, "Use GET to read the templates.");
    return readTemplate(env, path === "/api/templates" ? "" : decodeURIComponent(path.slice("/api/templates/".length)));
  }
  if (path === "/api/reports") {
    if (request.method !== "GET") throw new HttpError(405, "Use GET to read the reports.");
    return readReports(env, me);
  }
  const pm = PHOTO_PATH.exec(path);
  if (pm) return packPhoto(request, env, me, pm[1], pm[2], !!pm[3]);
  if (path.startsWith("/api/reports/") && path.endsWith("/form")) {
    if (request.method !== "POST") throw new HttpError(405, "Use POST to make the client form.");
    return clientForm(request, env, me, path.slice("/api/reports/".length, -"/form".length));
  }
  if (path.startsWith("/api/reports/")) {
    if (request.method !== "POST") throw new HttpError(405, "Use POST to save a report pack.");
    return savePack(request, env, me, path.slice("/api/reports/".length));
  }
  if (path.startsWith("/api/tasks/")) {
    if (request.method !== "POST") throw new HttpError(405, "Use POST to change a task.");
    return changeTask(request, env, me, path.slice("/api/tasks/".length));
  }
  if (path === "/api/leads") {
    if (request.method === "GET") return readLeads(env, me);
    if (request.method !== "POST") throw new HttpError(405, "Use GET to read the leads, or POST to add one.");
    return addLead(request, env);
  }
  if (path.startsWith("/api/leads/")) {
    if (request.method !== "POST") throw new HttpError(405, "Use POST to change a lead.");
    return changeLead(request, env, me, path.slice("/api/leads/".length));
  }
  if (path === "/api/speech") {
    if (request.method === "GET") return json({ on: speechOn(env) });
    if (request.method !== "POST") throw new HttpError(405, "Use POST to type up speech.");
    return speech(request, env);
  }
  if (path === "/api/mail") {
    if (request.method !== "GET") throw new HttpError(405, "Use GET to read the Outlook connection.");
    return mailStatus(env, session.email, url);
  }
  if (path === "/api/agreements" || path.startsWith("/api/agreements/")) return agreements(request, env, me, url, session.email);
  throw new HttpError(404, "There is nothing at that address.");
}

function checkConfig(env) {
  const missing = ["TENANT_ID", "CLIENT_ID", "CLIENT_SECRET", "SITE_ID", "LIST_ID", "STAFF", "SESSION_KEY"].filter((k) => !env[k]);
  if (!missing.length && String(env.SESSION_KEY).length < 32) missing.push("SESSION_KEY (at least 32 characters)");
  if (missing.length) {
    console.error(`desk worker: not set: ${missing.join(", ")}`);
    throw new HttpError(500, NOT_SET_UP);
  }
}

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status, headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" },
  });
}

function redirect(location, cookies = []) {
  const headers = new Headers({ Location: location, "Cache-Control": "no-store" });
  for (const c of cookies) headers.append("Set-Cookie", c);
  return new Response(null, { status: 302, headers });
}

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
// A plain page for sign-in messages. The link always starts a fresh sign-in; nothing here signs in by itself.
function page(status, title, text, linkText, cookies = []) {
  const html = `<!DOCTYPE html>\n<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">`
    + `<title>${esc(title)} · Job board</title></head><body><h1>${esc(title)}</h1><p>${esc(text)}</p>`
    + `<p><a href="/auth/login">${esc(linkText)}</a></p></body></html>`;
  const headers = new Headers({ "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" });
  for (const c of cookies) headers.append("Set-Cookie", c);
  return new Response(html, { status, headers });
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
const fromB64url = (s) => {
  const bin = atob(s.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((s.length + 3) % 4));
  return Uint8Array.from(bin, (c) => c.charCodeAt(0));
};
const random = () => toB64url(crypto.getRandomValues(new Uint8Array(32)));
const nowS = () => Math.floor(Date.now() / 1000);

function cookie(name, value, maxAge) {
  return `${name}=${value}; Max-Age=${maxAge}; Path=/; HttpOnly; Secure; SameSite=Lax`;
}
const site = (env) => env.BOARD_ORIGIN || SITE;
const redirectUri = (env) => `${site(env)}/auth/callback`;
// A short fingerprint of an account name for the log, so the log never holds a staff email.
async function fingerprint(s) {
  return [...new Uint8Array(await crypto.subtle.digest("SHA-256", enc(s)))].slice(0, 4).map((b) => b.toString(16).padStart(2, "0")).join("");
}
function cookieValue(request, name) {
  for (const part of (request.headers.get("Cookie") || "").split(";")) {
    const i = part.indexOf("=");
    if (i > 0 && part.slice(0, i).trim() === name) return part.slice(i + 1).trim();
  }
  return null;
}

let staffCache = { raw: undefined, map: null };
function staff(env) {
  if (staffCache.raw !== env.STAFF) {
    let obj = null;
    try { obj = JSON.parse(env.STAFF || ""); } catch { /* reported below */ }
    if (!obj || typeof obj !== "object" || Array.isArray(obj)) {
      console.error("desk worker: STAFF is not a JSON object of email -> name");
      throw new HttpError(500, NOT_SET_UP);
    }
    const map = new Map();
    for (const [email, name] of Object.entries(obj)) {
      if (typeof name === "string" && name.trim()) map.set(email.trim().toLowerCase(), name.trim());
    }
    staffCache = { raw: env.STAFF, map };
  }
  return staffCache.map;
}
const staffNames = (env) => new Set(staff(env).values());

// ---------------------------------------------------------------- signed cookies
// value = base64url(JSON).base64url(HMAC-SHA256 of the first part, keyed with SESSION_KEY).
// `p` says what the cookie is for, so a sign-in cookie can never pass as a session.
let hmac = { raw: null, key: null };
async function hmacKey(env) {
  if (hmac.raw !== env.SESSION_KEY) {
    hmac = { raw: env.SESSION_KEY, key: await crypto.subtle.importKey("raw", enc(env.SESSION_KEY),
      { name: "HMAC", hash: "SHA-256" }, false, ["sign", "verify"]) };
  }
  return hmac.key;
}

async function seal(env, obj) {
  const body = toB64url(enc(JSON.stringify(obj)));
  return `${body}.${toB64url(await crypto.subtle.sign("HMAC", await hmacKey(env), enc(body)))}`;
}

async function unseal(env, value, purpose) {
  if (!value || value.length > 4096) return null;
  const parts = value.split(".");
  if (parts.length !== 2) return null;
  let sig, obj;
  try { sig = fromB64url(parts[1]); } catch { return null; }
  // crypto.subtle.verify compares in constant time
  if (!(await crypto.subtle.verify("HMAC", await hmacKey(env), sig, enc(parts[0])))) return null;
  try { obj = JSON.parse(utf8(fromB64url(parts[0]))); } catch { return null; }
  if (!obj || obj.p !== purpose || typeof obj.exp !== "number" || obj.exp <= nowS()) return null;
  if (purpose === "session" && typeof obj.email !== "string") return null;
  return obj;
}

// ---------------------------------------------------------------- Microsoft sign-in
// Only a path on this site: "/x?y" yes; "//evil.com", "https://evil.com", "/\evil.com" no.
function safeNext(next) {
  if (typeof next !== "string" || next.length > 2000 || !next.startsWith("/") || next.startsWith("//")) return "/";
  if (/[\\\x00-\x1f\x7f]/.test(next) || next.startsWith("/auth/")) return "/";
  return next;
}

// What sign-in asks Microsoft for. ?mail=1 (Connect your Outlook) adds offline_access, delegated Mail.Send and
// delegated Files.ReadWrite.All, so Banks-E-Sign can email signers from the person's own mailbox and save signed PDFs
// into job folders they can open (desk/sign/README.md, "Emailing signers" and "Saving the signed PDF").
// Each later refresh asks for one of the two only (MAIL_REFRESH or FILES_REFRESH), so one never breaks the other.
const SIGNIN_SCOPE = "openid profile email";
const MAIL_SCOPE = "openid profile email offline_access https://graph.microsoft.com/Mail.Send https://graph.microsoft.com/Files.ReadWrite.All";
const MAIL_REFRESH = "offline_access https://graph.microsoft.com/Mail.Send";
const FILES_REFRESH = "offline_access https://graph.microsoft.com/Files.ReadWrite.All";

async function login(env, url) {
  const state = random(), nonce = random(), verifier = random();
  const challenge = toB64url(await crypto.subtle.digest("SHA-256", enc(verifier)));
  const mail = url.searchParams.get("mail") === "1";
  const sealed = await seal(env, { p: "login", state, nonce, verifier, next: safeNext(url.searchParams.get("next")),
    ...(mail ? { mail: true } : {}), exp: nowS() + LOGIN_S });
  const q = new URLSearchParams({
    client_id: env.CLIENT_ID, response_type: "code", redirect_uri: redirectUri(env),
    response_mode: "query", scope: mail ? MAIL_SCOPE : SIGNIN_SCOPE, state, nonce,
    code_challenge: challenge, code_challenge_method: "S256", prompt: "select_account",
  });
  return redirect(`${MS}/${encodeURIComponent(env.TENANT_ID)}/oauth2/v2.0/authorize?${q}`,
    [cookie(LOGIN, sealed, LOGIN_S)]);
}

async function callback(request, env, url) {
  const q = url.searchParams;
  const clear = cookie(LOGIN, "", 0);
  const again = (text) => page(400, "Sign-in did not finish", text, "Sign in again", [clear]);
  if (q.get("error")) {
    console.error(`desk worker: Microsoft sign-in error: ${q.get("error")} ${q.get("error_description") || ""}`);
    return again("Microsoft did not complete the sign-in.");
  }
  const started = await unseal(env, cookieValue(request, LOGIN), "login");
  if (!started) return again("The sign-in took too long, or was started in another window.");
  if (!q.get("state") || q.get("state") !== started.state || !q.get("code")) return again("The sign-in could not be matched to this window.");

  let r, body;
  try {
    r = await fetch(`${MS}/${encodeURIComponent(env.TENANT_ID)}/oauth2/v2.0/token`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ client_id: env.CLIENT_ID, client_secret: env.CLIENT_SECRET, grant_type: "authorization_code",
        code: q.get("code"), redirect_uri: redirectUri(env), code_verifier: started.verifier, scope: started.mail ? MAIL_SCOPE : SIGNIN_SCOPE }),
    });
    body = await r.json().catch(() => null);
  } catch (err) {
    console.error("desk worker: sign-in token request failed:", err?.message || err);
    return again("Microsoft could not be reached.");
  }
  if (!r.ok || !body?.id_token) {
    console.error(`desk worker: sign-in token request failed: ${r.status} ${body?.error || ""} ${body?.error_description || ""}`);
    return again("Microsoft would not confirm the sign-in.");
  }
  const claims = await verifyIdToken(body.id_token, env, started.nonce);
  if (!claims) return again("The sign-in could not be checked.");

  // Who you are: the account's sign-in name (UPN), never the `email` claim, which the account's owner can change.
  // In this tenant the sign-in name is the mail address, so STAFF is keyed by it. The session keeps it as `email`.
  const email = String(claims.preferred_username || "").trim().toLowerCase();
  const name = staff(env).get(email);
  if (!name) {
    console.error(`desk worker: sign-in refused, not on STAFF: ${email ? `account ${await fingerprint(email)}` : "(no sign-in name)"}`);
    return page(403, "Staff only", STAFF_ONLY, "Sign in with another account", [clear]);
  }
  // Connect your Outlook: keep the refresh token (encrypted) when Microsoft granted Mail.Send or Files.ReadWrite.All.
  // Never logged, and a failure here never stops the sign-in.
  if (body.refresh_token && (grantsMail(body.scope) || grantsFiles(body.scope)) && mailReady(env)) {
    try { await saveMailToken(env, email, name, body.refresh_token); }
    catch (err) { console.error(`desk worker: could not save the Outlook connection for account ${await fingerprint(email)}:`, err?.message || err); }
  }
  const session = await seal(env, { p: "session", name, email, exp: nowS() + SESSION_S });
  return redirect(started.next || "/", [clear, cookie(SESSION, session, SESSION_S)]);
}

// -> the id_token's claims if Microsoft signed it for this app, this tenant and this sign-in, else null.
async function verifyIdToken(jwt, env, nonce) {
  let header, claims, sig, signed;
  try {
    const parts = String(jwt).split(".");
    if (parts.length !== 3) return null;
    header = JSON.parse(utf8(fromB64url(parts[0])));
    claims = JSON.parse(utf8(fromB64url(parts[1])));
    sig = fromB64url(parts[2]);
    signed = enc(`${parts[0]}.${parts[1]}`);
  } catch { return null; }
  if (!header || header.alg !== "RS256" || typeof header.kid !== "string") return null;
  if (!claims || typeof claims !== "object") return null;
  const tenant = String(env.TENANT_ID).toLowerCase();
  const key = await signingKey(tenant, header.kid);
  if (!key || !(await crypto.subtle.verify("RSASSA-PKCS1-v1_5", key, sig, signed))) return null;
  const now = nowS();
  const fail = (why) => { console.error(`desk worker: id_token refused: ${why}`); return null; };
  if (claims.iss !== `${MS}/${tenant}/v2.0`) return fail("issuer");
  if (claims.aud !== env.CLIENT_ID) return fail("audience");
  if (String(claims.tid || "").toLowerCase() !== tenant) return fail("tenant");
  if (claims.nonce !== nonce) return fail("nonce");
  if (typeof claims.exp !== "number" || claims.exp <= now - LEEWAY) return fail("expired");
  if (claims.nbf != null && !(typeof claims.nbf === "number" && claims.nbf <= now + LEEWAY)) return fail("not valid yet");
  if (typeof claims.iat !== "number" || claims.iat > now + LEEWAY || claims.iat < now - 3600) return fail("issued at");
  return claims;
}

// Microsoft's public signing keys for the tenant, kept for an hour. A key id we have not seen makes us fetch
// them again once (Microsoft rotates its keys). Promises are not shared between requests: Workers forbid it.
let keys = { tenant: null, at: 0, byKid: new Map() };
async function signingKey(tenant, kid) {
  const fresh = keys.tenant === tenant && Date.now() - keys.at < KEYS_TTL;
  if (fresh && keys.byKid.has(kid)) return keys.byKid.get(kid);
  let body;
  try {
    const r = await fetch(`${MS}/${encodeURIComponent(tenant)}/discovery/v2.0/keys`);
    if (!r.ok) throw new Error(`status ${r.status}`);
    body = await r.json();
  } catch (err) {
    console.error("desk worker: could not fetch Microsoft's signing keys:", err?.message || err);
    throw new HttpError(503, "Your sign-in could not be checked just now. Try again in a minute.");
  }
  const byKid = new Map();
  for (const jwk of Array.isArray(body?.keys) ? body.keys : []) {
    if (jwk?.kty !== "RSA" || typeof jwk.kid !== "string") continue;
    try {
      byKid.set(jwk.kid, await crypto.subtle.importKey("jwk", { kty: "RSA", n: jwk.n, e: jwk.e, alg: "RS256", ext: true },
        { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]));
    } catch (err) { console.error(`desk worker: signing key ${jwk.kid} could not be read:`, err?.message || err); }
  }
  keys = { tenant, at: Date.now(), byKid };
  return byKid.get(kid) || null;
}

// ---------------------------------------------------------------- SharePoint through Microsoft Graph
let token = { value: null, until: 0 };
async function graphToken(env) {
  if (token.value && Date.now() < token.until) return token.value;
  let r;
  try {
    r = await fetch(`https://login.microsoftonline.com/${encodeURIComponent(env.TENANT_ID)}/oauth2/v2.0/token`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ client_id: env.CLIENT_ID, client_secret: env.CLIENT_SECRET,
        scope: "https://graph.microsoft.com/.default", grant_type: "client_credentials" }),
    });
  } catch (err) {
    console.error("desk worker: token request failed:", err?.message || err);
    throw new HttpError(502, NO_SHAREPOINT);
  }
  const body = await r.json().catch(() => null);
  if (!r.ok || !body?.access_token) {
    console.error(`desk worker: token request failed: ${r.status} ${body?.error || ""} ${body?.error_description || ""}`);
    throw new HttpError(502, NO_SHAREPOINT);
  }
  token = { value: body.access_token, until: Date.now() + (Number(body.expires_in) || 0) * 1000 - TOKEN_MARGIN };
  return token.value;
}

async function graph(env, method, url, { body, headers = {} } = {}) {
  if (!url.startsWith(`${G}/`)) throw new Error(`refusing to send the Graph token to ${url}`);
  for (let i = 0; ; i++) {
    const auth = await graphToken(env);
    let r;
    try {
      r = await fetch(url, {
        method,
        headers: { Authorization: `Bearer ${auth}`, Accept: "application/json",
          Prefer: "HonorNonIndexedQueriesWarningMayFailRandomly",
          ...(body ? { "Content-Type": "application/json" } : {}), ...headers },
        body: body ? JSON.stringify(body) : undefined,
      });
    } catch (err) {
      console.error(`desk worker: Graph ${method} failed:`, err?.message || err);
      throw new HttpError(502, NO_SHAREPOINT);
    }
    if (r.status !== 401 || i > 0) return r;
    await r.body?.cancel().catch(() => {});
    token = { value: null, until: 0 };   // revoked or expired early: get a new one and try once more
  }
}

// Logs what Graph said (never sent to the page) and returns the plain error for the page.
async function graphFailed(r, what) {
  console.error(`desk worker: Graph ${what} failed: ${r.status} ${await r.text().catch(() => "")}`);
  return new HttpError(502, NO_SHAREPOINT);
}

const itemsUrl = (env) => `${G}/sites/${env.SITE_ID}/lists/${env.LIST_ID}/items`;
const odata = (s) => String(s).replace(/'/g, "''");

// -> every List item whose text column `field` equals `value`, following Graph's pages.
async function itemsWhere(env, field, value) {
  const filter = encodeURIComponent(`fields/${field} eq '${odata(value)}'`);
  let url = `${itemsUrl(env)}?expand=fields&$filter=${filter}&$top=200`;
  const out = [];
  for (let page = 0; url; page++) {
    if (page >= 50) throw new Error("too many pages of List items");
    const r = await graph(env, "GET", url);
    if (!r.ok) throw await graphFailed(r, "read");
    const body = await r.json();
    out.push(...(Array.isArray(body.value) ? body.value : []));
    url = body["@odata.nextLink"] || null;
  }
  return out;
}

function parseJson(s, fallback) {
  if (!s) return fallback;
  try { return JSON.parse(s); } catch { return fallback; }
}

// List fields -> the page's state for one task (as state_of in shared/board_list.py).
function stateOf(f) {
  const notes = parseJson(f.Notes, []);
  const done = parseJson(f.Done, null);
  return {
    claimed_by: f.ClaimedBy || null,
    notes: Array.isArray(notes) ? notes : [],
    pinned: f.Pinned === true || f.Pinned === "true" || f.Pinned === 1,
    snoozed_until: f.SnoozedUntil || null,
    done: done && typeof done === "object" && !Array.isArray(done) ? done : null,
  };
}

// ---------------------------------------------------------------- GET /api/board
const obj = (v) => (v && typeof v === "object" && !Array.isArray(v) ? v : null);
const str = (v, fallback = "") => (typeof v === "string" ? v : fallback);
const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : 0);
const strs = (v) => (Array.isArray(v) ? v : typeof v === "string" ? [v] : []).filter((x) => typeof x === "string");

// The Task JSON with every field the page reads set to the type the page expects (as page_task in
// shared/board_list.py writes it), so one odd item cannot stop the page drawing the rest.
function pageTask(t) {
  const c = obj(t.client) || {}, v = obj(t.value), e = obj(t.email);
  return {
    ...t,
    kind: str(t.kind), title: str(t.title), job_ref: str(t.job_ref), score: num(t.score), effort_h: num(t.effort_h),
    due: isDay(t.due) ? t.due : null,
    value: v ? { amount: num(v.amount), estimated: !!v.estimated, basis: str(v.basis) } : null,
    why: str(t.why), about_task: strs(t.about_task), you_need: strs(t.you_need), job: str(t.job),
    client: { name: str(c.name), about: str(c.about), since: ["string", "number"].includes(typeof c.since) ? c.since : null,
      other_jobs: strs(c.other_jobs) },
    words: (Array.isArray(t.words) ? t.words : []).filter((w) => obj(w) && typeof w.term === "string" && w.term.trim())
      .map((w) => ({ term: w.term, meaning: str(w.meaning) })),
    steps: (Array.isArray(t.steps) ? t.steps : []).flatMap((s) => (typeof s === "string" ? [s] : obj(s)
      ? [{ ...s, do: str(s.do), why: str(s.why), clicks: strs(s.clicks), check: str(s.check) }] : [])),
    done_looks_like: str(t.done_looks_like),
    links: (Array.isArray(t.links) ? t.links : []).filter(obj).map((l) => ({ href: str(l.href), label: str(l.label), kind: str(l.kind) })),
    email: e ? { from: str(e.from), date: str(e.date), summary: str(e.summary), owner: str(e.owner), href: str(e.href) } : null,
    ask: str(t.ask),
  };
}

async function readBoard(env, me) {
  const head = (await itemsWhere(env, "TaskId", META))[0];
  if (!head) throw new HttpError(503, "The board has not been built yet.");
  const date = head.fields?.BoardDate;
  if (typeof date !== "string" || !date) throw new HttpError(503, "The board is being built. Try again in a minute.");
  const meta = obj(parseJson(head.fields?.Task, {})) || {};
  const team = (Array.isArray(meta.team) ? meta.team : []).filter((p) => obj(p) && typeof p.name === "string" && p.name)
    .map((p) => ({ name: p.name, hours: num(p.hours), role: str(p.role) }));
  const tasks = [], hidden = await hiddenJobs(env, me);
  for (const it of await itemsWhere(env, "BoardDate", date)) {
    const f = it.fields || {};
    if (!f.TaskId || f.TaskId === META || named(hidden, f.TaskId.split("|")[0])) continue;
    const t = obj(parseJson(f.Task, null));
    if (!t) {
      console.error(`desk worker: task ${f.TaskId} has no readable Task JSON; left off the board`);
      continue;
    }
    if (named(hidden, t.job_ref)) continue;
    const rank = Number(f.Rank);
    const s = stateOf(f);
    const notes = s.notes.filter(obj).map((n) => ({ by: str(n.by), at: str(n.at), text: str(n.text) }));
    const done = s.done && { by: str(s.done.by), at: str(s.done.at), what: str(s.done.what) };
    const shown = pageTask(t);
    shown.client.other_jobs = shown.client.other_jobs.filter((j) => !named(hidden, j));
    tasks.push({ ...shown, id: f.TaskId, rank: f.Rank == null || Number.isNaN(rank) ? null : rank, ...s, notes, done });
  }
  tasks.sort((a, b) => (a.rank ?? Infinity) - (b.rank ?? Infinity));
  return json({ date, built_at: meta.built_at ?? null, team, people: [...staffNames(env)], me, director: isDirector(env, me), tasks });
}

// ---------------------------------------------------------------- Director only
// env.DIRECTORS: names as in STAFF, "Ann,Bob". Unset: nobody is a director, and marked jobs stay hidden.
const isDirector = (env, me) => String(env.DIRECTORS || "").split(",").some((n) => n.trim() === me);
const refsIn = (v) => String(v || "").replace(/\s+/g, "").toUpperCase().match(/C\d{1,5}-\d{1,4}/g) || [];
const named = (hidden, v) => hidden.size > 0 && refsIn(v).some((r) => hidden.has(r));   // does v name a hidden job?
const NO_JOB = "There is no job with that reference.";
// -> the refs this person must not see. With `ref`, only that job is looked up. Fails closed: a read that fails stops
// the request (itemsWhere throws), and a state that cannot be understood counts as hidden.
async function hiddenJobs(env, me, ref) {
  const hidden = new Set();
  if (isDirector(env, me)) return hidden;
  for (const it of await (ref ? itemsWhere(env, "TaskId", `_state|${ref}`) : itemsWhere(env, "BoardDate", "_state"))) {
    const id = String(it.fields?.TaskId || ""), raw = it.fields?.Notes;
    if (!id.startsWith("_state|") || !raw) continue;
    const st = obj(parseJson(raw, null));
    if (!st || st.director) hidden.add(id.slice("_state|".length).toUpperCase());
  }
  return hidden;
}

// ---------------------------------------------------------------- GET /api/jobs, /api/jobs/{ref}
// Every job, for "All jobs" (written each morning by shared/board_list.publish_jobs): the short rows from the
// "_jobs|n" items, and one job's card from its "_job|<ref>" item.
async function readJobs(env, me) {
  const parts = (await itemsWhere(env, "BoardDate", "_jobs"))
    .map((it) => it.fields || {}).filter((f) => String(f.TaskId || "").startsWith("_jobs|"))
    .sort((a, b) => Number(a.Rank) - Number(b.Rank));
  if (!parts.length) throw new HttpError(503, "The jobs list has not been built yet. It is written each morning.");
  const jobs = [];
  for (const f of parts) for (const r of (Array.isArray(parseJson(f.Task, [])) ? parseJson(f.Task, []) : [])) if (obj(r)) jobs.push(r);
  const states = {};
  const hidden = await hiddenJobs(env, me);
  for (const it of await itemsWhere(env, "BoardDate", "_state")) {
    const st = obj(parseJson(it.fields?.Notes, null)), id = String(it.fields?.TaskId || "");
    if (!st || !id.startsWith("_state|") || named(hidden, id)) continue;
    const { log, ...rest } = st;              // the history is only sent with the job's own page
    states[id.slice("_state|".length)] = rest;
  }
  return json({ jobs: jobs.filter((r) => !named(hidden, r["Job ref"])), states });
}

async function readJob(env, me, ref) {
  if (!/^C\d{1,5}-\d{1,4}$/.test(ref)) throw new HttpError(404, "There is no job with that reference.");
  const it = (await itemsWhere(env, "TaskId", `_job|${ref}`))[0];
  const card = it && obj(parseJson(it.fields?.Task, null));
  if (!card || named(await hiddenJobs(env, me, ref), ref)) throw new HttpError(404, NO_JOB);
  const st = (await itemsWhere(env, "TaskId", `_state|${ref}`))[0];
  return json({ job: card, notes: jobNotes(it.fields?.Notes), state: obj(parseJson(st?.fields?.Notes, null)) || {} });
}

// ---------------------------------------------------------------- POST /api/jobs/{ref}/state, /api/todos
// Items only this Worker writes: "_state|<ref>" (BoardDate "_state") and "_todo|<id>" (BoardDate "_todo", or
// "_tododone" once done, so the open list stays short). The JSON is in Notes. The morning run reads them, never writes them.
const context = (env, me) => ({ me, now: new Date().toISOString(), names: [...staffNames(env)], director: isDirector(env, me) });

async function jsonBody(request) {
  if ((request.headers.get("Content-Type") || "").split(";")[0].trim().toLowerCase() !== "application/json") throw new HttpError(415, "Send the change as JSON.");
  return readBody(request);
}

// Reads the item with its eTag, saves (await) edit(what it holds) -> {data, day, title}, and tries again if someone else saved first.
// make: create the item when there is none; without it, a missing item is a 404.
async function saveOwn(env, id, edit, make) {
  for (let i = 0; i < TRIES; i++) {
    const item = (await itemsWhere(env, "TaskId", id))[0];
    if (!item && !make) throw new HttpError(404, "That task is no longer there.");
    const held = item ? obj(parseJson(item.fields?.Notes, null)) : {};
    if (!held) throw new HttpError(500, "What was saved before could not be read, so nothing was changed. Ask Maxwell.");
    const { data, day, title } = await edit(held);
    const fields = { Title: title.slice(0, 255), BoardDate: day, Notes: JSON.stringify(data) };
    const r = item
      ? await graph(env, "PATCH", `${itemsUrl(env)}/${encodeURIComponent(item.id)}/fields`, { body: fields, headers: item.eTag ? { "If-Match": item.eTag } : {} })
      : await graph(env, "POST", itemsUrl(env), { body: { fields: { TaskId: id, ...fields } } });
    if (r.status === (item ? 412 : 409)) continue;
    if (!r.ok) throw await graphFailed(r, item ? "update" : "create");
    return data;
  }
  throw new HttpError(409, "Someone else was changing this at the same moment. Try again.");
}

async function changeJobState(request, env, me, rawRef) {
  let ref, job;
  try { ref = decodeURIComponent(rawRef); } catch { throw new HttpError(400, "That job address is not valid."); }
  if (!/^C\d{1,5}-\d{1,4}$/.test(ref) || !(job = (await itemsWhere(env, "TaskId", `_job|${ref}`))[0]) || named(await hiddenJobs(env, me, ref), ref)) throw new HttpError(404, NO_JOB);
  const body = await jsonBody(request), ctx = { ...context(env, me), row: obj(parseJson(job.fields?.Task, null)) || {} };
  // who the board's card for this step is claimed by: it counts until the job has a claim of its own. Read again on each try.
  // Only a card on the board that is up, as on the page: an older one may still hold a name nobody can see
  const step = ["claim", "unclaim", "step_done", "step_undo"].includes(body.action) && ctx.row.Plan?.task;
  const card = async () => {
    if (!step) return undefined;
    const [f, up] = (await Promise.all([step, META].map((id) => itemsWhere(env, "TaskId", id)))).map((l) => l[0]?.fields);
    return (f?.BoardDate === up?.BoardDate && f?.ClaimedBy) || "";
  };
  return json({ ref, state: await saveOwn(env, `_state|${ref}`, async (st) => ({ data: changeJob(st, body, { ...ctx, card: await card() }), day: "_state", title: `Changes to ${ref}` }), true) });
}

const PRIVATE = "p-";      // private tasks: in D1, only ever read and changed with the owner's own sign-in email
const NO_PRIVATE = "The private list is not set up yet. Ask Maxwell.";
async function privateRows(env, email) {
  if (!env.DB) return null;
  try {
    return (await env.DB.prepare("SELECT id, data FROM private_tasks WHERE owner = ? AND open = 1").bind(email).all()).results
      .map((r) => ({ ...obj(parseJson(r.data, {})), id: r.id, private: true }));
  } catch (err) { console.error("desk worker: private tasks could not be read:", err?.message); return null; }
}

async function readTodos(env, me, email) {
  const todos = (await itemsWhere(env, "BoardDate", "_todo")).filter((it) => String(it.fields?.TaskId || "").startsWith("_todo|"))
    .map((it) => ({ ...obj(parseJson(it.fields.Notes, null)), id: it.fields.TaskId.slice("_todo|".length) })).filter((t) => t.title);
  const hidden = await hiddenJobs(env, me);
  return json({ todos: todos.filter((t) => seesTodo(hidden, t, me)), mine_private: await privateRows(env, email) });   // null: the private list is not set up
}

// a task for a hidden job is still seen by the person it is for and the person who added it
const seesTodo = (hidden, t, me) => !named(hidden, t.job) || t.who === me || t.by === me;

async function addTodo(request, env, me, email) {
  const body = await jsonBody(request), all = newTodos(body, context(env, me)), t = all[0], id = crypto.randomUUID();
  if (body.who === EVERYONE) return addForEveryone(env, all);
  if (body.private === true) {
    if (!(await privateRows(env, email))) throw new HttpError(503, NO_PRIVATE);
    await env.DB.prepare("INSERT INTO private_tasks (id, owner, open, data) VALUES (?, ?, 1, ?)").bind(PRIVATE + id, email, JSON.stringify(t)).run();
    return json({ todo: { ...t, id: PRIVATE + id, private: true } }, 201);
  }
  await saveOwn(env, `_todo|${id}`, () => ({ data: t, day: "_todo", title: t.title }), true);
  return json({ todo: { ...t, id } }, 201);
}

// A copy each. One that fails is tried once more. If some are still missing the error says whose, and adding the same task
// again only makes those. The group's id, and each copy's, are worked out from the task as it was first written and who the
// copy is for, so a copy since ticked off or moved to another day still counts, and two sends at once make the same copies.
// Once everyone has ticked theirs, the same task again is a new one.
const idFrom = async (...parts) => {
  const h = [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(JSON.stringify(parts))))].map((b) => b.toString(16).padStart(2, "0")).join("");
  return h.slice(0, 32).replace(/^(.{8})(.{4})(.{4})(.{4})/, "$1-$2-$3-$4-");
};
async function addForEveryone(env, all) {
  const { title, due, job, by } = all[0], made = (await Promise.all(["_todo", "_tododone"].map((d) => itemsWhere(env, "BoardDate", d)))).flat()
    .map((it) => ({ ...obj(parseJson(it.fields?.Notes, null)), id: String(it.fields?.TaskId || "").slice("_todo|".length) }));
  let todos, had;
  for (let n = 0; ; n++) {
    const group = await idFrom(title, due, job, by, n);
    had = new Map(made.filter((t) => t.group === group).map((t) => [t.id, t]));
    todos = await Promise.all(all.map(async (t) => { const id = await idFrom(group, t.who); return had.get(id) || { ...t, group, id }; }));
    if (!todos.every((t) => had.has(t.id) && t.done)) break;
  }
  let left = todos.filter((t) => !had.has(t.id));
  for (let go = 0; go < 2 && left.length; go++) {
    const failed = [];
    for (const t of left) {
      const { id, ...data } = t;
      try { await saveOwn(env, `_todo|${id}`, (was) => ({ data: was.title ? was : data, day: was.done ? "_tododone" : "_todo", title: t.title }), true); }
      catch (err) { console.error("desk worker: a copy of a task for everyone was not saved:", err?.message); failed.push(t); }
    }
    left = failed;
  }
  if (!left.length) return json({ todos }, 201);
  const said = (l) => l.map((t) => t.who).join(", ").replace(/, ([^,]*)$/, " and $1"), saved = todos.filter((t) => !left.includes(t));
  throw new HttpError(502, saved.length ? `This was saved for ${said(saved)}, but not for ${said(left)}. Press Add task again: it only adds the missing one${left.length > 1 ? "s" : ""}.`
    : "This was not saved for anyone. Try again in a minute.");
}

async function editTodo(request, env, me, email, id) {
  const secret = id.startsWith(PRIVATE);
  if (!UUID.test(secret ? id.slice(PRIVATE.length) : id)) throw new HttpError(404, "That task is no longer there.");
  const body = await jsonBody(request), ctx = context(env, me);
  if (secret) {
    if (!env.DB) throw new HttpError(503, NO_PRIVATE);
    if (body.action === "pass") throw new HttpError(400, "A private task can't be passed on. Add it again without the Private tick.");
    const row = await env.DB.prepare("SELECT data FROM private_tasks WHERE id = ? AND owner = ?").bind(id, email).first();
    if (!row) throw new HttpError(404, "That task is no longer there.");      // the same answer whether it is someone else's or nobody's
    const t = changeTodo(obj(parseJson(row.data, {})), body, ctx);
    await env.DB.prepare("UPDATE private_tasks SET data = ?, open = ? WHERE id = ? AND owner = ?").bind(JSON.stringify(t), t.done ? 0 : 1, id, email).run();
    return json({ todo: { ...t, id, private: true } });
  }
  const hidden = await hiddenJobs(env, me);
  const t = await saveOwn(env, `_todo|${id}`, (was) => { if (!seesTodo(hidden, was, me)) throw new HttpError(404, "That task is no longer there."); const n = changeTodo(was, body, ctx); return { data: n, day: n.done ? "_tododone" : "_todo", title: n.title }; });
  return json({ todo: { ...t, id } });
}

// ---------------------------------------------------------------- POST /api/jobs/{ref}/notes
// Notes staff add to a job's context file, kept in that job's "_job|<ref>" item's Notes as JSON {notes: [...]}.
// The morning run reads them into the job card's evidence (cards/digest.py), so the next step is rewritten.
// Notes are only ever added: who and when come from the sign-in and the clock, never from the page.
const NOTE_MAX = 2000, NOTES_KEPT = 100;
function jobNotes(raw) {
  const n = obj(parseJson(raw, null));
  return Array.isArray(n?.notes) ? n.notes.filter(obj) : [];
}

async function addJobNote(request, env, me, rawRef) {
  let ref;
  try { ref = decodeURIComponent(rawRef); } catch { throw new HttpError(400, "That job address is not valid."); }
  if (!/^C\d{1,5}-\d{1,4}$/.test(ref)) throw new HttpError(404, "There is no job with that reference.");
  const type = (request.headers.get("Content-Type") || "").split(";")[0].trim().toLowerCase();
  if (type !== "application/json") throw new HttpError(415, "Send the note as JSON.");
  const body = await readBody(request, NOTE_MAX * 4 + 200);
  const text = typeof body.text === "string" ? body.text.replace(/\r\n?/g, "\n").trim() : "";
  if (!text) throw new HttpError(400, "Write the note first.");
  if (text.length > NOTE_MAX) throw new HttpError(413, `Keep a note under ${NOTE_MAX} characters.`);
  for (let i = 0; i < TRIES; i++) {
    const item = (await itemsWhere(env, "TaskId", `_job|${ref}`))[0];
    if (!item || named(await hiddenJobs(env, me, ref), ref)) throw new HttpError(404, NO_JOB);
    const notes = [...jobNotes(item.fields?.Notes), { by: me, at: new Date().toISOString(), text }].slice(-NOTES_KEPT);
    const headers = item.eTag ? { "If-Match": item.eTag } : {};
    const r = await graph(env, "PATCH", `${itemsUrl(env)}/${encodeURIComponent(item.id)}/fields`,
      { body: { Notes: JSON.stringify({ notes }) }, headers });
    if (r.status === 412) continue;
    if (!r.ok) throw await graphFailed(r, "update");
    return json({ ref, notes });
  }
  throw new HttpError(409, "Someone else was adding a note to this job at the same moment. Try again.");
}

// ---------------------------------------------------------------- GET /api/reports, POST /api/reports/{id}
// The report packs (register/report_packs.py): the run writes each pack in Task ("_report|<job>|<type>",
// BoardDate "_reports"); what staff fill in is kept here in Notes as JSON {answers, photos, draft, visit_notes}. Packs whose needs
// plan is still being worked out wait under BoardDate "_planning": only their number is sent, for "N more reports
// being prepared".
const PACK_MAX = 60000;
const MAX_VISIT_NOTES = 20000;
const NO_PACK = "That report is not on the Reports page.";
const isPack = (f) => String(f.TaskId || "").startsWith("_report|");
async function readReports(env, me) {
  const reports = [], hidden = await hiddenJobs(env, me);
  const [live, waiting] = await Promise.all([itemsWhere(env, "BoardDate", "_reports"), itemsWhere(env, "BoardDate", "_planning")]);
  const seen = (f) => isPack(f) && !named(hidden, f.TaskId.split("|")[1]);   // "_report|<job>|<type>"
  const planning = waiting.filter((it) => seen(it.fields || {}) && !(obj(parseJson(it.fields?.Notes, null)) || {}).dismissed).length;
  for (const it of live) {
    const f = it.fields || {};
    if (!seen(f)) continue;
    const p = obj(parseJson(f.Task, null));
    if (!p || !Array.isArray(p.questions)) continue;
    const st = obj(parseJson(f.Notes, null)) || {};
    if (st.dismissed) continue;
    reports.push({ ...p, id: String(f.TaskId).slice("_report|".length), pack_state: st });
  }
  await addClientForms(env, reports);
  reports.sort((a, b) => String(a.due || "9999").localeCompare(String(b.due || "9999")));
  return json({ reports, planning });
}

async function savePack(request, env, me, rawId) {
  const id = packId(rawId);
  const type = (request.headers.get("Content-Type") || "").split(";")[0].trim().toLowerCase();
  if (type !== "application/json") throw new HttpError(415, "Send the change as JSON.");
  const body = await readBody(request, PACK_MAX + 1000);
  if (body.action !== "pack" || !obj(body.pack_state)) throw new HttpError(400, "That change could not be read.");
  const ps = body.pack_state;
  const clean = { answers: obj(ps.answers) || {}, photos: obj(ps.photos) || {} };
  // the surveyor's site visit notes (typed or dictated): research reads them overnight
  if (ps.visit_notes != null) {
    if (typeof ps.visit_notes !== "string") throw new HttpError(400, "The site visit notes could not be read.");
    const notes = ps.visit_notes.replace(/\r\n?/g, "\n");
    if (notes.length > MAX_VISIT_NOTES) throw new HttpError(413, `Site visit notes can be up to ${MAX_VISIT_NOTES.toLocaleString("en-GB")} characters.`);
    if (notes.trim()) clean.visit_notes = notes;
  }
  for (let i = 0; i < TRIES; i++) {
    const item = (await itemsWhere(env, "TaskId", `_report|${id}`))[0];
    if (!item || named(await hiddenJobs(env, me, id.split("|")[0]), id)) throw new HttpError(404, NO_PACK);
    const was = obj(parseJson(item.fields?.Notes, null)) || {};
    // a draft request: who and when come from the sign-in and the clock, never from the page
    if (obj(ps.draft)) clean.draft = obj(was.draft) || { by: me, at: new Date().toISOString(), status: "asked" };
    if (ps.dismissed) clean.dismissed = obj(was.dismissed) || { by: me, at: new Date().toISOString() };   // "not needed"
    const text = JSON.stringify(clean);
    if (text.length > PACK_MAX) throw new HttpError(413, "That report pack is too big to save. Shorten some answers.");
    const headers = item.eTag ? { "If-Match": item.eTag } : {};
    const r = await graph(env, "PATCH", `${itemsUrl(env)}/${encodeURIComponent(item.id)}/fields`, { body: { Notes: text }, headers });
    if (r.status === 412) continue;
    if (!r.ok) throw await graphFailed(r, "update");
    return json({ id, pack_state: clean });
  }
  throw new HttpError(409, "Someone else was saving this report pack at the same moment. Try again.");
}

// ---------------------------------------------------------------- pack photos (KV, FILES)
// The page keeps a reading copy of each pack photo (longest side 2000 px, JPEG, under about 1.5 MB) in KV as
// "photo:{pack id}:{ref}", metadata {name, by, at}, and its small preview (200 px) as "photo:{pack id}:{ref}:thumb".
// pack_state.photos[slot] then holds only {key, name, ref, taken, lat, lng, dir, warn}, so 30 and more photos fit
// in Notes. The overnight research reads the reading copies through GET /internal/photos/{id}/{ref} (PHOTO_KEY).
// Nothing here deletes a photo: taking one out of a slot leaves its copy in KV, so no file staff still use is lost.
const PHOTO_PATH = /^\/api\/reports\/([^/]+)\/photos(?:\/([^/]+?)(\/thumb)?)?$/;
const PHOTO_REF = /^[a-f0-9]{32}$/;
const PHOTO_MAX = 2 * 1024 * 1024, THUMB_MAX = 64 * 1024;
const NO_PHOTOS = "Saving photos is not set up yet. Ask Maxwell.";
const isJpeg = (b) => b.length > 3 && b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff;
function packId(rawId) {
  let id;
  try { id = decodeURIComponent(rawId); } catch { throw new HttpError(400, "That report address is not valid."); }
  if (!/^C\d{1,5}-\d{1,4}\|[a-z0-9_]{2,40}$/.test(id)) throw new HttpError(400, "That report address is not valid.");
  return id;
}
function jpeg(bytes, cache = "private, max-age=86400") {   // a copy never changes once saved: the browser may keep it
  return new Response(bytes, { headers: { "Content-Type": "image/jpeg", "Cache-Control": cache, "Content-Disposition": "inline" } });
}

async function packPhoto(request, env, me, rawId, ref, thumb) {
  const id = packId(rawId);
  if (ref !== undefined && !PHOTO_REF.test(ref)) throw new HttpError(404, "There is no photo at that address.");
  if (!env.FILES) { console.error("desk worker: pack photos not set up: needs the FILES KV binding"); throw new HttpError(503, NO_PHOTOS); }
  const key = ref ? `photo:${id}:${ref}${thumb ? ":thumb" : ""}` : "";
  const hidden = named(await hiddenJobs(env, me, id.split("|")[0]), id);
  if (hidden && ref) throw new HttpError(404, "There is no photo at that address.");
  if (request.method === "GET" || request.method === "HEAD") {
    if (!ref) throw new HttpError(405, "Use POST to add a photo.");
    const bytes = await env.FILES.get(key, "arrayBuffer");
    if (!bytes) throw new HttpError(404, "There is no photo at that address.");
    return jpeg(bytes);
  }
  if (request.method !== "POST") throw new HttpError(405, "Use POST to add a photo.");
  if (ref && !thumb) throw new HttpError(405, "A saved photo cannot be changed.");
  const type = (request.headers.get("Content-Type") || "").split(";")[0].trim().toLowerCase();
  if (type !== "image/jpeg") throw new HttpError(415, "Send the photo as a JPEG.");
  const bytes = await readBytes(request, thumb ? THUMB_MAX : PHOTO_MAX,
    thumb ? "That preview is too big." : "That photo is too big to save (2 MB at most).");
  if (!isJpeg(bytes)) throw new HttpError(400, "That is not a JPEG photo.");
  if (thumb) {                      // a preview only goes with a reading copy already saved
    if (!(await env.FILES.get(`photo:${id}:${ref}`, "arrayBuffer"))) throw new HttpError(404, "There is no photo at that address.");
    await env.FILES.put(key, bytes);
    return json({ ref });
  }
  if (hidden || !(await itemsWhere(env, "TaskId", `_report|${id}`))[0]) throw new HttpError(404, NO_PACK);
  const newRef = [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, "0")).join("");
  let name = "";
  try { name = decodeURIComponent(request.headers.get("X-File-Name") || ""); } catch { /* an odd name is left out */ }
  name = name.replace(/[\u0000-\u001f\u007f]/g, "").trim().slice(0, 120);
  await env.FILES.put(`photo:${id}:${newRef}`, bytes, { metadata: { name, by: me, at: new Date().toISOString() } });
  return json({ ref: newRef });
}

// ---------------------------------------------------------------- POST /api/reports/{id}/form (the client form)
// A private link the client opens on the sign Worker (desk/sign, /f/{form id}/{mac}) to answer the pack's client
// questions themselves. The form is a row in D1 `forms` (desk/sign/schema.sql): a snapshot of every question with
// who "client" (or listing the client_form source) and no judgement that is not yet ticked (or not applicable), each with its current answer as a
// starting value. mac = base64url(HMAC-SHA256(LINK_KEY, "form/{id}")) cut to 32 characters, as signing links.
// Nothing is emailed: staff copy the link and send it themselves. Without DB or LINK_KEY this answers 503.
const NO_FORMS = "The client form is not set up yet. Ask Maxwell.";
const FORM_QS = 60, FORM_Q = 500, FORM_HINT = 300, FORM_START = 2000;
const FROM_FORM = "client form";
const clip = (v, n) => str(v).slice(0, n);
// a question's `only` ({other id: [options]}), read against the saved pack state exactly as applies() in pack.js does
function questionApplies(q, all, answers) {
  if (!obj(q.only)) return true;
  return Object.entries(q.only).every(([id, wanted]) => {
    const other = id !== q.id && all.find((x) => obj(x) && x.id === id);
    if (!other || !Array.isArray(wanted) || !wanted.length) return true;
    const a = obj(answers[id]);
    if (a?.na) return true;
    const text = str(a?.answer ?? other.answer);
    if (!a?.ticked || !text.trim()) return false;
    const parts = text.replace(/^\s*\[check\]\s*/i, "").split(";").map((x) => x.trim());
    const has = (o) => parts.includes(String(o).trim());
    if (wanted.some(has)) return true;
    const known = (Array.isArray(other.options) ? other.options : []).some(has);
    return !known && (!a.agent || !!str(answers[q.id]?.answer ?? q.answer).trim());   // see applies()
  });
}

async function clientForm(request, env, me, rawId) {
  let id;
  try { id = decodeURIComponent(rawId); } catch { throw new HttpError(400, "That report address is not valid."); }
  if (!/^C\d{1,5}-\d{1,4}\|[a-z0-9_]{2,40}$/.test(id)) throw new HttpError(400, "That report address is not valid.");
  if (!env.DB || String(env.LINK_KEY || "").length < 32) {
    console.error("desk worker: client form not set up: needs DB and LINK_KEY (at least 32 characters)");
    throw new HttpError(503, NO_FORMS);
  }
  if (mediaType(request) !== "application/json") throw new HttpError(415, "Send the change as JSON.");
  const body = await readBody(request);
  const item = (await itemsWhere(env, "TaskId", `_report|${id}`))[0];
  if (!item || named(await hiddenJobs(env, me, id.split("|")[0]), id)) throw new HttpError(404, NO_PACK);
  const at = new Date().toISOString();

  if (body.action === "close") {
    await env.DB.prepare("UPDATE forms SET status = 'closed', closed_by = ?, closed_at = ? WHERE pack_id = ? AND status = 'open'")
      .bind(me, at, id).run();
    const last = await env.DB.prepare("SELECT * FROM forms WHERE pack_id = ? ORDER BY created_at DESC LIMIT 1").bind(id).first();
    return json({ form: last ? formView(last) : null });
  }
  if (body.action !== undefined && body.action !== "open") throw new HttpError(400, "That change could not be read.");

  // one open form a pack: copying the link again gives the same link
  const open = await env.DB.prepare("SELECT * FROM forms WHERE pack_id = ? AND status = 'open' ORDER BY created_at DESC LIMIT 1").bind(id).first();
  if (open) return json({ form: formView(open), link: await formLink(env, open.id) });

  const p = obj(parseJson(item.fields?.Task, null)) || {};
  const st = obj(parseJson(item.fields?.Notes, null)) || {};
  const answers = obj(st.answers) || {};
  const all = Array.isArray(p.questions) ? p.questions : [];
  const questions = all.filter((q) => {
    if (!obj(q) || !str(q.id) || q.judgement || q.later) return false;   // later: waits on work not done yet
    if (!questionApplies(q, all, answers)) return false;
    const onForm = Array.isArray(q.get) && q.get.some((s) => obj(s) && s.from === "client_form");   // a fact the client knows
    if (q.who !== "client" && !onForm && !(q.status == null && q.group === "client")) return false;   // old packs say group only
    const a = obj(answers[q.id]);
    return !(a && (a.na || (a.ticked && str(a.answer).trim())));
  }).slice(0, FORM_QS).map((q) => {
    const cur = currentAnswer(q, answers[q.id]);
    // the hint only: the agent's note (q.note) is for staff and never reaches the client
    const row = { id: clip(q.id, 60), q: clip(q.q, FORM_Q), hint: clip(q.hint, FORM_HINT),
      // the agent's "[check]" mark is for staff, not the client
      start: clip(formStart(q, answers[q.id]), FORM_START).replace(/^\s*\[check\]\s*/i, "") };
    // an answer held back is kept only as a mark (answerMark), so the merge can tell whether staff changed it since
    if (!row.start && cur.trim()) row.was = answerMark(cur);
    return row;
  });
  if (!questions.length) throw new HttpError(409, "Every client question is already answered, so there is nothing to ask.");
  const formId = crypto.randomUUID();
  const ref = id.split("|")[0];
  await env.DB.prepare("INSERT INTO forms (id, pack_id, job_ref, report, client_name, questions, status, created_by, created_at) "
    + "VALUES (?, ?, ?, ?, ?, ?, 'open', ?, ?)")
    .bind(formId, id, ref, clip(p.report, 150) || "Report", clip(p.client, 150) || null, JSON.stringify(questions), me, at).run();
  const row = await env.DB.prepare("SELECT * FROM forms WHERE id = ?").bind(formId).first();
  return json({ form: formView(row), link: await formLink(env, formId) }, 201);
}

// The starting value the client sees: the current answer only when it came from the master spreadsheet (or job
// card), the firm's standard answers, or an earlier client form. An answer the agent took from emails, documents or
// anything else, or one staff typed, may say things the client should not read, so the client starts blank.
const clientSafeSource = (s) => {
  const v = str(s).trim().toLowerCase();
  return v.includes("master spreadsheet") || v.includes("job card") || v.startsWith("firm standard");
};
const currentAnswer = (q, saved) => (obj(saved) && typeof saved.answer === "string" ? saved.answer : str(q.answer));
// FNV-1a over the trimmed words: only to see whether an answer changed, never shown to the client (the sign Worker
// renders q, hint and start only)
function answerMark(s) {
  let h = 0x811c9dc5;
  for (const c of new TextEncoder().encode(str(s).trim())) h = Math.imul(h ^ c, 0x01000193);
  return (h >>> 0).toString(16).padStart(8, "0");
}
function formStart(q, saved) {
  const a = obj(saved);
  if (a && typeof a.answer === "string") {
    if (a.from === FROM_FORM) return a.answer;   // pack.js keeps `from` only while the client's words are unchanged
    if (a.answer.trim() !== str(q.answer).trim()) return "";   // staff wrote their own answer
  }
  return clientSafeSource(q.source) ? str(q.answer) : "";
}

async function formLink(env, id) {
  return `${String(env.SIGN_ORIGIN || SIGN_SITE).replace(/\/+$/, "")}/f/${id}/${await linkMac(env, `form/${id}`)}`;
}

// What the pack page shows about a form: never the link (copying it again asks for it) and never the answers
// (those are merged into pack_state.answers).
function formView(r) {
  const qs = parseJson(r.questions, []), ans = obj(parseJson(r.answers, null)) || {};
  return { id: r.id, status: r.status, created_by: r.created_by, created_at: r.created_at, submitted_at: r.submitted_at || null,
    closed_by: r.closed_by || null, closed_at: r.closed_at || null, questions: Array.isArray(qs) ? qs.length : 0,
    answered: Object.values(ans).filter((v) => typeof v === "string" && v.trim()).length };
}

// GET /api/reports: each pack gets `client_form` (its newest form, or null), and the client's answers go into
// pack_state.answers as {answer, ticked: false, from: "client form", at}. A staff tick or "not applicable" always
// stands, and so does an answer staff changed after the form went out (it no longer matches the starting value).
// A client answer that only repeats the starting value adds nothing and is left out. Older forms first, so the
// newest answer wins. If D1 is not there or fails, the packs are sent without forms.
async function addClientForms(env, reports) {
  if (!env.DB || !reports.length) return;
  const byPack = new Map();
  try {
    const ids = reports.map((r) => r.id);
    for (let i = 0; i < ids.length; i += 50) {
      const part = ids.slice(i, i + 50);
      const { results } = await env.DB.prepare(`SELECT * FROM forms WHERE pack_id IN (${part.map(() => "?").join(", ")}) ORDER BY created_at`)
        .bind(...part).all();
      for (const f of results || []) (byPack.get(f.pack_id) || byPack.set(f.pack_id, []).get(f.pack_id)).push(f);
    }
  } catch (err) {
    console.error("desk worker: client forms not read:", err?.message || String(err));
    return;
  }
  for (const r of reports) {
    const forms = byPack.get(r.id) || [];
    r.client_form = forms.length ? formView(forms.at(-1)) : null;
    for (const f of forms) mergeForm(r.pack_state, f);
  }
}

function mergeForm(st, form) {
  const qs = parseJson(form.questions, []), ans = obj(parseJson(form.answers, null));
  if (!Array.isArray(qs) || !ans) return;
  st.answers = obj(st.answers) || {};
  for (const q of qs) {
    const text = typeof ans[q.id] === "string" ? ans[q.id].trim() : "";
    const start = str(q.start).trim();
    if (!text || text === start) continue;
    const cur = obj(st.answers[q.id]);
    if (cur && (cur.ticked || cur.na)) continue;
    // staff changed the answer after the form went out (forms that held the answer back keep its fingerprint in `was`)
    const changed = (v) => (typeof q.was === "string" && !start ? answerMark(v) !== q.was : str(v).trim() !== start);
    if (cur && cur.from !== FROM_FORM && str(cur.answer).trim() && changed(cur.answer)) continue;
    st.answers[q.id] = { answer: text, ticked: false, from: FROM_FORM, at: form.submitted_at || null };
  }
}

// ---------------------------------------------------------------- POST /api/tasks/{id}
async function changeTask(request, env, me, rawId) {
  let id;
  try { id = decodeURIComponent(rawId); } catch { throw new HttpError(400, "That task address is not valid."); }
  if (!id || id.length > 255) throw new HttpError(400, "That task address is not valid.");
  if (id === META || id.startsWith("_")) throw new HttpError(400, "That is not a task on the board.");
  const type = (request.headers.get("Content-Type") || "").split(";")[0].trim().toLowerCase();
  if (type !== "application/json") throw new HttpError(415, "Send the change as JSON.");
  const edit = planChange(await readBody(request), env, me), hidden = await hiddenJobs(env, me);
  const see = (f) => { if (named(hidden, id.split("|")[0]) || named(hidden, obj(parseJson(f.Task, null))?.job_ref)) throw new HttpError(404, NO_TASK); };
  return json({ id, ...(await saveTask(env, id, edit, see)) });
}

// Reads the task with its eTag, works out the change with edit(state), and saves it with If-Match. If someone
// else saved the task in between, it reads again and retries, up to TRIES times. -> the task's state after.
const NO_TASK = "That task is not on the board.";
async function saveTask(env, id, edit, see) {
  for (let i = 0; i < TRIES; i++) {
    const item = (await itemsWhere(env, "TaskId", id))[0];
    if (!item) throw new HttpError(404, NO_TASK);
    const fields = item.fields || {};
    see?.(fields);
    const patch = edit(stateOf(fields));
    const headers = item.eTag ? { "If-Match": item.eTag } : {};
    const r = await graph(env, "PATCH", `${itemsUrl(env)}/${encodeURIComponent(item.id)}/fields`, { body: patch, headers });
    if (r.status === 412) continue;          // someone saved this task since we read it: read it again
    if (!r.ok) throw await graphFailed(r, "update");
    const saved = await r.json().catch(() => ({}));
    return stateOf({ ...fields, ...patch, ...(saved && typeof saved === "object" ? saved : {}) });
  }
  throw new HttpError(409, "Someone else was changing this task at the same moment. Try again.");
}

// ---------------------------------------------------------------- POST /api/jobs/{ref}/priority
// "Make this job today's priority", from All jobs. If the job already has a task on today's board that is not
// done (or snoozed past today), the best of them (lowest Rank) is pinned, with a note saying who and why.
// If not, the Worker writes one task of its own for today's board: TaskId "<ref>|priority|staff", Rank 0,
// pinned and claimed by the person who asked. This is the only item whose Task, Title, BoardDate and Rank the
// Worker writes. The morning run never computes this id, so next morning the item keeps yesterday's BoardDate
// and drops off by itself: a priority lasts for the day. Asked for again later, the same item is reused.
const PRIORITY = "priority|staff";
const PRIORITY_NOTE = "Made today's priority from All jobs";
const httpsUrl = (s) => (typeof s === "string" && /^https:\/\/[^\s]+$/i.test(s.trim()) ? s.trim() : "");

async function makePriority(request, env, me, rawRef) {
  let ref;
  try { ref = decodeURIComponent(rawRef); } catch { throw new HttpError(400, "That job address is not valid."); }
  if (!/^C\d{1,5}-\d{1,4}$/.test(ref)) throw new HttpError(404, "There is no job with that reference.");
  const type = (request.headers.get("Content-Type") || "").split(";")[0].trim().toLowerCase();
  if (type !== "application/json") throw new HttpError(415, "Send the change as JSON.");
  await readBody(request);
  const job = (await itemsWhere(env, "TaskId", `_job|${ref}`))[0];
  const card = job && obj(parseJson(job.fields?.Task, null));
  if (!card || named(await hiddenJobs(env, me, ref), ref)) throw new HttpError(404, NO_JOB);
  const head = (await itemsWhere(env, "TaskId", META))[0];
  const date = head?.fields?.BoardDate;
  if (typeof date !== "string" || !isDay(date)) throw new HttpError(409, "Today's board is not up yet.");

  // The job's open tasks on today's board, best first.
  const today = new Date().toISOString().slice(0, 10);
  const open = (await itemsWhere(env, "BoardDate", date)).map((it) => it.fields || {})
    .filter((f) => String(f.TaskId || "").startsWith(`${ref}|`))
    .filter((f) => { const s = stateOf(f); return !s.done && !(s.snoozed_until && s.snoozed_until > today); })
    .sort((a, b) => rankOf(a) - rankOf(b));
  if (open.length) {
    const id = open[0].TaskId, at = new Date().toISOString();
    await saveTask(env, id, (s) => {
      const notes = JSON.stringify([...s.notes, { by: me, at, text: PRIORITY_NOTE }]);
      return { Pinned: true, ...(notes.length <= MAX_NOTES_JSON ? { Notes: notes } : {}) };
    });
    return json({ task_id: id, created: false });
  }

  // No open task for the job today: write (or reuse) the staff-made one.
  const id = `${ref}|${PRIORITY}`;
  const short = str(card["Job in short"]).trim() || ref;
  const fields = {
    Title: `Today's priority: ${short}`.slice(0, 255), BoardDate: date, Rank: 0, Task: priorityTask(id, ref, card, short, me),
    Pinned: true, ClaimedBy: me, Done: "", SnoozedUntil: "",
  };
  for (let i = 0; i < TRIES; i++) {
    const item = (await itemsWhere(env, "TaskId", id))[0];
    if (!item) {
      const r = await graph(env, "POST", itemsUrl(env), { body: { fields: { TaskId: id, ...fields } } });
      if (r.status === 409) continue;        // someone made it at the same moment (TaskId is unique): update theirs
      if (!r.ok) throw await graphFailed(r, "create");
      return json({ task_id: id, created: true }, 201);
    }
    const headers = item.eTag ? { "If-Match": item.eTag } : {};
    const r = await graph(env, "PATCH", `${itemsUrl(env)}/${encodeURIComponent(item.id)}/fields`, { body: fields, headers });
    if (r.status === 412) continue;
    if (!r.ok) throw await graphFailed(r, "update");
    return json({ task_id: id, created: true }, 201);
  }
  throw new HttpError(409, "Someone else was changing this job's priority at the same moment. Try again.");
}

const rankOf = (f) => (f.Rank == null || Number.isNaN(Number(f.Rank)) ? Infinity : Number(f.Rank));

// The staff-made task's Task JSON, in the shape page_task in shared/board_list.py writes.
function priorityTask(id, ref, card, short, me) {
  const deadline = str(card.Deadline).slice(0, 10);
  const links = [];
  if (httpsUrl(card.folder)) links.push({ href: httpsUrl(card.folder), label: "Job folder", kind: "folder" });
  if (httpsUrl(card.pdf)) links.push({ href: httpsUrl(card.pdf), label: "Job card", kind: "card" });
  const about = [str(card["In plain English"]).trim(), str(card["Next step"]).trim() && `Next step: ${str(card["Next step"]).trim()}`]
    .filter(Boolean);
  return JSON.stringify({
    id, kind: "priority", title: `Work on ${short}`.slice(0, 255), job_ref: ref, score: 0, effort_h: 1,
    due: isDay(deadline) ? deadline : null, value: null, why: `Made today's priority by ${me}.`,
    about_task: about, you_need: [], client: { name: str(card.Client).trim() }, job: short, words: [], steps: [],
    done_looks_like: "", links, email: null, ask: "Surveyor", person: me, detail: "",
    on_board: true,
  });
}

// ---------------------------------------------------------------- POST /api/speech (the Speak button)
async function speech(request, env) {
  if (!speechOn(env)) throw new HttpError(503, "Speaking is not set up yet. Ask Maxwell.");
  if ((request.headers.get("Content-Type") || "").split(";")[0].trim().toLowerCase() !== "audio/wav") throw new HttpError(415, "Send the recording as a WAV sound file.");
  const wav = await readBytes(request, MAX_WAV, "That recording is too long. Press Stop sooner and try again.");
  if (!isSpeechWav(wav)) throw new HttpError(400, "That recording could not be read. Try again.");
  const said = await transcribe(env, wav);
  if (said.error) throw new HttpError(said.status, said.error);
  return json({ text: said.text });
}

// Reads at most MAX_BODY bytes, whatever Content-Length says (or if it is missing), then stops.
async function readBody(request, max = MAX_BODY) {
  const buf = await readBytes(request, max, "That change is too big to save.");
  let body;
  try { body = JSON.parse(utf8(buf)); } catch { throw new HttpError(400, "That change could not be read."); }
  if (!body || typeof body !== "object" || Array.isArray(body)) throw new HttpError(400, "That change could not be read.");
  return body;
}

// The request's bytes, at most `max` of them: refused at once if Content-Length says more, and reading
// stops as soon as it passes `max` (Content-Length can be missing or wrong).
async function readBytes(request, max, tooBigText) {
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
  return buf;
}

const isDay = (s) => {
  if (typeof s !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
  const d = new Date(`${s}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === s;
};
const isTime = (s) => typeof s === "string" && s.length <= 40 && /^\d{4}-\d{2}-\d{2}T/.test(s) && !Number.isNaN(Date.parse(s));

// Checks the request and returns edit(state) -> the List fields to write. `by` and times come from here,
// never from the request. edit runs again on each try, so a note is added to the latest notes.
function planChange(body, env, me) {
  const now = new Date().toISOString();
  const held = (s) => { if ("expect" in body && s.claimed_by && s.claimed_by !== me && s.claimed_by !== body.expect) throw new HttpError(409, `${s.claimed_by} claimed this a moment ago.`); };
  switch (body.action) {
    case "claim": return (s) => { held(s); return { ClaimedBy: me }; };
    case "unclaim": return (s) => { held(s); return { ClaimedBy: "" }; };
    case "pin": return () => ({ Pinned: true });
    case "unpin": return () => ({ Pinned: false });
    case "undone": return () => ({ Done: "" });
    case "note": {
      const text = typeof body.text === "string" ? body.text.trim() : "";
      if (!text) throw new HttpError(400, "A note needs some text.");
      if (text.length > MAX_NOTE) throw new HttpError(400, `A note can be up to ${MAX_NOTE} characters.`);
      return (s) => {
        const notes = JSON.stringify([...s.notes, { by: me, at: now, text }]);
        if (notes.length > MAX_NOTES_JSON) throw new HttpError(400, "This task has too many notes to add another.");
        return { Notes: notes };
      };
    }
    case "done": {
      const what = typeof body.what === "string" ? body.what.trim() : "";
      if (!what) throw new HttpError(400, "Say what happened before marking the task done.");
      if (what.length > MAX_WHAT) throw new HttpError(400, `What happened can be up to ${MAX_WHAT} characters.`);
      return (s) => ({ Done: JSON.stringify({ by: me, at: now, what }), ...(s.claimed_by ? {} : { ClaimedBy: me }) });
    }
    case "snooze": {
      if (!isDay(body.until)) throw new HttpError(400, "Choose a date to snooze the task until.");
      if (body.until < now.slice(0, 10)) throw new HttpError(400, "A task cannot be snoozed until a day that has passed.");
      return () => ({ SnoozedUntil: body.until });
    }
    case "restore": {
      const { fields, expect } = restoreFields(body, env);
      return (s) => {
        if (!expect(s)) throw new HttpError(409, "Someone changed this task since, so it was not undone.");
        return fields;
      };
    }
    default: throw new HttpError(400, "That is not something the board can do.");
  }
}

// Undo: puts back the fields the undone action changed (only those sent: claim, pin, snooze, done), so a
// change someone else made to another field since is kept. Notes are never rewritten. With `expect`
// ({field: value the page last saw}), the undo is refused if any of those fields has changed since.
function restoreFields(body, env) {
  const bad = () => new HttpError(400, "That undo could not be saved.");
  const has = (k) => Object.prototype.hasOwnProperty.call(body, k);
  const names = staffNames(env);
  const out = {};
  if (has("claimed_by")) {
    const v = body.claimed_by;
    if (v !== null && !(typeof v === "string" && names.has(v))) throw bad();
    out.ClaimedBy = v || "";
  }
  if (has("pinned")) {
    if (typeof body.pinned !== "boolean") throw bad();
    out.Pinned = body.pinned;
  }
  if (has("snoozed_until")) {
    const v = body.snoozed_until;
    if (v !== null && !isDay(v)) throw bad();
    out.SnoozedUntil = v || "";
  }
  if (has("done")) {
    const d = body.done;
    if (d === null) out.Done = "";
    else {
      if (!d || typeof d !== "object" || Array.isArray(d) || !names.has(d.by) || !isTime(d.at)
        || typeof d.what !== "string" || d.what.length > MAX_WHAT) throw bad();
      out.Done = JSON.stringify({ by: d.by, at: d.at, what: d.what });
    }
  }
  if (!Object.keys(out).length) throw new HttpError(400, "There was nothing to undo.");
  if (has("expect") && !obj(body.expect)) throw bad();
  const want = obj(body.expect) || {};
  const same = {
    claimed_by: (s, v) => (s.claimed_by || null) === (v || null),
    pinned: (s, v) => s.pinned === v,
    snoozed_until: (s, v) => (s.snoozed_until || null) === (v || null),
    done: (s, v) => (!s.done && !v) || (!!s.done && !!obj(v) && s.done.by === v.by && s.done.at === v.at && s.done.what === v.what),
  };
  const keys = Object.keys(same).filter((k) => Object.prototype.hasOwnProperty.call(want, k));
  return { fields: out, expect: (s) => keys.every((k) => same[k](s, want[k])) };
}

// ---------------------------------------------------------------- /api/agreements (e-signing)
// The staff side of e-signing; desk/sign/README.md is the whole contract. Agreements ("envelopes"), their
// signers and the audit trail are in D1 (DB, desk/sign/schema.sql); each original PDF is in KV (FILES) as
// "pdf:{id}" and is never changed. Signers sign on the sign Worker at SIGN_ORIGIN; this Worker only makes
// their private links. It never reads inside a PDF (the free plan allows 10 ms of CPU a request): the job
// page builds the signed copy in the browser. Who did it always comes from the sign-in.
// Without DB, FILES or LINK_KEY these addresses answer 503 and the rest of the board carries on.
const SIGN_SITE = "https://sign.banks-surveyors.co.uk";   // env.SIGN_ORIGIN overrides it (tests)
const NO_SIGNING = "E-signing is not set up yet. Ask Maxwell.";
const NO_AGREEMENT = "There is no agreement at that address.";
const MAX_PDF = 10 * 1024 * 1024;
const MAX_UPLOAD = 11 * 1024 * 1024;   // the PDF plus the rest of the form
const MAX_SIGNERS = 10;
const LINK_DAYS = 30;                  // links stop working 30 days after sending
const LIST_MAX = 200;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
// Every signers column but `signature`, which only GET /api/agreements/{id} sends (it can be 200 KB each).
const SIGNER_COLS = "envelope_id, position, name, email, role, status, viewed_at, signed_at, typed_name, ip, user_agent, country, decline_reason, "
  + "emailed_at, email_error";

const mediaType = (request) => (request.headers.get("Content-Type") || "").split(";")[0].trim().toLowerCase();
const staffIp = (request) => request.headers.get("CF-Connecting-IP") || null;
const addEvent = (env, id, at, who, what, ip) => env.DB.prepare(
  "INSERT INTO events (envelope_id, at, who, what, ip) VALUES (?, ?, ?, ?, ?)").bind(id, at, who, what, ip);

async function agreements(request, env, me, url, myEmail) {
  if (!env.DB || !env.FILES || !env.LINK_KEY || String(env.LINK_KEY).length < 32) {
    console.error("desk worker: e-signing not set up: needs DB, FILES and LINK_KEY (at least 32 characters)");
    throw new HttpError(503, NO_SIGNING);
  }
  const rest = url.pathname.slice("/api/agreements".length);   // "", "/{id}", "/{id}/void", ...
  if (!rest) {
    if (request.method === "GET") return listAgreements(env, me, url);
    if (request.method === "POST") return createAgreement(request, env, me, myEmail);
    throw new HttpError(405, "Use GET to read agreements, or POST to send one.");
  }
  const m = /^\/([^/]+)(?:\/(document\.pdf|void|downloaded|save)|\/(email)\/([1-9]\d?))?$/.exec(rest);
  if (!m || !UUID.test(m[1])) throw new HttpError(404, NO_AGREEMENT);
  const id = m[1], what = m[2] || m[3];
  const about = await env.DB.prepare("SELECT job_ref FROM envelopes WHERE id = ?").bind(id).first();
  if (about && named(await hiddenJobs(env, me), about.job_ref)) throw new HttpError(404, NO_AGREEMENT);
  if (!what || what === "document.pdf") {
    if (request.method !== "GET") throw new HttpError(405, "Use GET to read an agreement.");
    return what ? agreementPdf(env, id) : readAgreement(env, id);
  }
  if (request.method !== "POST") throw new HttpError(405, "Use POST to change an agreement.");
  if (what === "email") return emailAgain(request, env, id, Number(m[4]));
  if (what === "save") return saveSigned(request, env, me, myEmail, id);
  return what === "void" ? voidAgreement(request, env, me, id) : downloadedAgreement(request, env, me, id);
}

// A signer's private link: {SIGN_ORIGIN}/s/{id}/{position}/{mac}, mac = base64url(HMAC-SHA256(LINK_KEY,
// "{id}/{position}")) cut to 32 characters. Nothing about it is stored; the sign Worker checks it the same way.
// Client forms use the same key on "form/{id}" (see clientForm).
let linkHmac = { raw: null, key: null };
async function linkMac(env, message) {
  if (linkHmac.raw !== env.LINK_KEY) {
    linkHmac = { raw: env.LINK_KEY, key: await crypto.subtle.importKey("raw", enc(env.LINK_KEY),
      { name: "HMAC", hash: "SHA-256" }, false, ["sign"]) };
  }
  return toB64url(await crypto.subtle.sign("HMAC", linkHmac.key, enc(message))).slice(0, 32);
}
async function signerLink(env, id, position) {
  const mac = await linkMac(env, `${id}/${position}`);
  return `${String(env.SIGN_ORIGIN || SIGN_SITE).replace(/\/+$/, "")}/s/${id}/${position}/${mac}`;
}

// envelopes rows + their signers rows -> the Envelope shape: each envelope with `expired`, the job-folder fields
// (saved_at, saved_url, save_error, save_tried_at; null until a save is tried) and its signers in
// order, each signer with `turn` (the first one still waiting, while the agreement is out and in date) and
// `link` (while they are waiting and the agreement is out and in date; otherwise null).
async function envelopes(env, rows, signerRows) {
  const by = new Map(rows.map((r) => [r.id, []]));
  for (const s of signerRows) by.get(s.envelope_id)?.push(s);
  const now = Date.now();
  return Promise.all(rows.map(async (e) => {
    const expired = !(Date.parse(e.expires_at) >= now);
    const open = e.status === "out" && !expired;
    const list = by.get(e.id).sort((a, b) => a.position - b.position);
    const next = open ? list.find((s) => s.status === "waiting") : null;
    const signers = await Promise.all(list.map(async (s) => ({ ...s, turn: s === next,
      link: open && s.status === "waiting" ? await signerLink(env, e.id, s.position) : null })));
    return { ...e, saved_at: e.saved_at ?? null, saved_url: e.saved_url ?? null, save_error: e.save_error ?? null,
      save_tried_at: e.save_tried_at ?? null, expired, signers };
  }));
}

// One agreement in the Envelope shape (with `signature` when `full`), or 404.
async function oneAgreement(env, id, full = false) {
  const row = await env.DB.prepare("SELECT * FROM envelopes WHERE id = ?").bind(id).first();
  if (!row) throw new HttpError(404, NO_AGREEMENT);
  const { results } = await env.DB.prepare(`SELECT ${full ? "*" : SIGNER_COLS} FROM signers WHERE envelope_id = ? ORDER BY position`).bind(id).all();
  return (await envelopes(env, [row], results))[0];
}

// GET /api/agreements?job={ref}: that job's, newest first. Without ?job: every one out or declined (the ones
// staff still need to act on), newest first, at most 200. Two queries, whatever the number of agreements.
async function listAgreements(env, me, url) {
  let where = "status IN ('out', 'declined')", args = [];
  if (url.searchParams.has("job")) {
    const job = url.searchParams.get("job").trim();
    if (!job || job.length > 40) throw new HttpError(400, "That job reference is not valid.");
    where = "job_ref = ?"; args = [job];
  } else if (url.searchParams.has("status")) {
    // Banks-E-Sign, the board's e-signing page: every agreement, whatever its state
    if (url.searchParams.get("status") !== "all") throw new HttpError(400, "That list is not one the board knows.");
    where = "1 = 1";
  }
  const pick = `FROM envelopes WHERE ${where} ORDER BY created_at DESC, rowid DESC LIMIT ${LIST_MAX}`;
  const [rows, signers] = await Promise.all([
    env.DB.prepare(`SELECT * ${pick}`).bind(...args).all(),
    env.DB.prepare(`SELECT ${SIGNER_COLS} FROM signers WHERE envelope_id IN (SELECT id ${pick}) ORDER BY envelope_id, position`).bind(...args).all(),
  ]);
  const hidden = await hiddenJobs(env, me);
  return json({ agreements: await envelopes(env, rows.results.filter((e) => !named(hidden, e.job_ref)), signers.results) });
}

// GET /api/agreements/{id}: the agreement with each signature, and its audit trail in order.
async function readAgreement(env, id) {
  const agreement = await oneAgreement(env, id, true);
  const { results } = await env.DB.prepare("SELECT at, who, what, ip FROM events WHERE envelope_id = ? ORDER BY id").bind(id).all();
  return json({ agreement, events: results });
}

// GET /api/agreements/{id}/document.pdf: the original PDF, exactly as uploaded, as a download.
async function agreementPdf(env, id) {
  const row = await env.DB.prepare("SELECT file_name FROM envelopes WHERE id = ?").bind(id).first();
  if (!row) throw new HttpError(404, NO_AGREEMENT);
  const pdf = await env.FILES.get(`pdf:${id}`, "arrayBuffer");
  if (!pdf) {
    console.error(`desk worker: agreement ${id} has no PDF in FILES`);
    throw new HttpError(503, "The agreement's PDF could not be found just now. Try again in a minute, or ask Maxwell.");
  }
  // A plain ASCII name only, so nothing in the uploaded name can break the header.
  const base = String(row.file_name || "").replace(/\.pdf$/i, "").replace(/[^A-Za-z0-9 ._-]+/g, "_")
    .replace(/^[ ._]+|[ ._]+$/g, "").slice(0, 100) || "agreement";
  return new Response(pdf, { headers: { "Content-Type": "application/pdf",
    "Content-Disposition": `attachment; filename="${base}.pdf"`, "Cache-Control": "private, no-store" } });
}

// POST /api/agreements: a multipart form with job, title, file (the PDF), signers (JSON
// [{name, email?, role?}] in signing order) and notify (email, the default, or none). The PDF goes into KV
// first, then the agreement, its signers and the "created" event go into D1 in one batch, so an agreement never
// points at a missing PDF. With notify email every signer needs an email, and signer 1 is emailed straight away
// from the sender's own Outlook; a failed email never stops the agreement (the signer's email_error says why).
async function createAgreement(request, env, me, myEmail) {
  if (mediaType(request) !== "multipart/form-data") throw new HttpError(415, "Send the agreement as a form with the PDF in it.");
  const bytes = await readBytes(request, MAX_UPLOAD, "That PDF is too big. An agreement can be up to 10 MB.");
  let form;
  try { form = await new Response(bytes, { headers: { "Content-Type": request.headers.get("Content-Type") } }).formData(); }
  catch { throw new HttpError(400, "That form could not be read."); }
  const text = (k) => { const v = form.get(k); return typeof v === "string" ? v.trim() : ""; };
  const job = text("job"), title = text("title");
  if (!job || job.length > 40) throw new HttpError(400, "Say which job the agreement is for.");
  if (!title || title.length > 150) throw new HttpError(400, "Give the agreement a title, up to 150 characters.");
  const notify = text("notify").toLowerCase() || "email";
  if (!["email", "none"].includes(notify)) throw new HttpError(400, "Say whether to email the signers.");
  if (named(await hiddenJobs(env, me), job)) throw new HttpError(404, NO_JOB);
  const signers = readSigners(form.get("signers"), notify === "email");
  const file = form.get("file");
  if (!file || typeof file === "string" || typeof file.arrayBuffer !== "function") throw new HttpError(400, "Attach the agreement as a PDF.");
  if (file.size > MAX_PDF) throw new HttpError(413, "That PDF is too big. An agreement can be up to 10 MB.");
  const pdf = new Uint8Array(await file.arrayBuffer());
  if (pdf.length < 5 || utf8(pdf.subarray(0, 5)) !== "%PDF-") throw new HttpError(400, "That file is not a PDF. Save it as a PDF and try again.");
  const fileName = String(file.name || "").replace(/[\x00-\x1f\x7f]/g, "").split(/[\\/]/).pop().trim().slice(0, 200) || "agreement.pdf";

  const id = crypto.randomUUID();
  const sha256 = [...new Uint8Array(await crypto.subtle.digest("SHA-256", pdf))].map((b) => b.toString(16).padStart(2, "0")).join("");
  const now = new Date(), at = now.toISOString();
  const expires = new Date(now.getTime() + LINK_DAYS * 864e5).toISOString();
  await env.FILES.put(`pdf:${id}`, pdf);
  try {
    await env.DB.batch([
      env.DB.prepare("INSERT INTO envelopes (id, job_ref, title, file_name, file_sha256, file_size, status, created_by, created_at, expires_at, "
        + "notify, sender_email) VALUES (?, ?, ?, ?, ?, ?, 'out', ?, ?, ?, ?, ?)")
        .bind(id, job, title, fileName, sha256, pdf.length, me, at, expires, notify, String(myEmail || "").trim().toLowerCase() || null),
      ...signers.map((s) => env.DB.prepare("INSERT INTO signers (envelope_id, position, name, email, role, status) VALUES (?, ?, ?, ?, ?, 'waiting')")
        .bind(id, s.position, s.name, s.email, s.role)),
      addEvent(env, id, at, me, "created", staffIp(request)),
    ]);
  } catch (err) {
    await env.FILES.delete(`pdf:${id}`).catch(() => {});   // nothing points at it: do not keep it
    throw err;
  }
  if (notify === "email") {
    try { await emailSigner(env, id, 1); }
    catch (err) { console.error(`desk worker: emailing signer 1 of ${id} failed:`, err?.message || err); }
  }
  return json({ agreement: await oneAgreement(env, id) }, 201);
}

// The signers field -> [{position, name, email, role}] in signing order, or a 400 that says which one is wrong.
function readSigners(raw, needEmail = false) {
  const bad = (t) => new HttpError(400, t);
  let list;
  try { list = JSON.parse(typeof raw === "string" ? raw : ""); } catch { throw bad("The signers could not be read."); }
  if (!Array.isArray(list) || !list.length) throw bad("Add at least one signer.");
  if (list.length > MAX_SIGNERS) throw bad(`An agreement can have up to ${MAX_SIGNERS} signers.`);
  return list.map((s, i) => {
    const n = i + 1;
    if (!obj(s)) throw bad(`Signer ${n} could not be read.`);
    const field = (v) => (v == null ? "" : typeof v === "string" ? v.trim() : null);   // null: not text
    const name = field(s.name), email = field(s.email), role = field(s.role);
    if (!name || name.length > 120) throw bad(`Give signer ${n} a name, up to 120 characters.`);
    if (email === null || email.length > 200 || (email && !EMAIL.test(email))) throw bad(`Signer ${n}'s email does not look right.`);
    if (needEmail && !email) throw bad(`Signer ${n} needs an email address, or untick Email signers.`);
    if (role === null || role.length > 60) throw bad(`Signer ${n}'s role can be up to 60 characters.`);
    return { position: n, name, email: email || null, role: role || null };
  });
}

// POST /api/agreements/{id}/void {reason}: withdraw an agreement that is out or declined. The update only
// counts if it is still out or declined at that moment (a signer may have just finished), and the "voided"
// event is added in the same batch only when the update happened.
async function voidAgreement(request, env, me, id) {
  if (mediaType(request) !== "application/json") throw new HttpError(415, "Send the change as JSON.");
  const body = await readBody(request);
  const reason = typeof body.reason === "string" ? body.reason.trim() : "";
  if (!reason) throw new HttpError(400, "Say why the agreement is being withdrawn.");
  if (reason.length > 500) throw new HttpError(400, "Keep the reason under 500 characters.");
  const row = await env.DB.prepare("SELECT status FROM envelopes WHERE id = ?").bind(id).first();
  if (!row) throw new HttpError(404, NO_AGREEMENT);
  const CHANGED = "This agreement changed just now. Reload and try again.";
  if (!["out", "declined"].includes(row.status)) {
    throw new HttpError(409, row.status === "completed" ? "This agreement has been signed by everyone, so it cannot be withdrawn."
      : row.status === "voided" ? "This agreement has already been withdrawn." : CHANGED);
  }
  const at = new Date().toISOString();
  const [done] = await env.DB.batch([
    env.DB.prepare("UPDATE envelopes SET status = 'voided', voided_by = ?, voided_at = ?, void_reason = ? WHERE id = ? AND status IN ('out', 'declined')")
      .bind(me, at, reason, id),
    env.DB.prepare("INSERT INTO events (envelope_id, at, who, what, ip) SELECT ?, ?, ?, 'voided', ? "
      + "WHERE EXISTS (SELECT 1 FROM envelopes WHERE id = ? AND status = 'voided' AND voided_at = ? AND voided_by = ?)")
      .bind(id, at, me, staffIp(request), id, at, me),
  ]);
  if (!done?.meta?.changes) throw new HttpError(409, CHANGED);
  return json({ agreement: await oneAgreement(env, id) });
}

// POST /api/agreements/{id}/downloaded {}: staff saved the signed PDF; noted in the audit trail.
async function downloadedAgreement(request, env, me, id) {
  if (mediaType(request) !== "application/json") throw new HttpError(415, "Send the change as JSON.");
  await readBody(request);
  const row = await env.DB.prepare("SELECT status FROM envelopes WHERE id = ?").bind(id).first();
  if (!row) throw new HttpError(404, NO_AGREEMENT);
  if (row.status !== "completed") throw new HttpError(409, "Only an agreement signed by everyone can be saved as signed.");
  await addEvent(env, id, new Date().toISOString(), me, "downloaded", staffIp(request)).run();
  return json({ ok: true });
}

// POST /api/agreements/{id}/email/{position} {}: (re)send that signer's email, from the sender's Outlook, only
// while it is their turn. -> {agreement}; how it went is on the signer's row (emailed_at, email_error).
async function emailAgain(request, env, id, position) {
  if (mediaType(request) !== "application/json") throw new HttpError(415, "Send the change as JSON.");
  await readBody(request);
  const agreement = await oneAgreement(env, id);
  const s = agreement.signers.find((x) => x.position === position);
  if (!s) throw new HttpError(404, "That agreement has no signer there.");
  if (!s.turn) throw new HttpError(409, `It is not ${s.name}'s turn to sign, so they were not emailed.`);
  if (agreement.notify !== "email") throw new HttpError(409, "This agreement was sent without emails. Copy the link instead.");
  await emailSigner(env, id, position);
  return json({ agreement: await oneAgreement(env, id) });
}

// ---------------------------------------------------------------- emailing signers (desk/sign/README.md)
// Each signer is emailed when it is their turn, from the Outlook of the staff member who sent the agreement,
// with that person's own delegated Mail.Send (never an application permission, never another mailbox). Their
// refresh token is kept in D1 mail_tokens, AES-GCM encrypted under MAIL_KEY: "{base64url iv}.{base64url ct}".
// Tokens are never logged and never sent to the page.
const MAX_ATTACH = 2 * 1024 * 1024;    // bigger PDFs go by link only (Graph's 4 MB message limit, the free plan's CPU)
const NO_MAIL = "Email is not set up yet. Ask Maxwell.";
const mailReady = (env) => !!env.DB && String(env.MAIL_KEY || "").length >= 32;
const grantsMail = (scope) => String(scope || "").split(/\s+/).some((s) => /(^|\/)Mail\.Send$/i.test(s));
const grantsFiles = (scope) => String(scope || "").split(/\s+/).some((s) => /(^|\/)Files\.ReadWrite\.All$/i.test(s));

let aes = { raw: null, key: null };
async function mailKey(env) {
  if (aes.raw !== env.MAIL_KEY) {
    const hash = await crypto.subtle.digest("SHA-256", enc(env.MAIL_KEY));
    aes = { raw: env.MAIL_KEY, key: await crypto.subtle.importKey("raw", hash, { name: "AES-GCM" }, false, ["encrypt", "decrypt"]) };
  }
  return aes.key;
}
async function sealToken(env, value) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  return `${toB64url(iv)}.${toB64url(await crypto.subtle.encrypt({ name: "AES-GCM", iv }, await mailKey(env), enc(value)))}`;
}
async function openToken(env, sealed) {
  const [iv, ct] = String(sealed).split(".");
  return utf8(await crypto.subtle.decrypt({ name: "AES-GCM", iv: fromB64url(iv) }, await mailKey(env), fromB64url(ct)));
}
async function saveMailToken(env, email, name, refreshToken) {
  await env.DB.prepare("INSERT INTO mail_tokens (email, name, refresh_token, updated_at) VALUES (?, ?, ?, ?) "
    + "ON CONFLICT (email) DO UPDATE SET name = excluded.name, refresh_token = excluded.refresh_token, updated_at = excluded.updated_at")
    .bind(email, name, await sealToken(env, refreshToken), new Date().toISOString()).run();
}

// GET /api/mail: has the signed-in person connected their Outlook, and where to go to connect it.
async function mailStatus(env, email, url) {
  const asked = url.searchParams.get("next");
  const next = asked ? safeNext(asked) : "/#sign";
  const connected = mailReady(env)
    && !!(await env.DB.prepare("SELECT 1 AS yes FROM mail_tokens WHERE email = ?").bind(String(email).toLowerCase()).first());
  return json({ connected, connect_url: `/auth/login?mail=1&next=${encodeURIComponent(next)}` });
}

// A Microsoft access token for `email`'s own account, with one delegated `scope` (MAIL_REFRESH or FILES_REFRESH):
// swaps their stored refresh token (keeping the new one Microsoft returns, whichever scope asked). -> {token}, or
// {error}: "connect" when the person must connect Outlook (again), "failed" when Microsoft said no for another
// reason (the caller says what could not be done), else a short reason. With `forget` (mail), a
// refused refresh token (invalid_grant) is deleted, as before; without it (files), a refusal, such as consent for
// Files.ReadWrite.All not given yet, keeps the row, because mail may still work with it. Never logs a token.
async function userToken(env, email, scope, { forget = false } = {}) {
  email = String(email || "").trim().toLowerCase();
  if (!email) return { error: "connect" };
  const row = await env.DB.prepare("SELECT refresh_token FROM mail_tokens WHERE email = ?").bind(email).first();
  if (!row) return { error: "connect" };
  const drop = () => env.DB.prepare("DELETE FROM mail_tokens WHERE email = ?").bind(email).run();
  let refresh;
  try { refresh = await openToken(env, row.refresh_token); }
  catch {
    console.error(`desk worker: an Outlook connection could not be read (MAIL_KEY changed?), account ${await fingerprint(email)}`);
    if (forget) await drop();
    return { error: "connect" };
  }

  let r, body;
  try {
    r = await fetch(`${MS}/${encodeURIComponent(env.TENANT_ID)}/oauth2/v2.0/token`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ client_id: env.CLIENT_ID, client_secret: env.CLIENT_SECRET, grant_type: "refresh_token",
        refresh_token: refresh, scope }),
    });
    body = await r.json().catch(() => null);
  } catch (err) {
    console.error("desk worker: Outlook token request failed:", err?.message || err);
    return { error: "Microsoft could not be reached. Try again in a minute." };
  }
  if (forget && body?.error === "invalid_grant") {        // revoked, expired or consent withdrawn: connect again
    console.error(`desk worker: Outlook connection refused (invalid_grant), removed: account ${await fingerprint(email)}`);
    await drop();
    return { error: "connect" };
  }
  if (!forget && refused(body)) {                        // no consent for this scope yet, or revoked: connect again
    console.error(`desk worker: Microsoft refused the ${scope.split("/").pop()} token (${body.error}): account ${await fingerprint(email)}`);
    return { error: "connect" };
  }
  if (!r.ok || !body?.access_token) {
    console.error(`desk worker: Outlook token request failed: ${r.status} ${body?.error || ""}`);
    return { error: "failed" };
  }
  if (typeof body.refresh_token === "string" && body.refresh_token && body.refresh_token !== refresh) {
    try {
      await env.DB.prepare("UPDATE mail_tokens SET refresh_token = ?, updated_at = ? WHERE email = ?")
        .bind(await sealToken(env, body.refresh_token), new Date().toISOString(), email).run();
    } catch (err) { console.error("desk worker: could not keep the new Outlook token:", err?.message || err); }
  }
  return { token: body.access_token };
}
// Microsoft's answers that mean the person has to connect (again): revoked or expired (invalid_grant), or consent
// missing for the scope asked (consent_required, interaction_required, AADSTS65001).
const refused = (body) => ["invalid_grant", "consent_required", "interaction_required"].includes(body?.error)
  || /AADSTS65001\b/.test(String(body?.error_description || "")) || (Array.isArray(body?.error_codes) && body.error_codes.includes(65001));

// Sends one email from senderEmail's own mailbox: a Mail.Send token (userToken), then Graph /me/sendMail. Graph takes
// one body, so `text` (the same words) is not sent. -> {ok: true}, or {error}: "connect" when the person must connect
// Outlook (again), else a short reason.
async function sendMail(env, senderEmail, { to, toName, subject, html, attachment }) {
  if (!mailReady(env)) return { error: NO_MAIL };
  const t = await userToken(env, senderEmail, MAIL_REFRESH, { forget: true });
  if (t.error) return { error: t.error === "failed" ? "Microsoft would not let the email be sent just now. Try again in a minute." : t.error };

  const message = { subject, body: { contentType: "HTML", content: html },
    toRecipients: [{ emailAddress: { address: to, name: toName } }] };
  if (attachment) {
    message.attachments = [{ "@odata.type": "#microsoft.graph.fileAttachment", name: attachment.name,
      contentType: "application/pdf", contentBytes: attachment.contentBytes }];
  }
  let s;
  try {
    s = await fetch(`${G}/me/sendMail`, {
      method: "POST",
      headers: { Authorization: `Bearer ${t.token}`, "Content-Type": "application/json" },
      body: JSON.stringify({ message, saveToSentItems: true }),
    });
  } catch (err) {
    console.error("desk worker: sendMail failed:", err?.message || err);
    return { error: "Outlook could not be reached. Try again in a minute." };
  }
  if (s.status === 202) return { ok: true };
  const said = await s.json().catch(() => null);
  console.error(`desk worker: sendMail failed: ${s.status} ${said?.error?.code || ""}`);
  return { error: s.status === 400 ? "Outlook would not accept the email. Check the signer's email address."
    : s.status === 401 || s.status === 403 ? "Outlook would not let the email be sent from your mailbox."
    : s.status === 413 ? "The email was too big for Outlook."
    : s.status === 429 || s.status >= 500 ? "Outlook is busy. Try again in a minute."
    : "Outlook could not send the email." };
}

// The signing email, as plain text and as HTML with the same words (every value escaped in the HTML).
const UK_DATE = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "Europe/London" });
const andList = (names) => (names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`);
function signingEmail({ name, title, link, expires, sender, signedBefore, attached }) {
  const first = String(name).trim().split(/\s+/)[0];
  const date = UK_DATE.format(new Date(expires));
  const words = (v, linked) => [
    `Hi ${v(first)},`,
    (attached ? `Please find attached ${v(title)} from Banks Chartered Surveyors for your signature.`
      : `Please find ${v(title)} from Banks Chartered Surveyors ready for your signature.`)
      + (signedBefore.length ? ` ${v(andList(signedBefore))} ${signedBefore.length === 1 ? "has" : "have"} signed; it is now your turn.` : ""),
    `You can read and sign it online here: ${linked}`,
    "It only takes a couple of minutes: read the document, tick to confirm, type your name and, if you like, "
      + `draw your signature. The link is personal to you, so please do not forward it. It works until ${v(date)}.`,
    "If anything needs changing, or you have any questions, just reply to this email.",
    "Kind regards,",
    [v(sender), "Banks Chartered Surveyors"],
  ];
  const text = words(String, link).map((p) => (Array.isArray(p) ? p.join("\n") : p)).join("\n\n");
  const html = words(esc, `<a href="${esc(link)}">${esc(link)}</a>`)
    .map((p) => `<p>${Array.isArray(p) ? p.join("<br>") : p}</p>`).join("\n");
  return { subject: `Please sign: ${title}`, text, html };
}

// base64 of up to 2 MB within the free plan's CPU: String.fromCharCode on 32 KB slices, then one btoa.
function base64(bytes) {
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  return btoa(bin);
}

// Emails signer `position` of agreement `id`, only when the agreement was sent with notify email, is out and in
// date, and it is that signer's turn (waiting, everyone before them signed). Records the try on the signer
// (emailed_at, or email_error) and in the audit trail (emailed / email_failed, who = the signer).
// -> {ok: true}, {error}, or {skipped: true} when it is not theirs to get.
async function emailSigner(env, id, position) {
  const e = await env.DB.prepare("SELECT * FROM envelopes WHERE id = ?").bind(id).first();
  if (!e) return { skipped: true };
  const { results: list } = await env.DB.prepare("SELECT position, name, email, status FROM signers WHERE envelope_id = ? ORDER BY position")
    .bind(id).all();
  const s = list.find((x) => x.position === position);
  if (e.notify !== "email" || e.status !== "out" || !(Date.parse(e.expires_at) > Date.now()) || !s || s.status !== "waiting"
    || list.some((x) => x.position < position && x.status !== "signed")) return { skipped: true };

  let result;
  try {
    if (!s.email) result = { error: "This signer has no email address." };
    else {
      let attachment = null;
      if (Number(e.file_size) <= MAX_ATTACH) {
        const pdf = await env.FILES.get(`pdf:${id}`, "arrayBuffer");
        if (pdf && pdf.byteLength <= MAX_ATTACH) {
          const name = String(e.file_name || "agreement.pdf");
          attachment = { name: /\.pdf$/i.test(name) ? name : `${name}.pdf`, contentBytes: base64(new Uint8Array(pdf)) };
        }
      }
      const mail = signingEmail({ name: s.name, title: e.title, link: await signerLink(env, id, position), expires: e.expires_at,
        sender: e.created_by, signedBefore: list.filter((x) => x.position < position).map((x) => x.name), attached: !!attachment });
      result = await sendMail(env, e.sender_email, { to: s.email, toName: s.name, ...mail, attachment });
    }
  } catch (err) {
    console.error(`desk worker: emailing signer ${position} of ${id} failed:`, err?.message || err);
    result = { error: "The email could not be sent. Try again in a minute." };
  }
  const at = new Date().toISOString();
  await env.DB.batch([
    result.ok
      ? env.DB.prepare("UPDATE signers SET emailed_at = ?, email_error = NULL WHERE envelope_id = ? AND position = ?").bind(at, id, position)
      : env.DB.prepare("UPDATE signers SET email_error = ? WHERE envelope_id = ? AND position = ?").bind(result.error, id, position),
    addEvent(env, id, at, s.name, result.ok ? "emailed" : "email_failed", null),
  ]);
  return result;
}

// ---------------------------------------------------------------- saving the signed PDF (desk/sign/README.md)
// POST /api/agreements/{id}/save, body application/pdf: the signed PDF a staff browser built (the free plan's CPU
// cannot build it here). Saved into the job's SharePoint folder with a delegated Files.ReadWrite.All token of the
// signed-in person, or else of the sender, so it only reaches folders that person can open. The job folder is the
// child of the job card's client `folder` whose name is the job ref, or starts with it and then a non-digit. The
// body is passed to Graph as it came (one buffer, never copied or converted). -> {agreement} either way: how it went
// is on saved_at / saved_url / save_error / save_tried_at and in the audit trail (saved / save_failed).
const MAX_SIGNED = 12 * 1024 * 1024;
const SIMPLE_UPLOAD = 4 * 1024 * 1024;  // Graph's limit for one PUT .../content; bigger goes by an upload session
const NO_FILES = "Saving to SharePoint is not set up yet. Ask Maxwell.";
const JOB_REF = /^C\d{1,5}-\d{1,4}$/;
const CLIENT_REF = /^C\d{1,5}$/;   // a client-level agreement (terms of business): saved in the client's own folder
class SaveError extends Error {}

async function saveSigned(request, env, me, myEmail, id) {
  if (mediaType(request) !== "application/pdf") throw new HttpError(415, "Send the signed agreement as a PDF.");
  const e = await env.DB.prepare("SELECT id, job_ref, title, status, completed_at, sender_email, saved_at FROM envelopes WHERE id = ?").bind(id).first();
  if (!e) throw new HttpError(404, NO_AGREEMENT);
  if (e.status !== "completed") throw new HttpError(409, "Only an agreement signed by everyone can be saved to the job folder.");
  const ref = String(e.job_ref || "").trim();
  if (!ref) throw new HttpError(400, "This agreement has no job or client reference, so it has no folder.");
  const pdf = await readBytes(request, MAX_SIGNED, "That PDF is too big to save. It can be up to 12 MB.");
  if (e.saved_at) return json({ agreement: await oneAgreement(env, id) });   // already in the job folder: no second copy
  if (pdf.length < 5 || utf8(pdf.subarray(0, 5)) !== "%PDF-") throw new HttpError(400, "That file is not a PDF.");

  let saved = null, error;
  try { saved = await saveToJobFolder(env, ref, fileNameFor(e), pdf, [myEmail, e.sender_email]); }
  catch (err) {
    if (err instanceof SaveError || err instanceof HttpError) error = err.message;
    else {
      console.error(`desk worker: saving the signed PDF of ${id} failed:`, err?.message || err);
      error = "The PDF could not be saved just now. Try again later.";
    }
  }
  const at = new Date().toISOString();
  await env.DB.batch([
    saved
      ? env.DB.prepare("UPDATE envelopes SET saved_at = ?, saved_url = ?, save_error = NULL, save_tried_at = ? WHERE id = ?").bind(at, saved, at, id)
      : env.DB.prepare("UPDATE envelopes SET save_error = ?, save_tried_at = ? WHERE id = ?").bind(error, at, id),
    addEvent(env, id, at, me, saved ? "saved" : "save_failed", staffIp(request)),
  ]);
  return json({ agreement: await oneAgreement(env, id) });
}

// "{completed date} {title} - signed.pdf": the date in UK time, characters SharePoint refuses ("*:<>?/\|#%) and
// control characters removed, at most 150 characters (the title is cut, the ending kept).
const LONDON_DAY = new Intl.DateTimeFormat("en-CA", { year: "numeric", month: "2-digit", day: "2-digit", timeZone: "Europe/London" });
function fileNameFor(e) {
  const when = Date.parse(e.completed_at);
  const clean = (v) => String(v).replace(/["*:<>?/\\|#%\x00-\x1f\x7f]/g, "").replace(/\s+/g, " ").trim();
  const date = LONDON_DAY.format(Number.isNaN(when) ? new Date() : new Date(when));
  const end = " - signed.pdf";
  const title = clean(e.title).slice(0, 150 - end.length - date.length - 1).trim() || "Agreement";
  return `${date} ${title}${end}`;
}

// Tries each person in turn (the signed-in one, then the sender): a Files.ReadWrite.All token, then the save. Moves
// on to the next person when there is no token, or when the client folder cannot be opened with theirs.
// -> the saved file's webUrl; throws SaveError with the reason for the page.
async function saveToJobFolder(env, rawRef, name, pdf, people) {
  if (!mailReady(env)) throw new SaveError(NO_FILES);
  const ref = String(rawRef).replace(/\s+/g, "").toUpperCase();
  const clientLevel = CLIENT_REF.test(ref);
  const it = JOB_REF.test(ref) ? (await itemsWhere(env, "TaskId", `_job|${ref}`))[0] : null;
  const raw = obj(parseJson(it?.fields?.Task, null))?.folder;   // a SharePoint URL, possibly with spaces in it
  const folder = typeof raw === "string" && /^https:\/\/[^\x00-\x20\x7f][^\x00-\x1f\x7f]*$/i.test(raw.trim()) ? raw.trim() : "";
  const noFolder = new SaveError(clientLevel ? `No client folder for ${ref} was found.` : `No job folder for ${ref} was found.`);
  // the Clients folder: CLIENTS_FOLDER, else the card's folder's parent. The master's folder link can be out of date
  // (a client folder renamed "C17 - ..."), so the client folder is also found by its ref among Clients' folders.
  const clients = String(env.CLIENTS_FOLDER || "").trim() || (folder ? folder.replace(/\/[^/]+\/?$/, "") : "");
  const clientRef = ref.replace(/-\d+$/, "");
  if (!folder && !clients) { console.error(`desk worker: the job card for ${ref} has no client folder`); throw noFolder; }
  const tried = new Set();
  let last = new SaveError("connect");
  for (const who of people) {
    const email = String(who || "").trim().toLowerCase();
    if (!email || tried.has(email)) continue;
    tried.add(email);
    const t = await userToken(env, email, FILES_REFRESH);
    if (t.error) {
      if (t.error !== "connect" && last.message === "connect") {
        last = new SaveError(t.error === "failed" ? "Microsoft would not let the PDF be saved just now. Try again later." : t.error);
      }
      continue;
    }
    let client = folder ? await openFolder(t.token, folder) : { status: 404 };
    if (client.status === 404 && clients) {     // by the client ref, inside Clients
      const root = await openFolder(t.token, clients);
      if (!root.status) {
        const id = await jobFolder(t.token, root.drive, root.id, clientRef);
        client = id ? { drive: root.drive, id } : { status: 404 };
      } else client = root;
    }
    if (client.status) {
      console.error(`desk worker: the client folder for ${ref} could not be opened: ${client.status}`);
      last = client.status === 404 ? noFolder : spRefused(client.status);
      if ([401, 403, 404].includes(client.status)) continue;   // not theirs to open: try the next person
      throw last;
    }
    const { drive } = client;
    if (clientLevel) return upload(t.token, drive, client.id, name, pdf);   // terms of business: the client folder itself
    const job = await jobFolder(t.token, drive, client.id, ref);
    if (!job) {
      console.error(`desk worker: no folder starting ${ref} in the client folder`);
      throw new SaveError(`The client folder has no ${ref} folder yet. Make one starting "${ref} - ", then press Save now.`);
    }
    return upload(t.token, drive, job, name, pdf);
  }
  throw last;
}

// ---------------- agreement templates (desk/sign/README.md, "Templates") ----------------
// The templates' wording (the firm's own and licensed model agreements) is kept out of this public repo: it lives in
// KV under tpl:index (the list: id, kind, title, level, new, fields) and tpl:{id} (the whole template), uploaded by
// sign/upload-templates.mjs from the private "BanksSign templates" folder. Staff only (behind the sign-in above).
const TEMPLATE_ID = /^[a-z0-9-]{1,60}$/;
async function readTemplate(env, id) {
  if (!env.FILES) throw new HttpError(503, "Templates are not set up yet.");
  if (!id) {
    const index = await env.FILES.get("tpl:index", "json");
    return json({ templates: Array.isArray(index?.templates) ? index.templates : [], staff: index?.staff || {} });
  }
  if (!TEMPLATE_ID.test(id)) throw new HttpError(404, "There is no template by that name.");
  const t = await env.FILES.get(`tpl:${id}`, "json");
  if (!t) throw new HttpError(404, "There is no template by that name.");
  return json({ template: t });
}

// A SharePoint folder URL -> {drive, id}, or {status} when Graph refused. The master holds plain library paths
// (https://x.sharepoint.com/sites/Y/Shared%20Documents/.../Clients/Z), which /shares will not open (403), so these go
// site -> its libraries -> the path inside the library. Anything else (a sharing link) still goes through /shares.
async function openFolder(token, url) {
  let u;
  try { u = new URL(url); } catch { return { status: 404 }; }
  let parts;
  try { parts = u.pathname.split("/").filter(Boolean).map(decodeURIComponent); } catch { return { status: 404 }; }
  if (parts.length >= 3 && /^(sites|teams)$/i.test(parts[0])) {
    const site = await userGraph(token, "GET", `${G}/sites/${u.hostname}:/${parts.slice(0, 2).map(encodeURIComponent).join("/")}?$select=id`);
    if (!site.ok) { await site.body?.cancel().catch(() => {}); return { status: site.status }; }
    const siteId = (await site.json())?.id;
    const ds = await userGraph(token, "GET", `${G}/sites/${encodeURIComponent(siteId)}/drives?$select=id,webUrl`);
    if (!ds.ok) { await ds.body?.cancel().catch(() => {}); return { status: ds.status }; }
    const low = (a) => a.map((x) => x.toLowerCase()).join("/");
    let best = null;   // the library whose address is the longest start of the folder's
    for (const d of (await ds.json())?.value || []) {
      let dp;
      try { dp = new URL(d.webUrl).pathname.split("/").filter(Boolean).map(decodeURIComponent); } catch { continue; }
      if (dp.length <= parts.length && low(parts.slice(0, dp.length)) === low(dp) && (!best || dp.length > best.n)) best = { id: d.id, n: dp.length };
    }
    if (!best) return { status: 404 };
    const rest = parts.slice(best.n).map(encodeURIComponent).join("/");
    const it = await userGraph(token, "GET", `${G}/drives/${encodeURIComponent(best.id)}/root${rest ? `:/${rest}` : ""}?$select=id,folder`);
    if (!it.ok) { await it.body?.cancel().catch(() => {}); return { status: it.status }; }
    const item = await it.json();
    return item?.id && item.folder ? { drive: best.id, id: item.id } : { status: 404 };
  }
  const share = await userGraph(token, "GET", `${G}/shares/u!${toB64url(enc(url))}/driveItem?$select=id,name,folder,parentReference`);
  if (!share.ok) { await share.body?.cancel().catch(() => {}); return { status: share.status }; }
  const item = await share.json();
  return item?.id && item?.parentReference?.driveId ? { drive: item.parentReference.driveId, id: item.id } : { status: 404 };
}

// The job's folder among the client folder's children, following Graph's pages: the name is the ref, or starts with
// it and then a non-digit ("C612-1 Grazing licence", never "C612-10 ..."). An exact name wins. -> its id, or null.
async function jobFolder(token, drive, parent, ref) {
  const want = ref.toUpperCase();
  let url = `${G}/drives/${encodeURIComponent(drive)}/items/${encodeURIComponent(parent)}/children?$select=id,name,folder&$top=200`;
  let best = null;
  for (let page = 0; url; page++) {
    if (page >= 50) break;
    const r = await userGraph(token, "GET", url);
    if (!r.ok) {
      await r.body?.cancel().catch(() => {});
      console.error(`desk worker: the client folder's list could not be read: ${r.status}`);
      throw spRefused(r.status);
    }
    const body = await r.json();
    for (const c of Array.isArray(body?.value) ? body.value : []) {
      const n = String(c?.name || "").toUpperCase();
      if (!c?.folder || !c.id || !n.startsWith(want)) continue;
      if (n === want) return c.id;
      if (!best && !/[0-9]/.test(n[want.length])) best = c.id;
    }
    url = typeof body?.["@odata.nextLink"] === "string" ? body["@odata.nextLink"] : null;
  }
  return best;
}

// Uploads the PDF into the job folder (conflictBehavior rename: never over another file). Up to 4 MB one PUT; bigger
// an upload session and one PUT of the whole file to its (pre-authorised) uploadUrl. -> the file's webUrl.
async function upload(token, drive, folderId, name, pdf) {
  const at = `${G}/drives/${encodeURIComponent(drive)}/items/${encodeURIComponent(folderId)}:/${encodeURIComponent(name)}:`;
  let r;
  if (pdf.length <= SIMPLE_UPLOAD) {
    r = await userGraph(token, "PUT", `${at}/content?@microsoft.graph.conflictBehavior=rename`, { body: pdf, type: "application/pdf" });
  } else {
    const s = await userGraph(token, "POST", `${at}/createUploadSession`,
      { body: JSON.stringify({ item: { "@microsoft.graph.conflictBehavior": "rename", name } }), type: "application/json" });
    const session = s.ok ? await s.json().catch(() => null) : null;
    if (!s.ok) await s.body?.cancel().catch(() => {});
    const to = typeof session?.uploadUrl === "string" && session.uploadUrl.startsWith("https://") ? session.uploadUrl : null;
    if (!to) {
      console.error(`desk worker: upload session refused: ${s.status}`);
      throw spRefused(s.ok ? 502 : s.status);
    }
    try {   // the uploadUrl carries its own authorisation: no token goes with it
      r = await fetch(to, { method: "PUT", headers: { "Content-Range": `bytes 0-${pdf.length - 1}/${pdf.length}` }, body: pdf });
    } catch (err) {
      console.error("desk worker: upload failed:", err?.message || err);
      throw new SaveError("SharePoint could not be reached. Try again later.");
    }
  }
  if (r.status !== 200 && r.status !== 201) {
    const said = await r.json().catch(() => null);
    console.error(`desk worker: upload failed: ${r.status} ${said?.error?.code || ""}`);
    throw spRefused(r.status);
  }
  const item = await r.json().catch(() => null);
  if (typeof item?.webUrl !== "string" || !item.webUrl) throw new SaveError("SharePoint did not say where the PDF was saved.");
  return item.webUrl;
}

// One Graph call with a person's own token (never the app's). Network failures become a SaveError.
async function userGraph(token, method, url, { body, type } = {}) {
  if (!url.startsWith(`${G}/`)) throw new Error("refusing to send a user token outside Graph");
  try {
    return await fetch(url, { method, body,
      headers: { Authorization: `Bearer ${token}`, Accept: "application/json", ...(type ? { "Content-Type": type } : {}) } });
  } catch (err) {
    console.error(`desk worker: Graph ${method} with a user token failed:`, err?.message || err);
    throw new SaveError("SharePoint could not be reached. Try again later.");
  }
}

const spRefused = (status) => new SaveError(status === 401 || status === 403 ? "SharePoint would not let the PDF be saved in the job folder."
  : status === 413 || status === 507 ? "The job folder has no room for the PDF."
  : status === 429 || status >= 500 ? "SharePoint is busy. Try again later."
  : "SharePoint would not save the PDF.");

// ---------------------------------------------------------------- /internal (the sign Worker and the research, no session)
// POST /internal/next-signer {id} with X-Internal-Key = LINK_KEY, through the sign Worker's service binding: a
// signer has signed and someone is still waiting, so email whoever's turn it now is. Anything else here, or
// the wrong key, gets the same plain 404. The answer says nothing about the agreement.
async function internal(request, env, path) {
  const nothing = () => json({ error: "There is nothing at that address." }, 404);
  if (path.startsWith("/internal/photos/")) return internalPhoto(request, env, path, nothing);
  if (path === "/internal/leads") return internalLead(request, env, nothing);
  if (path !== "/internal/next-signer" || request.method !== "POST") return nothing();
  if (!env.DB || !env.FILES || String(env.LINK_KEY || "").length < 32) return nothing();
  if (!(await sameSecret(request.headers.get("X-Internal-Key") || "", env.LINK_KEY))) return nothing();
  const body = await readBody(request, 1024);
  if (typeof body.id !== "string" || !UUID.test(body.id)) throw new HttpError(400, "That change could not be read.");
  let emailed = false;
  try {
    const { results } = await env.DB.prepare("SELECT position, status FROM signers WHERE envelope_id = ? ORDER BY position").bind(body.id).all();
    const next = results.find((s) => s.status !== "signed");
    if (next?.status === "waiting") emailed = (await emailSigner(env, body.id, next.position)).ok === true;
  } catch (err) { console.error(`desk worker: next-signer for ${body.id} failed:`, err?.message || err); }
  return json({ ok: true, emailed });
}

// GET /internal/photos/{pack id}/{ref} with X-Internal-Key = PHOTO_KEY (a Worker secret, at least 32 characters; the
// same value is the GitHub secret PHOTO_KEY): a pack photo's reading copy, for the overnight research, which has no
// Cloudflare or Microsoft sign-in to the board. Read only. Without PHOTO_KEY or FILES, a wrong key, an odd address
// or no such photo: the same plain 404.
async function internalPhoto(request, env, path, nothing) {
  if (request.method !== "GET") return nothing();
  if (!env.FILES || String(env.PHOTO_KEY || "").length < 32) return nothing();
  if (!(await sameSecret(request.headers.get("X-Internal-Key") || "", env.PHOTO_KEY))) return nothing();
  const m = /^\/internal\/photos\/([^/]+)\/([a-f0-9]{32})$/.exec(path);
  if (!m) return nothing();
  let id;
  try { id = packId(m[1]); } catch { return nothing(); }
  const bytes = await env.FILES.get(`photo:${id}:${m[2]}`, "arrayBuffer");
  return bytes ? jpeg(bytes, "no-store") : nothing();
}

// Compares two secrets in constant time (their SHA-256s, byte by byte, always all 32).
async function sameSecret(a, b) {
  const [x, y] = await Promise.all([a, b].map(async (v) => new Uint8Array(await crypto.subtle.digest("SHA-256", enc(String(v))))));
  let diff = 0;
  for (let i = 0; i < x.length; i++) diff |= x[i] ^ y[i];
  return diff === 0;
}

// ---------------------------------------------------------------- leads: GET, POST /api/leads and /internal/leads
// One item per lead: TaskId "_lead|<id>", BoardDate "_leads", Title the name, Task the record (leads.js), Notes what
// staff pressed. Whatever found the lead writes Task; a press writes only Notes, so neither overwrites the other.
// Never log a name, email or phone number.
const LEAD = "_lead|";
const LEADS = "_leads";
const LEAD_ID = /^[0-9a-f]{24}$/;
const LEAD_BODY = 64 * 1024;             // a website form: a dozen fields of up to 2,000 characters
const NO_LEAD = "There is no lead at that address.";
const LEAD_CHANGED = "Someone else just changed this lead.";

// A lead's List item -> {item, id, lead, state}, or null if its record cannot be read.
function parseLead(item) {
  const id = String(item.fields?.TaskId || "").slice(LEAD.length);
  const lead = obj(parseJson(item.fields?.Task, null));
  if (!lead) {
    console.error(`desk worker: lead ${id} has no readable Task JSON; left off the page`);
    return null;
  }
  return { item, id, lead, state: obj(parseJson(item.fields?.Notes, {})) || {} };
}

const allLeads = async (env) => (await itemsWhere(env, "BoardDate", LEADS))
  .filter((it) => String(it.fields?.TaskId || "").startsWith(LEAD)).map(parseLead).filter(Boolean);

// A lead with every field set to the type the page expects (as pageTask), so one odd item cannot stop the page.
function pageLead(record, id, marks) {
  const auto = obj(record.auto) || {};
  const lead = { ...record,
    ...Object.fromEntries(["name", "email", "phone", "postcode", "wants", "service", "way", "source", "at"].map((k) => [k, str(record[k])])),
    needs_reply: record.needs_reply !== false, check: record.check === true, dry: record.dry === true,
    auto: { status: auto.status === "replied" ? "replied" : "to_reply", at: str(auto.at) },
    touches: (Array.isArray(record.touches) ? record.touches : []).filter(obj).map((t) => ({ ...t,
      id: str(t.id), way: str(t.way), at: str(t.at), wants: str(t.wants),
      ...Object.fromEntries(["name", "email", "phone"].filter((k) => k in t).map((k) => [k, str(t[k])])) })) };
  const state = {};
  if (marks.lost) state.lost = { by: str(marks.lost.by), at: str(marks.lost.at), reason: str(marks.lost.reason) };
  if (marks.not_lead) state.not_lead = { by: str(marks.not_lead.by), at: str(marks.not_lead.at) };
  return { ...lead, id, group: leadGroup(lead, state), state };
}

// Leads found in a dry run of the morning scan are for one person to check (env.LEADS_CHECKER, a STAFF name;
// unset or blank: nobody).
const hiddenDry = (env, me, lead) => lead.dry === true && me !== (str(env.LEADS_CHECKER).trim() || null);

async function readLeads(env, me) {
  const leads = (await allLeads(env)).filter((l) => !hiddenDry(env, me, l.lead))
    .map((l) => pageLead(l.lead, l.id, l.state)).filter((l) => l.group !== "hidden");
  return json({ leads });
}

// Puts a new contact on the board: nothing if it is there already, else into the open lead for the same person,
// else a new item. Another contact may be saved at the same moment, so If-Match and read again. -> the page's lead.
async function saveContact(env, fresh) {
  const { id } = fresh.touches[0];
  for (let i = 0; i < TRIES; i++) {
    const leads = await allLeads(env);
    const seen = leads.find((l) => Array.isArray(l.lead.touches) && l.lead.touches.some((t) => t?.id === id));
    if (seen) return pageLead(seen.lead, seen.id, seen.state);
    // a website form or Add lead never joins a dry-run lead: staff could not see it there
    const old = leads.find((l) => l.lead.dry !== true && ["to_reply", "replied"].includes(leadGroup(l.lead, l.state))
      && sameLead(l.lead, fresh));
    if (!old) {
      const r = await graph(env, "POST", itemsUrl(env), { body: { fields: {
        TaskId: LEAD + id, BoardDate: LEADS, Title: fresh.name, Task: JSON.stringify(fresh) } } });
      if (!r.ok && r.status !== 409) throw await graphFailed(r, "create");   // 409: TaskId is unique, it is there
      return pageLead(fresh, id, {});
    }
    const merged = mergeLead(old.lead, fresh);
    const headers = old.item.eTag ? { "If-Match": old.item.eTag } : {};
    const r = await graph(env, "PATCH", `${itemsUrl(env)}/${encodeURIComponent(old.item.id)}/fields`,
      { body: { Title: str(merged.name).slice(0, 255), Task: JSON.stringify(merged) }, headers });
    if (r.status === 412) continue;
    if (!r.ok) throw await graphFailed(r, "update");
    return pageLead(merged, old.id, old.state);
  }
  throw new HttpError(409, "Someone else was changing this lead at the same moment. Try again.");
}

// The website Worker passes each form here (a service binding), X-Internal-Key = LEAD_KEY: {data: {form fields}}.
async function internalLead(request, env, nothing) {
  if (request.method !== "POST" || String(env.LEAD_KEY || "").length < 32) return nothing();
  if (!(await sameSecret(request.headers.get("X-Internal-Key") || "", env.LEAD_KEY))) return nothing();
  const data = obj((await readBody(request, LEAD_BODY)).data);
  const lead = data && await fromForm(data, new Date().toISOString());
  if (!lead || !(lead.name || lead.email || lead.phone)) throw new HttpError(400, "That change could not be read.");
  await saveContact(env, lead);
  return json({ ok: true });
}

// The Add lead button: {name, phone, service, word_of_mouth}.
async function addLead(request, env) {
  if (mediaType(request) !== "application/json") throw new HttpError(415, "Send the lead as JSON.");
  const body = await readBody(request);
  const lead = fromStaff(body, new Date().toISOString());
  if (!lead) {
    const typed = str(body.name).trim() && str(body.phone).trim();
    throw new HttpError(400, typed ? "That phone number does not look right." : "Add their name and phone number.");
  }
  const saved = await saveContact(env, lead);
  return json({ lead: saved }, 201);
}

// Lost, Not a lead and their undo: {action: "lost", reason} | {action: "not_lead"} | {action: "restore"}.
// A lead already marked keeps its mark: it has to be restored before it can be marked again.
async function changeLead(request, env, me, id) {
  if (!LEAD_ID.test(id)) throw new HttpError(404, NO_LEAD);
  if (mediaType(request) !== "application/json") throw new HttpError(415, "Send the change as JSON.");
  const { action, reason } = await readBody(request);
  const at = new Date().toISOString();
  let state;
  if (action === "lost" && LOST_REASONS.includes(reason)) state = { lost: { by: me, at, reason } };
  else if (action === "not_lead") state = { not_lead: { by: me, at } };
  else if (action === "restore") state = {};
  else throw new HttpError(400, "That change could not be read.");
  let first;
  for (let i = 0; i < TRIES; i++) {
    const item = (await itemsWhere(env, "TaskId", LEAD + id))[0];
    const now = item && parseLead(item);
    if (!now || hiddenDry(env, me, now.lead)) throw new HttpError(404, NO_LEAD);
    first ??= JSON.stringify(now.state);
    // marked already (perhaps by someone else, since this page was loaded), or marked while we were restoring it
    if ((now.state.lost || now.state.not_lead) && (action !== "restore" || JSON.stringify(now.state) !== first)) {
      throw new HttpError(409, LEAD_CHANGED);
    }
    const headers = item.eTag ? { "If-Match": item.eTag } : {};
    const r = await graph(env, "PATCH", `${itemsUrl(env)}/${encodeURIComponent(item.id)}/fields`,
      { body: { Notes: action === "restore" ? "" : JSON.stringify(state) }, headers });
    if (r.status === 412) continue;
    if (!r.ok) throw await graphFailed(r, "update");
    return json({ lead: pageLead(now.lead, id, state) });
  }
  throw new HttpError(409, "Someone else was changing this lead at the same moment. Try again.");
}

// ---------------------------------------------------------------- the page's files
// The page reads its API address from <meta name="board-api">. Empty in git (so a local copy runs the demo);
// filled in here, so the page served by the Worker runs live.
async function asset(request, env, path) {
  const res = await env.ASSETS.fetch(request);
  if ((path === "/" || path === "/index.html") && res.ok && (res.headers.get("Content-Type") || "").includes("text/html")) {
    const html = (await res.text()).replace('<meta name="board-api" content="">', '<meta name="board-api" content="/api">');
    const headers = new Headers(res.headers);
    headers.delete("Content-Length"); headers.delete("ETag");
    headers.set("Cache-Control", "no-store");
    return new Response(html, { status: res.status, headers });
  }
  return res;
}

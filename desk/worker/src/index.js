// Banks job board: the desk Worker.
// Serves the page (desk/public) and its API from the SharePoint List "Job board" (shared/board_list.py in
// emailsync writes the board each morning; this Worker reads it and saves what people do during the day).
//
//   GET  /auth/login       Microsoft sign-in (OpenID Connect, code flow with PKCE), then back to ?next=
//   GET  /auth/callback    where Microsoft sends people back; sets the __Host-board_session cookie
//   GET  /auth/logout      clears the session, then shows /signed-out
//   GET  /api/board        today's board: {date, built_at, team, me, tasks}
//   GET  /api/reports      the report packs; POST /api/reports/{id} {action: "pack", pack_state} saves one
//   GET  /api/jobs         every job's short row, for "All jobs"; /api/jobs/{ref} one job's card and notes
//   POST /api/jobs/{ref}/notes   add a note to a job's context file {text}
//   POST /api/tasks/{id}   {action, ...}: claim, unclaim, note, done, undone, snooze, pin, unpin, restore
//   anything else          the page's files; "/" and "/index.html" are switched to live mode
//
// Everything but sign-in needs a signed session cookie, and the person must still be on the STAFF list.
// Who you are comes from the session, never from the request. The Worker never writes the Task column
// (the morning run owns it). No dependencies, so the same file runs in Node for desk/worker/test.mjs.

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
      if (err instanceof HttpError) res = json({ error: err.message }, err.status);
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
  if (path.startsWith("/api/jobs/") && path.endsWith("/notes")) {
    if (request.method !== "POST") throw new HttpError(405, "Use POST to add a note.");
    return addJobNote(request, env, me, path.slice("/api/jobs/".length, -"/notes".length));
  }
  if (path === "/api/jobs" || path.startsWith("/api/jobs/")) {
    if (request.method !== "GET") throw new HttpError(405, "Use GET to read jobs.");
    return path === "/api/jobs" ? readJobs(env) : readJob(env, decodeURIComponent(path.slice("/api/jobs/".length)));
  }
  if (path === "/api/reports") {
    if (request.method !== "GET") throw new HttpError(405, "Use GET to read the reports.");
    return readReports(env);
  }
  if (path.startsWith("/api/reports/")) {
    if (request.method !== "POST") throw new HttpError(405, "Use POST to save a report pack.");
    return savePack(request, env, me, path.slice("/api/reports/".length));
  }
  if (path.startsWith("/api/tasks/")) {
    if (request.method !== "POST") throw new HttpError(405, "Use POST to change a task.");
    return changeTask(request, env, me, path.slice("/api/tasks/".length));
  }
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

async function login(env, url) {
  const state = random(), nonce = random(), verifier = random();
  const challenge = toB64url(await crypto.subtle.digest("SHA-256", enc(verifier)));
  const sealed = await seal(env, { p: "login", state, nonce, verifier, next: safeNext(url.searchParams.get("next")), exp: nowS() + LOGIN_S });
  const q = new URLSearchParams({
    client_id: env.CLIENT_ID, response_type: "code", redirect_uri: redirectUri(env),
    response_mode: "query", scope: "openid profile email", state, nonce,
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
        code: q.get("code"), redirect_uri: redirectUri(env), code_verifier: started.verifier, scope: "openid profile email" }),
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
    .map((p) => ({ name: p.name, hours: num(p.hours) }));
  const tasks = [];
  for (const it of await itemsWhere(env, "BoardDate", date)) {
    const f = it.fields || {};
    if (!f.TaskId || f.TaskId === META) continue;
    const t = obj(parseJson(f.Task, null));
    if (!t) {
      console.error(`desk worker: task ${f.TaskId} has no readable Task JSON; left off the board`);
      continue;
    }
    const rank = Number(f.Rank);
    const s = stateOf(f);
    const notes = s.notes.filter(obj).map((n) => ({ by: str(n.by), at: str(n.at), text: str(n.text) }));
    const done = s.done && { by: str(s.done.by), at: str(s.done.at), what: str(s.done.what) };
    tasks.push({ ...pageTask(t), id: f.TaskId, rank: f.Rank == null || Number.isNaN(rank) ? null : rank, ...s, notes, done });
  }
  tasks.sort((a, b) => (a.rank ?? Infinity) - (b.rank ?? Infinity));
  return json({ date, built_at: meta.built_at ?? null, team, me, tasks });
}

// ---------------------------------------------------------------- GET /api/jobs, /api/jobs/{ref}
// Every job, for "All jobs" (written each morning by shared/board_list.publish_jobs): the short rows from the
// "_jobs|n" items, and one job's card from its "_job|<ref>" item.
async function readJobs(env) {
  const parts = (await itemsWhere(env, "BoardDate", "_jobs"))
    .map((it) => it.fields || {}).filter((f) => String(f.TaskId || "").startsWith("_jobs|"))
    .sort((a, b) => Number(a.Rank) - Number(b.Rank));
  if (!parts.length) throw new HttpError(503, "The jobs list has not been built yet. It is written each morning.");
  const jobs = [];
  for (const f of parts) for (const r of (Array.isArray(parseJson(f.Task, [])) ? parseJson(f.Task, []) : [])) if (obj(r)) jobs.push(r);
  return json({ jobs });
}

async function readJob(env, ref) {
  if (!/^C\d{1,5}-\d{1,4}$/.test(ref)) throw new HttpError(404, "There is no job with that reference.");
  const it = (await itemsWhere(env, "TaskId", `_job|${ref}`))[0];
  const card = it && obj(parseJson(it.fields?.Task, null));
  if (!card) throw new HttpError(404, "There is no job with that reference.");
  return json({ job: card, notes: jobNotes(it.fields?.Notes) });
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
    if (!item) throw new HttpError(404, "There is no job with that reference.");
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
// BoardDate "_reports"); what staff fill in is kept here in Notes as JSON {answers, photos, draft}.
const PACK_MAX = 60000;
async function readReports(env) {
  const reports = [];
  for (const it of await itemsWhere(env, "BoardDate", "_reports")) {
    const f = it.fields || {};
    if (!String(f.TaskId || "").startsWith("_report|")) continue;
    const p = obj(parseJson(f.Task, null));
    if (!p || !Array.isArray(p.questions)) continue;
    const st = obj(parseJson(f.Notes, null)) || {};
    if (st.dismissed) continue;
    reports.push({ ...p, id: String(f.TaskId).slice("_report|".length), pack_state: st });
  }
  reports.sort((a, b) => String(a.due || "9999").localeCompare(String(b.due || "9999")));
  return json({ reports });
}

async function savePack(request, env, me, rawId) {
  let id;
  try { id = decodeURIComponent(rawId); } catch { throw new HttpError(400, "That report address is not valid."); }
  if (!/^C\d{1,5}-\d{1,4}\|[a-z0-9_]{2,40}$/.test(id)) throw new HttpError(400, "That report address is not valid.");
  const type = (request.headers.get("Content-Type") || "").split(";")[0].trim().toLowerCase();
  if (type !== "application/json") throw new HttpError(415, "Send the change as JSON.");
  const body = await readBody(request, PACK_MAX + 1000);
  if (body.action !== "pack" || !obj(body.pack_state)) throw new HttpError(400, "That change could not be read.");
  const ps = body.pack_state;
  const clean = { answers: obj(ps.answers) || {}, photos: obj(ps.photos) || {} };
  for (let i = 0; i < TRIES; i++) {
    const item = (await itemsWhere(env, "TaskId", `_report|${id}`))[0];
    if (!item) throw new HttpError(404, "That report is not on the Reports page.");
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

// ---------------------------------------------------------------- POST /api/tasks/{id}
async function changeTask(request, env, me, rawId) {
  let id;
  try { id = decodeURIComponent(rawId); } catch { throw new HttpError(400, "That task address is not valid."); }
  if (!id || id.length > 255) throw new HttpError(400, "That task address is not valid.");
  if (id === META || id.startsWith("_")) throw new HttpError(400, "That is not a task on the board.");
  const type = (request.headers.get("Content-Type") || "").split(";")[0].trim().toLowerCase();
  if (type !== "application/json") throw new HttpError(415, "Send the change as JSON.");
  const edit = planChange(await readBody(request), env, me);

  for (let i = 0; i < TRIES; i++) {
    const item = (await itemsWhere(env, "TaskId", id))[0];
    if (!item) throw new HttpError(404, "That task is not on the board.");
    const fields = item.fields || {};
    const patch = edit(stateOf(fields));
    const headers = item.eTag ? { "If-Match": item.eTag } : {};
    const r = await graph(env, "PATCH", `${itemsUrl(env)}/${encodeURIComponent(item.id)}/fields`, { body: patch, headers });
    if (r.status === 412) continue;          // someone saved this task since we read it: read it again
    if (!r.ok) throw await graphFailed(r, "update");
    const saved = await r.json().catch(() => ({}));
    return json({ id, ...stateOf({ ...fields, ...patch, ...(saved && typeof saved === "object" ? saved : {}) }) });
  }
  throw new HttpError(409, "Someone else was changing this task at the same moment. Try again.");
}

// Reads at most MAX_BODY bytes, whatever Content-Length says (or if it is missing), then stops.
async function readBody(request, max = MAX_BODY) {
  const tooBig = () => new HttpError(413, "That change is too big to save.");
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
  try { body = JSON.parse(utf8(buf)); } catch { throw new HttpError(400, "That change could not be read."); }
  if (!body || typeof body !== "object" || Array.isArray(body)) throw new HttpError(400, "That change could not be read.");
  return body;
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
  switch (body.action) {
    case "claim": return () => ({ ClaimedBy: me });
    case "unclaim": return () => ({ ClaimedBy: "" });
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

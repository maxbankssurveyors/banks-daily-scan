// Desk Worker checks against a fake Microsoft sign-in (Entra) and a fake SharePoint List: sign-in and sessions,
// reading the board, every action, undo, limits, the eTag retry, and the live page. E-signing against fake D1 and
// KV, and its signing emails against a fake refresh-token grant and a fake Graph /me/sendMail.
// No network, no packages, made-up people and tasks.
// Run from the repo folder: node desk/worker/test.mjs
import { readFileSync } from "node:fs";
import { webcrypto as crypto, createHmac, createHash } from "node:crypto";
import { fakeD1, fakeKV } from "../sign/fakes.mjs";

const HERE = new URL(".", import.meta.url);
let ok = true;
function check(name, cond) {
  console.log((cond ? "PASS " : "FAIL ") + name);
  ok &&= !!cond;
}

// ---------------------------------------------------------------- keys and id_tokens
const TENANT = "11111111-2222-3333-4444-555555555555", CLIENT = "client-1", SESSION_KEY = "k".repeat(24) + "-test-session-key";
const ORIGIN = "https://board.example.test";
const MS = "https://login.microsoftonline.com";
const ALG = { name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" };
const k1 = await crypto.subtle.generateKey(ALG, true, ["sign", "verify"]);
const k2 = await crypto.subtle.generateKey(ALG, true, ["sign", "verify"]);   // Microsoft's next key, after a rotation
const rogue = await crypto.subtle.generateKey(ALG, true, ["sign", "verify"]);
const jwk = async (k, kid) => ({ ...(await crypto.subtle.exportKey("jwk", k.publicKey)), kid, use: "sig" });
const msKeys = [await jwk(k1, "kid-1")];
const nextKey = await jwk(k2, "kid-2");

const b64url = (bytes) => Buffer.from(bytes).toString("base64url");
const now = () => Math.floor(Date.now() / 1000);
async function idToken(claims = {}, { kid = "kid-1", key = k1, alg = "RS256" } = {}) {
  const head = b64url(JSON.stringify({ alg, kid, typ: "JWT" }));
  const body = b64url(JSON.stringify({ iss: `${MS}/${TENANT}/v2.0`, aud: CLIENT, tid: TENANT, iat: now(), nbf: now(), exp: now() + 3600,
    preferred_username: "ann@example.test", ...claims }));
  const sig = await crypto.subtle.sign("RSASSA-PKCS1-v1_5", key.privateKey, new TextEncoder().encode(`${head}.${body}`));
  return `${head}.${body}.${b64url(new Uint8Array(sig))}`;
}
// A cookie signed the way the Worker signs them (the test knows SESSION_KEY), to make expired or odd ones.
function mint(obj, key = SESSION_KEY) {
  const body = b64url(JSON.stringify(obj));
  return `${body}.${createHmac("sha256", key).update(body).digest("base64url")}`;
}

// ---------------------------------------------------------------- the fake world
const TODAY = new Date().toISOString().slice(0, 10);
const day = (n) => new Date(Date.now() + n * 864e5).toISOString().slice(0, 10);
const G = "https://graph.microsoft.com/v1.0/sites/SITE-1/lists/LIST-1/items";

const world = { items: new Map(), next: 1, calls: [], keyFetches: 0, tokenFetches: 0, tokenBodies: [], codeBodies: [],
  pageSize: 2, fail412: 0, during412: null, failCreate: [], graphError: null, signin: null, created: 0, duringCreate: null,
  // Outlook (delegated Mail.Send): live refresh tokens -> mailbox, access tokens -> mailbox, what was sent
  refresh: new Map(), access: new Map(), rtN: 0, refreshBodies: [], invalidGrant: false, sent: [], sendStatus: 202,
  // SharePoint files with a user token (Files.ReadWrite.All): mailboxes without that consent, shared folders by URL,
  // drive items, who may open what, the uploads, upload sessions
  noFiles: new Set(), shares: new Map(), pathCalls: 0, shareCalls: 0, driveItems: new Map(), denied: new Set(), uploads: [], sessions: new Map(), childPage: 2 };

function addItem(fields) {
  const id = String(world.next++);
  world.items.set(id, { id, version: 1, fields: { ...fields } });
  return id;
}
const etag = (it) => `"guid-${it.id},${it.version}"`;
const byTask = (tid) => [...world.items.values()].find((it) => it.fields.TaskId === tid);
const view = (it) => ({ id: it.id, eTag: etag(it), fields: { ...it.fields } });

function resp(body, status = 200, headers = {}) {
  return new Response(typeof body === "string" ? body : JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });
}

globalThis.fetch = async (input, init = {}) => {
  const url = typeof input === "string" ? input : input.url;
  const method = (init.method || "GET").toUpperCase();
  const headers = new Headers(init.headers || {});
  world.calls.push({ method, url, headers });

  if (url === `${MS}/${TENANT}/discovery/v2.0/keys`) {
    world.keyFetches++;
    return resp({ keys: msKeys });
  }
  if (url === `${MS}/${TENANT}/oauth2/v2.0/token`) {
    const form = Object.fromEntries(new URLSearchParams(String(init.body)));
    if (form.client_id !== CLIENT || form.client_secret !== "secret-1") return resp({ error: "invalid_client" }, 401);
    if (form.grant_type === "client_credentials") {
      world.tokenFetches++; world.tokenBodies.push(form);
      return resp({ token_type: "Bearer", expires_in: 3599, access_token: `tok-${world.tokenFetches}` });
    }
    if (form.grant_type === "authorization_code") {    // the sign-in: check PKCE, then hand back the id_token set up by the test
      world.codeBodies.push(form);
      const s = world.signin;
      const pkce = createHash("sha256").update(form.code_verifier || "").digest("base64url");
      if (!s || form.code !== s.code || pkce !== s.challenge || form.redirect_uri !== `${ORIGIN}/auth/callback`) return resp({ error: "invalid_grant" }, 400);
      const extra = {};
      if (/\boffline_access\b/.test(form.scope || "")) {       // asked for a refresh token: Connect your Outlook
        extra.refresh_token = `rt-${++world.rtN}`;
        world.refresh.set(extra.refresh_token, s.email);
        extra.scope = s.grantScope ?? form.scope.replace(/\b(openid|offline_access)\b ?/g, "").trim();
      } else extra.scope = "openid profile email";
      return resp({ token_type: "Bearer", id_token: await s.token(s.nonce), access_token: "user-token-unused", ...extra });
    }
    if (form.grant_type === "refresh_token") {          // sending an email: rotate the refresh token, hand back a user token
      world.refreshBodies.push(form);
      const box = world.refresh.get(form.refresh_token);
      if (world.invalidGrant || !box) return resp({ error: "invalid_grant", error_description: "AADSTS70000 token revoked" }, 400);
      const files = /Files\.ReadWrite\.All/.test(form.scope || "");
      if (files && world.noFiles.has(box)) {           // asked for a scope the person has not consented to (yet)
        return resp({ error: "invalid_grant", error_description: "AADSTS65001: The user or administrator has not consented to use the application.",
          error_codes: [65001], suberror: "consent_required" }, 400);
      }
      world.refresh.delete(form.refresh_token);
      const rt = `rt-${++world.rtN}`, at = `${files ? "files" : "mail"}-at-${world.rtN}`;
      world.refresh.set(rt, box); world.access.set(at, box);
      return resp({ token_type: "Bearer", expires_in: 3599, access_token: at, refresh_token: rt, scope: form.scope.replace(/\boffline_access\b ?/, "") });
    }
  }
  if (url.startsWith(G)) {
    if (headers.get("authorization") !== `Bearer tok-${world.tokenFetches}`) return resp({ error: "bad token" }, 401);
    if (world.graphError) return resp(world.graphError.body, world.graphError.status);
    const u = new URL(url);
    if (method === "GET" && u.pathname.endsWith("/items")) {
      if (!headers.get("prefer")?.includes("HonorNonIndexedQueriesWarningMayFailRandomly")) return resp({ error: "no Prefer" }, 400);
      const m = /^fields\/(\w+) eq '((?:[^']|'')*)'$/.exec(u.searchParams.get("$filter") || "");
      if (!m || u.searchParams.get("expand") !== "fields") return resp({ error: "bad query" }, 400);
      const value = m[2].replace(/''/g, "'");
      if (world.failStates && value.startsWith("_state")) return resp({ error: "busy" }, 503);
      const all = [...world.items.values()].filter((it) => it.fields[m[1]] === value);
      const skip = Number(u.searchParams.get("$skiptoken") || 0);
      const body = { value: all.slice(skip, skip + world.pageSize).map(view) };
      if (skip + world.pageSize < all.length) {
        u.searchParams.set("$skiptoken", String(skip + world.pageSize));
        body["@odata.nextLink"] = u.toString();
      }
      return resp(body);
    }
    const pm = /\/items\/([^/]+)\/fields$/.exec(u.pathname);
    if (method === "PATCH" && pm) {
      const it = world.items.get(decodeURIComponent(pm[1]));
      if (!it) return resp({ error: "not found" }, 404);
      if (world.fail412 > 0) {           // someone else saved the task in between
        world.fail412--;
        if (world.during412) world.during412(it);
        it.version++;
      }
      if (headers.get("if-match") !== etag(it)) return resp({ error: { code: "preconditionFailed" } }, 412);
      const patch = JSON.parse(init.body);
      // run-only columns: only the items this Worker makes itself ("<ref>|priority|staff", "_state|", "_todo|") may have
      // them written by it, and a lead's item ("_lead|<id>") its Task, never its BoardDate or Rank
      const staffMade = /\|priority\|staff$|^_state\||^_todo\|/.test(it.fields.TaskId || "");
      const isLead = String(it.fields.TaskId || "").startsWith("_lead|");
      if ("TaskId" in patch || (!staffMade && (("Task" in patch && !isLead) || "BoardDate" in patch || "Rank" in patch))) return resp({ error: "the Worker wrote a run-only column" }, 400);
      Object.assign(it.fields, patch); it.version++;
      return resp({ ...it.fields });
    }
    if (method === "POST" && u.pathname.endsWith("/items")) {   // create an item; TaskId is unique, as in the real List
      const fields = JSON.parse(init.body)?.fields || {};
      if (world.duringCreate) { world.duringCreate(fields); world.duringCreate = null; }
      if (!/\|priority\|staff$|^_state\||^_todo\||^_lead\|[0-9a-f]{24}$/.test(fields.TaskId || "")) return resp({ error: "the Worker made an item that is not a staff priority, state, task or lead" }, 400);
      if (byTask(fields.TaskId)) return resp({ error: { code: "nameAlreadyExists" } }, 409);
      if (world.failCreate.length && world.failCreate.shift()) return resp({ error: "busy" }, 503);
      const id = addItem(fields); world.created++;
      return resp(view(world.items.get(id)), 201);
    }
  }
  if (url === "https://graph.microsoft.com/v1.0/me/sendMail") {     // the sender's own mailbox, by their user token
    const box = world.access.get((headers.get("authorization") || "").replace(/^Bearer /, ""));
    if (method !== "POST" || !box) return resp({ error: { code: "InvalidAuthenticationToken" } }, 401);
    if (!(headers.get("content-type") || "").startsWith("application/json")) return resp({ error: { code: "BadRequest" } }, 400);
    if (world.sendStatus !== 202) return resp({ error: { code: "ErrorSendFailed", message: "detail mail-at-secret" } }, world.sendStatus);
    world.sent.push({ from: box, ...JSON.parse(init.body) });
    return new Response(null, { status: 202 });
  }
  if (url.startsWith("https://graph.microsoft.com/v1.0/shares/") || url.startsWith("https://graph.microsoft.com/v1.0/drives/")
      || url.startsWith("https://graph.microsoft.com/v1.0/sites/example.sharepoint.com:") || url.startsWith("https://graph.microsoft.com/v1.0/sites/site-x/")) {
    const auth = (headers.get("authorization") || "").replace(/^Bearer /, "");
    const box = world.access.get(auth);
    if (!box || !auth.startsWith("files-at-")) return resp({ error: { code: "InvalidAuthenticationToken" } }, 401);
    const u = new URL(url);
    // a plain library path: the site, its libraries, then the path inside the library (as the master holds them)
    if (method === "GET" && u.pathname === "/v1.0/sites/example.sharepoint.com:/sites/Clients") {
      world.pathCalls++;
      return world.denied.has(box) ? resp({ error: { code: "accessDenied" } }, 403) : resp({ id: "site-x" });
    }
    if (method === "GET" && u.pathname === "/v1.0/sites/site-x/drives") {
      return resp({ value: [{ id: "drive-2", webUrl: "https://example.sharepoint.com/sites/Clients/Other" },
        { id: "drive-1", webUrl: "https://example.sharepoint.com/sites/Clients/Shared%20Documents" }] });
    }
    const rm = /^\/v1\.0\/drives\/drive-1\/root:\/(.+)$/.exec(u.pathname);
    if (method === "GET" && rm) {
      const item = world.shares.get("https://example.sharepoint.com/sites/Clients/Shared Documents/" + decodeURIComponent(rm[1]));
      return item ? resp({ id: item.id, name: item.name, folder: { childCount: 0 } }) : resp({ error: { code: "itemNotFound" } }, 404);
    }
    const sm = /^\/v1\.0\/shares\/u!([\w-]+)\/driveItem$/.exec(u.pathname);
    if (method === "GET" && sm) {                    // a sharing URL -> its drive item, if this person may open it
      world.shareCalls++;
      const item = world.shares.get(Buffer.from(sm[1], "base64url").toString());
      if (!item) return resp({ error: { code: "itemNotFound" } }, 404);
      if (world.denied.has(box)) return resp({ error: { code: "accessDenied" } }, 403);
      return resp({ id: item.id, name: item.name, folder: { childCount: 0 }, parentReference: { driveId: "drive-1" } });
    }
    const cm = /^\/v1\.0\/drives\/drive-1\/items\/([^/]+)\/children$/.exec(u.pathname);
    if (method === "GET" && cm) {                    // a folder's children, a few at a time
      const kids = [...world.driveItems.values()].filter((it) => it.parent === decodeURIComponent(cm[1]));
      const skip = Number(u.searchParams.get("$skiptoken") || 0);
      const body = { value: kids.slice(skip, skip + world.childPage).map((k) => ({ id: k.id, name: k.name, ...(k.folder ? { folder: { childCount: 0 } } : { file: {} }) })) };
      if (skip + world.childPage < kids.length) { u.searchParams.set("$skiptoken", String(skip + world.childPage)); body["@odata.nextLink"] = u.toString(); }
      return resp(body);
    }
    const um = /^\/v1\.0\/drives\/drive-1\/items\/([^/:]+):\/([^/:]+):\/(content|createUploadSession)$/.exec(u.pathname);
    if (um) {
      const folder = world.driveItems.get(decodeURIComponent(um[1])), name = decodeURIComponent(um[2]);
      if (!folder?.folder) return resp({ error: { code: "itemNotFound" } }, 404);
      if (um[3] === "content" && method === "PUT") {
        const bytes = Buffer.from(init.body);
        world.uploads.push({ by: box, folder: folder.id, name, bytes, how: "simple", conflict: u.searchParams.get("@microsoft.graph.conflictBehavior"),
          type: headers.get("content-type") });
        return resp({ id: `file-${world.uploads.length}`, name, webUrl: `https://example.sharepoint.com/${folder.name}/${encodeURIComponent(name)}` }, 201);
      }
      if (um[3] === "createUploadSession" && method === "POST") {
        const sid = `s${world.sessions.size + 1}`;
        world.sessions.set(sid, { by: box, folder, name, item: JSON.parse(init.body).item });
        return resp({ uploadUrl: `https://upload.example.test/session/${sid}`, expirationDateTime: new Date(Date.now() + 864e5).toISOString() });
      }
    }
    return resp({ error: `unexpected Graph files call ${method} ${url}` }, 599);
  }
  if (url.startsWith("https://upload.example.test/session/")) {   // an upload session's pre-authorised URL
    const sess = world.sessions.get(url.split("/").pop());
    if (!sess || method !== "PUT") return resp({ error: "no session" }, 404);
    if (headers.get("authorization")) return resp({ error: "a token was sent to the upload URL" }, 400);
    const bytes = Buffer.from(init.body);
    if (headers.get("content-range") !== `bytes 0-${bytes.length - 1}/${bytes.length}`) return resp({ error: "bad Content-Range" }, 400);
    world.uploads.push({ by: sess.by, folder: sess.folder.id, name: sess.name, bytes, how: "session", conflict: sess.item?.["@microsoft.graph.conflictBehavior"] });
    return resp({ id: `file-${world.uploads.length}`, name: sess.name, webUrl: `https://example.sharepoint.com/${sess.folder.name}/${encodeURIComponent(sess.name)}` }, 201);
  }
  return resp({ error: `unexpected fetch ${method} ${url}` }, 599);
};

const INDEX = readFileSync(new URL("../public/index.html", HERE), "utf8");
const ASSETS = {
  async fetch(req) {
    const p = new URL(req.url).pathname;
    if (p === "/" || p === "/index.html") return new Response(INDEX, { headers: { "Content-Type": "text/html; charset=utf-8", "Content-Length": String(Buffer.byteLength(INDEX)), ETag: '"abc"' } });
    if (p === "/board.js") return new Response("// js", { headers: { "Content-Type": "text/javascript" } });
    return new Response("Not found", { status: 404 });
  },
};

const STAFF = { "Ann@Example.test": "Ann", "bob@example.test": "Bob", "cara@example.test": "Cara" };
const env = { SITE_ID: "SITE-1", LIST_ID: "LIST-1", TENANT_ID: TENANT, CLIENT_ID: CLIENT, CLIENT_SECRET: "secret-1",
  SESSION_KEY, STAFF: JSON.stringify(STAFF), ASSETS, BOARD_ORIGIN: ORIGIN };

let n = 0;
const load = async () => (await import(`./src/index.js?fresh=${++n}`)).default;   // a fresh copy: empty caches
let worker = await load();

const logs = [];
console.error = (...a) => logs.push(a.join(" "));

const setCookie = (res, name) => res.headers.getSetCookie().find((c) => c.startsWith(`${name}=`)) || null;
const cookieVal = (res, name) => setCookie(res, name)?.split(";")[0].slice(name.length + 1) ?? null;

async function raw(path, { method = "GET", cookie, headers = {}, body, w = worker } = {}) {
  const h = new Headers(headers);
  if (cookie) h.set("Cookie", cookie);
  const res = await w.fetch(new Request(`${ORIGIN}${path}`, { method, headers: h, body, redirect: "manual" }), env);
  const text = await res.text();
  let json = null; try { json = JSON.parse(text); } catch { /* html or js */ }
  return { status: res.status, headers: res.headers, text, json, location: res.headers.get("location") };
}

// The whole sign-in: /auth/login, Microsoft (faked), /auth/callback. `token` makes the id_token from the nonce.
async function signIn({ email = "ann@example.test", next, token, state, w = worker, loginCookie, mail = false, grantScope } = {}) {
  const qs = [mail ? "mail=1" : "", next !== undefined ? `next=${encodeURIComponent(next)}` : ""].filter(Boolean).join("&");
  const start = await raw(`/auth/login${qs ? `?${qs}` : ""}`, { w });
  const to = new URL(start.location);
  const nonce = to.searchParams.get("nonce");
  world.signin = { code: "code-123", challenge: to.searchParams.get("code_challenge"), nonce, email: email.toLowerCase(), grantScope,
    token: token || ((nc) => idToken({ nonce: nc, preferred_username: email })) };
  const lc = loginCookie !== undefined ? loginCookie : cookieVal(start, "__Host-board_login");
  const back = await raw(`/auth/callback?code=code-123&state=${encodeURIComponent(state ?? to.searchParams.get("state"))}`,
    { cookie: lc ? `__Host-board_login=${lc}` : undefined, w });
  return { start, to, back, session: cookieVal(back, "__Host-board_session") };
}

// ---------------------------------------------------------------- sign-in
const start = await raw("/auth/login?next=%2F%3Ftab%3Dmine");
const to = start.location ? new URL(start.location) : null;
const q = to?.searchParams;
const lc = setCookie(start, "__Host-board_login") || "";
check("login: 302 to Microsoft's authorize page for the tenant", start.status === 302 && to.origin === MS && to.pathname === `/${TENANT}/oauth2/v2.0/authorize`);
check("login: code flow, query response, openid profile email, account picker", q.get("client_id") === CLIENT && q.get("response_type") === "code"
  && q.get("response_mode") === "query" && q.get("scope") === "openid profile email" && q.get("prompt") === "select_account"
  && q.get("redirect_uri") === `${ORIGIN}/auth/callback`);
check("login: random state and nonce, PKCE S256 challenge", q.get("state")?.length >= 43 && q.get("nonce")?.length >= 43
  && q.get("state") !== q.get("nonce") && q.get("code_challenge_method") === "S256" && /^[\w-]{43}$/.test(q.get("code_challenge")));
check("login: short-lived signed cookie, HttpOnly, Secure, SameSite=Lax", /Max-Age=600/.test(lc) && /HttpOnly/.test(lc) && /Secure/.test(lc)
  && /SameSite=Lax/.test(lc) && /Path=\/;/.test(lc) && !lc.includes(q.get("state")));
check("cookies are __Host- cookies: Secure, Path=/, no Domain", lc.startsWith("__Host-board_login=") && !/Domain=/i.test(lc));
const elsewhere = await worker.fetch(new Request("https://other.example.test/auth/login", { redirect: "manual" }), env);
check("redirect_uri comes from the board's address, not the request's host",
  new URL(elsewhere.headers.get("location")).searchParams.get("redirect_uri") === `${ORIGIN}/auth/callback`);

let si = await signIn({ next: "/?tab=mine" });
const sc = setCookie(si.back, "__Host-board_session") || "";
check("good sign-in: PKCE verifier and secret sent, back to next", si.back.status === 302 && si.back.location === "/?tab=mine"
  && world.codeBodies.at(-1)?.code_verifier?.length >= 43 && world.codeBodies.at(-1)?.client_secret === "secret-1");
check("good sign-in: session cookie HttpOnly, Secure, SameSite=Lax, Path=/, 12 hours", !!si.session && /HttpOnly/.test(sc)
  && /Secure/.test(sc) && /SameSite=Lax/.test(sc) && /Path=\/;/.test(sc + ";") && /Max-Age=43200/.test(sc)
  && sc.startsWith("__Host-board_session=") && !/Domain=/i.test(sc));
check("good sign-in: sign-in cookie cleared", /^__Host-board_login=;.*Max-Age=0/.test(setCookie(si.back, "__Host-board_login") || ""));
const ANN = si.session;
check("the session works", (await raw("/api/board", { cookie: `__Host-board_session=${ANN}` })).status !== 401);
check("no next: back to /", (await signIn()).back.location === "/");
si = await signIn({ token: (nc) => idToken({ nonce: nc, email: "ann@example.test", preferred_username: "dan@example.test" }) });
check("the email claim is not who you are: a staff email on a non-staff account is refused", si.back.status === 403 && !si.session);
si = await signIn({ token: (nc) => idToken({ nonce: nc, email: "dan@example.test", preferred_username: "BOB@Example.test" }) });
check("who you are is the sign-in name (UPN), lowercased", !!si.session
  && JSON.parse(Buffer.from(si.session.split(".")[0], "base64url")).name === "Bob");

check("callback with the wrong state: 400, no session", ((r) => r.back.status === 400 && !r.session)(await signIn({ state: "wrong" })));
check("callback without the sign-in cookie: 400", (await signIn({ loginCookie: null })).back.status === 400);
check("callback with a forged sign-in cookie: 400", (await signIn({ loginCookie: mint({ p: "login", state: "s", nonce: "n", verifier: "v", next: "/", exp: now() + 600 }, "wrong-key".repeat(4)) })).back.status === 400);
check("Microsoft reports an error: 400", (await raw("/auth/callback?error=access_denied&state=x")).status === 400);
check("a session cookie cannot pass as a sign-in cookie", (await signIn({ loginCookie: ANN })).back.status === 400);

const refused = async (name, token) => {
  const r = await signIn({ token });
  check(`id_token refused: ${name}`, r.back.status === 400 && !r.session);
};
await refused("signed by another key", (nc) => idToken({ nonce: nc }, { key: rogue }));
await refused("alg none", (nc) => idToken({ nonce: nc }, { alg: "none" }));
await refused("expired", (nc) => idToken({ nonce: nc, exp: now() - 3600, iat: now() - 7200 }));
await refused("not valid yet", (nc) => idToken({ nonce: nc, nbf: now() + 3600 }));
await refused("issued long ago", (nc) => idToken({ nonce: nc, iat: now() - 86400 }));
await refused("wrong audience", (nc) => idToken({ nonce: nc, aud: "someone-elses-app" }));
await refused("wrong tenant", (nc) => idToken({ nonce: nc, tid: "99999999-2222-3333-4444-555555555555" }));
await refused("wrong issuer", (nc) => idToken({ nonce: nc, iss: `${MS}/99999999-2222-3333-4444-555555555555/v2.0` }));
await refused("wrong nonce", () => idToken({ nonce: "replayed" }));
await refused("payload changed after signing", async (nc) => {
  const [h, , s] = (await idToken({ nonce: nc })).split(".");
  return `${h}.${b64url(JSON.stringify({ iss: `${MS}/${TENANT}/v2.0`, aud: CLIENT, tid: TENANT, nonce: nc, iat: now(), exp: now() + 99, preferred_username: "ann@example.test" }))}.${s}`;
});

logs.length = 0;
si = await signIn({ email: "dan@example.test" });
check("signed in but not on the staff list: 403 'This board is for Banks staff only.'", si.back.status === 403
  && si.back.text.includes("This board is for Banks staff only.") && !si.session);
check("a refused sign-in is logged without the address", logs.some((l) => /sign-in refused.*account [0-9a-f]{8}/.test(l))
  && !logs.some((l) => l.includes("dan@")));

for (const bad of ["//evil.example", "https://evil.example/x", "/\\evil.example", "/\\/evil.example", "javascript:alert(1)", "/auth/logout"]) {
  check(`open redirect refused: next=${bad}`, (await signIn({ next: bad })).back.location === "/");
}

check("no session, page: 302 to sign-in with next", ((r) => r.status === 302 && r.location === "/auth/login?next=%2Fboard.js%3Fv%3D2")(await raw("/board.js?v=2")));
check("no session, API: 401 'Please sign in again.'", ((r) => r.status === 401 && r.json?.error === "Please sign in again.")(await raw("/api/board")));
const [body, sig] = ANN.split(".");
const asBob = `${b64url(JSON.stringify({ ...JSON.parse(Buffer.from(body, "base64url")), name: "Bob", email: "bob@example.test" }))}.${sig}`;
check("tampered session: 401", (await raw("/api/board", { cookie: `__Host-board_session=${asBob}` })).status === 401
  && (await raw("/", { cookie: `__Host-board_session=${asBob}` })).status === 302);
check("expired session: 401", (await raw("/api/board", { cookie: `__Host-board_session=${mint({ p: "session", name: "Ann", email: "ann@example.test", exp: now() - 1 })}` })).status === 401);
check("session signed with another key: 401", (await raw("/api/board", { cookie: `__Host-board_session=${mint({ p: "session", name: "Ann", email: "ann@example.test", exp: now() + 99 }, "x".repeat(40))}` })).status === 401);
check("a sign-in cookie cannot pass as a session", (await raw("/api/board", { cookie: `__Host-board_session=${mint({ p: "login", email: "ann@example.test", exp: now() + 99 })}` })).status === 401);
check("garbage session: 401", (await raw("/api/board", { cookie: "__Host-board_session=abc" })).status === 401);

const CARA = (await signIn({ email: "cara@example.test" })).session;
env.STAFF = JSON.stringify({ "ann@example.test": "Ann", "bob@example.test": "Bob" });
const gone = await raw("/api/board", { cookie: `__Host-board_session=${CARA}` });
check("taken off STAFF: refused at once, despite a live session", gone.status === 403 && gone.json?.error === "This board is for Banks staff only."
  && (await raw("/", { cookie: `__Host-board_session=${CARA}` })).status === 403);
env.STAFF = JSON.stringify(STAFF);

const out = await raw("/auth/logout", { cookie: `__Host-board_session=${ANN}` });
check("logout: clears the session, goes to /signed-out (not back to sign-in)", out.status === 302 && out.location === "/signed-out"
  && /^__Host-board_session=;.*Max-Age=0/.test(setCookie(out, "__Host-board_session") || ""));
const so = await raw("/signed-out");
check("/signed-out: a plain page with a sign-in link, no session needed", so.status === 200 && so.text.includes('href="/auth/login"'));
check("sign-in pages carry the security headers", so.headers.get("x-frame-options") === "DENY" && start.headers.get("x-content-type-options") === "nosniff");

async function call(path, { method = "GET", body, type = "application/json", raw: rawBody, w = worker, session = ANN, origin } = {}) {
  const headers = {};
  let payload;
  if (rawBody != null) payload = rawBody;
  else if (body !== undefined) payload = JSON.stringify(body);
  if (payload != null && type) headers["Content-Type"] = type;
  if (origin) headers.Origin = origin;
  return raw(path, { method, headers, body: payload, w, cookie: session ? `__Host-board_session=${session}` : undefined });
}
let r;
const post = (id, body, opts = {}) => call(`/api/tasks/${encodeURIComponent(id)}`, { method: "POST", body, ...opts });
const secure = (r) => r.headers.get("x-content-type-options") === "nosniff" && r.headers.get("referrer-policy") === "same-origin"
  && r.headers.get("x-frame-options") === "DENY";
check("API errors carry the security headers", secure(await raw("/api/board")));

// ---------------------------------------------------------------- before the first build
const empty = await call("/api/board");
check("no board yet: 503", empty.status === 503 && empty.json?.error === "The board has not been built yet.");
const half = addItem({ TaskId: "_board", Title: "Board", Task: "{}" });   // the header, before the run sets its day
world.calls.length = 0;
r = await call("/api/board");
check("header without BoardDate: 503 'being built', no 'undefined' filter", r.status === 503
  && r.json?.error === "The board is being built. Try again in a minute." && !world.calls.some((c) => decodeURIComponent(c.url).includes("undefined")));
world.items.delete(half);

// ---------------------------------------------------------------- the board
const task = (id, title, extra = {}) => JSON.stringify({ id, kind: "reply", title, job_ref: id.split("|")[0], score: 100, effort_h: 0.5,
  why: "waiting", client: { name: "Test Farm" }, steps: [], notes: ["the Task column must not decide notes"], ...extra });
addItem({ TaskId: "C901-1|respond|email", BoardDate: TODAY, Rank: 3, Title: "Third", Task: task("C901-1|respond|email", "Third") });
addItem({ TaskId: "C902-1|chase|court", BoardDate: TODAY, Rank: 1, Title: "First", Task: task("C902-1|chase|court", "First", { kind: "chase" }),
  ClaimedBy: "Bob", Notes: JSON.stringify([{ by: "Bob", at: "2026-01-05T09:00:00Z", text: "rang them" }]), Pinned: true,
  SnoozedUntil: "", Done: "" });
addItem({ TaskId: "C903-1|admin|o'neill", BoardDate: TODAY, Rank: 2, Title: "Second", Task: task("C903-1|admin|o'neill", "Second", { kind: "admin" }),
  Done: JSON.stringify({ by: "Cara", at: "2026-01-05T10:00:00Z", what: "sent" }), SnoozedUntil: day(3) });
addItem({ TaskId: "C904-1|bill|old", BoardDate: day(-5), Rank: 1, Title: "Old", Task: task("C904-1|bill|old", "Old") });
addItem({ TaskId: "C905-1|check|broken", BoardDate: TODAY, Rank: 4, Title: "Broken", Task: "{not json" });
addItem({ TaskId: "_board", BoardDate: TODAY, Rank: 0, Title: "Board", Task: JSON.stringify({ built_at: "2026-01-05T06:00:00Z", team: [{ name: "Ann", hours: 7.5 }, { name: "Bob", hours: 6 }] }) });

world.calls.length = 0;
const b = await call("/api/board");
const ids = b.json?.tasks?.map((t) => t.id) || [];
check("board: 200, no-store", b.status === 200 && b.headers.get("cache-control") === "no-store" && secure(b));
check("board shape: date, built_at, team, me from the sign-in", b.json.date === TODAY && b.json.built_at === "2026-01-05T06:00:00Z"
  && b.json.team.length === 2 && b.json.me === "Ann" && Array.isArray(b.json.tasks) && !("demo" in b.json));
check("board order by Rank; header, old days and unreadable tasks left out",
  JSON.stringify(ids) === JSON.stringify(["C902-1|chase|court", "C903-1|admin|o'neill", "C901-1|respond|email"]));
const [first, second, third] = b.json.tasks;
check("task: the page's fields plus rank and state", first.title === "First" && first.kind === "chase" && first.rank === 1
  && first.claimed_by === "Bob" && first.notes.length === 1 && first.notes[0].text === "rang them" && first.pinned === true
  && first.snoozed_until === null && first.done === null);
check("task state parsed like state_of", second.done?.by === "Cara" && second.snoozed_until === day(3) && second.pinned === false
  && third.claimed_by === null && Array.isArray(third.notes) && third.notes.length === 0 && third.done === null);
check("list read through Graph's pages, with the Prefer header", world.calls.filter((c) => c.url.includes("BoardDate")).length >= 2
  && world.calls.filter((c) => c.url.startsWith(G)).every((c) => c.headers.get("prefer") === "HonorNonIndexedQueriesWarningMayFailRandomly"));
check("an unreadable task is logged, not sent", logs.some((l) => l.includes("C905-1|check|broken")));

const odd = [addItem({ TaskId: "C906-1|check|odd", BoardDate: TODAY, Rank: 5, Title: "Odd", Task: JSON.stringify({ title: 5, client: "x",
    effort_h: "1", score: null, steps: ["one", 2, { do: "two", clicks: "a click" }], words: [{ term: 1 }, { term: "LPA", meaning: "council" }],
    links: [{ href: "javascript:alert(1)", label: "x" }, "y"], email: "z", you_need: "a pen", due: "soon" }),
    Notes: JSON.stringify(["junk", { by: "Bob", at: "2026-01-05T09:00:00Z", text: "ok" }]) }),
  addItem({ TaskId: "C907-1|check|array", BoardDate: TODAY, Rank: 6, Title: "Array", Task: "[1,2]" }),
  addItem({ TaskId: "C908-1|check|null", BoardDate: TODAY, Rank: 7, Title: "Null", Task: "null" })];
const ob = (await call("/api/board")).json, o = ob.tasks.find((t) => t.id === "C906-1|check|odd");
check("odd Task JSON: set to the types the page needs", o && o.title === "" && o.client.name === "" && o.effort_h === 0 && o.score === 0
  && JSON.stringify(o.steps) === JSON.stringify(["one", { do: "two", clicks: ["a click"], why: "", check: "" }])
  && o.words.length === 1 && o.words[0].term === "LPA" && o.links.length === 1 && o.links[0].href === "javascript:alert(1)"
  && o.email === null && JSON.stringify(o.you_need) === '["a pen"]' && o.due === null && Array.isArray(o.about_task)
  && o.notes.length === 1 && o.notes[0].text === "ok");
check("Task JSON that is not an object: left off the board", !ob.tasks.some((t) => /array|null/.test(t.id)) && ob.tasks.length === 4);
for (const id of odd) world.items.delete(id);

// ---------------------------------------------------------------- actions
const F = (tid) => byTask(tid).fields;
const T1 = "C901-1|respond|email", T2 = "C902-1|chase|court", T3 = "C903-1|admin|o'neill";

r = await post(T1, { action: "claim", by: "Bob" });
check("claim: by comes from the sign-in, not the body", r.status === 200 && F(T1).ClaimedBy === "Ann" && r.json.claimed_by === "Ann" && r.json.id === T1);
r = await post(T1, { action: "unclaim" });
check("unclaim", r.status === 200 && F(T1).ClaimedBy === "" && r.json.claimed_by === null);

r = await post(T1, { action: "note", text: "  left a voicemail  ", by: "Bob", at: "1999-01-01T00:00:00Z" });
let notes = JSON.parse(F(T1).Notes);
check("note: added with the signed-in name and the Worker's time", r.status === 200 && notes.length === 1 && notes[0].by === "Ann"
  && notes[0].text === "left a voicemail" && notes[0].at.startsWith(TODAY) && r.json.notes.length === 1);
r = await post(T1, { action: "note", text: "second" });
check("note: appends", JSON.parse(F(T1).Notes).map((x) => x.text).join(",") === "left a voicemail,second");
check("empty note refused", (await post(T1, { action: "note", text: "   " })).status === 400);
r = await post(T1, { action: "note", text: "x".repeat(2001) });
check("note over 2000 characters refused", r.status === 400 && JSON.parse(F(T1).Notes).length === 2);
check("note of exactly 2000 characters saved", (await post(T1, { action: "note", text: "y".repeat(2000) })).status === 200);

r = await post(T1, { action: "done", what: "sent the reply", by: "Bob" });
let done = JSON.parse(F(T1).Done);
check("done: by and time from the Worker, and claims an unclaimed task", r.status === 200 && done.by === "Ann" && done.what === "sent the reply"
  && done.at.startsWith(TODAY) && F(T1).ClaimedBy === "Ann" && r.json.done.by === "Ann");
r = await post(T2, { action: "done", what: "booked" });
check("done: keeps someone else's claim", r.status === 200 && F(T2).ClaimedBy === "Bob" && JSON.parse(F(T2).Done).by === "Ann");
check("done needs what happened, up to 500 characters", (await post(T1, { action: "done" })).status === 400
  && (await post(T1, { action: "done", what: "z".repeat(501) })).status === 400);
r = await post(T1, { action: "undone" });
check("undone", r.status === 200 && F(T1).Done === "" && r.json.done === null);

r = await post(T1, { action: "snooze", until: day(1) });
check("snooze until tomorrow", r.status === 200 && F(T1).SnoozedUntil === day(1) && r.json.snoozed_until === day(1));
check("snooze until today is allowed", (await post(T1, { action: "snooze", until: TODAY })).status === 200);
check("snooze into the past refused", (await post(T1, { action: "snooze", until: day(-1) })).status === 400 && F(T1).SnoozedUntil === TODAY);
check("snooze with a bad date refused", (await post(T1, { action: "snooze", until: "2099-02-30" })).status === 400
  && (await post(T1, { action: "snooze", until: "next week" })).status === 400 && (await post(T1, { action: "snooze" })).status === 400);

r = await post(T1, { action: "pin" });
check("pin", r.status === 200 && F(T1).Pinned === true && r.json.pinned === true);
r = await post(T1, { action: "unpin" });
check("unpin", r.status === 200 && F(T1).Pinned === false && r.json.pinned === false);

const notesBefore = F(T1).Notes;
r = await post(T1, { action: "restore", claimed_by: "Cara", pinned: true, snoozed_until: null,
  done: { by: "Bob", at: "2026-01-05T11:00:00Z", what: "rang" }, notes: [{ by: "Mallory", at: "x", text: "forged" }] });
check("restore: puts back claim, pin, snooze and done", r.status === 200 && F(T1).ClaimedBy === "Cara" && F(T1).Pinned === true
  && F(T1).SnoozedUntil === "" && JSON.parse(F(T1).Done).by === "Bob");
check("restore leaves notes alone", F(T1).Notes === notesBefore && r.json.notes.length === 3);
r = await post(T1, { action: "restore", claimed_by: null, done: null });
check("restore to unclaimed and not done", r.status === 200 && F(T1).ClaimedBy === "" && F(T1).Done === "" && F(T1).Pinned === true);
F(T1).SnoozedUntil = day(2);              // someone else snoozes it; an undo of a pin must not touch that
r = await post(T1, { action: "restore", pinned: false });
check("restore writes only the fields sent", r.status === 200 && F(T1).Pinned === false && F(T1).SnoozedUntil === day(2) && F(T1).ClaimedBy === "");
F(T1).ClaimedBy = "Bob";                   // Bob claimed it after Ann's claim, so Ann's undo must not unclaim Bob
r = await post(T1, { action: "restore", claimed_by: null, expect: { claimed_by: "Ann" } });
check("restore with expect: refused with 409 if the field changed since", r.status === 409 && F(T1).ClaimedBy === "Bob");
r = await post(T1, { action: "restore", claimed_by: null, expect: { claimed_by: "Bob", pinned: false } });
check("restore with expect: saved when the fields are as expected", r.status === 200 && F(T1).ClaimedBy === "");
F(T1).Done = JSON.stringify({ by: "Ann", at: "2026-01-05T11:00:00Z", what: "rang" });
check("restore expect on done compares who, when and what", (await post(T1, { action: "restore", done: null,
  expect: { done: { by: "Ann", at: "2026-01-05T11:00:01Z", what: "rang" } } })).status === 409
  && (await post(T1, { action: "restore", done: null, expect: { done: { by: "Ann", at: "2026-01-05T11:00:00Z", what: "rang" } } })).status === 200
  && F(T1).Done === "" && (await post(T1, { action: "restore", pinned: false, expect: "yes" })).status === 400);
F(T1).SnoozedUntil = "";
check("restore checks each field", (await post(T1, { action: "restore", claimed_by: "Mallory" })).status === 400
  && (await post(T1, { action: "restore", pinned: "yes" })).status === 400
  && (await post(T1, { action: "restore", snoozed_until: "soon" })).status === 400
  && (await post(T1, { action: "restore", done: { by: "Mallory", at: "2026-01-05T11:00:00Z", what: "x" } })).status === 400
  && (await post(T1, { action: "restore", done: "yes" })).status === 400
  && (await post(T1, { action: "restore" })).status === 400 && F(T1).ClaimedBy === "");

// ---------------------------------------------------------------- refusals
check("unknown action refused", (await post(T1, { action: "delete" })).status === 400);
check("wrong content type refused (no cross-site form posts)", (await post(T1, null, { raw: "action=claim", type: "application/x-www-form-urlencoded" })).status === 415
  && (await post(T1, null, { raw: '{"action":"claim"}', type: "text/plain" })).status === 415);
check("body over 16 KB refused", (await post(T1, { action: "note", text: "a", pad: "p".repeat(17000) })).status === 413);
let pulls = 0;
const endless = new ReadableStream({ pull(c) { if (++pulls > 1000) c.close(); else c.enqueue(new Uint8Array(4096).fill(32)); } });
const streamed = await worker.fetch(new Request(`${ORIGIN}/api/tasks/${encodeURIComponent(T1)}`, { method: "POST", body: endless, duplex: "half",
  headers: { "Content-Type": "application/json", Cookie: `__Host-board_session=${ANN}` } }), env);
check("body over 16 KB with no Content-Length: 413, stops reading", streamed.status === 413 && pulls < 20);
check("not JSON refused", (await post(T1, null, { raw: "{oops" })).status === 400 && (await post(T1, [1, 2])).status === 400);
r = await post("C999-1|bill|nowhere", { action: "claim" });
check("unknown task: 404", r.status === 404);
check("the header item is not a task", (await post("_board", { action: "claim" })).status === 400 && F("_board").ClaimedBy === undefined);
check("bad task address refused", (await call("/api/tasks/%E0%A4%A", { method: "POST", body: { action: "claim" } })).status === 400);
check("GET on a task, POST on the board: 405", (await call(`/api/tasks/${encodeURIComponent(T1)}`)).status === 405
  && (await call("/api/board", { method: "POST", body: {} })).status === 405);
check("change sent from another site refused", (await post(T1, { action: "claim" }, { origin: "https://evil.example" })).status === 403
  && (await post(T1, { action: "pin" }, { origin: "https://board.example.test" })).status === 200);
check("unknown API address: 404 JSON", (await call("/api/nothing")).json?.error != null);

r = await post(T3, { action: "claim" });
check("task id with a quote mark (OData escaping)", r.status === 200 && F(T3).ClaimedBy === "Ann"
  && world.calls.some((c) => decodeURIComponent(c.url).includes("o''neill")));

// ---------------------------------------------------------------- someone else saves at the same moment
world.fail412 = 1;
world.during412 = (it) => { it.fields.Notes = JSON.stringify([...JSON.parse(it.fields.Notes || "[]"), { by: "Bob", at: "2026-01-05T12:00:00Z", text: "from Bob" }]); };
const before412 = JSON.parse(F(T2).Notes).length;
world.calls.length = 0;
r = await post(T2, { action: "note", text: "from Ann" });
notes = JSON.parse(F(T2).Notes);
check("412: read again and retry, keeping the other person's note", r.status === 200 && notes.length === before412 + 2
  && notes.at(-2).text === "from Bob" && notes.at(-1).text === "from Ann"
  && world.calls.filter((c) => c.method === "PATCH").length === 2);
world.fail412 = 5; world.during412 = null;
r = await post(T2, { action: "pin" });
check("412 every time: gives up after 3 tries with 409", r.status === 409 && world.fail412 === 2);
world.fail412 = 0;

// ---------------------------------------------------------------- Graph errors stay in the log
world.graphError = { status: 500, body: { error: { message: "internal detail tok-SECRET" } } };
logs.length = 0;
r = await call("/api/board");
check("Graph error: plain message, no Graph body or token sent", r.status === 502 && !r.text.includes("internal detail")
  && !r.text.includes("tok-") && logs.some((l) => l.includes("internal detail")));
world.graphError = null;

// ---------------------------------------------------------------- the page
let pg = await call("/");
check("index.html served live: board-api meta set to /api", pg.status === 200 && pg.text.includes('<meta name="board-api" content="/api">')
  && !pg.text.includes('<meta name="board-api" content="">') && secure(pg) && pg.headers.get("content-length") === null);
pg = await call("/index.html");
check("/index.html too", pg.text.includes('<meta name="board-api" content="/api">'));
check("index.html in git keeps demo mode (empty board-api)", INDEX.includes('<meta name="board-api" content="">'));
pg = await call("/board.js");
check("other files served unchanged, with security headers", pg.status === 200 && pg.text === "// js" && secure(pg));
check("missing file: the asset's 404", (await call("/nope.txt")).status === 404);

// ---------------------------------------------------------------- caching
check("one Graph token for all of the above", world.tokenFetches === 1 && world.tokenBodies[0].grant_type === "client_credentials"
  && world.tokenBodies[0].scope === "https://graph.microsoft.com/.default");
check("Microsoft's signing keys fetched once for all the sign-ins above", world.keyFetches === 1);

worker = await load();                       // a fresh isolate: empty caches
world.keyFetches = 0; const tokensBefore = world.tokenFetches;
for (let i = 0; i < 4; i++) await call("/api/board", { w: worker });
check("fresh isolate: the old session still works, one token request across several calls",
  world.tokenFetches === tokensBefore + 1 && (await call("/api/board", { w: worker })).status === 200);
check("fresh isolate: keys fetched on the first sign-in only", (await signIn({ w: worker })).session && (await signIn({ w: worker })).session && world.keyFetches === 1);
msKeys.push(nextKey);                        // Microsoft rotates to a new key
si = await signIn({ w: worker, token: (nc) => idToken({ nonce: nc }, { kid: "kid-2", key: k2 }) });
check("unknown key id: keys fetched again once, then accepted", !!si.session && world.keyFetches === 2);
si = await signIn({ w: worker, token: (nc) => idToken({ nonce: nc }, { kid: "kid-9", key: k2 }) });
check("key id Microsoft does not have: refused after one more fetch", !si.session && si.back.status === 400 && world.keyFetches === 3);

// ---------------------------------------------------------------- Graph refuses the token
world.tokenFetches++;                        // the cached token is revoked: Graph now answers 401 to it
const tokens401 = world.tokenFetches;
r = await call("/api/board", { w: worker });
check("Graph 401: a new token, then the same call again, once", r.status === 200 && world.tokenFetches === tokens401 + 1);
world.graphError = { status: 401, body: { error: "InvalidAuthenticationToken" } };
world.calls.length = 0;
r = await call("/api/board", { w: worker });
check("Graph 401 twice: gives up with 502 after one retry", r.status === 502 && world.calls.filter((c) => c.url.startsWith(G)).length === 2);
world.graphError = null;

// All jobs: the short rows from the "_jobs|n" parts in order, and one job's card
r = await call("/api/jobs", { w: worker });
check("jobs before the first build: 503", r.status === 503);
addItem({ TaskId: "_jobs|1", BoardDate: "_jobs", Rank: 1, Title: "Jobs list part 2", Task: JSON.stringify([{ "Job ref": "C2-1" }]) });
addItem({ TaskId: "_jobs|0", BoardDate: "_jobs", Rank: 0, Title: "Jobs list part 1", Task: JSON.stringify([{ "Job ref": "C1-1" }, 5]) });
addItem({ TaskId: "_job|C1-1", BoardDate: "_job", Title: "Job C1-1", Task: JSON.stringify({ "Job ref": "C1-1", Steps: "now: x" }) });
r = await call("/api/jobs", { w: worker });
check("jobs: every part, in order, odd rows dropped", r.status === 200 && JSON.stringify(r.json?.jobs.map((j) => j["Job ref"])) === '["C1-1","C2-1"]');
r = await call("/api/jobs/C1-1", { w: worker });
check("one job's card", r.status === 200 && r.json?.job.Steps === "now: x");
check("an unknown or odd job ref: 404", (await call("/api/jobs/C9-9", { w: worker })).status === 404
  && (await call("/api/jobs/x'y", { w: worker })).status === 404);
check("jobs cannot be changed", (await call("/api/jobs", { method: "POST", body: {}, w: worker })).status === 405
  && (await call("/api/tasks/_job%7CC1-1", { method: "POST", body: { action: "claim" }, w: worker })).status === 400);
// Notes on a job's context file: added only, by the signed-in person, kept in that job's Notes
r = await call("/api/jobs/C1-1/notes", { method: "POST", body: { text: "  Client rang: survey moved to Friday  " }, w: worker });
check("a note is added, with who and when from the sign-in", r.status === 200 && r.json?.notes.length === 1
  && r.json.notes[0].text === "Client rang: survey moved to Friday" && r.json.notes[0].by && r.json.notes[0].at);
world.during412 = (it) => { it.fields.Notes = JSON.stringify({ notes: [{ by: "Bob", at: "2026-01-05T12:00:00Z", text: "from Bob" }, ...JSON.parse(it.fields.Notes).notes] }); };
world.fail412 = 1;
r = await call("/api/jobs/C1-1/notes", { method: "POST", body: { text: "second", by: "Mallory", at: "1999-01-01" }, w: worker });
world.during412 = null;
check("someone else's note at the same moment is kept; who and when never from the page", r.status === 200
  && r.json?.notes.map((n) => n.text).join("|") === "from Bob|Client rang: survey moved to Friday|second"
  && r.json.notes[2].by !== "Mallory" && r.json.notes[2].at !== "1999-01-01");
r = await call("/api/jobs/C1-1", { w: worker });
check("the job comes back with its notes, card untouched", r.json?.notes.length === 3 && r.json?.job.Steps === "now: x"
  && JSON.parse(byTask("_job|C1-1").fields.Task).Steps === "now: x");
check("an empty, too long or unknown-job note is refused",
  (await call("/api/jobs/C1-1/notes", { method: "POST", body: { text: "  " }, w: worker })).status === 400
  && (await call("/api/jobs/C1-1/notes", { method: "POST", body: { text: "x".repeat(2001) }, w: worker })).status === 413
  && (await call("/api/jobs/C9-9/notes", { method: "POST", body: { text: "hi" }, w: worker })).status === 404
  && (await call("/api/jobs/C1-1/notes", { w: worker })).status === 405);
check("job items never show on the board", !(await call("/api/board", { w: worker })).json?.tasks.some((t) => t.id.startsWith("_job")));

// "Make this job today's priority" (from All jobs)
{
  const prio = (ref, opts = {}) => call(`/api/jobs/${encodeURIComponent(ref)}/priority`, { method: "POST", body: {}, w: worker, ...opts });
  const card = (ref, extra = {}) => addItem({ TaskId: `_job|${ref}`, BoardDate: "_job", Title: `Job ${ref}`,
    Task: JSON.stringify({ "Job ref": ref, Client: "Moss Farm", "Job in short": "Hedge grant claim", Deadline: "2027-01-15",
      Surveyor: "Luke", folder: "https://example.sharepoint.com/sites/x/Moss", pdf: "javascript:alert(1)", ...extra }) });
  const count = (tid) => [...world.items.values()].filter((it) => it.fields.TaskId === tid).length;
  const board = async () => (await call("/api/board", { w: worker })).json;

  // a job with open tasks on today's board: the best one (lowest Rank) is pinned, nothing new is made
  card("C11-1");
  addItem({ TaskId: "C11-1|chase|court", BoardDate: TODAY, Rank: 9, Title: "Chase", Task: task("C11-1|chase|court", "Chase", { kind: "chase" }) });
  addItem({ TaskId: "C11-1|bill|xero", BoardDate: TODAY, Rank: 4, Title: "Bill", Task: task("C11-1|bill|xero", "Bill", { kind: "bill" }) });
  addItem({ TaskId: "C11-1|check|done", BoardDate: TODAY, Rank: 1, Title: "Done", Task: task("C11-1|check|done", "Done"),
    Done: JSON.stringify({ by: "Bob", at: "2026-01-05T10:00:00Z", what: "x" }) });
  addItem({ TaskId: "C11-1|admin|snoozed", BoardDate: TODAY, Rank: 2, Title: "Snoozed", Task: task("C11-1|admin|snoozed", "Snoozed"), SnoozedUntil: day(2) });
  addItem({ TaskId: "C11-1|review|old", BoardDate: day(-1), Rank: 0, Title: "Yesterday", Task: task("C11-1|review|old", "Yesterday") });
  const made = world.created;
  r = await prio("C11-1");
  const pinned = F("C11-1|bill|xero"), pnotes = JSON.parse(pinned.Notes || "[]");
  check("priority, job on today's board: its best open task pinned, 200 {task_id, created: false}", r.status === 200
    && r.json?.task_id === "C11-1|bill|xero" && r.json.created === false && pinned.Pinned === true
    && F("C11-1|chase|court").Pinned === undefined && F("C11-1|check|done").Pinned === undefined && F("C11-1|admin|snoozed").Pinned === undefined);
  check("priority pin: a note by the sign-in", pnotes.length === 1 && pnotes[0].by === "Ann" && pnotes[0].text === "Made today's priority from All jobs"
    && pnotes[0].at.startsWith(TODAY));
  check("priority pin: no new item", world.created === made && count("C11-1|priority|staff") === 0);

  // a job with nothing on today's board: a new staff-made task for today
  card("C12-1", { Client: "Fell Estate", "Job in short": "Rent review", "In plain English": "Reviewing the rent.", "Next step": "Ring the agent" });
  r = await prio("C12-1", { body: { by: "Mallory" } });
  const P12 = "C12-1|priority|staff", pf = byTask(P12)?.fields || {}, pt = JSON.parse(pf.Task || "{}");
  check("priority, job not on the board: 201 {task_id, created: true}", r.status === 201 && r.json?.task_id === P12 && r.json.created === true
    && count(P12) === 1);
  check("new priority item: List fields", pf.Title === "Today's priority: Rent review" && pf.BoardDate === TODAY && pf.Rank === 0
    && pf.Pinned === true && pf.ClaimedBy === "Ann" && pf.Done === "" && pf.SnoozedUntil === "");
  check("new priority item: Task JSON in page_task's shape", pt.id === P12 && pt.kind === "priority" && pt.job_ref === "C12-1"
    && pt.client?.name === "Fell Estate" && pt.job === "Rent review" && pt.title === "Work on Rent review" && pt.why === "Made today's priority by Ann."
    && pt.effort_h === 1 && pt.due === "2027-01-15" && Array.isArray(pt.steps) && pt.steps.length === 0 && pt.on_board === true
    && pt.about_task.length === 2 && pt.ask === "Surveyor" && pt.links.length === 1 && pt.links[0].href.startsWith("https://"));
  let bd = await board(), bt = bd?.tasks.find((t) => t.id === P12);
  check("new priority item: on GET /api/board, first, pinned and claimed by the caller", bt && bd.tasks[0].id === P12 && bt.kind === "priority"
    && bt.pinned === true && bt.claimed_by === "Ann" && bt.rank === 0 && bt.done === null && bt.title === "Work on Rent review"
    && bt.client.name === "Fell Estate" && bt.due === "2027-01-15");
  r = await prio("C12-1");
  check("priority twice: still one item (the first is pinned again)", r.status === 200 && r.json?.task_id === P12 && r.json.created === false && count(P12) === 1);

  // the usual actions work on it
  const BOB = (await signIn({ email: "bob@example.test", w: worker })).session;
  r = await post(P12, { action: "unclaim" }, { w: worker });
  check("priority item: unclaim", r.status === 200 && byTask(P12).fields.ClaimedBy === "");
  r = await post(P12, { action: "claim" }, { w: worker, session: BOB });
  check("priority item: claim", r.status === 200 && byTask(P12).fields.ClaimedBy === "Bob");
  r = await post(P12, { action: "note", text: "on it" }, { w: worker });
  check("priority item: note", r.status === 200 && r.json?.notes.at(-1).text === "on it");
  r = await post(P12, { action: "unpin" }, { w: worker });
  check("priority item: unpin", r.status === 200 && byTask(P12).fields.Pinned === false);
  r = await post(P12, { action: "snooze", until: day(1) }, { w: worker });
  check("priority item: snooze", r.status === 200 && byTask(P12).fields.SnoozedUntil === day(1));
  byTask(P12).fields.SnoozedUntil = "";
  r = await post(P12, { action: "done", what: "rang the agent" }, { w: worker });
  check("priority item: done", r.status === 200 && JSON.parse(byTask(P12).fields.Done).by === "Ann"
    && (await board()).tasks.find((t) => t.id === P12)?.done?.what === "rang the agent");
  r = await prio("C12-1");
  const again = byTask(P12).fields;
  check("priority after done: the same item reused, done cleared, pinned again", r.status === 201 && r.json?.created === true && count(P12) === 1
    && again.Done === "" && again.Pinned === true && again.ClaimedBy === "Ann" && again.BoardDate === TODAY
    && JSON.parse(again.Notes).some((n) => n.text === "on it"));

  // an item made on an old day: reused for today
  card("C13-1", { "Job in short": "" });
  addItem({ TaskId: "C13-1|priority|staff", BoardDate: day(-3), Rank: 0, Title: "old", Task: "{}", Pinned: false, ClaimedBy: "Bob",
    Done: JSON.stringify({ by: "Bob", at: "2026-01-05T10:00:00Z", what: "x" }), SnoozedUntil: day(5),
    Notes: JSON.stringify([{ by: "Bob", at: "2026-01-05T10:00:00Z", text: "old note" }]) });
  r = await prio("C13-1");
  const of = byTask("C13-1|priority|staff").fields;
  check("old-day priority item reused: today, pinned, done and snooze cleared, one item", r.status === 201 && r.json?.created === true
    && count("C13-1|priority|staff") === 1 && of.BoardDate === TODAY && of.Pinned === true && of.Done === "" && of.SnoozedUntil === ""
    && of.Title === "Today's priority: C13-1" && JSON.parse(of.Task).title === "Work on C13-1" && JSON.parse(of.Notes)[0].text === "old note");

  // someone else makes it at the same moment: theirs is updated, not duplicated
  card("C14-1");
  world.duringCreate = (f) => addItem({ ...f, ClaimedBy: "Bob" });
  r = await prio("C14-1");
  check("priority made by someone else at the same moment: one item, updated", r.status === 201 && count("C14-1|priority|staff") === 1
    && byTask("C14-1|priority|staff").fields.ClaimedBy === "Ann");

  // refusals
  check("priority: unknown job 404, odd ref 404", (await prio("C77-7")).status === 404 && (await prio("x'y")).status === 404
    && count("C77-7|priority|staff") === 0);
  const headDate = F("_board").BoardDate;
  F("_board").BoardDate = "";
  r = await prio("C11-1");
  check("priority before today's board is up: 409", r.status === 409 && r.json?.error === "Today's board is not up yet.");
  F("_board").BoardDate = headDate;
  check("priority signed out: 401", (await prio("C11-1", { session: null })).status === 401);
  env.STAFF = JSON.stringify({ "ann@example.test": "Ann", "bob@example.test": "Bob" });
  check("priority not on STAFF: 403", (await prio("C11-1", { session: CARA })).status === 403);
  env.STAFF = JSON.stringify(STAFF);
  check("priority from another site: 403", (await prio("C12-1", { origin: "https://evil.example" })).status === 403);
  check("priority: GET 405, not JSON 415", (await call("/api/jobs/C11-1/priority", { w: worker })).status === 405
    && (await prio("C11-1", { body: undefined, raw: "x", type: "text/plain" })).status === 415);
  check("priority items never written as a run column on other tasks", byTask("C11-1|bill|xero").fields.BoardDate === TODAY
    && byTask("C11-1|bill|xero").fields.Rank === 4);
}

// Report packs: the run's pack from Task, what staff filled in from Notes; saving writes Notes only
addItem({ TaskId: "_report|C5-1|class_q", BoardDate: "_reports", Title: "Pack", Task: JSON.stringify({ report: "Class Q", questions: [{ id: "a", q: "A?" }], photos: [], due: "2027-01-02" }) });
addItem({ TaskId: "_report|C6-1|old", BoardDate: "", Title: "Gone", Task: JSON.stringify({ questions: [] }) });
r = await call("/api/reports", { w: worker });
check("reports: only the live packs, with their id", r.status === 200 && r.json?.reports.length === 1 && r.json.reports[0].id === "C5-1|class_q");
addItem({ TaskId: "_report|C8-1|fee_proposal", BoardDate: "_planning", Title: "Planning", Task: JSON.stringify({ report: "Fee proposal", questions: [], photos: [] }) });
addItem({ TaskId: "_report|C9-1|fee_proposal", BoardDate: "_planning", Title: "Not needed", Notes: JSON.stringify({ dismissed: { by: "Ann" } }), Task: JSON.stringify({ questions: [] }) });
r = await call("/api/reports", { w: worker });
check("/api/reports counts packs being planned", r.status === 200 && r.json?.planning === 1 && r.json.reports.length === 1
  && r.json.reports.every((x) => x.id !== "C8-1|fee_proposal"));
const rp = (id, body) => call(`/api/reports/${encodeURIComponent(id)}`, { method: "POST", body, w: worker });
r = await rp("C5-1|class_q", { action: "pack", pack_state: { answers: { a: { answer: "yes", ticked: true } }, draft: { by: "Someone else", at: "2000-01-01T00:00:00Z" } } });
check("pack saved, draft request signed by the sign-in, not the page", r.status === 200 && r.json?.pack_state.answers.a.ticked === true
  && r.json.pack_state.draft.by === "Ann" && r.json.pack_state.draft.at > "2026");
r = await call("/api/reports", { w: worker });
check("saved answers come back", r.json?.reports[0].pack_state.answers.a.answer === "yes");
check("pack for an unknown report: 404; odd address: 400", (await rp("C7-1|class_q", { action: "pack", pack_state: {} })).status === 404
  && (await rp("../x", { action: "pack", pack_state: {} })).status === 400);
check("pack too big: 413", (await rp("C5-1|class_q", { action: "pack", pack_state: { answers: { a: { answer: "x".repeat(70000) } } } })).status === 413);
check("report items cannot be changed as tasks", (await call("/api/tasks/_report%7CC5-1%7Cclass_q", { method: "POST", body: { action: "claim" }, w: worker })).status === 400);

// Report-pack photos: reading copies in KV (FILES), staff view them, the overnight research reads them with PHOTO_KEY
{
  const PID = "C5-1|class_q", P = encodeURIComponent(PID);
  const JPG = (n, fill = 7) => { const b = new Uint8Array(n).fill(fill); b.set([0xff, 0xd8, 0xff, 0xe0]); return b; };
  const up = (body, opts = {}) => call(`/api/reports/${P}/photos`, { method: "POST", raw: body, type: "image/jpeg", w: worker, ...opts });
  const get = (path, headers = {}) => worker.fetch(new Request(`${ORIGIN}${path}`, { headers }), env);
  const asAnn = { Cookie: `__Host-board_session=${ANN}` };
  const same = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);

  r = await up(JPG(1000));
  check("photos without FILES: 503 with a plain message", r.status === 503 && r.json?.error === "Saving photos is not set up yet. Ask Maxwell.");
  const kv = fakeKV(), meta = new Map(), kvPut = kv.put;
  kv.put = async (k, v, o) => { meta.set(k, o?.metadata); return kvPut(k, v); };
  env.FILES = kv;
  check("photo upload signed out: 401, nothing kept", (await up(JPG(1000), { session: null })).status === 401 && kv.map.size === 0);
  check("photo upload: not image/jpeg 415, not a JPEG 400, over 2 MB 413, another site 403, unknown pack 404, odd address 400; nothing kept",
    (await up(JPG(1000), { type: "image/png" })).status === 415
    && (await up(new TextEncoder().encode("not a jpeg, just words"))).status === 400
    && (await up(JPG(2 * 1024 * 1024 + 1))).status === 413
    && (await up(JPG(1000), { origin: "https://evil.example" })).status === 403
    && (await call(`/api/reports/${encodeURIComponent("C7-1|class_q")}/photos`, { method: "POST", raw: JPG(10), type: "image/jpeg", w: worker })).status === 404
    && (await call("/api/reports/..%2Fx/photos", { method: "POST", raw: JPG(10), type: "image/jpeg", w: worker })).status === 400
    && kv.map.size === 0);

  const PHOTO = JPG(1_400_000, 9);
  r = await raw(`/api/reports/${P}/photos`, { method: "POST", w: worker, cookie: asAnn.Cookie, body: PHOTO,
    headers: { "Content-Type": "image/jpeg", "X-File-Name": encodeURIComponent("IMG_0001 plate.jpg") } });
  const REF = r.json?.ref || "", KEY = `photo:${PID}:${REF}`;
  check("photo saved in KV as photo:<pack id>:<ref> -> {ref}, with name, by (the sign-in, not the page) and at",
    r.status === 200 && /^[a-f0-9]{32}$/.test(REF) && JSON.stringify(Object.keys(r.json)) === '["ref"]'
    && same(kv.map.get(KEY) || [], PHOTO) && meta.get(KEY)?.name === "IMG_0001 plate.jpg" && meta.get(KEY).by === "Ann" && meta.get(KEY).at > "2026");
  const r2 = await up(JPG(500));
  check("each photo gets its own random ref", r2.status === 200 && r2.json.ref !== REF && kv.map.has(`photo:${PID}:${r2.json.ref}`));
  check("a saved photo cannot be overwritten: POST to its address 405", (await up(JPG(10)).then(() => call(`/api/reports/${P}/photos/${REF}`,
    { method: "POST", raw: JPG(10), type: "image/jpeg", w: worker }))).status === 405 && same(kv.map.get(KEY), PHOTO));

  let v = await get(`/api/reports/${P}/photos/${REF}`, asAnn);
  const got = new Uint8Array(await v.arrayBuffer());
  check("staff view the reading copy with their sign-in: the same JPEG, private cache, security headers", v.status === 200
    && v.headers.get("content-type") === "image/jpeg" && same(got, PHOTO) && v.headers.get("cache-control").startsWith("private")
    && v.headers.get("x-content-type-options") === "nosniff");
  env.STAFF = JSON.stringify({ "ann@example.test": "Ann" });
  check("view signed out: 401; no longer on STAFF: 403", (await get(`/api/reports/${P}/photos/${REF}`)).status === 401
    && (await call(`/api/reports/${P}/photos/${REF}`, { session: CARA, w: worker })).status === 403);
  env.STAFF = JSON.stringify(STAFF);
  check("view: unknown ref 404, odd ref 404, another pack's address 404",
    (await get(`/api/reports/${P}/photos/${"0".repeat(32)}`, asAnn)).status === 404
    && (await get(`/api/reports/${P}/photos/..%2F..`, asAnn)).status === 404
    && (await get(`/api/reports/${encodeURIComponent("C6-1|class_q")}/photos/${REF}`, asAnn)).status === 404);

  const TH = JPG(9000, 3);
  check("preview: saved next to its photo; over 64 KB 413; for an unknown ref 404",
    (await call(`/api/reports/${P}/photos/${REF}/thumb`, { method: "POST", raw: TH, type: "image/jpeg", w: worker })).status === 200
    && same(kv.map.get(`${KEY}:thumb`) || [], TH)
    && (await call(`/api/reports/${P}/photos/${REF}/thumb`, { method: "POST", raw: JPG(64 * 1024 + 1), type: "image/jpeg", w: worker })).status === 413
    && (await call(`/api/reports/${P}/photos/${"1".repeat(32)}/thumb`, { method: "POST", raw: TH, type: "image/jpeg", w: worker })).status === 404);
  v = await get(`/api/reports/${P}/photos/${REF}/thumb`, asAnn);
  check("preview viewed with a sign-in", v.status === 200 && same(new Uint8Array(await v.arrayBuffer()), TH)
    && (await get(`/api/reports/${P}/photos/${REF}/thumb`)).status === 401);

  // GET /internal/photos/{id}/{ref}: X-Internal-Key = PHOTO_KEY, no session; everything else the same plain 404
  const PHOTO_KEY = "photo-key-for-tests-".repeat(3);
  const ip = `/internal/photos/${P}/${REF}`;
  const nothing = async (res) => res.status === 404 && (await res.text()) === '{"error":"There is nothing at that address."}';
  check("internal photo without PHOTO_KEY set: 404", await nothing(await get(ip, { "X-Internal-Key": PHOTO_KEY })));
  env.PHOTO_KEY = "short";
  check("internal photo with a PHOTO_KEY under 32 characters: 404", await nothing(await get(ip, { "X-Internal-Key": "short" })));
  env.PHOTO_KEY = PHOTO_KEY;
  check("internal photo: no key, wrong key, a session instead, POST, odd ref, unknown ref, odd pack: all the same 404",
    await nothing(await get(ip)) && await nothing(await get(ip, { "X-Internal-Key": PHOTO_KEY + "x" }))
    && await nothing(await get(ip, asAnn))
    && await nothing(await worker.fetch(new Request(`${ORIGIN}${ip}`, { method: "POST", headers: { "X-Internal-Key": PHOTO_KEY } }), env))
    && await nothing(await get(`/internal/photos/${P}/${REF.toUpperCase()}`, { "X-Internal-Key": PHOTO_KEY }))
    && await nothing(await get(`/internal/photos/${P}/${"2".repeat(32)}`, { "X-Internal-Key": PHOTO_KEY }))
    && await nothing(await get(`/internal/photos/..%2Fx/${REF}`, { "X-Internal-Key": PHOTO_KEY })));
  v = await get(ip, { "X-Internal-Key": PHOTO_KEY });
  check("internal photo, right key, no session: the reading copy, not cached", v.status === 200 && v.headers.get("content-type") === "image/jpeg"
    && same(new Uint8Array(await v.arrayBuffer()), PHOTO) && v.headers.get("cache-control") === "no-store");
  check("internal photo never serves the preview", await nothing(await get(`${ip}/thumb`, { "X-Internal-Key": PHOTO_KEY })));
  check("PHOTO_KEY never logged", !logs.some((l) => l.includes(PHOTO_KEY)));

  // 30 photos with refs (no pictures in the List) fit in Notes easily; old packs with big thumbs still read and save
  const photos = Object.fromEntries(Array.from({ length: 30 }, (_, i) => [`slot_${i}`, { key: `IMG_${1000 + i}.jpg|2400000|1765000000000`,
    name: `IMG_${1000 + i}.jpg`, ref: REF, taken: "2026-12-01", lat: 52.123456, lng: -2.654321, dir: 270,
    warn: ["Taken 2.3 km from the site.", "No date in the photo, so we can't tell it's from the visit."] }]));
  r = await rp(PID, { action: "pack", pack_state: { answers: { a: { answer: "yes", ticked: true } }, photos } });
  check("30 photos with refs save, well inside PACK_MAX", r.status === 200 && Object.keys(r.json.pack_state.photos).length === 30
    && F(`_report|${PID}`).Notes.length < 60000 / 3 && JSON.parse(F(`_report|${PID}`).Notes).photos.slot_29.ref === REF);
  const small = Object.fromEntries(Object.entries(photos).map(([k, p]) => [k, { ...p, thumb: "data:image/jpeg;base64," + "A".repeat(1200) }]));
  check("30 photos even with small (1,200 character) thumbs still fit", (await rp(PID, { action: "pack", pack_state: { photos: small } })).status === 200);
  const OLD = "data:image/jpeg;base64," + "B".repeat(26000);
  F(`_report|${PID}`).Notes = JSON.stringify({ answers: {}, photos: { front: { key: "old|1|1", name: "old.jpg", thumb: OLD, warn: [] } } });
  r = await call("/api/reports", { w: worker });
  check("an old pack with a big thumb still reads back as it was", r.json?.reports.find((x) => x.id === PID)?.pack_state.photos.front.thumb === OLD);
  check("an old pack with two big thumbs still saves", (await rp(PID, { action: "pack", pack_state: { photos: { front: { name: "old.jpg", thumb: OLD },
    back: { name: "old2.jpg", thumb: OLD } } } })).status === 200);
  delete env.FILES; delete env.PHOTO_KEY;
}

// ---------------------------------------------------------------- agreements (e-signing, desk/sign/README.md)
const NO_SIGNING = "E-signing is not set up yet. Ask Maxwell.";
r = await call("/api/agreements", { w: worker });
check("e-signing without DB, FILES, LINK_KEY: 503 with the plain message", r.status === 503 && r.json?.error === NO_SIGNING
  && (await call("/api/agreements/00000000-0000-4000-8000-000000000000", { w: worker })).status === 503);
check("e-signing not set up: the rest of the board still works", (await call("/api/board", { w: worker })).status === 200
  && (await call("/", { w: worker })).status === 200);
env.DB = fakeD1(); env.FILES = fakeKV(); env.LINK_KEY = "short";
check("LINK_KEY under 32 characters: still 503", (await call("/api/agreements", { w: worker })).status === 503);
const LINK_KEY = "link-key-for-tests-".repeat(3), SIGN = "https://sign.example.test";
env.LINK_KEY = LINK_KEY; env.SIGN_ORIGIN = SIGN;
const sql = env.DB.sqlite;
const rows = (q, ...a) => sql.prepare(q).all(...a);

const PDF = new TextEncoder().encode("%PDF-1.7\n1 0 obj << >> endobj\n%%EOF\n" + "x".repeat(2000));
const SIGNERS = [{ name: "Lyn Landlord", email: "lyn@example.test", role: "Landlord" }, { name: "Tom Tenant", role: "Tenant" },
  { name: "Ann", email: "", role: "For Banks" }];
function agreementForm({ job = "C12-3", title = "Farm business tenancy, Glebe Farm", file = PDF, name = "FBT Glebe Farm.pdf", signers = SIGNERS,
  notify = "none" } = {}) {
  const f = new FormData();
  if (notify != null) f.set("notify", notify);
  if (job != null) f.set("job", job);
  if (title != null) f.set("title", title);
  if (file != null) f.set("file", new Blob([file], { type: "application/pdf" }), name);
  if (signers != null) f.set("signers", typeof signers === "string" ? signers : JSON.stringify(signers));
  return f;
}
const send = (opts = {}, extra = {}) => call("/api/agreements", { method: "POST", raw: agreementForm(opts), type: null, w: worker, ...extra });
const mac = (id, pos) => createHmac("sha256", LINK_KEY).update(`${id}/${pos}`).digest("base64url").slice(0, 32);
const counts = () => `${rows("SELECT COUNT(*) AS n FROM envelopes")[0].n}/${env.FILES.map.size}`;

r = await send();
const A = r.json?.agreement, AID = A?.id;
check("upload: 201 with the Envelope", r.status === 201 && /^[0-9a-f-]{36}$/.test(AID) && A.status === "out" && A.job_ref === "C12-3"
  && A.title === "Farm business tenancy, Glebe Farm" && A.file_name === "FBT Glebe Farm.pdf" && A.file_size === PDF.length
  && A.created_by === "Ann" && A.expired === false && A.completed_at === null && A.voided_by === null);
check("upload: SHA-256 of the exact bytes", A?.file_sha256 === createHash("sha256").update(PDF).digest("hex"));
check("upload: KV holds the PDF bytes as pdf:{id}", Buffer.from(env.FILES.map.get(`pdf:${AID}`) || []).equals(Buffer.from(PDF)));
check("upload: links last 30 days", Math.abs(Date.parse(A?.expires_at) - Date.parse(A?.created_at) - 30 * 864e5) < 1000);
const dbSigners = rows("SELECT * FROM signers WHERE envelope_id = ? ORDER BY position", AID);
check("upload: signers stored in order, waiting; empty email stored as null", dbSigners.length === 3
  && dbSigners.map((s) => s.name).join("|") === "Lyn Landlord|Tom Tenant|Ann" && dbSigners.every((s) => s.status === "waiting")
  && dbSigners[0].email === "lyn@example.test" && dbSigners[1].email === null && dbSigners[2].email === null && dbSigners[1].role === "Tenant");
const ev = rows("SELECT * FROM events WHERE envelope_id = ?", AID);
check("upload: a 'created' event by the signed-in person", ev.length === 1 && ev[0].what === "created" && ev[0].who === "Ann");
const linkRe = (pos) => new RegExp(`^${SIGN}/s/${AID}/${pos}/[A-Za-z0-9_-]{32}$`);
check("upload: every waiting signer has a link in the agreed format", A?.signers.length === 3 && A.signers.every((s) => linkRe(s.position).test(s.link)));
check("upload: each link's mac is HMAC-SHA256(LINK_KEY, id/position), base64url, 32 characters",
  A?.signers.every((s) => s.link.endsWith(`/${mac(AID, s.position)}`)) && A.signers[0].link !== A.signers[1].link);
check("upload: only signer 1's turn", JSON.stringify(A?.signers.map((s) => s.turn)) === "[true,false,false]");
check("upload: signers carry no signature column", A?.signers.every((s) => !("signature" in s)));

const before = counts();
check("not a PDF: 400, nothing stored", (await send({ file: new TextEncoder().encode("hello, not a pdf"), name: "x.pdf" })).status === 400 && counts() === before);
check("no file: 400", (await send({ file: null })).status === 400);
const eleven = Array.from({ length: 11 }, (_, i) => ({ name: `Signer ${i + 1}` }));
check("11 signers: 400; no signers: 400", (await send({ signers: eleven })).status === 400 && (await send({ signers: [] })).status === 400
  && (await send({ signers: "not json" })).status === 400 && (await send({ signers: null })).status === 400);
check("a bad email: 400", (await send({ signers: [{ name: "Lyn", email: "lyn at example" }] })).status === 400
  && (await send({ signers: [{ name: "Lyn", email: `${"a".repeat(200)}@x.test` }] })).status === 400);
check("signer without a name, name over 120, role over 60: 400", (await send({ signers: [{ email: "a@b.test" }] })).status === 400
  && (await send({ signers: [{ name: "n".repeat(121) }] })).status === 400 && (await send({ signers: [{ name: "Lyn", role: "r".repeat(61) }] })).status === 400);
check("no job, job over 40, no title, title over 150: 400", (await send({ job: "" })).status === 400 && (await send({ job: "j".repeat(41) })).status === 400
  && (await send({ title: null })).status === 400 && (await send({ title: "t".repeat(151) })).status === 400);
const big = new Uint8Array(10 * 1024 * 1024 + 1).fill(32); big.set(new TextEncoder().encode("%PDF-"));
check("PDF over 10 MB: 413", (await send({ file: big })).status === 413);
check("not a form: 415", (await call("/api/agreements", { method: "POST", body: { job: "C12-3" }, w: worker })).status === 415);
pulls = 0;
const flood = new ReadableStream({ pull(c) { if (++pulls > 40) c.close(); else c.enqueue(new Uint8Array(1024 * 1024).fill(32)); } });
const flooded = await worker.fetch(new Request(`${ORIGIN}/api/agreements`, { method: "POST", body: flood, duplex: "half",
  headers: { "Content-Type": "multipart/form-data; boundary=x", Cookie: `__Host-board_session=${ANN}` } }), env);
check("upload over 11 MB with no Content-Length: 413, stops reading", flooded.status === 413 && pulls <= 13);
check("nothing stored by the refused uploads", counts() === before);

check("signed out: 401", (await send({}, { session: null })).status === 401 && (await call("/api/agreements", { session: null, w: worker })).status === 401);
env.STAFF = JSON.stringify({ "ann@example.test": "Ann", "bob@example.test": "Bob" });
check("not on STAFF: 403", (await send({}, { session: CARA })).status === 403 && (await call(`/api/agreements/${AID}`, { session: CARA, w: worker })).status === 403);
env.STAFF = JSON.stringify(STAFF);
check("upload from another site: 403, nothing stored", (await send({}, { origin: "https://evil.example" })).status === 403 && counts() === before);
check("void from another site: 403", (await call(`/api/agreements/${AID}/void`, { method: "POST", body: { reason: "x" }, origin: "https://evil.example", w: worker })).status === 403);

// list: one job's (newest first), or everything out or declined
const B = (await send({ title: "Licence, Glebe Farm", signers: [{ name: "Lyn Landlord" }] })).json?.agreement;
const C = (await send({ job: "C99-1", title: "Other job", signers: [{ name: "Ola" }] })).json?.agreement;
const D = (await send({ job: "C99-1", title: "Done one", signers: [{ name: "Pat" }] })).json?.agreement;
sql.prepare("UPDATE envelopes SET status = 'completed', completed_at = ? WHERE id = ?").run(new Date().toISOString(), D.id);
sql.prepare("UPDATE signers SET status = 'signed', signed_at = ?, typed_name = 'Pat', signature = 'data:image/png;base64,AAAA' WHERE envelope_id = ?").run(new Date().toISOString(), D.id);
r = await call("/api/agreements?job=C12-3", { w: worker });
check("list by job: that job's only, newest first, with signers", r.status === 200
  && JSON.stringify(r.json?.agreements.map((a) => a.id)) === JSON.stringify([B.id, AID])
  && r.json.agreements[1].signers.length === 3 && r.json.agreements[0].signers.length === 1);
r = await call("/api/agreements?job=C99-1", { w: worker });
check("list by job includes completed ones", JSON.stringify(r.json?.agreements.map((a) => a.id)) === JSON.stringify([D.id, C.id])
  && r.json.agreements[0].signers.every((s) => !("signature" in s) && s.link === null && s.turn === false));
r = await call("/api/agreements", { w: worker });
check("default list: out or declined only, newest first", r.status === 200
  && JSON.stringify(r.json?.agreements.map((a) => a.id)) === JSON.stringify([C.id, B.id, AID]));
check("list: an empty job ref is refused", (await call("/api/agreements?job=", { w: worker })).status === 400);

// one agreement: signatures and the audit trail
sql.prepare("UPDATE signers SET status = 'signed', signed_at = ?, typed_name = 'Lyn Landlord', signature = 'data:image/png;base64,SIG1', ip = '203.0.113.9' WHERE envelope_id = ? AND position = 1").run(new Date().toISOString(), AID);
sql.prepare("INSERT INTO events (envelope_id, at, who, what, ip) VALUES (?, ?, 'Lyn Landlord', 'signed', '203.0.113.9')").run(AID, new Date().toISOString());
r = await call(`/api/agreements/${AID}`, { w: worker });
const s1 = r.json?.agreement?.signers[0], s2 = r.json?.agreement?.signers[1];
check("detail: signers include signature", r.status === 200 && s1?.signature === "data:image/png;base64,SIG1" && "signature" in s2 && s2.signature === null);
check("detail: events in order, {at, who, what, ip}", JSON.stringify(r.json?.events.map((e) => e.what)) === '["created","signed"]'
  && r.json.events[1].ip === "203.0.113.9" && Object.keys(r.json.events[0]).sort().join() === "at,ip,what,who");
check("after signer 1 signs: turn moves to 2, signer 1 has no link", s1?.turn === false && s1?.link === null
  && s2?.turn === true && linkRe(2).test(s2?.link) && r.json.agreement.signers[2].turn === false && linkRe(3).test(r.json.agreement.signers[2].link));
check("detail: unknown or odd id 404", (await call("/api/agreements/00000000-0000-4000-8000-000000000000", { w: worker })).status === 404
  && (await call("/api/agreements/not-a-uuid", { w: worker })).status === 404 && (await call(`/api/agreements/${AID}/nope`, { w: worker })).status === 404);
check("wrong methods: 405", (await call("/api/agreements", { method: "DELETE", w: worker })).status === 405
  && (await call(`/api/agreements/${AID}`, { method: "POST", body: {}, w: worker })).status === 405
  && (await call(`/api/agreements/${AID}/void`, { w: worker })).status === 405);

// the original PDF
r = await worker.fetch(new Request(`${ORIGIN}/api/agreements/${AID}/document.pdf`, { headers: { Cookie: `__Host-board_session=${ANN}` } }), env);
const got = Buffer.from(await r.arrayBuffer());
check("document.pdf: the exact bytes, application/pdf, as an attachment with a safe name", r.status === 200 && got.equals(Buffer.from(PDF))
  && r.headers.get("content-type") === "application/pdf" && r.headers.get("content-disposition") === 'attachment; filename="FBT Glebe Farm.pdf"'
  && r.headers.get("x-content-type-options") === "nosniff");
const E = (await send({ name: "bad\"name;\r\n../é.pdf", signers: [{ name: "Q" }] })).json?.agreement;
r = await worker.fetch(new Request(`${ORIGIN}/api/agreements/${E.id}/document.pdf`, { headers: { Cookie: `__Host-board_session=${ANN}` } }), env);
check("document.pdf: odd file names made safe", /^attachment; filename="[A-Za-z0-9 ._-]+\.pdf"$/.test(r.headers.get("content-disposition") || ""));
env.FILES.map.delete(`pdf:${E.id}`);
check("document.pdf missing from KV: 503", (await call(`/api/agreements/${E.id}/document.pdf`, { w: worker })).status === 503);

// void
const voidIt = (id, body) => call(`/api/agreements/${id}/void`, { method: "POST", body, w: worker });
check("void needs a reason, up to 500", (await voidIt(B.id, {})).status === 400 && (await voidIt(B.id, { reason: "  " })).status === 400
  && (await voidIt(B.id, { reason: "r".repeat(501) })).status === 400);
r = await voidIt(B.id, { reason: "Wrong rent figure", by: "Mallory" });
check("void: out -> voided, by the sign-in, links gone", r.status === 200 && r.json?.agreement.status === "voided"
  && r.json.agreement.voided_by === "Ann" && r.json.agreement.void_reason === "Wrong rent figure" && r.json.agreement.voided_at
  && r.json.agreement.signers.every((s) => s.link === null && s.turn === false));
check("void: a 'voided' event", rows("SELECT who FROM events WHERE envelope_id = ? AND what = 'voided'", B.id).map((e) => e.who).join() === "Ann");
check("void twice: 409", (await voidIt(B.id, { reason: "again" })).status === 409);
check("void a completed agreement: 409, unchanged", (await voidIt(D.id, { reason: "no" })).status === 409
  && rows("SELECT status FROM envelopes WHERE id = ?", D.id)[0].status === "completed");
sql.prepare("UPDATE envelopes SET status = 'declined' WHERE id = ?").run(C.id);
check("void a declined agreement: allowed", (await voidIt(C.id, { reason: "Tenant declined; sending a new one" })).json?.agreement?.status === "voided");
check("void an unknown agreement: 404", (await voidIt("00000000-0000-4000-8000-000000000000", { reason: "x" })).status === 404);
check("default list leaves voided ones out", JSON.stringify((await call("/api/agreements", { w: worker })).json?.agreements.map((a) => a.id)) === JSON.stringify([E.id, AID]));
r = await call("/api/agreements?status=all", { w: worker });
check("status=all (Banks-E-Sign): every agreement, voided and completed too, newest first", r.status === 200
  && r.json?.agreements.length === rows("SELECT COUNT(*) AS n FROM envelopes")[0].n
  && ["voided", "completed", "out"].every((st) => r.json.agreements.some((x) => x.status === st))
  && r.json.agreements.every((x, k, all) => k === 0 || all[k - 1].created_at >= x.created_at));
check("status=anything else: 400", (await call("/api/agreements?status=open", { w: worker })).status === 400);

// downloaded
const dl = (id) => call(`/api/agreements/${id}/downloaded`, { method: "POST", body: {}, w: worker });
check("downloaded on an agreement not yet signed by everyone: 409", (await dl(AID)).status === 409 && (await dl(B.id)).status === 409);
r = await dl(D.id);
check("downloaded on a completed one: ok and a 'downloaded' event by the sign-in", r.status === 200 && r.json?.ok === true
  && rows("SELECT who FROM events WHERE envelope_id = ? AND what = 'downloaded'", D.id).map((e) => e.who).join() === "Ann");
check("downloaded needs JSON: 415", (await call(`/api/agreements/${D.id}/downloaded`, { method: "POST", raw: "x", type: "text/plain", w: worker })).status === 415);

// expired: no links, nobody's turn
sql.prepare("UPDATE envelopes SET expires_at = ? WHERE id = ?").run(new Date(Date.now() - 1000).toISOString(), AID);
r = await call(`/api/agreements/${AID}`, { w: worker });
check("past expires_at: expired, no links, nobody's turn", r.json?.agreement.expired === true
  && r.json.agreement.signers.every((s) => s.link === null && s.turn === false));
// end to end: the board sends an agreement, each signer signs through the sign Worker (desk/sign) using the
// link the board gave, sharing the same D1, KV and LINK_KEY; the board then sees it completed
{
  const signWorker = (await import("../sign/src/index.js")).default;
  const out = await send({ job: "C77-1", title: "End to end lease" });
  const E = out.json?.agreement;
  const viaSign = async (link, suffix = "", init = {}) => {
    const u = new URL(link + suffix);
    const req = new Request(u.href, { headers: { "CF-Connecting-IP": "198.51.100.9", "User-Agent": "E2E/1.0", ...(init.headers || {}) }, ...init });
    Object.defineProperty(req, "cf", { value: { country: "GB" } });
    return signWorker.fetch(req, env);
  };
  let allOk = !!E;
  for (const s of E?.signers || []) {
    const now = (await call(`/api/agreements/${E.id}`, { w: worker })).json.agreement.signers.find((x) => x.position === s.position);
    const page = await viaSign(now.link);
    const pdf = await viaSign(now.link, "/document.pdf");
    const signed = await viaSign(now.link, "/sign", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ typed_name: s.name, read: true, consent: true, signature: null }) });
    allOk &&= page.status === 200 && pdf.status === 200 && Buffer.from(await pdf.arrayBuffer()).equals(Buffer.from(PDF))
      && signed.status === 200 && now.turn === true;
  }
  const done = (await call(`/api/agreements/${E?.id}`, { w: worker })).json;
  check("end to end: board link opens on the sign Worker, everyone signs in turn, board shows it completed",
    allOk && done?.agreement.status === "completed" && done.agreement.signers.every((s) => s.status === "signed" && s.link === null)
    && done.events.filter((e) => e.what === "signed").length === 3 && done.events.some((e) => e.what === "completed"));
}
// ---------------------------------------------------------------- client forms and site visit notes (report packs)
{
  const PID = "C150-4|planning_statement";
  const Q = (id, o) => ({ id, q: `${id}?`, hint: `${id} hint`, ...o });
  addItem({ TaskId: `_report|${PID}`, BoardDate: "_reports", Title: "Pack", Task: JSON.stringify({ report: "Planning Statement", client: "Bleasdale Farm Foods",
    due: "2027-01-15", photos: [], questions: [
      Q("site", { status: "found", who: "office", answer: "Bleasdale" }),
      Q("cafe", { status: "ask", who: "client" }),
      Q("hours", { status: "ask", who: "client", answer: "[check] 9 to 5", source: "Master spreadsheet" }),
      Q("staff", { status: "ask", who: "client" }),
      Q("goods", { status: "ask", who: "client" }),
      Q("use", { status: "found", who: "client", answer: "Lambing", source: "Firm standard answers" }),
      Q("fee", { status: "ask", who: "client", judgement: true }),
      Q("done", { status: "ask", who: "client" }),
      Q("gone", { status: "ask", who: "client" }),
      Q("old", { group: "client" }),
      Q("tenure", { status: "ask", who: "office", get: [{ from: "evidence" }, { from: "client_form" }] }),
      Q("office", { status: "ask", who: "office", get: [{ from: "evidence" }] }),
    ] }), Notes: JSON.stringify({ answers: { done: { answer: "Yes", ticked: true }, gone: { answer: "", na: true }, staff: { answer: "Two" } } }) });
  const formUrl = `/api/reports/${encodeURIComponent(PID)}/form`;
  const makeForm = (body = {}, opts = {}) => call(formUrl, { method: "POST", body, w: worker, ...opts });
  const fmac = (id) => createHmac("sha256", LINK_KEY).update(`form/${id}`).digest("base64url").slice(0, 32);

  check("client form: no session 401, from another site 403, not JSON 415, unknown pack 404, odd address 400",
    (await makeForm({}, { session: null })).status === 401 && (await makeForm({}, { origin: "https://evil.example" })).status === 403
    && (await call(formUrl, { method: "POST", raw: "x", type: "text/plain", w: worker })).status === 415
    && (await call(`/api/reports/${encodeURIComponent("C7-1|class_q")}/form`, { method: "POST", body: {}, w: worker })).status === 404
    && (await call("/api/reports/..%2Fx/form", { method: "POST", body: {}, w: worker })).status === 400
    && (await call(formUrl, { w: worker })).status === 405 && rows("SELECT COUNT(*) AS n FROM forms")[0].n === 0);
  const savedDb = env.DB; delete env.DB;
  check("client form without D1: 503 with a plain message", (await makeForm()).status === 503);
  env.DB = savedDb;

  r = await makeForm();
  const F = r.json?.form, link = r.json?.link;
  const row = F && rows("SELECT * FROM forms WHERE id = ?", F.id)[0];
  const qs = row ? JSON.parse(row.questions) : [];
  check("client form: 201, link on the sign site is /f/{id}/{HMAC-SHA256(LINK_KEY, form/id)}", r.status === 201 && F?.status === "open"
    && link === `${SIGN}/f/${F.id}/${fmac(F.id)}` && F.created_by === "Ann" && F.submitted_at === null);
  check("client form: questions are who client or listing client_form, no judgement, not ticked or n/a (old group client too), in order",
    qs.map((q) => q.id).join(",") === "cafe,hours,staff,goods,use,old,tenure" && row.pack_id === PID && row.job_ref === "C150-4"
    && row.report === "Planning Statement" && row.client_name === "Bleasdale Farm Foods" && row.created_by === "Ann");
  check("client form: master and firm answers start filled in ([check] taken off); a staff answer is held back, marked", qs.find((q) => q.id === "staff").start === ""
    && /^[0-9a-f]{8}$/.test(qs.find((q) => q.id === "staff").was || "") && !("was" in qs.find((q) => q.id === "hours"))
    && qs.find((q) => q.id === "hours").start === "9 to 5" && qs.find((q) => q.id === "use").start === "Lambing"
    && qs.find((q) => q.id === "cafe").start === "" && qs.find((q) => q.id === "cafe").hint === "cafe hint");
  r = await makeForm();
  check("client form: asked again, the same open form and link (200)", r.status === 200 && r.json?.form.id === F.id && r.json.link === link
    && rows("SELECT COUNT(*) AS n FROM forms")[0].n === 1);
  check("client form: nothing was emailed", world.sent.length === 0);

  // the client answers on the sign Worker, which shares the D1 database and LINK_KEY
  const signWorker = (await import("../sign/src/index.js")).default;
  const viaSign = (path, init = {}) => {
    const req = new Request(new URL(path, SIGN).href, { ...init, headers: { "CF-Connecting-IP": "198.51.100.20", "User-Agent": "Phone/2.0", ...(init.headers || {}) } });
    Object.defineProperty(req, "cf", { value: { country: "GB" } });
    return signWorker.fetch(req, env);
  };
  const answer = (answers) => viaSign(new URL(link).pathname + "/save", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ answers }) });
  check("form page opens from the board's link; a wrong mac is 404", (await viaSign(new URL(link).pathname)).status === 200
    && (await viaSign(`/f/${F.id}/${"x".repeat(32)}`)).status === 404);

  // staff tick "cafe" and change "goods" after the form went out; then the client answers everything
  r = await rp(PID, { action: "pack", pack_state: { answers: { done: { answer: "Yes", ticked: true }, gone: { answer: "", na: true }, staff: { answer: "Two" },
    cafe: { answer: "30 seats", ticked: true }, goods: { answer: "Lamb and beef (Luke)", ticked: false } } } });
  const saved = await answer({ cafe: "40 seats", hours: "9 to 5", staff: "Three full-time", goods: "Cheese", use: "Straw store since 2023", old: "  ", nope: "x" });
  check("client saves answers: 200, stored with when, IP and browser", saved.status === 200
    && JSON.parse(rows("SELECT answers FROM forms WHERE id = ?", F.id)[0].answers).staff === "Three full-time"
    && !!rows("SELECT submitted_at FROM forms WHERE id = ?", F.id)[0].submitted_at
    && rows("SELECT ip FROM forms WHERE id = ?", F.id)[0].ip === "198.51.100.20" && rows("SELECT user_agent FROM forms WHERE id = ?", F.id)[0].user_agent === "Phone/2.0");

  r = await call("/api/reports", { w: worker });
  const P = r.json?.reports.find((x) => x.id === PID), A2 = P?.pack_state.answers || {};
  check("reports: client answers merged unticked, from the client form, with when", A2.staff?.answer === "Three full-time" && A2.staff.ticked === false
    && A2.staff.from === "client form" && !!A2.staff.at && A2.use?.answer === "Straw store since 2023" && A2.use.from === "client form");
  check("merge never overwrites a staff tick", A2.cafe?.answer === "30 seats" && A2.cafe.ticked === true && !A2.cafe.from);
  check("merge keeps an answer staff changed after the form went out", A2.goods?.answer === "Lamb and beef (Luke)" && !A2.goods.from);
  check("merge skips a client answer that only repeats the starting value, blanks and unknown questions", !A2.hours && !A2.old && !A2.nope
    && A2.done?.ticked === true && A2.gone?.na === true);
  check("reports: client_form says who sent it, when, and how many were answered", P?.client_form?.id === F.id && P.client_form.created_by === "Ann"
    && !!P.client_form.submitted_at && P.client_form.questions === 7 && P.client_form.answered === 5 && !("link" in P.client_form) && !("answers" in P.client_form));
  check("other packs: client_form null", r.json.reports.find((x) => x.id === "C5-1|class_q")?.client_form === null);
  // the client changes an answer: the merged copy that staff saved is updated, a ticked one still is not
  await rp(PID, { action: "pack", pack_state: { answers: A2 } });
  await answer({ staff: "Four full-time", cafe: "50 seats" });
  r = await call("/api/reports", { w: worker });
  const A3 = r.json?.reports.find((x) => x.id === PID)?.pack_state.answers || {};
  check("a newer client answer replaces the earlier client one, never a ticked one", A3.staff?.answer === "Four full-time" && A3.cafe?.answer === "30 seats");

  // site visit notes: kept by the save, with a size limit
  const notes = "Shed sound.\r\nOwner says lambing until 2023.";
  r = await rp(PID, { action: "pack", pack_state: { answers: {}, visit_notes: notes } });
  check("visit notes saved (line ends made plain) and come back", r.status === 200 && r.json?.pack_state.visit_notes === "Shed sound.\nOwner says lambing until 2023."
    && (await call("/api/reports", { w: worker })).json.reports.find((x) => x.id === PID).pack_state.visit_notes === "Shed sound.\nOwner says lambing until 2023.");
  check("visit notes: over 20,000 characters 413; not text 400; blank not kept", (await rp(PID, { action: "pack", pack_state: { visit_notes: "x".repeat(20001) } })).status === 413
    && (await rp(PID, { action: "pack", pack_state: { visit_notes: 5 } })).status === 400
    && !("visit_notes" in (await rp(PID, { action: "pack", pack_state: { visit_notes: "   " } })).json.pack_state)
    && (await rp(PID, { action: "pack", pack_state: { visit_notes: "y".repeat(20000) } })).status === 200);

  // staff close the form: the client can no longer save; a new link makes a new form
  r = await makeForm({ action: "close" });
  check("close: form closed by the sign-in", r.status === 200 && r.json?.form.status === "closed" && r.json.form.closed_by === "Ann" && !!r.json.form.closed_at);
  const late = await answer({ staff: "Five" });
  check("closed form: the client's save is refused (409) and the page says closed", late.status === 409
    && (await (await viaSign(new URL(link).pathname)).text()).includes("This form is closed")
    && JSON.parse(rows("SELECT answers FROM forms WHERE id = ?", F.id)[0].answers).staff === "Four full-time");
  r = await makeForm({ action: "bogus" });
  check("odd action: 400", r.status === 400);
  r = await makeForm();
  check("after closing, Copy client form link makes a new form", r.status === 201 && r.json?.form.id !== F.id && rows("SELECT COUNT(*) AS n FROM forms")[0].n === 2);
}
// ---------------------------------------------------------------- client forms: only safe starting values, never the agent's note
{
  const PID = "C151-1|planning_statement";
  const Q = (id, o) => ({ id, q: `${id}?`, hint: `${id} hint`, status: "found", who: "client", ...o });
  addItem({ TaskId: `_report|${PID}`, BoardDate: "_reports", Title: "Pack", Task: JSON.stringify({ report: "Planning Statement", client: "Fell Farm",
    due: "2027-01-15", photos: [], questions: [
      Q("mail", { answer: "[check] Behind on rent", source: "Emails, 3 Dec 2026", note: "Staff only: arrears in the 3 Dec email" }),
      Q("doc", { answer: "Overdraft", source: "Documents: bank letter.pdf" }),
      Q("master", { answer: "12 ha", source: "Master spreadsheet", note: "Matches the job card" }),
      Q("card", { answer: "Bob Fell", source: "Job card" }),
      Q("firm", { answer: "Yes", source: "Firm standard answers" }),
      Q("earlier", { answer: "Agent words", source: "Emails" }),
      Q("kept", { answer: "Agent words", source: "Emails" }),
    ] }), Notes: JSON.stringify({ answers: { earlier: { answer: "Client words", from: "client form", at: "2026-12-01T10:00:00Z" },
      kept: { answer: "Agent words", ticked: false } } }) });
  const r1 = await call(`/api/reports/${encodeURIComponent(PID)}/form`, { method: "POST", body: {}, w: worker });
  const raw1 = r1.json?.form ? rows("SELECT questions FROM forms WHERE id = ?", r1.json.form.id)[0].questions : "";
  const fq = raw1 ? JSON.parse(raw1) : [], by = (id) => fq.find((q) => q.id === id) || {};
  check("client form: an answer from emails or documents starts blank", r1.status === 201 && by("mail").start === "" && by("doc").start === ""
    && by("kept").start === "");
  check("client form: master, job card, firm standard and earlier client form answers keep their starting value", by("master").start === "12 ha"
    && by("card").start === "Bob Fell" && by("firm").start === "Yes" && by("earlier").start === "Client words");
  check("client form: the agent's note never reaches the form row, only the hint", !raw1.includes("Staff only") && !raw1.includes("Matches the job card")
    && !raw1.includes("Behind on rent") && !raw1.includes("Overdraft") && fq.every((q) => !("note" in q)) && by("mail").hint === "mail hint");
  // the client answers a held-back question: merged, as staff had not changed it
  const signWorker = (await import("../sign/src/index.js")).default;
  const path = new URL(r1.json.link).pathname + "/save";
  const req = new Request(new URL(path, SIGN).href, { method: "POST", headers: { "Content-Type": "application/json", "CF-Connecting-IP": "198.51.100.21" },
    body: JSON.stringify({ answers: { mail: "Paid up now", kept: "All paid" } }) });
  Object.defineProperty(req, "cf", { value: { country: "GB" } });
  await signWorker.fetch(req, env);
  const A = (await call("/api/reports", { w: worker })).json?.reports.find((x) => x.id === PID)?.pack_state.answers || {};
  check("merge: a client answer to a held-back question replaces the unchanged agent answer", A.mail?.answer === "Paid up now" && A.mail.from === "client form"
    && A.kept?.answer === "All paid");
}
// ---------------------------------------------------------------- client forms: a question with `only` that does not apply
{
  const make = async (n, frame, extra = {}) => {
    const PID = `C${n}-1|planning_statement`;
    const Q = (id, o) => ({ id, q: `${id}?`, status: "ask", who: "client", ...o });
    addItem({ TaskId: `_report|${PID}`, BoardDate: "_reports", Title: "Pack", Task: JSON.stringify({ report: "Planning Statement", client: "Fell Farm",
      due: "2027-01-15", photos: [], questions: [
        { id: "frame", q: "frame?", who: "surveyor", judgement: true, options: ["New", "Built"], pick: "many" },
        Q("built", { only: { frame: ["Built"] } }), Q("plain", {}), Q("orphan", { only: { nope: ["x"] } }),
      ], ...extra }), Notes: JSON.stringify({ answers: frame ? { frame } : {} }) });
    const res = await call(`/api/reports/${encodeURIComponent(PID)}/form`, { method: "POST", body: {}, w: worker });
    return res.json?.form ? JSON.parse(rows("SELECT questions FROM forms WHERE id = ?", res.json.form.id)[0].questions).map((q) => q.id).join(",") : res.status;
  };
  check("client form only: other still open (no answer, or unticked) leaves it out", await make(161) === "plain,orphan"
    && await make(162, { answer: "Built", ticked: false }) === "plain,orphan");
  check("client form only: ticked answer with the option asks it, without leaves it out", await make(163, { answer: "New; Built", ticked: true }) === "built,plain,orphan"
    && await make(164, { answer: "New", ticked: true }) === "plain,orphan");
  check("client form only: other not applicable asks it", await make(165, { answer: "", na: true }) === "built,plain,orphan");
}
// ---------------------------------------------------------------- signing emails (desk/sign/README.md "Emailing signers")
{
  const MAIL_SCOPE = "openid profile email offline_access https://graph.microsoft.com/Mail.Send https://graph.microsoft.com/Files.ReadWrite.All";
  const MAIL_REFRESH = "offline_access https://graph.microsoft.com/Mail.Send";
  const MAIL_KEY = "mail-key-for-tests-".repeat(3);
  env.MAIL_KEY = MAIL_KEY;
  const tokens = () => rows("SELECT * FROM mail_tokens ORDER BY email");
  const tokenOf = (email) => tokens().find((t) => t.email === email);
  const openTok = async (sealed) => {
    const [iv, ct] = sealed.split(".");
    const key = await crypto.subtle.importKey("raw", createHash("sha256").update(MAIL_KEY).digest(), "AES-GCM", false, ["decrypt"]);
    return new TextDecoder().decode(await crypto.subtle.decrypt({ name: "AES-GCM", iv: Buffer.from(iv, "base64url") }, key, Buffer.from(ct, "base64url")));
  };
  const ukDate = (iso) => new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "Europe/London" }).format(new Date(iso));
  // The HTML body as plain words: paragraphs -> blank lines, <br> -> new line, tags dropped, entities read back.
  const words = (html) => html.replace(/<br>/g, "\n").replace(/<\/p>\n<p>/g, "\n\n").replace(/<[^>]+>/g, "")
    .replace(/&#(\d+);/g, (_, c) => String.fromCharCode(Number(c)));
  const readme = ({ first, opening, link, date, sender }) => [`Hi ${first},`, opening, `You can read and sign it online here: ${link}`,
    "It only takes a couple of minutes: read the document, tick to confirm, type your name and, if you like, draw your signature. "
      + `The link is personal to you, so please do not forward it. It works until ${date}.`,
    "If anything needs changing, or you have any questions, just reply to this email.", "Kind regards,", `${sender}\nBanks Chartered Surveyors`].join("\n\n");
  const TWO = [{ name: "Lyn Landlord", email: "lyn@example.test", role: "Landlord" }, { name: "Tom Tenant", email: "tom@example.test", role: "Tenant" }];
  const emailIt = (id, pos, opts = {}) => call(`/api/agreements/${id}/email/${pos}`, { method: "POST", body: {}, w: worker, ...opts });
  const failed = (id) => rows("SELECT who FROM events WHERE envelope_id = ? AND what = 'email_failed'", id).map((e) => e.who).join();
  const emailedEv = (id) => rows("SELECT who FROM events WHERE envelope_id = ? AND what = 'emailed'", id).map((e) => e.who).join();
  logs.length = 0;

  // Connect your Outlook
  r = await raw("/auth/login?mail=1&next=%2F%23sign", { w: worker });
  const mq = new URL(r.location).searchParams;
  check("mail login: authorize URL asks for offline_access, Mail.Send and Files.ReadWrite.All", r.status === 302 && mq.get("scope") === MAIL_SCOPE
    && mq.get("prompt") === "select_account" && mq.get("code_challenge_method") === "S256");
  r = await call("/api/mail", { w: worker });
  check("GET /api/mail before connecting: not connected, connect_url back to /#sign", r.status === 200 && r.json?.connected === false
    && r.json.connect_url === "/auth/login?mail=1&next=%2F%23sign");
  check("GET /api/mail: connect_url carries ?next=, made safe", (await call("/api/mail?next=%2Fjobs%3Fref%3DC1-1%23sign", { w: worker })).json?.connect_url
    === "/auth/login?mail=1&next=%2Fjobs%3Fref%3DC1-1%23sign" && (await call("/api/mail?next=%2F%2Fevil.example", { w: worker })).json?.connect_url
    === "/auth/login?mail=1&next=%2F");
  check("GET /api/mail: POST 405, signed out 401", (await call("/api/mail", { method: "POST", body: {}, w: worker })).status === 405
    && (await call("/api/mail", { session: null, w: worker })).status === 401);

  si = await signIn({ w: worker });
  check("ordinary sign-in: openid profile email only, nothing stored", !!si.session && world.codeBodies.at(-1).scope === "openid profile email"
    && tokens().length === 0);
  si = await signIn({ w: worker, mail: true, next: "/#sign", grantScope: "openid profile email" });
  check("mail sign-in without Mail.Send granted: signed in, nothing stored", !!si.session && tokens().length === 0);
  si = await signIn({ w: worker, mail: true, next: "/#sign" });
  const annRow = tokenOf("ann@example.test");
  check("mail sign-in: the same scope in the token request, back to next", !!si.session && si.back.location === "/#sign"
    && world.codeBodies.at(-1).scope === MAIL_SCOPE);
  check("mail sign-in: refresh token stored for the sign-in email and STAFF name, AES-GCM encrypted", tokens().length === 1 && annRow?.name === "Ann"
    && /^[\w-]{16}\.[\w-]{20,}$/.test(annRow.refresh_token) && !annRow.refresh_token.includes("rt-")
    && (await openTok(annRow.refresh_token)) === `rt-${world.rtN}` && !!annRow.updated_at);
  sql.exec("ALTER TABLE mail_tokens RENAME TO mail_tokens_away");
  si = await signIn({ w: worker, mail: true, email: "bob@example.test" });
  sql.exec("ALTER TABLE mail_tokens_away RENAME TO mail_tokens");
  check("storing the token fails: the sign-in still works", !!si.session && si.back.status === 302 && tokens().length === 1);
  env.MAIL_KEY = "short";
  si = await signIn({ w: worker, mail: true, email: "bob@example.test" });
  env.MAIL_KEY = MAIL_KEY;
  check("MAIL_KEY under 32 characters: signed in, nothing stored", !!si.session && tokens().length === 1);
  const BOB = si.session;
  check("GET /api/mail after connecting: connected (and only for that person)", (await call("/api/mail", { w: worker })).json?.connected === true
    && (await call("/api/mail", { session: BOB, w: worker })).json?.connected === false);

  // POST /api/agreements with notify=email: signer 1 emailed at once
  let sent = world.sent.length;
  r = await send({ notify: "email", signers: TWO });
  const M = r.json?.agreement, m1 = world.sent.at(-1), msg = m1?.message || {}, html = msg.body?.content || "";
  check("notify email: 201, notify and sender_email stored", r.status === 201 && M.notify === "email" && M.sender_email === "ann@example.test");
  check("notify email: signer 1 emailed from the sender's own mailbox, saved to Sent items", world.sent.length === sent + 1
    && m1.from === "ann@example.test" && m1.saveToSentItems === true && msg.toRecipients?.length === 1
    && msg.toRecipients[0].emailAddress.address === "lyn@example.test" && msg.toRecipients[0].emailAddress.name === "Lyn Landlord");
  check("email: subject 'Please sign: {title}', HTML, 'Hi Lyn,', the link, the date", msg.subject === "Please sign: Farm business tenancy, Glebe Farm"
    && msg.body?.contentType === "HTML" && html.includes("<p>Hi Lyn,</p>") && html.includes(`<a href="${M.signers[0].link}">${M.signers[0].link}</a>`)
    && html.includes(`It works until ${ukDate(M.expires_at)}.`) && /^\d{1,2} [A-Z][a-z]+ \d{4}$/.test(ukDate(M.expires_at)));
  check("email: exactly the README's words", words(html) === readme({ first: "Lyn", link: M.signers[0].link, date: ukDate(M.expires_at), sender: "Ann",
    opening: "Please find attached Farm business tenancy, Glebe Farm from Banks Chartered Surveyors for your signature." }));
  check("email: the small PDF attached", msg.attachments?.length === 1 && msg.attachments[0]["@odata.type"] === "#microsoft.graph.fileAttachment"
    && msg.attachments[0].name === "FBT Glebe Farm.pdf" && msg.attachments[0].contentType === "application/pdf"
    && Buffer.from(msg.attachments[0].contentBytes, "base64").equals(Buffer.from(PDF)));
  const rb = world.refreshBodies.at(-1) || {};
  check("email: refresh token swapped (Mail.Send only, app secret), the rotated one kept", rb.grant_type === "refresh_token" && rb.scope === MAIL_REFRESH
    && rb.client_secret === "secret-1" && tokenOf("ann@example.test").refresh_token !== annRow.refresh_token
    && world.refresh.has(await openTok(tokenOf("ann@example.test").refresh_token)) && !world.refresh.has(await openTok(annRow.refresh_token)));
  check("answer: signer 1 emailed_at set, no error; signer 2 not yet", !!M.signers[0].emailed_at && M.signers[0].email_error === null
    && M.signers[1].emailed_at === null && M.signers[1].email_error === null);
  check("event: emailed, who = the signer", emailedEv(M.id) === "Lyn Landlord" && failed(M.id) === "");
  r = await call(`/api/agreements?job=C12-3`, { w: worker });
  const d = await call(`/api/agreements/${M.id}`, { w: worker });
  check("list and detail signer rows carry emailed_at and email_error", r.json?.agreements.every((a) => a.signers.every((s) => "emailed_at" in s && "email_error" in s))
    && !!d.json?.agreement.signers[0].emailed_at && "email_error" in d.json.agreement.signers[1]);

  // notify: default, none, odd; a missing email
  const before = counts();
  r = await send({ notify: null, signers: [{ name: "Lyn", email: "lyn@example.test" }, { name: "Tom Tenant" }] });
  check("notify left out means email: a signer without email is 400, nothing stored", r.status === 400
    && r.json?.error === "Signer 2 needs an email address, or untick Email signers." && counts() === before);
  check("notify email, signer without email: 400", (await send({ notify: "email", signers: [{ name: "Lyn" }] })).json?.error
    === "Signer 1 needs an email address, or untick Email signers.");
  check("notify must be email or none: 400", (await send({ notify: "sms", signers: TWO })).status === 400 && counts() === before);
  sent = world.sent.length;
  r = await send({ notify: "none", signers: TWO });
  check("notify none: created, nothing emailed", r.status === 201 && r.json.agreement.notify === "none" && world.sent.length === sent
    && r.json.agreement.signers.every((s) => s.emailed_at === null && s.email_error === null) && emailedEv(r.json.agreement.id) + failed(r.json.agreement.id) === "");
  const NONE = r.json.agreement;
  check("resend on an agreement sent without emails: 409", (await emailIt(NONE.id, 1)).status === 409 && world.sent.length === sent);

  // attachment only up to 2 MB
  const sized = (n) => { const b = new Uint8Array(n).fill(32); b.set(new TextEncoder().encode("%PDF-1.7\n")); return b; };
  r = await send({ notify: "email", signers: TWO, title: "Exactly two", file: sized(2 * 1024 * 1024) });
  check("PDF of exactly 2 MB: attached", r.status === 201 && Buffer.from(world.sent.at(-1).message.attachments?.[0]?.contentBytes || "", "base64").length === 2 * 1024 * 1024);
  r = await send({ notify: "email", signers: TWO, title: "Big lease", file: sized(2 * 1024 * 1024 + 1) });
  const bm = world.sent.at(-1).message;
  check("PDF over 2 MB: emailed without an attachment, 'ready for your signature'", r.status === 201 && bm.subject === "Please sign: Big lease"
    && !("attachments" in bm) && bm.body.content.includes("<p>Please find Big lease from Banks Chartered Surveyors ready for your signature.</p>")
    && !bm.body.content.includes("attached") && !!r.json.agreement.signers[0].emailed_at);

  // HTML escaping
  r = await send({ notify: "email", signers: [{ name: "<i>Al</i> \"Ox\"", email: "al@example.test" }], title: "Lease <b>bold</b> & 'co'" });
  const xm = world.sent.at(-1).message;
  check("every value escaped in the HTML; subject is plain text", r.status === 201 && xm.subject === "Please sign: Lease <b>bold</b> & 'co'"
    && xm.body.content.includes("Lease &#60;b&#62;bold&#60;/b&#62; &#38; &#39;co&#39;") && xm.body.content.includes("<p>Hi &#60;i&#62;Al&#60;/i&#62;,</p>")
    && !/<b>|<i>/.test(xm.body.content));

  // a sender who has not connected Outlook
  sent = world.sent.length;
  r = await send({ notify: "email", signers: TWO }, { session: BOB });
  const NB = r.json?.agreement;
  check("sender not connected: agreement created, signer 1 email_error 'connect', nothing sent", r.status === 201 && NB.sender_email === "bob@example.test"
    && NB.signers[0].email_error === "connect" && NB.signers[0].emailed_at === null && world.sent.length === sent);
  check("event: email_failed, who = the signer", failed(NB.id) === "Lyn Landlord" && emailedEv(NB.id) === "");
  check("resend: not their turn 409; no such signer 404; odd position 404; GET 405; not JSON 415", (await emailIt(NB.id, 2)).status === 409
    && (await emailIt(NB.id, 9)).status === 404 && (await emailIt(NB.id, 0)).status === 404 && (await emailIt(NB.id, "x")).status === 404
    && (await call(`/api/agreements/${NB.id}/email/1`, { w: worker })).status === 405
    && (await emailIt(NB.id, 1, { body: undefined, raw: "x", type: "text/plain" })).status === 415 && world.sent.length === sent);
  r = await emailIt(NB.id, 1);
  check("resend before connecting: 200, still 'connect'", r.status === 200 && r.json?.agreement.signers[0].email_error === "connect" && world.sent.length === sent
    && failed(NB.id) === "Lyn Landlord,Lyn Landlord");
  const BOB2 = (await signIn({ w: worker, mail: true, email: "bob@example.test" })).session;
  r = await emailIt(NB.id, 1);                       // Ann presses it; the email still goes from Bob's mailbox, the sender's
  check("resend after the sender connects: emailed from the sender's mailbox, error cleared", r.status === 200 && !!BOB2
    && r.json?.agreement.signers[0].emailed_at && r.json.agreement.signers[0].email_error === null
    && world.sent.length === sent + 1 && world.sent.at(-1).from === "bob@example.test" && emailedEv(NB.id) === "Lyn Landlord");

  // Graph refuses to send
  world.sendStatus = 500;
  r = await emailIt(NB.id, 1);
  check("sendMail fails: a short plain reason, event email_failed, nothing from Graph shown", r.status === 200
    && r.json?.agreement.signers[0].email_error === "Outlook is busy. Try again in a minute." && failed(NB.id) === "Lyn Landlord,Lyn Landlord,Lyn Landlord"
    && !r.text.includes("mail-at") && !logs.some((l) => l.includes("mail-at-secret")));
  world.sendStatus = 202;

  // the refresh token is refused (invalid_grant): forgotten, connect again
  world.invalidGrant = true;
  sent = world.sent.length;
  r = await send({ notify: "email", signers: TWO });
  world.invalidGrant = false;
  check("invalid_grant: agreement created, 'connect', the stored token deleted", r.status === 201 && r.json.agreement.signers[0].email_error === "connect"
    && !tokenOf("ann@example.test") && world.sent.length === sent && (await call("/api/mail", { w: worker })).json?.connected === false);
  const IG = r.json.agreement;
  sql.prepare("UPDATE mail_tokens SET refresh_token = ? WHERE email = 'bob@example.test'").run("AAAAAAAAAAAAAAAA.AAAAAAAAAAAAAAAAAAAAAAAA");
  r = await emailIt(NB.id, 1);
  check("a stored token that cannot be decrypted: deleted, 'connect'", r.json?.agreement.signers[0].email_error === "connect" && !tokenOf("bob@example.test"));
  await signIn({ w: worker, mail: true });            // Ann connects again
  await signIn({ w: worker, mail: true, email: "bob@example.test" });
  r = await emailIt(IG.id, 1);
  check("after connecting again: the resend works", r.json?.agreement.signers[0].emailed_at && r.json.agreement.signers[0].email_error === null);

  // MAIL_KEY not set: plain reason, agreement still made
  delete env.MAIL_KEY;
  r = await send({ notify: "email", signers: TWO });
  env.MAIL_KEY = MAIL_KEY;
  check("MAIL_KEY not set: created, 'Email is not set up yet'", r.status === 201 && r.json.agreement.signers[0].email_error === "Email is not set up yet. Ask Maxwell.");

  // /internal/next-signer (the sign Worker, after a signature)
  const THREE = [...TWO, { name: "Ann", email: "ann@example.test", role: "For Banks" }];
  const I = (await send({ notify: "email", signers: THREE, title: "Licence, Moss Farm" }, { session: BOB })).json.agreement;
  const nextSigner = (body, { key = LINK_KEY, method = "POST", path = "/internal/next-signer" } = {}) => raw(path, { w: worker, method,
    headers: { "Content-Type": "application/json", ...(key != null ? { "X-Internal-Key": key } : {}) }, body: method === "GET" ? undefined : JSON.stringify(body) });
  sql.prepare("UPDATE signers SET status = 'signed', signed_at = ? WHERE envelope_id = ? AND position = 1").run(new Date().toISOString(), I.id);
  sent = world.sent.length;
  check("internal: no key 404, wrong key 404, GET 404, other path 404, nothing sent", (await nextSigner({ id: I.id }, { key: null })).status === 404
    && (await nextSigner({ id: I.id }, { key: LINK_KEY.slice(0, -1) + "x" })).status === 404
    && (await nextSigner({ id: I.id }, { key: LINK_KEY + "x" })).status === 404
    && (await nextSigner({ id: I.id }, { method: "GET" })).status === 404
    && (await nextSigner({ id: I.id }, { path: "/internal/other" })).status === 404 && world.sent.length === sent);
  r = await nextSigner({ id: I.id });
  const t = world.sent.at(-1), th = t?.message.body.content || "";
  check("internal, right key, no session: {ok: true, emailed: true} and nothing else", r.status === 200 && JSON.stringify(r.json) === '{"ok":true,"emailed":true}');
  check("internal: signer 2 emailed from the sender's (Bob's) mailbox, with the 'have signed' line", world.sent.length === sent + 1 && t.from === "bob@example.test"
    && t.message.toRecipients[0].emailAddress.address === "tom@example.test" && th.includes("<p>Hi Tom,</p>")
    && th.includes("<p>Please find attached Licence, Moss Farm from Banks Chartered Surveyors for your signature. Lyn Landlord has signed; it is now your turn.</p>")
    && th.includes("<p>Bob<br>Banks Chartered Surveyors</p>"));
  sql.prepare("UPDATE signers SET status = 'signed', signed_at = ? WHERE envelope_id = ? AND position = 2").run(new Date().toISOString(), I.id);
  r = await nextSigner({ id: I.id });
  check("internal: signer 3 told both earlier signers have signed", r.json?.emailed === true && world.sent.at(-1).message.toRecipients[0].emailAddress.address === "ann@example.test"
    && world.sent.at(-1).message.body.content.includes("Lyn Landlord and Tom Tenant have signed; it is now your turn."));
  check("internal: unknown agreement, notify none, nobody left: emailed false", (await nextSigner({ id: "00000000-0000-4000-8000-000000000000" })).json?.emailed === false
    && (await nextSigner({ id: NONE.id })).json?.emailed === false
    && JSON.stringify((await nextSigner({ id: D.id })).json) === '{"ok":true,"emailed":false}');
  check("internal: a bad body is refused", (await nextSigner({ id: "x" })).status === 400);

  // end to end: the sign Worker calls the board through its service binding when signer 1 signs
  {
    const signWorker = (await import("../sign/src/index.js")).default;
    env.BOARD = { fetch: (u, init) => worker.fetch(new Request(u, init), env) };
    const X = (await send({ notify: "email", signers: TWO, title: "E2E email" })).json.agreement;
    const waits = [];
    const viaSign = async (link, suffix = "", init = {}) => {
      const req = new Request(link + suffix, { headers: { "CF-Connecting-IP": "198.51.100.9", "User-Agent": "E2E/1.0", ...(init.headers || {}) }, ...init });
      Object.defineProperty(req, "cf", { value: { country: "GB" } });
      return signWorker.fetch(req, env, { waitUntil: (p) => waits.push(p) });
    };
    sent = world.sent.length;
    await viaSign(X.signers[0].link);
    const signed = await viaSign(X.signers[0].link, "/sign", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ typed_name: "Lyn Landlord", read: true, consent: true, signature: null }) });
    await Promise.all(waits);
    const last = world.sent.at(-1)?.message;
    check("end to end: signer 1 signs on the sign Worker, the board emails signer 2", signed.status === 200 && world.sent.length === sent + 1
      && last.toRecipients[0].emailAddress.address === "tom@example.test" && last.body.content.includes("Lyn Landlord has signed; it is now your turn.")
      && emailedEv(X.id) === "Lyn Landlord,Tom Tenant");
    delete env.BOARD;
  }

  // ---------------------------------------------------------------- the signed PDF saved to the job folder
  // (desk/sign/README.md "Saving the signed PDF to the job folder"): Files.ReadWrite.All with a person's own token
  {
    const FILES_REFRESH = "offline_access https://graph.microsoft.com/Files.ReadWrite.All";
    const MOSS = "https://example.sharepoint.com/sites/Clients/Shared Documents/Moss Farm";
    world.shares.set(MOSS, { id: "client-moss", name: "Moss Farm" });
    const kid = (id, name, folder = true, parent = "client-moss") => world.driveItems.set(id, { id, name, folder, parent });
    kid("client-moss", "Moss Farm", true, "root");
    kid("f-10", "C612-10 Hedge grant");              // must never be taken for C612-1
    kid("f-file", "C612-1 notes.txt", false);         // a file, not a folder
    kid("f-20", "C612-20 Barn lease");
    kid("f-1", "C612-1 Grazing licence");             // on the second page of children
    const jobCard = (ref, extra = {}) => addItem({ TaskId: `_job|${ref}`, BoardDate: "_job", Title: `Job ${ref}`,
      Task: JSON.stringify({ "Job ref": ref, Client: "Moss Farm", folder: MOSS, ...extra }) });
    jobCard("C612-1"); jobCard("C612-2"); jobCard("C612-4", { folder: "" });
    const SIGNED = new TextEncoder().encode("%PDF-1.7\n% signed copy, secret-pdf-words\n" + "s".repeat(5000));
    const sizedPdf = (n) => { const b = new Uint8Array(n).fill(32); b.set(new TextEncoder().encode("%PDF-1.7\n")); return b; };
    const completed = async (opts = {}, extra = {}) => {
      const a = (await send({ notify: "none", signers: [{ name: "Pat" }], job: "C612-1", title: "Licence, Moss Farm", ...opts }, extra)).json.agreement;
      sql.prepare("UPDATE envelopes SET status = 'completed', completed_at = ? WHERE id = ?").run("2026-12-15T10:00:00.000Z", a.id);
      return a;
    };
    const save = (id, body = SIGNED, opts = {}) => call(`/api/agreements/${id}/save`, { method: "POST", raw: body, type: "application/pdf", w: worker, ...opts });
    const evs = (id, what) => rows("SELECT who FROM events WHERE envelope_id = ? AND what = ?", id, what).map((e) => e.who).join();
    const ups = () => world.uploads.length;

    // success: Ann (connected) saves Ann's agreement
    const S1 = await completed();
    let up = ups();
    const annBefore = tokenOf("ann@example.test").refresh_token;
    r = await save(S1.id);
    const u1 = world.uploads.at(-1), a1 = r.json?.agreement;
    check("save: 200 {agreement}, one simple PUT into the job folder 'C612-1 Grazing licence' (found on page 2), not 'C612-10 ...'",
      r.status === 200 && ups() === up + 1 && u1.folder === "f-1" && u1.how === "simple" && u1.type === "application/pdf");
    check("save: file name '2026-12-15 Licence, Moss Farm - signed.pdf', conflictBehavior=rename, the exact bytes, Ann's own token",
      u1.name === "2026-12-15 Licence, Moss Farm - signed.pdf" && u1.conflict === "rename" && u1.bytes.equals(Buffer.from(SIGNED))
      && u1.by === "ann@example.test");
    check("save: saved_at, saved_url (the file's webUrl), save_error null, save_tried_at; event 'saved' by the person", !!a1?.saved_at
      && a1.saved_url === `https://example.sharepoint.com/C612-1 Grazing licence/${encodeURIComponent(u1.name)}` && a1.save_error === null && !!a1.save_tried_at
      && evs(S1.id, "saved") === "Ann" && evs(S1.id, "save_failed") === "");
    const fb = world.refreshBodies.at(-1) || {};
    check("save: the master's plain library path is opened by site and library, never through /shares (which refuses it)",
      world.pathCalls > 0 && world.shareCalls === 0);
    check("save: refresh asks for Files.ReadWrite.All only; the rotated token kept", fb.scope === FILES_REFRESH && fb.grant_type === "refresh_token"
      && tokenOf("ann@example.test").refresh_token !== annBefore && world.refresh.has(await openTok(tokenOf("ann@example.test").refresh_token)));
    up = ups();
    r = await save(S1.id);
    check("save again once saved: nothing uploaded twice, still saved", r.status === 200 && ups() === up && r.json?.agreement.saved_url === a1.saved_url);

    // the rows every agreements route sends carry the job-folder fields
    const listed = (await call("/api/agreements?status=all", { w: worker })).json?.agreements || [];
    const four = (a) => ["saved_at", "saved_url", "save_error", "save_tried_at"].every((k) => k in a);
    check("rows carry saved_at, saved_url, save_error, save_tried_at: status=all (completed included), ?job, detail, create",
      listed.length > 0 && listed.every(four) && listed.find((a) => a.id === S1.id)?.saved_url === a1.saved_url
      && listed.some((a) => a.status === "completed")
      && (await call("/api/agreements?job=C612-1", { w: worker })).json?.agreements.every(four)
      && (await call(`/api/agreements/${S1.id}`, { w: worker })).json?.agreement.saved_url === a1.saved_url
      && four(S1) && S1.saved_at === null && S1.save_error === null);

    // the job folder must exist: C612-2 has only 'C612-20 ...'; C612-4's card has no folder; C99-9 has no card
    up = ups();
    for (const [job, title] of [["C612-2", "Two"], ["C612-4", "Four"], ["C99-9", "Nine"]]) {
      const X = await completed({ job, title });
      r = await save(X.id);
      check(`no job folder for ${job}: 200, save_error says so, save_tried_at, event save_failed, nothing uploaded`, r.status === 200
        && r.json?.agreement.save_error === (job === "C612-2" ? 'The client folder has no C612-2 folder yet. Make one starting "C612-2 - ", then press Save now.'
          : `No job folder for ${job} was found.`) && !!r.json.agreement.save_tried_at && r.json.agreement.saved_at === null
        && evs(X.id, "save_failed") === "Ann" && ups() === up);
    }

    // the master's folder link is out of date (or missing): the client folder is found by its ref inside CLIENTS_FOLDER
    {
      const CLIENTS = "https://example.sharepoint.com/sites/Clients/Shared Documents/Clients";
      world.shares.set(CLIENTS, { id: "clients-root", name: "Clients" });
      kid("clients-root", "Clients", true, "root");
      kid("c-6120", "C6120 - Not this one", true, "clients-root");
      kid("c-612", "C612 - Moss Farm", true, "clients-root");
      kid("j-7", "C612-7 - Barn conversion", true, "c-612");
      jobCard("C612-7", { folder: "https://example.sharepoint.com/sites/Clients/Shared Documents/Moss Farm Old" });
      jobCard("C612-8", { folder: "" });
      kid("j-8", "C612-8 - Hedges", true, "c-612");
      env.CLIENTS_FOLDER = CLIENTS;
      up = ups();
      for (const [job, folder] of [["C612-7", "j-7"], ["C612-8", "j-8"]]) {
        const X = await completed({ job, title: "Fallback" });
        r = await save(X.id);
        check(`stale or missing folder link (${job}): found Clients/'C612 - Moss Farm' by ref (not C6120), saved in its ${job} folder`,
          r.status === 200 && !!r.json?.agreement.saved_at && world.uploads.at(-1)?.folder === folder);
      }
      check("fallback: one upload each", ups() === up + 2);
      // terms of business belong to the client: a client ref saves into the client's own folder
      const T = await completed({ job: "c612", title: "Terms of Business" });
      r = await save(T.id);
      check("client-level agreement (job box 'c612'): saved in Clients/'C612 - Moss Farm' itself, not a job folder",
        r.status === 200 && !!r.json?.agreement.saved_at && world.uploads.at(-1)?.folder === "c-612" && ups() === up + 3);
      const T2 = await completed({ job: "C999", title: "Terms of Business" });
      r = await save(T2.id);
      check("client-level agreement with no client folder: 'No client folder for C999 was found.'",
        r.json?.agreement.save_error === "No client folder for C999 was found." && ups() === up + 3);
      delete env.CLIENTS_FOLDER;
      up = ups();
    }

    // no usable token: "connect"
    const CARA = (await signIn({ email: "cara@example.test", w: worker })).session;
    const SC = await completed({}, { session: CARA });
    r = await save(SC.id, SIGNED, { session: CARA });
    check("no token (Cara, who sent it, never connected): save_error 'connect', nothing uploaded", r.status === 200
      && r.json?.agreement.save_error === "connect" && r.json.agreement.saved_at === null && ups() === up && evs(SC.id, "save_failed") === "Cara");

    // falls back from the person pressing it to the sender
    const SB = await completed({ title: "Bob's licence" }, { session: BOB2 });
    r = await save(SB.id, SIGNED, { session: CARA });
    check("save: Cara has no token, so it is saved with the sender's (Bob's); event by Cara", r.status === 200 && !!r.json?.agreement.saved_at
      && world.uploads.at(-1).by === "bob@example.test" && evs(SB.id, "saved") === "Cara");

    // Files.ReadWrite.All not consented: no row deleted (mail still works), and on to the sender
    world.noFiles.add("ann@example.test");
    const SA = await completed({ title: "Ann no files" });
    r = await save(SA.id);
    check("files consent missing (AADSTS65001): 'connect', and Ann's Outlook connection is kept", r.json?.agreement.save_error === "connect"
      && !!tokenOf("ann@example.test") && (await call("/api/mail", { w: worker })).json?.connected === true);
    sent = world.sent.length;
    r = await send({ notify: "email", signers: TWO, title: "Still emails" });
    check("... and Ann's emails still go (the mail refresh asks for Mail.Send only)", r.json?.agreement.signers[0].emailed_at && world.sent.length === sent + 1
      && world.refreshBodies.at(-1).scope === MAIL_REFRESH);
    const SB2 = await completed({ title: "Bob's other licence" }, { session: BOB2 });
    r = await save(SB2.id);
    check("files consent missing for Ann: falls back to the sender (Bob)", !!r.json?.agreement.saved_at && world.uploads.at(-1).by === "bob@example.test");
    world.noFiles.delete("ann@example.test");

    // the person pressing it cannot open the client folder: on to the sender
    world.denied.add("ann@example.test");
    const SB3 = await completed({ title: "Bob's third" }, { session: BOB2 });
    r = await save(SB3.id);
    world.denied.delete("ann@example.test");
    check("client folder refused (403) with Ann's token: saved with the sender's", !!r.json?.agreement.saved_at && world.uploads.at(-1).by === "bob@example.test");

    // over 4 MB: an upload session, one PUT with Content-Range, no token on the upload URL
    const S4 = await completed({ title: "Big: lease? <draft>" });
    const big4 = sizedPdf(4 * 1024 * 1024 + 1);
    r = await save(S4.id, big4);
    const u4 = world.uploads.at(-1);
    check("over 4 MB: upload session (conflictBehavior rename), one PUT of the whole file, saved", r.status === 200 && u4.how === "session"
      && u4.conflict === "rename" && u4.bytes.length === big4.length && u4.folder === "f-1" && !!r.json?.agreement.saved_url);
    check("file name: characters SharePoint refuses removed", u4.name === "2026-12-15 Big lease draft - signed.pdf");
    const S5 = await completed({ title: "t".repeat(150) });
    r = await save(S5.id, sizedPdf(4 * 1024 * 1024));
    check("exactly 4 MB: one simple PUT; long title cut to a 150-character name, ending kept", world.uploads.at(-1).how === "simple"
      && world.uploads.at(-1).name.length === 150 && world.uploads.at(-1).name.endsWith("t - signed.pdf"));

    // refusals
    const OUT = (await send({ notify: "none", signers: [{ name: "Pat" }], job: "C612-1", title: "Not signed yet" })).json.agreement;
    up = ups();
    check("save: not completed 409, unknown 404, GET 405", (await save(OUT.id)).status === 409
      && (await save("00000000-0000-4000-8000-000000000000")).status === 404 && (await call(`/api/agreements/${OUT.id}/save`, { w: worker })).status === 405);
    const NJ = await completed({ title: "No job" });
    sql.prepare("UPDATE envelopes SET job_ref = '' WHERE id = ?").run(NJ.id);
    const S6 = await completed({ title: "Refusals" });
    check("save: no job ref 400; not a PDF 400; not application/pdf 415; over 12 MB 413; nothing uploaded or recorded",
      (await save(NJ.id)).status === 400 && (await save(S6.id, new TextEncoder().encode("hello, not a pdf"))).status === 400
      && (await call(`/api/agreements/${S6.id}/save`, { method: "POST", raw: SIGNED, type: "application/octet-stream", w: worker })).status === 415
      && (await save(S6.id, sizedPdf(12 * 1024 * 1024 + 1))).status === 413 && ups() === up
      && rows("SELECT save_tried_at FROM envelopes WHERE id = ?", S6.id)[0].save_tried_at === null);
    check("save from another site: 403", (await save(S6.id, SIGNED, { origin: "https://evil.example" })).status === 403 && ups() === up);

    // a connection with Files.ReadWrite.All only is kept too
    await signIn({ w: worker, mail: true, email: "cara@example.test", grantScope: "https://graph.microsoft.com/Files.ReadWrite.All" });
    r = await save(SC.id, SIGNED, { session: CARA });
    check("sign-in granting Files.ReadWrite.All only: stored, and Cara's save now works", !!tokenOf("cara@example.test")
      && !!r.json?.agreement.saved_at && r.json.agreement.save_error === null && world.uploads.at(-1).by === "cara@example.test");
    check("every mail refresh asked for Mail.Send only, every files refresh for Files.ReadWrite.All only",
      world.refreshBodies.every((b) => b.scope === MAIL_REFRESH || b.scope === FILES_REFRESH)
      && world.refreshBodies.some((b) => b.scope === FILES_REFRESH));
    check("no PDF contents or file tokens logged", !logs.some((l) => /secret-pdf-words|files-at-/.test(l)));
  }

  check("tokens never logged, never stored in plain text", !logs.some((l) => /\brt-\d|mail-at-|files-at-/.test(l))
    && !JSON.stringify(tokens()).includes("rt-"));
  delete env.MAIL_KEY;
}
delete env.DB; delete env.FILES; delete env.LINK_KEY; delete env.SIGN_ORIGIN;

// ---------------------------------------------------------------- leads (the website's forms and Add lead)
{
  const { normPhone, leadGroup, sameLead, mergeLead, fromForm, fromStaff } = await import("./src/leads.js");
  check("phones match in either form", normPhone("+44 7700 900461") === "07700900461" && normPhone("07700 900461") === "07700900461" && normPhone("123") === "");
  check("phones as calls.norm_phone: brackets, 0044, too short, empty", normPhone("(01632) 960555") === "01632960555"
    && normPhone("0044 7700 900461") === "07700900461" && normPhone("0770090046") === "0770090046" && normPhone("077009004") === ""
    && normPhone(undefined) === "");
  const at = "2026-12-29T09:00:00Z";
  const a = await fromForm({ form: "Call-back request", name: "Ann Example", postcode: "BB7 1AA", property: "The barn" }, at);
  check("a form's lead has the agreed fields", JSON.stringify(Object.keys(a)) === JSON.stringify(["name", "email", "phone", "postcode", "wants",
    "service", "way", "source", "at", "needs_reply", "check", "dry", "auto", "touches"]) && a.wants === "Property: The barn" && a.needs_reply === true
    && JSON.stringify(a.auto) === '{"status":"to_reply","at":""}' && /^[0-9a-f]{24}$/.test(a.touches[0].id)
    && a.touches[0].id === createHash("sha256").update("Call-back request|Ann Example||||Property: The barn|2026-12-29").digest("hex").slice(0, 24));
  // everything a visitor told us, with the field names each website form sends
  const callback = { form: "Call-back request", property: "Land at Example Lane", page: "https://www.example.test/land/", service: "Buying, selling or letting land",
    name: "Ann Example", phone: "07700 900461", best_time: "Morning", message: "Is it still available?", prefer_email: "yes", email: "ann@example.test" };
  const cb = await fromForm(callback, at);
  check("call-back form: the message first, then each answer on its own labelled line", cb.wants
    === "Is it still available?\nProperty: Land at Example Lane\nService: Buying, selling or letting land\nBest time to call: Morning\nPrefers email: yes" && cb.touches[0].wants === cb.wants && cb.source === "");
  const fee = await fromForm({ form: "Fee checker", service: "Wayleave or utility works", page: "https://www.example.test/", what_happened: "Works planned on my land",
    from: "Water", signed: "No", name: "Ann Example", phone: "07700 900461", best_time: "Any time", message: "" }, at);
  check("fee checker: every answer, no blank line for the empty message", fee.wants
    === "Service: Wayleave or utility works\nWhat happened: Works planned on my land\nCompany or authority: Water\nSigned anything: No\nBest time to call: Any time");
  const alerts = await fromForm({ form: "Property alerts", name: "Bob Sample", email: "bob@example.test", interest: "Land, Farms" }, at);
  check("property alerts: what they want to hear about", alerts.wants === "Interested in: Land, Farms" && alerts.needs_reply === false);
  const second = await fromForm({ form: "Call-back request", service: "Planning", name: "Ann Example", phone: "07700 900461", best_time: "Any time" }, at);
  check("a second form about another service shows that service", mergeLead(fee, second).touches[1].wants === "Service: Planning\nBest time to call: Any time");
  const other = await fromForm({ ...callback, property: "Barn at Example Farm" }, at);
  check("two properties on one day are two contacts; an exact repeat is the same one", other.touches[0].id !== cb.touches[0].id
    && (await fromForm({ ...callback }, at)).touches[0].id === cb.touches[0].id);
  const huge = await fromForm({ ...callback, message: "m".repeat(6000) }, at);
  check("over the limit: the message and property are the last to be cut", huge.wants.length === 5000
    && huge.wants.endsWith("m\nProperty: Land at Example Lane"));
  const nearly = await fromForm({ ...callback, message: "m".repeat(4960) }, at);
  check("over the limit: an answer that does not fit is left out whole", nearly.wants === "m".repeat(4960) + "\nProperty: Land at Example Lane");
  const long = await fromForm({ name: "n".repeat(200), email: "e".repeat(300), message: "m".repeat(6000), service: "s".repeat(200) }, at);
  check("a form's fields are held to their limits", long.name.length === 120 && long.email.length === 200 && long.wants.length === 5000
    && long.service.length === 120);
  check("same name and postcode is one person, the name alone is not", sameLead(a, { name: "ann  example", postcode: "bb71aa" })
    && !sameLead(a, { name: "Ann Example" }) && !sameLead({ name: "A" }, { name: "A" })
    && sameLead({ email: "Ann@Example.test" }, { email: "ann@example.test" }));
  const m = mergeLead({ ...a, service: "Planning", auto: { status: "replied", at } },
    { ...a, service: "Valuation", phone: "07700 900462", touches: [{ id: "x", way: "website", at, wants: "" }] });
  check("merging fills blanks, never overwrites, adds the touch, back to reply", m.service === "Planning" && m.phone === "07700 900462"
    && m.touches.length === 2 && m.auto.status === "to_reply");
  const done = { ...a, auto: { status: "replied", at } };
  const next = (way, status, more) => mergeLead(done, { ...a, way, auto: { status, at: "" }, ...more,
    touches: [{ id: "n", way, at, wants: "" }] }).auto.status;
  check("a later contact that needs an answer goes back to To reply, whatever way it came", ["website", "email", "portal", "social", "phone"]
    .every((way) => next(way, "to_reply") === "to_reply"));
  check("a call with nothing owed, a property alert and Add lead do not", next("phone", "replied") === "replied"
    && next("website", "to_reply", { needs_reply: false }) === "replied" && next("in_person", "to_reply") === "replied");
  check("group: lost, not a lead, alert, else the status", leadGroup(a, { lost: {} }) === "lost" && leadGroup(a, { not_lead: {} }) === "hidden"
    && leadGroup({ ...a, needs_reply: false }, {}) === "alerts" && leadGroup({ ...a, auto: { status: "replied" } }, {}) === "replied"
    && leadGroup(a, {}) === "to_reply");
  const sf = fromStaff({ name: "Cy Sample", phone: "07700 900470", service: "Valuation", word_of_mouth: true }, at);
  check("Add lead: in person, word of mouth; no name or no real phone is no lead", sf.way === "in_person" && sf.source === "word of mouth"
    && /^[0-9a-f]{24}$/.test(sf.touches[0].id) && fromStaff({ name: "Cy Sample" }, at) === null
    && fromStaff({ name: "Cy Sample", phone: "123" }, at) === null && fromStaff({ phone: "07700 900470" }, at) === null);

  const LEAD_KEY = "lead-key-".padEnd(40, "x");
  env.LEAD_KEY = LEAD_KEY;
  logs.length = 0;
  const leadItems = () => [...world.items.values()].filter((it) => String(it.fields.TaskId || "").startsWith("_lead|"));
  const wipe = () => { for (const it of leadItems()) world.items.delete(it.id); };
  const send = (data, { key = LEAD_KEY, method = "POST" } = {}) => raw("/internal/leads", { method,
    headers: { "Content-Type": "application/json", ...(key === null ? {} : { "X-Internal-Key": key }) },
    body: method === "POST" ? JSON.stringify({ data }) : undefined });
  const leads = async () => (await call("/api/leads")).json.leads;
  const press = (id, body, opts = {}) => call(`/api/leads/${id}`, { method: "POST", body, ...opts });

  r = await send({ form: "Call-back request", name: "Ann Example", phone: "+44 7700 900461", service: "Planning", message: "Barn conversion" });
  check("a form is accepted, no session needed", r.status === 200 && JSON.stringify(r.json) === '{"ok":true}');
  let l = await leads();
  check("a form becomes a lead to reply to", l[0].group === "to_reply" && l[0].wants === "Barn conversion\nService: Planning" && l[0].way === "website"
    && /^[0-9a-f]{24}$/.test(l[0].id) && JSON.stringify(l[0].state) === "{}");
  const f = leadItems()[0].fields;
  check("a lead's item: TaskId, BoardDate, Title, Task, no Notes", f.TaskId === `_lead|${l[0].id}` && f.BoardDate === "_leads"
    && f.Title === "Ann Example" && JSON.parse(f.Task).name === "Ann Example" && !f.Notes);
  await send({ form: "Call-back request", name: "Ann Example", phone: "+44 7700 900461", service: "Planning", message: "Barn conversion" });
  check("the identical form sent twice makes one item with one touch", leadItems().length === 1 && (await leads())[0].touches.length === 1);
  await send({ form: "Fee checker", name: "Ann Example", phone: "07700 900461", service: "Valuation" });
  l = await leads();
  check("the same phone is one lead with two touches", l.length === 1 && l[0].touches.length === 2 && l[0].service === "Planning");
  await send({ form: "Fee checker", name: "Ann Example", phone: "07700 900461", service: "Valuation" });
  check("a form already merged in is not added again", leadItems().length === 1 && (await leads())[0].touches.length === 2);
  await send({ form: "Property alerts", name: "Bob Sample", email: "bob@example.test", interest: "Land" });
  check("a property alert needs no reply", (await leads()).find((x) => x.name === "Bob Sample").group === "alerts");
  await send({ form: "Call-back request", name: "Bob Sample", email: "BOB@example.test", message: "A question" });
  check("a property alert sign-up is not merged into", leadItems().length === 3);

  // two forms at once
  world.fail412 = 1;
  world.during412 = (it) => { const t = JSON.parse(it.fields.Task); t.touches.push({ id: "f".repeat(24), way: "website", at, wants: "other" }); it.fields.Task = JSON.stringify(t); };
  r = await send({ form: "Call-back request", name: "Ann Example", phone: "07700 900461", message: "Second thought" });
  world.during412 = null;
  l = await leads();
  check("two forms landing together: read again, both kept", r.status === 200 && l.find((x) => x.name === "Ann Example").touches.length === 4);
  wipe();
  world.duringCreate = (fields) => addItem({ ...fields });
  r = await send({ form: "Call-back request", name: "Dee Sample", phone: "07700 900463" });
  check("made by someone else at the same moment (409 on create): ok, one item", r.status === 200 && r.json?.ok === true && leadItems().length === 1);

  // the key
  wipe();
  const form = { form: "Call-back request", name: "Eve Sample", phone: "07700 900464" };
  check("internal leads: no key, wrong key, GET: 404", (await send(form, { key: null })).status === 404
    && (await send(form, { key: "y".repeat(40) })).status === 404 && (await send(form, { method: "GET" })).status === 404);
  delete env.LEAD_KEY;
  check("internal leads without LEAD_KEY: 404", (await send(form)).status === 404);
  env.LEAD_KEY = "short";
  check("internal leads with a LEAD_KEY under 32 characters: 404", (await send(form, { key: "short" })).status === 404);
  env.LEAD_KEY = LEAD_KEY;
  check("internal leads: nothing to go on is 400", (await send({ form: "Call-back request" })).status === 400 && (await send("x")).status === 400);
  check("internal leads: refusals make no item, LEAD_KEY never logged", leadItems().length === 0 && !logs.some((x) => x.includes(LEAD_KEY)));

  // staff
  check("GET /api/leads without a session: 401", (await call("/api/leads", { session: null })).status === 401);
  r = await call("/api/leads", { method: "POST", body: { name: "Fay Sample", phone: "07700 900465", service: "Planning", word_of_mouth: true } });
  const fay = r.json?.lead;
  check("Add lead: 201 {lead}, in person, to reply to", r.status === 201 && fay.way === "in_person" && fay.source === "word of mouth"
    && fay.group === "to_reply" && /^[0-9a-f]{24}$/.test(fay.id) && leadItems().length === 1);
  check("Add lead without a phone: 400", (await call("/api/leads", { method: "POST", body: { name: "Gil Sample" } })).status === 400 && leadItems().length === 1);
  check("Add lead from another site 403, not JSON 415, DELETE 405", (await call("/api/leads", { method: "POST", body: {}, origin: "https://evil.example" })).status === 403
    && (await call("/api/leads", { method: "POST", raw: "x", type: "text/plain" })).status === 415
    && (await call("/api/leads", { method: "DELETE" })).status === 405);
  r = await press(fay.id, { action: "lost", reason: "price", by: "Mallory" });
  check("lost records the session's name, not one in the body", r.status === 200 && r.json.lead.group === "lost"
    && r.json.lead.state.lost.by === "Ann" && r.json.lead.state.lost.reason === "price" && !!r.json.lead.state.lost.at
    && JSON.parse(leadItems()[0].fields.Notes).lost.by === "Ann" && (await leads())[0].group === "lost");
  r = await press(fay.id, { action: "restore" });
  check("restore clears it", r.status === 200 && r.json.lead.group === "to_reply" && JSON.stringify(r.json.lead.state) === "{}" && !leadItems()[0].fields.Notes);
  check("unknown reason 400, unknown action 400", (await press(fay.id, { action: "lost", reason: "bored" })).status === 400
    && (await press(fay.id, { action: "delete" })).status === 400);
  check("unknown id 404, odd id 404", (await press("0".repeat(24), { action: "not_lead" })).status === 404
    && (await press("x'y", { action: "not_lead" })).status === 404);
  check("a press: GET 405, signed out 401", (await call(`/api/leads/${fay.id}`)).status === 405
    && (await press(fay.id, { action: "not_lead" }, { session: null })).status === 401);

  // two staff at once
  world.fail412 = 1;
  world.during412 = (it) => { it.fields.Notes = JSON.stringify({ not_lead: { by: "Bob", at } }); };
  r = await press(fay.id, { action: "lost", reason: "price" });
  check("someone else made it not a lead meanwhile: 409, theirs kept", r.status === 409 && r.json?.error === "Someone else just changed this lead."
    && !!JSON.parse(leadItems()[0].fields.Notes).not_lead);
  world.during412 = null;
  check("not a lead is left off the page", (await leads()).length === 0);
  await press(fay.id, { action: "restore" });
  world.fail412 = 1;
  world.calls.length = 0;
  r = await press(fay.id, { action: "lost", reason: "no_reply" });
  check("only something else changed: the press is applied", r.status === 200 && r.json.lead.state.lost.reason === "no_reply"
    && world.calls.filter((c) => c.method === "PATCH").length === 2);
  world.fail412 = 5;
  r = await press(fay.id, { action: "restore" });
  check("412 every time: 409 after 3 tries", r.status === 409 && world.fail412 === 2);
  world.fail412 = 0;

  await send({ form: "Call-back request", name: "Fay Sample", phone: "07700 900465", message: "Back again" });
  check("a lost lead who gets in touch again is a new lead", leadItems().length === 2 && (await leads()).map((x) => x.group).sort().join() === "lost,to_reply");

  const bad = addItem({ TaskId: `_lead|${"b".repeat(24)}`, BoardDate: "_leads", Title: "Hal Sample", Task: "not json" });
  check("an unreadable lead is left out and logged", (await leads()).length === 2 && logs.some((x) => x.includes("b".repeat(24))));
  world.items.delete(bad);
  // a mark is kept until it is restored: a press from a page loaded earlier cannot replace it
  wipe();
  const ivy = (await call("/api/leads", { method: "POST", body: { name: "Ivy Sample", phone: "07700 900466" } })).json.lead.id;
  await press(ivy, { action: "not_lead" }, { session: ANN });
  r = await press(ivy, { action: "lost", reason: "price" });
  check("lost on a lead marked not a lead: 409, the first mark kept", r.status === 409 && r.json?.error === "Someone else just changed this lead."
    && Object.keys(JSON.parse(leadItems()[0].fields.Notes)).join() === "not_lead");
  check("not a lead twice: 409", (await press(ivy, { action: "not_lead" })).status === 409);
  r = await press(ivy, { action: "restore" });
  check("restore clears not a lead", r.status === 200 && r.json.lead.group === "to_reply");
  await press(ivy, { action: "lost", reason: "price" });
  r = await press(ivy, { action: "not_lead" });
  check("not a lead on a lost lead: 409, the first mark kept", r.status === 409 && JSON.parse(leadItems()[0].fields.Notes).lost.reason === "price");
  check("lost twice: 409", (await press(ivy, { action: "lost", reason: "no_reply" })).status === 409);
  r = await press(ivy, { action: "restore" });
  check("restore clears lost", r.status === 200 && !leadItems()[0].fields.Notes);

  // a long history never stops a lead saving
  wipe();
  const words = (i) => `message ${i}\n${'"x\\'.repeat(400)}`;
  let allOk = true;
  for (let i = 0; i < 200; i++) {
    r = await send({ form: "Call-back request", name: "Jo Sample", phone: "07700 900467", message: words(i) });
    allOk &&= r.status === 200;
  }
  const big = leadItems()[0].fields.Task, jo = JSON.parse(big);
  check("200 long contacts from one person: all saved, the record under 60,000 characters", allOk && leadItems().length === 1 && big.length < 60000);
  check("every contact's id, way and time kept; the first and the newest keep their words", jo.touches.length === 200
    && new Set(jo.touches.map((t) => t.id)).size === 200 && jo.touches.every((t) => t.way === "website" && t.at)
    && jo.touches[0].wants.startsWith("message 0") && jo.touches[199].wants.startsWith("message 199") && jo.touches[1].wants === "");
  await send({ form: "Call-back request", name: "Jo Sample", phone: "07700 900467", message: words(1) });
  check("a contact whose words were blanked is still seen", JSON.parse(leadItems()[0].fields.Task).touches.length === 200);
  const many = { ...a, touches: Array.from({ length: 900 }, (_, i) => ({ id: `t${i}`, way: "website", at, wants: "" })) };
  const cut = mergeLead(many, { ...a, wants: "new", touches: [{ id: "new", way: "website", at, wants: "new" }] });
  check("still too big: the oldest after the first are dropped", JSON.stringify(cut).length < 60000 && cut.touches[0].id === "t0"
    && cut.touches[1].id !== "t1" && cut.touches.at(-1).id === "new");

  const ctl = await fromForm({ form: "Call-back request", name: "Kit\u0000 \u0007Sample\u009f", phone: "07700\t900468", service: "Plan\u001bning",
    message: "one\r\ntwo\u0001\nthree\tfour" }, at);
  check("control characters are stripped, newlines kept", ctl.name === "Kit Sample" && ctl.phone === "07700 900468" && ctl.service === "Planning"
    && ctl.wants === "one\ntwo\nthree four\nService: Planning" && ctl.touches[0].wants === ctl.wants);
  check("Add lead strips them too", fromStaff({ name: "Kit\u0000 Sample", phone: "07700 900468\u0000" }, at).name === "Kit Sample");

  // a shared office number: who actually wrote is kept on the contact
  wipe();
  await send({ form: "Call-back request", name: "Lee Sample", email: "lee@example.test", phone: "01632 960555", message: "first" });
  await send({ form: "Call-back request", name: "Max Sample", email: "max@example.test", phone: "+44 1632 960555", message: "second" });
  await send({ form: "Call-back request", name: "lee sample", phone: "01632 960555", message: "third" });
  l = await leads();
  const [t1, t2, t3] = l[0].touches;
  check("shared number: one lead, the other person's name and email on their contact", l.length === 1 && l[0].name === "Lee Sample"
    && l[0].email === "lee@example.test" && t2.name === "Max Sample" && t2.email === "max@example.test" && !("phone" in t2));
  check("nothing is repeated where it matches the lead's", [t1, t3].every((t) => !("name" in t) && !("email" in t) && !("phone" in t)));

  check("0044 numbers without the +44 (0), as calls.norm_phone", normPhone("0044 1632 96055") === "0163296055"
    && normPhone("0044 1632 960555") === "01632960555");
  check("+44 (0) numbers", normPhone("+44 (0)7700 900461") === "07700900461" && normPhone("0044 (0) 7700 900461") === "07700900461"
    && normPhone("0044 7700 900461") === "07700900461" && normPhone("+44 (0)1632 960555") === "01632960555" && normPhone("+44 0") === "");

  r = await call("/api/leads", { method: "POST", body: { name: "Nan Sample", phone: "12345" } });
  check("Add lead with an unusable phone says so", r.status === 400 && r.json?.error === "That phone number does not look right.");
  r = await call("/api/leads", { method: "POST", body: { name: "Nan Sample", phone: "  " } });
  check("Add lead with no phone asks for one", r.status === 400 && r.json?.error === "Add their name and phone number.");

  // one odd item does not stop the page, or the next contact
  wipe();
  addItem({ TaskId: `_lead|${"c".repeat(24)}`, BoardDate: "_leads", Title: "odd", Notes: JSON.stringify({ lost: true }),
    Task: JSON.stringify({ name: { toString: 1 }, email: 5, phone: null, wants: ["x"], at: 7, needs_reply: "no", check: "yes", auto: "x",
      touches: [null, "x", { id: 4, wants: {} }] }) });
  addItem({ TaskId: `_lead|${"d".repeat(24)}`, BoardDate: "_leads", Title: "odd", Task: JSON.stringify({ touches: "none" }) });
  r = await send({ form: "Call-back request", name: "Ora Sample", phone: "07700 900469" });
  const odd = await call("/api/leads");
  const strings = (o, keys) => keys.every((k) => typeof o[k] === "string");
  check("odd items: the page still loads and every field has its type", r.status === 200 && odd.status === 200 && odd.json.leads.length === 3
    && odd.json.leads.every((x) => strings(x, ["name", "email", "phone", "postcode", "wants", "service", "way", "source", "at", "id", "group"])
      && ["needs_reply", "check", "dry"].every((k) => typeof x[k] === "boolean") && strings(x.auto, ["status", "at"])
      && Array.isArray(x.touches) && x.touches.every((t) => strings(t, ["id", "way", "at", "wants"]))));
  const oddLost = odd.json.leads.find((x) => x.id === "c".repeat(24));
  check("odd mark: still lost, its fields text", oddLost.group === "lost" && strings(oddLost.state.lost, ["by", "at", "reason"]));
  const open = addItem({ TaskId: `_lead|${"e".repeat(24)}`, BoardDate: "_leads", Title: "odd", Task: JSON.stringify({ name: { toString: 1 },
    email: "pip@example.test", phone: 5, auto: "x", touches: [null, "x", { id: 4, wants: {} }] }) });
  r = await send({ form: "Call-back request", name: "Pip Sample", email: "pip@example.test", message: "hello" });
  const pip = (await leads()).find((x) => x.id === "e".repeat(24));
  check("a contact that matches an odd item joins it, and its odd name is filled", r.status === 200 && leadItems().length === 4
    && pip.name === "Pip Sample" && world.items.get(open).fields.Title === "Pip Sample" && pip.touches.at(-1).wants === "hello");

  // dry-run leads: only the checker (env.LEADS_CHECKER) sees them
  wipe();
  const BOBS = (await signIn({ email: "bob@example.test", w: worker })).session;
  const dryId = "9".repeat(24);
  const dryItem = addItem({ TaskId: `_lead|${dryId}`, BoardDate: "_leads", Title: "Quin Sample", Task: JSON.stringify({ name: "Quin Sample",
    email: "quin@example.test", phone: "07700 900480", way: "email", at, needs_reply: true, dry: true, auto: { status: "to_reply", at: "" },
    touches: [{ id: "mail1", way: "email", at, wants: "A valuation" }] }) });
  const seenBy = async (session) => (await call("/api/leads", { session })).json.leads.map((x) => x.id);
  delete env.LEADS_CHECKER;
  check("LEADS_CHECKER unset: nobody sees a dry lead", !(await seenBy(ANN)).length && !(await seenBy(BOBS)).length);
  env.LEADS_CHECKER = "  ";
  check("LEADS_CHECKER blank: nobody sees a dry lead", !(await seenBy(ANN)).length);
  check("nor can they press its buttons: 404", (await press(dryId, { action: "not_lead" })).status === 404);
  env.LEADS_CHECKER = "Ann";
  l = await leads();
  check("the checker sees it, marked dry", l.length === 1 && l[0].id === dryId && l[0].dry === true);
  check("nobody else does", !(await seenBy(BOBS)).length);
  r = await press(dryId, { action: "not_lead" }, { session: BOBS });
  check("someone else pressing on a dry lead: 404 as if it were not there, nothing written", r.status === 404
    && r.json?.error === "There is no lead at that address." && !world.items.get(dryItem).fields.Notes);
  r = await press(dryId, { action: "not_lead" });
  check("the checker can press it", r.status === 200 && r.json.lead.group === "hidden");
  await press(dryId, { action: "restore" });
  await send({ form: "Call-back request", name: "Quin Sample", phone: "07700 900480", message: "Website this time" });
  check("a website form never joins a dry lead", leadItems().length === 2 && JSON.parse(world.items.get(dryItem).fields.Task).touches.length === 1
    && (await seenBy(BOBS)).length === 1);
  world.items.delete(leadItems().find((it) => it.id !== dryItem).id);
  r = await call("/api/leads", { method: "POST", session: BOBS, body: { name: "Quin Sample", phone: "07700 900480" } });
  check("Add lead never joins a dry lead", r.status === 201 && r.json.lead.id !== dryId && r.json.lead.dry === false && leadItems().length === 2
    && JSON.parse(world.items.get(dryItem).fields.Task).touches.length === 1);
  delete env.LEADS_CHECKER;

  check("no lead's name, phone or email is in the logs", !logs.some((x) => / (Example|Sample)\b|7700 ?900|1632 ?96|@example\.test/i.test(x)));
  wipe();
  delete env.LEAD_KEY;
}

// ---------------------------------------------------------------- what staff change on a job, and tasks they add
{
  addItem({ TaskId: "_job|C950-1", BoardDate: "_job", Task: JSON.stringify({ "Job ref": "C950-1", Client: "State Farm" }) });
  addItem({ TaskId: "_jobs|0", BoardDate: "_jobs", Rank: 0, Task: JSON.stringify([{ "Job ref": "C950-1" }]) });
  const st = (body, opts = {}) => call(`/api/jobs/${opts.ref || "C950-1"}/state`, { method: "POST", body, ...opts });
  const w = await load(), BOB = (await signIn({ email: "bob@example.test" })).session;
  r = await st({ action: "stage", value: "Submitted", by: "Bob" }, { w });
  check("state: a stage is saved with who, from the sign-in", r.status === 200 && r.json.state.stage.value === "Submitted" && r.json.state.stage.by === "Ann"
    && byTask("_state|C950-1").fields.BoardDate === "_state");
  world.during412 = null; world.fail412 = 1;
  r = await st({ action: "deadline", date: day(3), fixed: true }, { w });
  check("state: a clash is read again and saved; the stage is kept", r.status === 200 && r.json.state.deadline.fixed === true && r.json.state.stage.value === "Submitted" && r.json.state.log.length === 2);
  check("state: an unknown job is 404, and nothing is made", (await st({ action: "stage", value: "x" }, { ref: "C999-9", w })).status === 404 && !byTask("_state|C999-9"));
  check("state: wrong values are 400", (await Promise.all([{ action: "owner", name: "Mallory" }, { action: "hours", value: 9 }, { action: "deadline", date: "soon" },
    { action: "complete", sent: true }, { action: "complete", sent: true, invoiced: "no", paid: true }, { action: "help", why: " " }, { action: "nope" }].map((b) => st(b, { w })))).every((x) => x.status === 400));
  check("state: another site 403, not JSON 415, GET 405", (await st({ action: "today" }, { w, origin: "https://evil.example" })).status === 403
    && (await st({ action: "today" }, { w, type: "text/plain" })).status === 415 && (await call("/api/jobs/C950-1/state", { w })).status === 405);
  Object.assign(byTask("_job|C950-1").fields, { Task: JSON.stringify({ "Job ref": "C950-1", Client: "State Farm", Stage: "Waiting", Deadline: day(2), "Deadline kind": "fixed", "Xero n": 2 }) });
  r = await st({ action: "stage", value: "Decided", was: "made up" }, { w });
  check("state: what the change replaces comes from the job, never from the page", r.json.state.stage.was === "Waiting");
  await st({ action: "deadline", date: day(2), fixed: true }, { w });
  check("state: Done past a fixed deadline is refused until it is said to be met", (await st({ action: "step_done", step: "x", chase: day(9) }, { w })).status === 400
    && (await st({ action: "step_done", step: "x", chase: day(9), met: true }, { w })).json.state.deadline.date === "" && (await st({ action: "step_undo" }, { w })).json.state.deadline.date === day(2));
  r = await st({ action: "complete", sent: true, invoiced: "yes", paid: false }, { w, session: BOB });
  check("complete: records who and the three answers", r.json.state.completed.by === "Bob" && r.json.state.completed.invoiced === "yes" && r.json.state.completed.paid === false);
  r = await call("/api/jobs", { w });
  check("GET /api/jobs carries the states, without the history", r.json.states["C950-1"].completed.by === "Bob" && !("log" in r.json.states["C950-1"]));
  check("GET /api/jobs/{ref} carries the whole state", (await call("/api/jobs/C950-1", { w })).json.state.log.length === 7 && r.json.states["C950-1"].completed.n === 2);
  check("reopen: open again, with its history; twice is refused", (await st({ action: "reopen" }, { w })).json.state.completed === undefined
    && (await st({ action: "reopen" }, { w })).status === 409);
  byTask("_state|C950-1").fields.Notes = "{broken";
  env.DIRECTORS = "Ann";        // anyone else is told there is no such job: it may be Director only
  check("an unreadable state is never overwritten", (await st({ action: "today" }, { w })).status === 500 && byTask("_state|C950-1").fields.Notes === "{broken");
  delete env.DIRECTORS;
  world.items.delete(byTask("_state|C950-1").id);

  // claims: on the job for the step it is at, with the board's card for that step counting until there is one
  const STEP = "C950-1|build|next-step", claimed = () => JSON.parse(byTask("_state|C950-1")?.fields.Notes || "{}").claim;
  byTask("_job|C950-1").fields.Task = JSON.stringify({ "Job ref": "C950-1", Surveyor: "Cara", Plan: { task: STEP, step: "Write the statement" } });
  addItem({ TaskId: STEP, BoardDate: TODAY, Rank: 90, Title: "Write the statement", Task: JSON.stringify({ title: "Write the statement", job_ref: "C950-1" }), ClaimedBy: "Bob" });
  const claim = (o) => ({ action: "claim", task: STEP, step: "Write the statement", expect: "", ...o }), unclaim = { action: "unclaim", task: STEP, step: "Write the statement" };
  r = await st(claim(), { w });
  check("claim: refused when the board's card is already someone else's, and nothing is saved", r.status === 409 && r.json.error === "Bob claimed this a moment ago." && !claimed());
  r = await st(claim({ expect: "Bob", by: "Bob", name: "Bob" }), { w });
  check("claim: taken over from the card, for the person signed in; the card and owner are left alone", r.status === 200 && r.json.state.claim.name === "Ann" && r.json.state.claim.task === STEP && byTask(STEP).fields.ClaimedBy === "Bob" && r.json.state.owner === undefined);
  check("claim: everyone's page gets it", (await call("/api/jobs", { w, session: BOB })).json.states["C950-1"].claim.name === "Ann");
  check("unclaim: only by whoever has it; let go is kept, so the card's old claim does not come back", (await st(unclaim, { w, session: BOB })).status === 409
    && (await st(unclaim, { w })).json.state.claim.name === "" && (await st(claim(), { w, session: BOB })).json.state.claim.name === "Bob");
  await st(unclaim, { w, session: BOB });
  world.fail412 = 1; world.during412 = (it) => { it.fields.Notes = JSON.stringify({ claim: { name: "Bob", task: STEP, step: "Write the statement", by: "Bob", at: day(0) } }); };
  r = await st(claim(), { w }); world.during412 = null;
  check("claim: two at the same moment, the second is told who got it", r.status === 409 && r.json.error === "Bob claimed this a moment ago." && claimed().name === "Bob");
  world.items.delete(byTask("_state|C950-1").id); byTask(STEP).fields.ClaimedBy = "";
  world.duringCreate = (f) => addItem({ ...f, Notes: JSON.stringify({ claim: { name: "Bob", task: STEP, step: "Write the statement", by: "Bob", at: day(0) } }) });
  r = await st(claim(), { w });
  check("claim: the same on a job never changed before", r.status === 409 && claimed().name === "Bob");
  await st({ action: "step_done", step: "Write the statement", task: STEP, chase: day(9) }, { w, session: BOB });
  check("claim: gone once the step is done, and back with Undo", claimed().name === "" && (await st({ action: "step_undo" }, { w })).json.state.claim.name === "Bob");
  world.items.delete(byTask("_state|C950-1").id); byTask(STEP).fields.ClaimedBy = "Cara";
  world.fail412 = 0;
  r = await st({ action: "step_done", step: "Write the statement", task: STEP, chase: day(9) }, { w });
  check("claim: one made on the card ends when the step is done, and is back with Undo", r.json.state.claim.name === "" && (await st({ action: "step_undo" }, { w })).json.state.claim.name === "Cara");
  world.items.delete(byTask("_state|C950-1").id); Object.assign(byTask(STEP).fields, { ClaimedBy: "Bob", BoardDate: day(-5) });
  r = await st(claim(), { w });
  check("claim: a name left on a card that is not on today's board does not count, as the page cannot show it", r.status === 200 && r.json.state.claim.name === "Ann");
  byTask(STEP).fields.BoardDate = TODAY;
  check("claim: a step the job has left is refused in plain words", (await st(claim({ task: "C950-1|old|next-step" }), { w })).status === 409);
  byTask(STEP).fields.ClaimedBy = "Bob";
  check("card claim: with what the page last saw, refused if someone else has it since", (await post(STEP, { action: "claim", expect: null }, { w })).json.error === "Bob claimed this a moment ago." && byTask(STEP).fields.ClaimedBy === "Bob"
    && (await post(STEP, { action: "claim", expect: "Bob" }, { w })).json.claimed_by === "Ann" && (await post(STEP, { action: "claim", expect: "" }, { w })).status === 200);
  check("card unclaim: with what the page last saw, refused if someone else has it since", (await post(STEP, { action: "unclaim", expect: "Ann" }, { w })).json.claimed_by === null && (byTask(STEP).fields.ClaimedBy = "Bob") && (await post(STEP, { action: "unclaim", expect: "Ann" }, { w })).status === 409);
  world.items.delete(byTask("_state|C950-1").id); world.items.delete(byTask(STEP).id);

  const add = (body, opts = {}) => call("/api/todos", { method: "POST", body, w, ...opts });
  const edit = (id, body, opts = {}) => call(`/api/todos/${id}`, { method: "POST", body, w, ...opts });
  const list = async (session = ANN) => (await call("/api/todos", { w, session })).json;
  r = await add({ title: "Order a sales board", who: "Bob", due: day(1), job: "c950-1" });
  const T1 = r.json.todo;
  check("task: added for someone else, and on their list straight away", r.status === 201 && T1.by === "Ann" && T1.job === "C950-1" && (await list(BOB)).todos.some((t) => t.id === T1.id && t.who === "Bob"));
  check("task: needs a title, a person and a date", (await Promise.all([{ who: "Bob", due: day(1) }, { title: "x", who: "Eve", due: day(1) }, { title: "x", who: "Bob" }].map((b) => add(b)))).every((x) => x.status === 400));
  r = await edit(T1.id, { action: "pass", who: "Ann", note: "you have the plan" }, { session: BOB });
  check("task: passed on with a note", r.json.todo.who === "Ann" && r.json.todo.history.at(-1).text === "Passed to Ann: you have the plan" && r.json.todo.history.at(-1).by === "Bob");
  await edit(T1.id, { action: "done", took: 12 });
  check("task: done leaves the list, undone brings it back", !(await list()).todos.length && (await edit(T1.id, { action: "undone" })).json.todo.done === null && (await list()).todos.length === 1);

  const every = { title: "Close the gates", who: "Everyone", due: day(1) }, gates = async () => (await list()).todos.filter((t) => t.title === "Close the gates");
  check("everyone and private together: 400, nothing made", (await add({ ...every, private: true })).status === 400 && !(await gates()).length);
  r = await add(every);
  check("task for everyone: a copy each, the adder's too, in one group", r.status === 201 && r.json.todos.map((t) => t.who).sort().join() === "Ann,Bob,Cara" && new Set(r.json.todos.map((t) => t.group)).size === 1
    && new Set(r.json.todos.map((t) => t.id)).size === 3 && (await gates()).length === 3);
  await edit(r.json.todos.find((t) => t.who === "Bob").id, { action: "done" }, { session: BOB });
  check("task for everyone: one person's tick leaves the others'", (await gates()).map((t) => t.who).sort().join() === "Ann,Cara");
  for (const t of await gates()) await edit(t.id, { action: "done" });
  world.failCreate = [false, true];
  r = await add(every);
  check("task for everyone: one copy that fails is tried again", r.status === 201 && (await gates()).length === 3);
  for (const t of await gates()) await edit(t.id, { action: "done" });
  world.failCreate = [false, true, false, true];
  r = await add(every);
  check("task for everyone: saved for some, it says who and what to do", r.status === 502 && r.json.error === "This was saved for Ann and Cara, but not for Bob. Press Add task again: it only adds the missing one." && (await gates()).length === 2);
  r = await add(every);
  check("task for everyone: trying again adds only the missing copy", r.status === 201 && r.json.todos.length === 3 && (await gates()).map((t) => t.who).sort().join() === "Ann,Bob,Cara" && new Set((await gates()).map((t) => t.group)).size === 1);
  check("task for everyone: sent twice makes no second copies", (await add(every)).status === 201 && (await gates()).length === 3);
  for (const t of await gates()) await edit(t.id, { action: "done" });
  // saved for some; those copies are ticked off, or moved to another day; then Add task again
  const again = async (body, change) => {
    world.failCreate = [false, true, false, true]; await add(body);
    const mine = (await list()).todos.filter((t) => t.title === body.title), ann = mine.find((t) => t.who === "Ann");
    await edit(ann.id, change); r = await add(body);
    return { ann, r, open: (await list()).todos.filter((t) => t.title === body.title), all: [...world.items.values()].filter((it) => it.fields.Title === body.title).length };
  };
  let g = await again({ ...every, title: "Test the alarm" }, { action: "done" });
  check("task for everyone: trying again never brings back a copy already ticked off", g.r.status === 201 && g.all === 3 && g.open.map((t) => t.who).sort().join() === "Bob,Cara");
  g = await again({ ...every, title: "Lock the store" }, { action: "due", due: day(4) });
  check("task for everyone: nor doubles one moved to another day", g.r.status === 201 && g.all === 3 && g.open.length === 3 && g.open.find((t) => t.who === "Ann").due === day(4));
  await Promise.all([add({ ...every, title: "Salt the path" }), add({ ...every, title: "Salt the path" })]);
  check("task for everyone: two sends at the same moment make one copy each", (await list()).todos.filter((t) => t.title === "Salt the path").length === 3);
  for (const t of (await list()).todos.filter((t) => t.group)) await edit(t.id, { action: "done" });
  world.failCreate = Array(6).fill(true);
  r = await add(every);
  check("task for everyone: saved for no one, it says so", r.status === 502 && r.json.error === "This was not saved for anyone. Try again in a minute." && !(await gates()).length);
  world.failCreate = [];

  check("private: with no database, refused in plain words and never put in the List", (await add({ title: "SECRET-WORDS", due: day(1), private: true })).status === 503
    && (await list()).mine_private === null && ![...world.items.values()].some((it) => JSON.stringify(it).includes("SECRET-WORDS")));
  env.DB = fakeD1();
  r = await add({ title: "SECRET-WORDS", who: "Bob", due: day(1), private: true });
  const P1 = r.json.todo;
  check("private: saved for the person who added it, whoever is named", r.status === 201 && P1.who === "Ann" && P1.private === true && (await list()).mine_private.length === 1);
  const bobSees = await Promise.all(["/api/todos", "/api/board", "/api/jobs", "/api/jobs/C950-1", "/api/reports"].map((p) => call(p, { w, session: BOB })));
  check("private: nowhere in anything another person can load, nor in the List", bobSees.every((x) => !x.text.includes("SECRET-WORDS")) && (await list(BOB)).mine_private.length === 0
    && ![...world.items.values()].some((it) => JSON.stringify(it).includes("SECRET-WORDS")));
  check("private: another person with its address gets the same 404 as for nothing", (await edit(P1.id, { action: "done" }, { session: BOB })).status === 404
    && (await edit(`p-${crypto.randomUUID()}`, { action: "done" })).status === 404 && (await list()).mine_private.length === 1);
  check("private: cannot be passed on; done leaves the list", (await edit(P1.id, { action: "pass", who: "Bob" })).status === 400
    && (await edit(P1.id, { action: "done" })).status === 200 && (await list()).mine_private.length === 0);
  check("private: never in the log", !logs.some((l) => l.includes("SECRET-WORDS")));
  delete env.DB;
}

// ---------------------------------------------------------------- speech (the Speak button)
{
  const HEARD = "WORDS-SPOKEN by the surveyor";
  const ai = { calls: [], text: HEARD, body: undefined, fail: null };
  const AI = { run: async (...args) => {
    ai.calls.push(args);
    if (ai.fail) return ai.fail();
    return ai.body !== undefined ? ai.body : { text: ai.text, word_count: 1, segments: [] };
  } };
  const said = [];
  const real = { log: console.log, warn: console.warn, info: console.info };
  console.warn = console.info = (...a) => said.push(a.join(" "));
  console.log = (...a) => { said.push(a.join(" ")); real.log(...a); };

  // A WAV as the page sends it; each part can be bent to make a bad one.
  const chunk = (id, data, size = data.length) => { const h = Buffer.alloc(8); h.write(id, "latin1"); h.writeUInt32LE(size >>> 0, 4); return Buffer.concat([h, data, Buffer.alloc(data.length & 1)]); };
  const fmt = ({ format = 1, channels = 1, rate = 16000, bits = 16, size = 16 } = {}) => {
    const b = Buffer.alloc(size);
    if (size >= 16) { b.writeUInt16LE(format, 0); b.writeUInt16LE(channels, 2); b.writeUInt32LE(rate, 4); b.writeUInt32LE(rate * channels * bits / 8, 8); b.writeUInt16LE(channels * bits / 8, 12); b.writeUInt16LE(bits, 14); }
    return chunk("fmt ", b);
  };
  const riff = (...chunks) => { const body = Buffer.concat([Buffer.from("WAVE"), ...chunks]); return chunk("RIFF", body); };
  const AUDIO = Buffer.from("AUDIOMARK".repeat(400));
  const WAV = riff(fmt(), chunk("data", AUDIO));
  const answers = [];
  const speak = async (bytes = WAV, opts = {}) => { const x = await call("/api/speech", { method: "POST", raw: bytes, type: "audio/wav", ...opts }); answers.push(x); return x; };
  const state = async () => (await call("/api/speech")).json;

  delete env.AI;
  r = await call("/api/speech");
  check("speech: not set up says off, not stored by the browser", r.status === 200 && r.json.on === false && r.headers.get("cache-control") === "no-store" && secure(r));
  r = await speak();
  check("speech: not set up, speaking is 503 in plain words", r.status === 503 && r.json.error === "Speaking is not set up yet. Ask Maxwell.");
  check("speech: the rest of the board still answers", (await call("/api/todos")).status === 200);
  env.AI = AI;
  r = await call("/api/speech");
  check("speech: set up says on, and nothing else", r.status === 200 && JSON.stringify(r.json) === '{"on":true}');

  check("speech: signed out, 401", (await call("/api/speech", { session: null })).status === 401 && (await speak(WAV, { session: null })).status === 401);
  const CARA2 = (await signIn({ email: "cara@example.test" })).session;
  env.STAFF = JSON.stringify({ "ann@example.test": "Ann", "bob@example.test": "Bob" });
  check("speech: not on STAFF, 403", (await call("/api/speech", { session: CARA2 })).status === 403 && (await speak(WAV, { session: CARA2 })).status === 403);
  env.STAFF = JSON.stringify(STAFF);
  check("speech: from another site, 403", (await speak(WAV, { origin: "https://evil.example" })).status === 403);
  check("speech: other methods, 405", (await call("/api/speech", { method: "PUT", raw: WAV, type: "audio/wav" })).status === 405
    && (await call("/api/speech", { method: "DELETE" })).status === 405);
  check("speech: none of those reached the speech service", ai.calls.length === 0);

  ai.text = "  The   barn is\nlisted.  Ask about overage. ";
  r = await speak(WAV, { origin: ORIGIN });
  check("speech: words come back tidied", r.status === 200 && r.json.text === "The barn is listed. Ask about overage." && r.headers.get("cache-control") === "no-store" && secure(r));
  const [model, ask, ...extra] = ai.calls[0];
  check("speech: one request, to Cloudflare's Whisper, with the whole WAV", ai.calls.length === 1 && !extra.length
    && model === "@cf/openai/whisper-large-v3-turbo" && Buffer.from(ask.audio, "base64").equals(WAV));
  check("speech: English, quiet stretches left out, the hint of surveying words, nothing else", ask.language === "en" && ask.vad_filter === true
    && ["Clitheroe", "Ribble Valley", "curtilage", "Class Q", "wayleave", "Dutch barn"].every((p) => ask.initial_prompt.includes(p))
    && Object.keys(ask).sort().join() === "audio,initial_prompt,language,vad_filter");

  ai.text = "";
  r = await speak();
  check("speech: nothing heard is empty text", r.status === 200 && r.json.text === "");
  ai.text = "   ";
  check("speech: only spaces is empty text", (await speak()).json.text === "");
  ai.text = HEARD;
  check("speech: a content type with extras is accepted", (await speak(WAV, { type: "Audio/WAV; rate=16000" })).status === 200);
  check("speech: other chunks before the sound are stepped over, odd sizes padded", (await speak(riff(chunk("LIST", Buffer.from("abc")), fmt({ size: 18 }), chunk("JUNK", Buffer.from("x")), chunk("data", AUDIO)))).status === 200);
  const sized = (n) => riff(fmt(), chunk("data", Buffer.alloc(n)));
  check("speech: a full 55 seconds is accepted", (await speak(sized(55 * 32000))).status === 200);

  let before = ai.calls.length;
  for (const type of ["audio/webm", "application/json", "text/plain", "multipart/form-data; boundary=x", null]) {
    r = await speak(WAV, { type });
    check(`speech: content type ${type} is 415`, r.status === 415 && r.json.error === "Send the recording as a WAV sound file.");
  }
  r = await speak(sized(57 * 32000));
  check("speech: too long is 413 in plain words", r.status === 413 && r.json.error === "That recording is too long. Press Stop sooner and try again.");
  let pulls = 0;
  const flood = new ReadableStream({ pull(ctl) { if (++pulls > 2000) ctl.close(); else ctl.enqueue(new Uint8Array(65536)); } });
  r = await worker.fetch(new Request(`${ORIGIN}/api/speech`, { method: "POST", body: flood, duplex: "half", headers: { "Content-Type": "audio/wav", Cookie: `__Host-board_session=${ANN}` } }), env);
  check("speech: an endless upload is cut off", r.status === 413 && pulls < 100);

  const patch = (at, text) => { const b = Buffer.from(WAV); b.write(text, at, "latin1"); return b; };
  const bad = {
    "empty body": Buffer.alloc(0),
    "too short to be a WAV": Buffer.from("RIFF"),
    "not a WAV at all": Buffer.from("x".repeat(100)),
    "no RIFF": patch(0, "RIFX"),
    "not WAVE": patch(8, "AVI "),
    "header only": riff(),
    "no fmt": riff(chunk("data", AUDIO)),
    "no data": riff(fmt()),
    "data before fmt": riff(chunk("data", AUDIO), fmt()),
    "empty data": riff(fmt(), chunk("data", Buffer.alloc(0))),
    "half a sample": riff(fmt(), chunk("data", Buffer.alloc(3))),
    "short fmt": riff(fmt({ size: 8 }), chunk("data", AUDIO)),
    "two fmt": riff(fmt(), fmt({ rate: 8000 }), chunk("data", AUDIO)),
    "not PCM": riff(fmt({ format: 3 }), chunk("data", AUDIO)),
    "stereo": riff(fmt({ channels: 2 }), chunk("data", AUDIO)),
    "8 kHz": riff(fmt({ rate: 8000 }), chunk("data", AUDIO)),
    "48 kHz": riff(fmt({ rate: 48000 }), chunk("data", AUDIO)),
    "8 bit": riff(fmt({ bits: 8 }), chunk("data", AUDIO)),
    "data longer than the file": riff(fmt(), chunk("data", AUDIO, AUDIO.length + 2)),
    "huge chunk size": riff(fmt(), chunk("JUNK", Buffer.alloc(4), 0xffffffff), chunk("data", AUDIO)),
    "chunk size that wraps backwards": riff(fmt(), chunk("JUNK", Buffer.alloc(4), 0xfffffff8), chunk("data", AUDIO)),
    "cut off inside fmt": WAV.subarray(0, 30),
    "cut off inside a chunk header": WAV.subarray(0, 40),
  };
  for (const [name, bytes] of Object.entries(bad)) {
    r = await speak(bytes);
    check(`speech: bad WAV (${name}) is a plain 400`, r.status === 400 && r.json.error === "That recording could not be read. Try again.");
  }
  check("speech: nothing refused reached the speech service", ai.calls.length === before);

  const AGAIN = "Your words could not be typed up. Try again.", USED = "Today's free speaking time is used up. It starts again tomorrow. Please type this one.";
  const aiError = (message) => () => { throw Object.assign(new Error(message), { name: "AiError" }); };
  for (const [name, message, out, text, log] of [["free time used up", "4006: you have used up your daily free allocation of 10,000 neurons SERVICE-DETAIL", 429, USED, "(AiError 4006)"],
    ["free time used up, worded only", "used up your daily free allocation SERVICE-DETAIL", 429, USED, "(AiError )"],
    ["out of room", "3040: Capacity temporarily exceeded SERVICE-DETAIL", 502, AGAIN, "(AiError 3040)"],
    ["any other failure", `network down SERVICE-DETAIL ${HEARD}`, 502, AGAIN, "(AiError )"]]) {
    ai.fail = aiError(message); logs.length = 0;
    r = await speak();
    check(`speech: ${name} is ${out} in plain words, only the name and number logged`, r.status === out && r.json.error === text
      && logs.length === 1 && logs[0] === `desk worker: speech: no answer from Workers AI ${log}`);
  }
  const realTimer = globalThis.setTimeout;
  let waited = 0;
  globalThis.setTimeout = (fn, ms, ...a) => { if (ms >= 1000) { waited = ms; ms = 10; } return realTimer(fn, ms, ...a); };
  ai.fail = () => new Promise(() => {});
  r = await speak();
  globalThis.setTimeout = realTimer;
  check("speech: the service is given 25 seconds, then asked to try again", waited === 25000 && r.status === 502 && r.json.error === AGAIN);
  ai.fail = null;
  for (const [name, body] of [["not an object", "oops"], ["without text", { word_count: 1 }], ["null", null]]) {
    ai.body = body;
    r = await speak();
    check(`speech: an answer that is ${name} asks to try again`, r.status === 502 && r.json.error === AGAIN);
  }
  ai.body = undefined;
  await speak();

  const everything = [...logs, ...said.filter((l) => !/^(PASS|FAIL) /.test(l))].join("\n");
  const errors = answers.filter((a) => a.status !== 200).map((a) => a.text).join("\n");
  const secrets = [HEARD, "AUDIOMARK", Buffer.from("AUDIOMARK").toString("base64"), "SERVICE-DETAIL"];
  check("speech: words, audio and the service's own message are never logged", secrets.every((x) => !everything.includes(x)));
  check("speech: nor sent back in an error", errors.length > 0 && secrets.every((x) => !errors.includes(x)));
  check("speech: nothing was saved in the List", ![...world.items.values()].some((it) => JSON.stringify(it).includes("WORDS-SPOKEN")));

  Object.assign(console, real);
  delete env.AI;
}

// ---------------------------------------------------------------- Director only jobs, and confirming a stage
{
  const HID = "C777-1", OPEN = "C777-2", NONE = "C777-9", SECRET = "HUSH-WORDS";
  const was = { STAFF: env.STAFF, DB: env.DB, FILES: env.FILES, LINK_KEY: env.LINK_KEY, SIGN_ORIGIN: env.SIGN_ORIGIN };
  Object.assign(env, { STAFF: JSON.stringify({ ...STAFF, "luke@example.test": "Luke" }), DB: fakeD1(), FILES: fakeKV(),
    LINK_KEY: "link-key-for-tests-".repeat(3), SIGN_ORIGIN: "https://sign.example.test", DIRECTORS: " Luke , Maxwell" });
  const w = await load();
  const LUKE = (await signIn({ email: "luke@example.test", w })).session, BOB = (await signIn({ email: "bob@example.test", w })).session;
  const as = (session) => (path, body, o = {}) => call(path, { w, session, ...(body !== undefined && { method: "POST", body }), ...o });
  const luke = as(LUKE), bob = as(BOB);
  const card = (ref) => ({ "Job ref": ref, Client: `${SECRET} Farm`, "Job status": "Active", Stage: "Waiting", Plan: { task: `${ref}|build|a`, step: "Write" } });
  for (const ref of [HID, OPEN]) {
    addItem({ TaskId: `_job|${ref}`, BoardDate: "_job", Task: JSON.stringify(ref === HID ? card(ref) : { "Job ref": ref, Client: "Open Farm" }) });
    const title = ref === HID ? SECRET : "Open card";
    addItem({ TaskId: `${ref}|build|a`, BoardDate: TODAY, Rank: 50, Title: title, Task: task(`${ref}|build|a`, title, { client: { name: title, other_jobs: ref === HID ? [] : [`${HID} ${SECRET}`, "Barn survey"] } }) });
    for (const day_ of ["_reports", "_planning"]) {
      const id = `${ref}|${day_ === "_reports" ? "class_q" : "valuation"}`;
      addItem({ TaskId: `_report|${id}`, BoardDate: day_, Task: JSON.stringify({ job_ref: ref, client: title, questions: [{ id: "q1", q: "Who owns it?", who: "client" }] }) });
    }
  }
  addItem({ TaskId: "_jobs|7", BoardDate: "_jobs", Rank: 7, Task: JSON.stringify([card(HID), { "Job ref": OPEN, Client: "Open Farm" }]) });
  const planningBefore = (await bob("/api/reports")).json.planning;

  // made while everyone can still see the job
  const ids = async (who) => (await who("/api/board")).json.tasks.map((t) => t.job_ref);
  check("director only: before it is marked, everyone sees the job", (await ids(bob)).includes(HID) && (await bob(`/api/jobs/${HID}`)).status === 200);
  const add = async (who, title, to) => (await who("/api/todos", { title, who: to, due: day(1), job: HID })).json.todo;
  const theirs = await add(luke, "HUSH-TASK for Luke", "Luke"), given = await add(luke, "Given to Bob", "Bob"), byBob = await add(bob, "Added by Bob", "Cara");
  const agreement = (await send({ job: HID, title: "HUSH-AGREEMENT" }, { w, session: LUKE })).json.agreement, open = (await send({ job: OPEN }, { w, session: LUKE })).json.agreement;
  const PID = encodeURIComponent(`${HID}|class_q`), NPID = encodeURIComponent(`${NONE}|class_q`);
  const jpegBytes = new Uint8Array([0xff, 0xd8, 0xff, 1, 2, 3]);
  const REF = (await luke(`/api/reports/${PID}/photos`, undefined, { method: "POST", raw: jpegBytes, type: "image/jpeg" })).json.ref;
  await luke(`/api/reports/${PID}/photos/${REF}/thumb`, undefined, { method: "POST", raw: jpegBytes, type: "image/jpeg" });

  check("director only: only a director may set or clear it", (await bob(`/api/jobs/${HID}/state`, { action: "director", on: true })).status === 403 && !byTask(`_state|${HID}`));
  r = await luke(`/api/jobs/${HID}/state`, { action: "director", on: true });
  check("director only: a director sets it, with who and when", r.status === 200 && r.json.state.director.by === "Luke" && !!JSON.parse(byTask(`_state|${HID}`).fields.Notes).director.at);
  check("the board tells the page who is a director", (await luke("/api/board")).json.director === true && (await bob("/api/board")).json.director === false);

  const bobBoard = await bob("/api/board");
  check("hidden: the job's cards are off the board, and not named on another job's card", !bobBoard.text.includes(HID) && !bobBoard.text.includes(SECRET)
    && bobBoard.json.tasks.some((t) => t.job_ref === OPEN && t.client.other_jobs.includes("Barn survey")) && (await ids(luke)).includes(HID));
  const bobJobs = (await bob("/api/jobs")).json, lukeJobs = (await luke("/api/jobs")).json;
  check("hidden: not in the jobs list or its states", !bobJobs.jobs.some((j) => j["Job ref"] === HID) && !(HID in bobJobs.states) && bobJobs.jobs.some((j) => j["Job ref"] === OPEN)
    && lukeJobs.jobs.some((j) => j["Job ref"] === HID) && lukeJobs.states[HID].director.by === "Luke");
  const packs = (await bob("/api/reports")).json;
  check("hidden: its report packs, and the count of those being prepared", !JSON.stringify(packs).includes(HID) && packs.reports.some((x) => x.job_ref === OPEN)
    && packs.planning === planningBefore - 1 && (await luke("/api/reports")).json.reports.some((x) => x.job_ref === HID));
  const bobTodos = (await bob("/api/todos")).json.todos.map((t) => t.title);
  check("hidden: its tasks, except one given to or added by that person", bobTodos.includes("Given to Bob") && bobTodos.includes("Added by Bob") && !bobTodos.includes("HUSH-TASK for Luke"));
  check("hidden: a task given to them can still be ticked", (await bob(`/api/todos/${given.id}`, { action: "done" })).status === 200 && (await bob(`/api/todos/${byBob.id}`, { action: "due", due: day(2) })).status === 200);
  const list = await bob("/api/agreements"), all = await bob("/api/agreements?status=all"), one = await bob(`/api/agreements?job=${HID}`);
  check("hidden: its agreements are in no list", !list.text.includes("HUSH") && !all.text.includes("HUSH") && all.json.agreements.some((a) => a.id === open.id)
    && one.status === 200 && one.json.agreements.length === 0 && (await luke(`/api/agreements?job=${HID}`)).json.agreements.length === 1);

  // every address that takes the job answers a non-director exactly as for one that does not exist
  const before = JSON.stringify([...world.items.values()]), events = () => env.DB.sqlite.prepare("SELECT COUNT(*) AS n FROM events").get().n, eventsBefore = events();
  const photo = { method: "POST", raw: jpegBytes, type: "image/jpeg" }, noAgreement = "00000000-0000-4000-8000-000000000000";
  const pairs = [
    ["GET job", (x) => bob(`/api/jobs/${x.ref}`)],
    ["POST state", (x) => bob(`/api/jobs/${x.ref}/state`, { action: "today" })],
    ["POST state (encoded)", (x) => bob(`/api/jobs/${x.ref.replace("-", "%2D")}/state`, { action: "confirm_stage" })],
    ["POST notes", (x) => bob(`/api/jobs/${x.ref}/notes`, { text: "hello" })],
    ["POST priority", (x) => bob(`/api/jobs/${x.ref}/priority`, {})],
    ["POST task", (x) => bob(`/api/tasks/${encodeURIComponent(`${x.ref}|build|a`)}`, { action: "claim" })],
    ["POST task note", (x) => bob(`/api/tasks/${encodeURIComponent(`${x.ref}|build|a`)}`, { action: "note", text: "x" })],
    ["POST todo", (x) => bob(`/api/todos/${x.todo}`, { action: "done" })],
    ["POST report", (x) => bob(`/api/reports/${x.pid}`, { action: "pack", pack_state: {} })],
    ["POST client form", (x) => bob(`/api/reports/${x.pid}/form`, {})],
    ["POST close client form", (x) => bob(`/api/reports/${x.pid}/form`, { action: "close" })],
    ["POST photo", (x) => bob(`/api/reports/${x.pid}/photos`, undefined, photo)],
    ["POST preview", (x) => bob(`/api/reports/${x.pid}/photos/${REF}/thumb`, undefined, photo)],
    ["GET photo", (x) => bob(`/api/reports/${x.pid}/photos/${REF}`)],
    ["GET preview", (x) => bob(`/api/reports/${x.pid}/photos/${REF}/thumb`)],
    ["GET agreement", (x) => bob(`/api/agreements/${x.agreement}`)],
    ["GET agreement PDF", (x) => bob(`/api/agreements/${x.agreement}/document.pdf`)],
    ["POST void", (x) => bob(`/api/agreements/${x.agreement}/void`, { reason: "x" })],
    ["POST downloaded", (x) => bob(`/api/agreements/${x.agreement}/downloaded`, {})],
    ["POST save", (x) => bob(`/api/agreements/${x.agreement}/save`, undefined, { method: "POST", raw: PDF, type: "application/pdf" })],
    ["POST email", (x) => bob(`/api/agreements/${x.agreement}/email/1`, {})],
  ];
  const H = { ref: HID, pid: PID, todo: theirs.id, agreement: agreement.id }, N = { ref: NONE, pid: NPID, todo: noAgreement, agreement: noAgreement };
  for (const [name, f] of pairs) {
    const h = await f(H), n_ = await f(N);
    check(`hidden: ${name} is 404, as for no such thing`, h.status === 404 && n_.status === 404 && h.text === n_.text);
  }
  r = await send({ job: "c777-1 ", title: "By Bob" }, { w, session: BOB });
  check("hidden: no agreement can be sent for it", r.status === 404 && r.json.error === "There is no job with that reference." && env.DB.sqlite.prepare("SELECT COUNT(*) AS n FROM envelopes").get().n === 2);
  check("hidden: none of that changed anything", JSON.stringify([...world.items.values()]) === before && events() === eventsBefore);
  check("hidden: a director still gets all of it", (await luke(`/api/jobs/${HID}`)).status === 200 && (await luke(`/api/reports/${PID}/photos/${REF}`)).status === 200
    && (await luke(`/api/agreements/${agreement.id}`)).status === 200 && (await luke(`/api/tasks/${encodeURIComponent(`${HID}|build|a`)}`, { action: "claim" })).status === 200);
  check("hidden: a claimed card stays hidden from the claimer who is not a director", byTask(`${HID}|build|a`).fields.ClaimedBy === "Luke"
    && ((byTask(`${HID}|build|a`).fields.ClaimedBy = "Bob"), !(await ids(bob)).includes(HID)));

  env.PHOTO_KEY = "photo-key-for-tests-".repeat(2);
  r = await raw(`/internal/photos/${PID}/${REF}`, { w, headers: { "X-Internal-Key": env.PHOTO_KEY } });
  check("hidden: the overnight research still reads its photos", r.status === 200);
  delete env.PHOTO_KEY;
  r = await raw("/internal/next-signer", { w, method: "POST", headers: { "X-Internal-Key": env.LINK_KEY, "Content-Type": "application/json" }, body: JSON.stringify({ id: agreement.id }) });
  check("hidden: the sign Worker can still move it on", r.status === 200 && r.json.ok === true);

  const safe = async () => [await bob("/api/board"), await bob("/api/jobs"), await bob(`/api/jobs/${HID}`), await bob("/api/reports"), await bob("/api/todos"), await bob("/api/agreements")];
  world.failStates = true;
  check("fail closed: states that cannot be read show nothing", (await safe()).every((x) => x.status === 502 && !x.text.includes(HID)));
  world.failStates = false;
  const kept = byTask(`_state|${HID}`).fields.Notes;
  byTask(`_state|${HID}`).fields.Notes = "{broken";
  check("fail closed: a state that cannot be understood keeps the job hidden", (await safe()).slice(0, 4).every((x) => !x.text.includes(SECRET)) && (await bob(`/api/jobs/${HID}`)).status === 404);
  byTask(`_state|${HID}`).fields.Notes = kept;

  delete env.DIRECTORS;
  check("no DIRECTORS: nobody is a director, and a marked job stays hidden", (await luke("/api/board")).json.director === false && (await luke(`/api/jobs/${HID}`)).status === 404
    && (await luke(`/api/jobs/${OPEN}/state`, { action: "director", on: true })).status === 403 && !byTask(`_state|${OPEN}`));
  env.DIRECTORS = "Luke,Maxwell";
  check("director only: Show to everyone", (await luke(`/api/jobs/${HID}/state`, { action: "director", on: false })).status === 200 && (await bob(`/api/jobs/${HID}`)).status === 200);

  r = await bob(`/api/jobs/${HID}/state`, { action: "confirm_stage", by: "Luke" });
  check("confirm stage: saved with who from the sign-in, and comes back with the jobs", r.status === 200 && r.json.state.stage_ok.by === "Bob" && (await bob("/api/jobs")).json.states[HID].stage_ok.by === "Bob");
  Object.assign(env, was); delete env.DIRECTORS;
}

const saveKey = env.SESSION_KEY; env.SESSION_KEY = "too-short";
check("SESSION_KEY missing or short: every request refused", (await call("/", { w: await load() })).status === 500);
env.SESSION_KEY = saveKey;

console.log(ok ? "ALL PASS" : "SOME FAILED");
process.exit(ok ? 0 : 1);

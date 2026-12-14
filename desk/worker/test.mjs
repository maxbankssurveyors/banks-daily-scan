// Desk Worker checks against a fake Microsoft sign-in (Entra) and a fake SharePoint List: sign-in and sessions,
// reading the board, every action, undo, limits, the eTag retry, and the live page.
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
  pageSize: 2, fail412: 0, during412: null, graphError: null, signin: null };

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
      return resp({ token_type: "Bearer", id_token: await s.token(s.nonce), access_token: "user-token-unused" });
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
      if ("Task" in patch || "TaskId" in patch || "BoardDate" in patch || "Rank" in patch) return resp({ error: "the Worker wrote a run-only column" }, 400);
      Object.assign(it.fields, patch); it.version++;
      return resp({ ...it.fields });
    }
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
async function signIn({ email = "ann@example.test", next, token, state, w = worker, loginCookie } = {}) {
  const start = await raw(`/auth/login${next !== undefined ? `?next=${encodeURIComponent(next)}` : ""}`, { w });
  const to = new URL(start.location);
  const nonce = to.searchParams.get("nonce");
  world.signin = { code: "code-123", challenge: to.searchParams.get("code_challenge"), nonce,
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

// Report packs: the run's pack from Task, what staff filled in from Notes; saving writes Notes only
addItem({ TaskId: "_report|C5-1|class_q", BoardDate: "_reports", Title: "Pack", Task: JSON.stringify({ report: "Class Q", questions: [{ id: "a", q: "A?" }], photos: [], due: "2027-01-02" }) });
addItem({ TaskId: "_report|C6-1|old", BoardDate: "", Title: "Gone", Task: JSON.stringify({ questions: [] }) });
r = await call("/api/reports", { w: worker });
check("reports: only the live packs, with their id", r.status === 200 && r.json?.reports.length === 1 && r.json.reports[0].id === "C5-1|class_q");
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
function agreementForm({ job = "C12-3", title = "Farm business tenancy, Glebe Farm", file = PDF, name = "FBT Glebe Farm.pdf", signers = SIGNERS } = {}) {
  const f = new FormData();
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
check("status=all (BanksSign): every agreement, voided and completed too, newest first", r.status === 200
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
delete env.DB; delete env.FILES; delete env.LINK_KEY; delete env.SIGN_ORIGIN;

const saveKey = env.SESSION_KEY; env.SESSION_KEY = "too-short";
check("SESSION_KEY missing or short: every request refused", (await call("/", { w: await load() })).status === 500);
env.SESSION_KEY = saveKey;

console.log(ok ? "ALL PASS" : "SOME FAILED");
process.exit(ok ? 0 : 1);

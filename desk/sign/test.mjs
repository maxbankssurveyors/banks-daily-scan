import { readFileSync } from "node:fs";
// Sign Worker checks against a fake D1 (node:sqlite) and a fake KV: links, the page in every state, signing in
// order, completing, declining, limits, headers and the PDF. No network, no packages, made-up people.
// Run from the repo folder: node desk/sign/test.mjs
import { createHmac } from "node:crypto";
import { fakeD1, fakeKV } from "./fakes.mjs";

let ok = true;
function check(name, cond) {
  console.log((cond ? "PASS " : "FAIL ") + name);
  ok &&= !!cond;
}

const worker = (await import("./src/index.js")).default;
const ORIGIN = "https://sign.example.test";
const KEY = "test-link-key-".repeat(3);
const env = { DB: fakeD1(), FILES: fakeKV(), LINK_KEY: KEY, SIGN_ORIGIN: ORIGIN };
const db = env.DB.sqlite;
const day = (n) => new Date(Date.now() + n * 864e5).toISOString();

// The link made the way the README says, independently of the Worker.
const mac = (id, pos, key = KEY) => createHmac("sha256", key).update(`${id}/${pos}`).digest("base64url").slice(0, 32);
const link = (id, pos) => `/s/${id}/${pos}/${mac(id, pos)}`;

let n = 0;
function seed({ title = "Farm business tenancy, Glebe Farm", status = "out", expires = day(30), file = "FBT Glebe Farm.pdf",
  signers = [["Ann Landlord", "Landlord"], ["Tom Tenant", "Tenant"]] } = {}) {
  const id = `00000000-0000-4000-8000-${String(++n).padStart(12, "0")}`;
  db.prepare("INSERT INTO envelopes (id, job_ref, title, file_name, file_sha256, file_size, status, created_by, created_at, expires_at) "
    + "VALUES (?, 'C12-3', ?, ?, 'abc', 10, ?, 'Luke', ?, ?)").run(id, title, file, status, day(-1), expires);
  signers.forEach(([name, role], i) => db.prepare("INSERT INTO signers (envelope_id, position, name, role, status) VALUES (?, ?, ?, ?, 'waiting')")
    .run(id, i + 1, name, role ?? null));
  return id;
}
const signer = (id, pos) => db.prepare("SELECT * FROM signers WHERE envelope_id = ? AND position = ?").get(id, pos);
const envelope = (id) => db.prepare("SELECT * FROM envelopes WHERE id = ?").get(id);
const events = (id, what) => db.prepare("SELECT * FROM events WHERE envelope_id = ? AND what = ?").all(id, what);

async function call(path, { method = "GET", body, headers = {}, country = "GB" } = {}) {
  const init = { method, headers: { "CF-Connecting-IP": "203.0.113.7", "User-Agent": "TestBrowser/1.0", ...headers } };
  if (body !== undefined) {
    init.body = typeof body === "string" ? body : JSON.stringify(body);
    if (!("Content-Type" in headers)) init.headers["Content-Type"] = "application/json";
  }
  const req = new Request(ORIGIN + path, init);
  if (country !== null) Object.defineProperty(req, "cf", { value: { country } });
  const res = await worker.fetch(req, env);
  const text = res.headers.get("Content-Type")?.includes("pdf") ? null : await res.text();
  let data = null;
  try { data = JSON.parse(text); } catch { /* a page */ }
  return { res, status: res.status, text, data, h: (k) => res.headers.get(k) || "" };
}
const post = (path, body, opts = {}) => call(path, { method: "POST", body, ...opts, headers: { Origin: ORIGIN, ...(opts.headers || {}) } });
const signBody = (o = {}) => ({ typed_name: "Ann Landlord", read: true, consent: true, signature: null, ...o });
// A tiny real PNG (1x1), as a canvas would make.
const PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==";

// ---------------------------------------------------------------- links
const A = seed();
{
  const bad = await call(`/s/${A}/1/${"x".repeat(32)}`);
  check("bad mac: 404 'This link is not right'", bad.status === 404 && bad.text.includes("This link is not right"));
  const other = await call(`/s/${A}/1/${mac(A, 1, "another-key-".repeat(3))}`);
  check("mac made with another key: 404", other.status === 404);
  const swapped = await call(`/s/${A}/2/${mac(A, 1)}`);
  check("signer 1's mac on position 2: 404", swapped.status === 404);
  const short = await call(`/s/${A}/1/${mac(A, 1).slice(0, 31)}`);
  check("short mac: 404", short.status === 404);
  const missing = await call(`/s/${A}/1`);
  check("no mac: 404", missing.status === 404 && missing.text.includes("This link is not right"));
  const ghost = "00000000-0000-4000-8000-999999999999";
  const unknown = await call(link(ghost, 1));
  check("unknown envelope with a good mac: same 404 page", unknown.status === 404 && unknown.text.includes("This link is not right"));
  const noSigner = await call(link(A, 3));
  check("position with no signer: 404", noSigner.status === 404);
  const zero = await call(`/s/${A}/01/${mac(A, "01")}`);
  check("position written '01': 404", zero.status === 404);
  for (const p of ["/", "/s/", "/robots.txt", `${link(A, 1)}/`, `${link(A, 1)}/other`]) {
    check(`GET ${p.replace(A, "{id}").replace(mac(A, 1), "{mac}")}: 404`, (await call(p)).status === 404);
  }
  check("GET .../sign: 404", (await call(`${link(A, 1)}/sign`)).status === 404);
  check("POST to the page itself: 404", (await post(link(A, 1), {})).status === 404);
  const badPost = await post(`/s/${A}/1/${"x".repeat(32)}/sign`, signBody());
  check("POST sign with a bad mac: 404 JSON {error}", badPost.status === 404 && typeof badPost.data?.error === "string");
  check("bad links record no view", signer(A, 1).viewed_at === null && events(A, "viewed").length === 0);
}

// ---------------------------------------------------------------- the page, ready to sign
{
  const p = await call(link(A, 1));
  check("good link: 200", p.status === 200);
  check("page shows the title", p.text.includes("Farm business tenancy, Glebe Farm"));
  check("page says Sent by Banks Chartered Surveyors", p.text.includes("Sent by Banks Chartered Surveyors"));
  check("page embeds the PDF and links to it", p.text.includes(`<iframe class="pdf" src="${link(A, 1)}/document.pdf"`)
    && p.text.includes(`href="${link(A, 1)}/document.pdf"`) && p.text.includes("Open the document"));
  check("page lists the signers in order", p.text.indexOf("Ann Landlord") < p.text.indexOf("Tom Tenant") && p.text.includes("(you)"));
  check("page: your turn", p.text.includes("Your turn") && p.text.includes("Please read and sign"));
  check("page has both ticks, name, canvas, Sign, Decline", p.text.includes("I have read the document")
    && p.text.includes("I agree to sign electronically, and that this has the same legal effect as signing on paper")
    && p.text.includes('id="name"') && p.text.includes('<canvas id="pad"') && p.text.includes('id="clear"')
    && p.text.includes(">Sign</button>") && p.text.includes("Decline to sign"));
  check("opening the page alone records no view (link checkers open links too)", signer(A, 1).viewed_at === null
    && events(A, "viewed").length === 0);
  check("page's script reports the view", p.text.includes('"/viewed"'));
  await call(link(A, 1) + "/viewed", { method: "POST", body: {}, headers: { "Content-Type": "application/json" } });
  const s1 = signer(A, 1);
  check("first view report sets viewed_at and adds one 'viewed' event", !!s1.viewed_at && events(A, "viewed").length === 1
    && events(A, "viewed")[0].who === "Ann Landlord" && events(A, "viewed")[0].ip === "203.0.113.7");
  await call(link(A, 1) + "/viewed", { method: "POST", body: {}, headers: { "Content-Type": "application/json" } });
  check("second view report: viewed_at kept, still one 'viewed' event", signer(A, 1).viewed_at === s1.viewed_at && events(A, "viewed").length === 1);

  // headers
  check("page: Cache-Control no-store", p.h("Cache-Control") === "no-store");
  check("page: Referrer-Policy no-referrer", p.h("Referrer-Policy") === "no-referrer");
  check("page: X-Robots-Tag noindex", p.h("X-Robots-Tag").includes("noindex"));
  check("page: nosniff", p.h("X-Content-Type-Options") === "nosniff");
  check("page: X-Frame-Options DENY", p.h("X-Frame-Options") === "DENY");
  const csp = p.h("Content-Security-Policy");
  const nonce = /script-src 'nonce-([A-Za-z0-9_-]+)'/.exec(csp)?.[1];
  check("page: CSP frame-ancestors 'none', default-src 'none', nonce on script and style", csp.includes("frame-ancestors 'none'")
    && csp.includes("default-src 'none'") && !!nonce && p.text.includes(`<script nonce="${nonce}">`) && p.text.includes(`<style nonce="${nonce}">`)
    && !csp.includes("unsafe-inline"));
  const nonce2 = /'nonce-([A-Za-z0-9_-]+)'/.exec((await call(link(A, 1))).h("Content-Security-Policy"))?.[1];
  check("a new nonce each time", nonce2 && nonce2 !== nonce);
  const script = /<script nonce="[^"]+">([\s\S]*?)<\/script>/.exec(p.text)?.[1] || "";
  let parses = false;
  try { new Function(script); parses = true; } catch (e) { console.log(e); }
  check("the page's script is valid JavaScript", parses && script.length > 200);
  const nf = await call("/nothing");
  check("404 page also has the headers", nf.h("Cache-Control") === "no-store" && nf.h("Referrer-Policy") === "no-referrer"
    && nf.h("X-Robots-Tag").includes("noindex") && nf.h("X-Content-Type-Options") === "nosniff" && nf.h("X-Frame-Options") === "DENY"
    && nf.h("Content-Security-Policy").includes("frame-ancestors 'none'"));
}

// ---------------------------------------------------------------- order, signing, completing
{
  const p2 = await call(link(A, 2));
  check("signer 2 before signer 1: 'Ann Landlord needs to sign first'", p2.status === 200 && p2.text.includes("Ann Landlord needs to sign first")
    && !p2.text.includes('<canvas id="pad"') && p2.text.includes("Their turn") && p2.text.includes("Decline to sign"));
  const early = await post(`${link(A, 2)}/sign`, signBody({ typed_name: "Tom Tenant" }));
  check("signer 2 cannot sign before signer 1: 409", early.status === 409 && early.data?.error === "Ann Landlord needs to sign first.");
  check("signer 2 still waiting", signer(A, 2).status === "waiting" && events(A, "signed").length === 0);

  const longUa = "U".repeat(400);
  const s = await post(`${link(A, 1)}/sign`, signBody({ typed_name: "  Ann   Landlord ", signature: PNG }), { headers: { "User-Agent": longUa } });
  check("signer 1 signs: 200 {ok:true}", s.status === 200 && s.data?.ok === true && s.data.completed === false);
  const r1 = signer(A, 1);
  check("signer 1 recorded: signed, name tidied, signature, ip, country, UA capped at 300", r1.status === "signed" && !!r1.signed_at
    && r1.typed_name === "Ann Landlord" && r1.signature === PNG && r1.ip === "203.0.113.7" && r1.country === "GB" && r1.user_agent.length === 300);
  check("'signed' event added", events(A, "signed").length === 1 && events(A, "signed")[0].who === "Ann Landlord");
  check("envelope still out", envelope(A).status === "out");

  const again = await post(`${link(A, 1)}/sign`, signBody());
  check("double sign: 409 'already signed'", again.status === 409 && /already signed/.test(again.data?.error) && events(A, "signed").length === 1);

  const thanks = await call(link(A, 1));
  check("signer 1's page: thank you, date, waiting for the others", thanks.text.includes("Thank you, you have signed")
    && thanks.text.includes("We are waiting for the others to sign") && !thanks.text.includes('<canvas id="pad"')
    && !thanks.text.includes("Decline to sign"));

  const s2 = await post(`${link(A, 2)}/sign`, signBody({ typed_name: "Tom Tenant" }), { country: null });
  check("signer 2 signs: 200, completed", s2.status === 200 && s2.data?.completed === true);
  const e = envelope(A);
  check("last signer completes the envelope", e.status === "completed" && !!e.completed_at);
  check("signer 2 without a drawn signature or country", signer(A, 2).signature === null && signer(A, 2).country === null);
  check("one 'completed' event", events(A, "completed").length === 1);
  const done = await call(link(A, 1));
  check("signer 1's page now: Everyone has now signed", done.text.includes("Everyone has now signed"));
  const done2 = await call(link(A, 2));
  check("signer 2's page: thank you", done2.text.includes("Thank you, you have signed"));
}

// ---------------------------------------------------------------- three signers, a race
{
  const B = seed({ signers: [["One"], ["Two"], ["Three"]] });
  const [x, y] = await Promise.all([post(`${link(B, 1)}/sign`, signBody({ typed_name: "One" })), post(`${link(B, 1)}/sign`, signBody({ typed_name: "One" }))]);
  check("two clicks at once: one 200, one 409", [x.status, y.status].sort().join() === "200,409" && events(B, "signed").length === 1);
  const skip = await post(`${link(B, 3)}/sign`, signBody({ typed_name: "Three" }));
  check("signer 3 cannot skip signer 2", skip.status === 409 && skip.data?.error === "Two needs to sign first.");
  check("envelope with 3 signers not completed after 1", envelope(B).status === "out");
}

// ---------------------------------------------------------------- checks on what is sent
{
  const C = seed({ signers: [["Cat"]] });
  const u = `${link(C, 1)}/sign`;
  const cross = await post(u, signBody(), { headers: { Origin: "https://evil.example.test" } });
  check("cross-origin POST: 403, nothing saved", cross.status === 403 && signer(C, 1).status === "waiting");
  const form = await post(u, "typed_name=Cat", { headers: { "Content-Type": "application/x-www-form-urlencoded" } });
  check("not JSON: 415", form.status === 415);
  const junk = await post(u, "{not json");
  check("bad JSON: 400", junk.status === 400);
  check("no ticks: 400", (await post(u, signBody({ read: false }))).status === 400);
  check("consent missing: 400", (await post(u, signBody({ consent: undefined }))).status === 400);
  check("consent as a string 'true': 400", (await post(u, signBody({ consent: "true" }))).status === 400);
  check("empty name: 400", (await post(u, signBody({ typed_name: "   " }))).status === 400);
  check("name 121 characters: 400", (await post(u, signBody({ typed_name: "a".repeat(121) }))).status === 400);
  check("name not a string: 400", (await post(u, signBody({ typed_name: 42 }))).status === 400);
  const gif = "data:image/png;base64," + Buffer.from("GIF89a-not-a-png-at-all").toString("base64");
  check("PNG data URL that is not a PNG: 400", (await post(u, signBody({ signature: gif }))).status === 400);
  check("JPEG data URL: 400", (await post(u, signBody({ signature: PNG.replace("image/png", "image/jpeg") }))).status === 400);
  check("signature not base64: 400", (await post(u, signBody({ signature: PNG + "!!" }))).status === 400);
  check("signature as an object: 400", (await post(u, signBody({ signature: { src: PNG } }))).status === 400);
  const big = "data:image/png;base64,iVBORw0KGgoA" + "A".repeat(200 * 1024);
  check("signature over 200 KB: 400", (await post(u, signBody({ signature: big }))).status === 400);
  const huge = await post(u, signBody({ signature: "data:image/png;base64," + "A".repeat(400 * 1024) }));
  check("body over the limit: 413", huge.status === 413);
  check("after all that, Cat still waiting and no events", signer(C, 1).status === "waiting" && events(C, "signed").length === 0);
  const noOrigin = await call(u, { method: "POST", body: signBody({ typed_name: "Cat", signature: PNG }) });
  check("POST with no Origin header (same-site tools): allowed", noOrigin.status === 200 && envelope(C).status === "completed");
}

// ---------------------------------------------------------------- declining
{
  const D = seed();
  const u = `${link(D, 2)}/decline`;
  check("decline with no reason: 400", (await post(u, { reason: "  " })).status === 400);
  check("decline reason over 500: 400", (await post(u, { reason: "r".repeat(501) })).status === 400);
  check("decline cross-origin: 403", (await post(u, { reason: "No" }, { headers: { Origin: "https://evil.example.test" } })).status === 403);
  const d = await post(u, { reason: "The rent is wrong.\nPlease call me." });
  check("signer 2 declines (before their turn): 200", d.status === 200 && d.data?.ok === true);
  const s2 = signer(D, 2);
  check("signer declined with reason, ip, country", s2.status === "declined" && s2.decline_reason === "The rent is wrong.\nPlease call me."
    && s2.ip === "203.0.113.7" && s2.country === "GB");
  check("envelope declined, one 'declined' event", envelope(D).status === "declined" && events(D, "declined").length === 1);
  const p1 = await call(link(D, 1));
  check("signer 1's page: declined by Tom Tenant, no Sign form", p1.text.includes("This agreement was declined")
    && p1.text.includes("Tom Tenant declined to sign") && !p1.text.includes('<canvas id="pad"'));
  const p2 = await call(link(D, 2));
  check("signer 2's page: You declined to sign", p2.text.includes("You declined to sign"));
  const s = await post(`${link(D, 1)}/sign`, signBody());
  check("sign after a decline: 409", s.status === 409 && /declined/.test(s.data?.error) && signer(D, 1).status === "waiting");
  const again = await post(u, { reason: "again" });
  check("decline twice: 409", again.status === 409 && events(D, "declined").length === 1);
}

// ---------------------------------------------------------------- withdrawn and expired
{
  const V = seed({ status: "voided" });
  const p = await call(link(V, 1));
  check("voided: 'This agreement was withdrawn', no document, no form", p.status === 200 && p.text.includes("This agreement was withdrawn")
    && !p.text.includes("<iframe") && !p.text.includes('<canvas id="pad"') && !p.text.includes("Decline to sign"));
  check("voided: sign 409", (await post(`${link(V, 1)}/sign`, signBody())).status === 409);
  check("voided: decline 409", (await post(`${link(V, 1)}/decline`, { reason: "x" })).status === 409);
  await env.FILES.put(`pdf:${V}`, "%PDF-1.4 voided");
  check("voided: document.pdf 410", (await call(`${link(V, 1)}/document.pdf`)).status === 410);

  const X = seed({ expires: day(-0.01) });
  const px = await call(link(X, 1));
  check("expired: 'This link has expired', no form", px.text.includes("This link has expired") && !px.text.includes('<canvas id="pad"'));
  const sx = await post(`${link(X, 1)}/sign`, signBody());
  check("expired: sign 409 with 'expired'", sx.status === 409 && /expired/.test(sx.data?.error) && signer(X, 1).status === "waiting");
  check("expired: decline 409", (await post(`${link(X, 1)}/decline`, { reason: "x" })).status === 409);
  check("expired: document.pdf 410", (await call(`${link(X, 1)}/document.pdf`)).status === 410);
}

// ---------------------------------------------------------------- escaping
{
  const E = seed({ title: `<script>alert(1)</script> & "Glebe"`, signers: [[`"><img src=x onerror=alert(1)>`, "<b>Landlord</b>"], ["Bob"]] });
  const p = await call(link(E, 1));
  check("title escaped", p.text.includes("&#60;script&#62;alert(1)&#60;/script&#62; &#38; &#34;Glebe&#34;") && !p.text.includes("<script>alert"));
  check("signer name and role escaped", !p.text.includes("<img src=x") && !p.text.includes("<b>Landlord") && p.text.includes("&#60;b&#62;Landlord"));
  check("only our one script tag", (p.text.match(/<script/g) || []).length === 1);
  const p2 = await call(link(E, 2));
  check("'needs to sign first' with an odd name is escaped", p2.text.includes("&#34;&#62;&#60;img src=x onerror=alert(1)&#62; needs to sign first"));
}

// ---------------------------------------------------------------- the PDF
{
  const F = seed({ file: 'Lease "draft"\r\nX-Bad: 1 ../ é.pdf' });
  const missing = await call(`${link(F, 1)}/document.pdf`);
  check("PDF not in KV yet: 503 'Try again in a minute', Retry-After", missing.status === 503 && missing.text.includes("Try again in a minute")
    && missing.h("Retry-After") === "60" && missing.h("Cache-Control") === "no-store");
  const bytes = new Uint8Array([0x25, 0x50, 0x44, 0x46, 0x2d, 0x31, 0x2e, 0x37, 0x0a, 0xff, 0x00, 0x80]);
  await env.FILES.put(`pdf:${F}`, bytes);
  const r = await call(`${link(F, 1)}/document.pdf`);
  const got = new Uint8Array(await r.res.arrayBuffer());
  check("document.pdf: 200 application/pdf, the exact bytes", r.status === 200 && r.h("Content-Type") === "application/pdf"
    && got.length === bytes.length && got.every((b, i) => b === bytes[i]));
  const cd = r.h("Content-Disposition");
  check("document.pdf: inline, safe file name", /^inline; filename="[A-Za-z0-9 ._()-]+\.pdf"$/.test(cd) && !/[\r\n"]/.test(cd.slice(18, -1)));
  console.log(`      (Content-Disposition: ${cd})`);
  check("document.pdf: may be framed by this site only", r.h("X-Frame-Options") === "SAMEORIGIN"
    && r.h("Content-Security-Policy").includes("frame-ancestors 'self'") && !r.h("Content-Security-Policy").includes("frame-ancestors 'none'"));
  check("document.pdf: no-store, no-referrer, noindex, nosniff", r.h("Cache-Control") === "no-store" && r.h("Referrer-Policy") === "no-referrer"
    && r.h("X-Robots-Tag").includes("noindex") && r.h("X-Content-Type-Options") === "nosniff");
  check("document.pdf with a bad mac: 404", (await call(`/s/${F}/1/${"y".repeat(32)}/document.pdf`)).status === 404);
  check("document.pdf on a completed envelope: still allowed (503 here, as not in KV)", (await call(`${link(A, 1)}/document.pdf`)).status === 503);
  check("viewing the PDF records no event", events(F, "viewed").length === 0);
}

// ---------------------------------------------------------------- not set up
{
  const short = { ...env, LINK_KEY: "too-short" };
  const r = await worker.fetch(new Request(ORIGIN + link(A, 1)), short);
  check("LINK_KEY under 32 characters: 500 not set up", r.status === 500 && (await r.text()).includes("not set up"));
  const none = await worker.fetch(new Request(ORIGIN + link(A, 1)), { DB: env.DB, FILES: env.FILES });
  check("no LINK_KEY: 500", none.status === 500);
  const j = await worker.fetch(new Request(ORIGIN + `${link(A, 1)}/sign`, { method: "POST", body: "{}" }), short);
  check("not set up on POST: JSON {error}", j.status === 500 && typeof (await j.json()).error === "string");
}

// ---------------------------------------------------------------- the page's files
{
  const assets = { ...env, ASSETS: { fetch: async (req) => new Response("<svg/>", { headers: { "Content-Type": "image/svg+xml" } }) } };
  const r = await worker.fetch(new Request(ORIGIN + "/logo.svg"), assets);
  check("/logo.svg from ASSETS, with the headers", r.status === 200 && r.headers.get("X-Content-Type-Options") === "nosniff"
    && r.headers.get("Referrer-Policy") === "no-referrer");
  const other = await worker.fetch(new Request(ORIGIN + "/README.md"), assets);
  check("other files are not served", other.status === 404);
}

// ---------------------------------------------------------------- the next signer (BOARD service binding)
{
  const calls = [];
  const fakeBoard = (fail) => ({
    fetch: async (url, init) => {
      calls.push({ url: String(url), method: init?.method, headers: init?.headers || {}, body: init?.body });
      if (fail) throw new Error("board is down");
      return new Response(JSON.stringify({ ok: true }), { headers: { "Content-Type": "application/json" } });
    },
  });
  const fakeCtx = () => { const waits = []; return { waits, waitUntil: (p) => waits.push(p) }; };
  const signWith = async (path, body, envX, ctx) => {
    const req = new Request(ORIGIN + path, { method: "POST", body: JSON.stringify(body),
      headers: { Origin: ORIGIN, "Content-Type": "application/json", "CF-Connecting-IP": "203.0.113.7" } });
    const res = await worker.fetch(req, envX, ctx);
    await Promise.all(ctx?.waits || []);
    return { status: res.status, data: await res.json() };
  };

  const G = seed();
  const envB = { ...env, BOARD: fakeBoard(false) };
  const c1 = fakeCtx();
  const g1 = await signWith(`${link(G, 1)}/sign`, signBody(), envB, c1);
  const sent = calls[0];
  check("signer 1 of 2 signs: one next-signer call, through waitUntil", g1.status === 200 && g1.data?.completed === false
    && calls.length === 1 && c1.waits.length === 1);
  check("next-signer call: POST https://board.internal/internal/next-signer, JSON {id}, X-Internal-Key = LINK_KEY",
    sent?.url === "https://board.internal/internal/next-signer" && sent.method === "POST"
    && sent.headers["Content-Type"] === "application/json" && sent.headers["X-Internal-Key"] === KEY
    && JSON.stringify(JSON.parse(sent.body)) === JSON.stringify({ id: G }));
  const c2 = fakeCtx();
  const g2 = await signWith(`${link(G, 2)}/sign`, signBody({ typed_name: "Tom Tenant" }), envB, c2);
  check("last signer signs: no next-signer call", g2.status === 200 && g2.data?.completed === true && calls.length === 1 && c2.waits.length === 0);

  const H = seed();
  const errors = [];
  const realError = console.error;
  console.error = (...a) => errors.push(a.join(" "));
  const c3 = fakeCtx();
  let h1;
  try { h1 = await signWith(`${link(H, 1)}/sign`, signBody(), { ...env, BOARD: fakeBoard(true) }, c3); }
  finally { console.error = realError; }
  check("BOARD throws: signer still gets 200 and the signature is stored", h1.status === 200 && h1.data?.ok === true
    && signer(H, 1).status === "signed" && events(H, "signed").length === 1 && calls.length === 2);
  check("BOARD failure logged without the key", errors.length === 1 && errors[0].includes("next-signer") && !errors[0].includes(KEY));

  const I = seed();
  const i1 = await signWith(`${link(I, 1)}/sign`, signBody(), env, fakeCtx());
  check("no BOARD binding: signs fine, no call", i1.status === 200 && signer(I, 1).status === "signed" && calls.length === 2);
  const J = seed();
  const j1 = await worker.fetch(new Request(ORIGIN + `${link(J, 1)}/sign`, { method: "POST", body: JSON.stringify(signBody()),
    headers: { Origin: ORIGIN, "Content-Type": "application/json" } }), envB);
  check("BOARD but no ctx: signs fine", j1.status === 200 && signer(J, 1).status === "signed");
  check("wrangler.toml binds BOARD to banks-job-board", /\{\s*binding = "BOARD", service = "banks-job-board"\s*\}/
    .test(readFileSync(new URL("./wrangler.toml", import.meta.url), "utf8")));
}

// the page's script is client() sent as text: the build must not add __name(...) calls to it (see wrangler.toml)
check("wrangler.toml keeps keep_names = false", /^keep_names = false$/m.test(readFileSync(new URL("./wrangler.toml", import.meta.url), "utf8")));

// ---------------------------------------------------------------- client forms (/f/{id}/{mac})
{
  const fmac = (id, key = KEY) => createHmac("sha256", key).update(`form/${id}`).digest("base64url").slice(0, 32);
  const flink = (id) => `/f/${id}/${fmac(id)}`;
  let fn = 0;
  const seedForm = ({ status = "open", questions = [
    { id: "cafe", q: "How many seats will the café have?", hint: "Inside and outside", start: "" },
    { id: "hours", q: "Opening hours you want", hint: "", start: "9 to 5 <b>daily</b>" },
  ], answers = null, submitted = null } = {}) => {
    const id = `10000000-0000-4000-8000-${String(++fn).padStart(12, "0")}`;
    db.prepare("INSERT INTO forms (id, pack_id, job_ref, report, client_name, questions, answers, status, created_by, created_at, submitted_at) "
      + "VALUES (?, 'C150-4|planning_statement', 'C150-4', 'Planning Statement', 'Bleasdale Farm Foods', ?, ?, ?, 'Luke', ?, ?)")
      .run(id, JSON.stringify(questions), answers && JSON.stringify(answers), status, day(-1), submitted);
    return id;
  };
  const form = (id) => db.prepare("SELECT * FROM forms WHERE id = ?").get(id);
  const save = (id, answers, opts = {}) => post(`${flink(id)}/save`, answers === undefined ? {} : { answers }, opts);

  const F = seedForm();
  check("form: bad mac 404, another key 404, a signing-style mac 404, unknown form 404", (await call(`/f/${F}/${"x".repeat(32)}`)).status === 404
    && (await call(`/f/${F}/${fmac(F, "another-key-".repeat(3))}`)).status === 404
    && (await call(`/f/${F}/${mac(F, 1)}`)).status === 404
    && (await call(flink("10000000-0000-4000-8000-999999999999"))).status === 404
    && (await call(`/f/${F}`)).status === 404 && (await call(`${flink(F)}/other`)).status === 404);
  check("form: save with a bad mac 404 JSON, nothing stored", (await post(`/f/${F}/${"x".repeat(32)}/save`, { answers: { cafe: "x" } })).status === 404
    && form(F).answers === null);
  const p = await call(flink(F));
  check("form page: 200 with the firm, the report, the short line, each question, hint and a prefilled box", p.status === 200
    && p.text.includes("Banks Chartered Surveyors") && p.text.includes("<h1>Planning Statement</h1>")
    && p.text.includes("Please answer what you can. Leave anything you are not sure of blank.")
    && p.text.includes("1. How many seats will the café have?") && p.text.includes("Inside and outside")
    && p.text.includes('aria-describedby="h0"') && p.text.includes('<label class="field" for="q1">')
    && p.text.includes("9 to 5 &#60;b&#62;daily&#60;/b&#62;</textarea>") && p.text.includes(">Save my answers</button>")
    && p.text.includes('src="/logo.svg"'));
  const csp = p.h("Content-Security-Policy"), nonce = /script-src 'nonce-([A-Za-z0-9_-]+)'/.exec(csp)?.[1];
  check("form page: no-store, no referrer, noindex, CSP with a nonce, its own script", p.h("Cache-Control") === "no-store"
    && p.h("Referrer-Policy") === "no-referrer" && p.h("X-Robots-Tag").includes("noindex") && csp.includes("frame-ancestors 'none'")
    && !!nonce && p.text.includes(`<script nonce="${nonce}">`) && p.text.includes('"/save"') && !p.text.includes('"/viewed"'));

  check("form save: from another site 403, not JSON 415, no answers 400, an answer not text 400",
    (await save(F, { cafe: "x" }, { headers: { Origin: "https://evil.example" } })).status === 403
    && (await post(`${flink(F)}/save`, "answers=x", { headers: { "Content-Type": "application/x-www-form-urlencoded" } })).status === 415
    && (await save(F, undefined)).status === 400 && (await save(F, ["x"])).status === 400 && (await save(F, { cafe: 5 })).status === 400
    && form(F).answers === null);
  check("form save: an answer over 2,000 characters 400; a body over 64 KB 413", (await save(F, { cafe: "x".repeat(2001) })).status === 400
    && (await save(F, { cafe: "x".repeat(70 * 1024) })).status === 413 && form(F).answers === null);
  const s1 = await save(F, { cafe: "  30 inside,\r\n12 outside  ", hours: "", other: "not on the form" });
  const row = form(F);
  check("form save: 200; answers trimmed, blanks and unknown questions left out; when, IP, browser and country kept", s1.status === 200
    && s1.data?.ok === true && row.answers === JSON.stringify({ cafe: "30 inside,\n12 outside" }) && !!row.submitted_at
    && row.ip === "203.0.113.7" && row.user_agent === "TestBrowser/1.0" && row.country === "GB");
  const p2 = await call(flink(F));
  check("after saving: thank-you state, saved answer shown, blank one stays blank (not the starting value)", p2.text.includes("Thank you, your answers are saved")
    && p2.text.includes("change them until we close the form") && p2.text.includes("30 inside,\n12 outside</textarea>")
    && !p2.text.includes("9 to 5 &#60;b&#62;"));
  const s2 = await save(F, { cafe: "40 seats", hours: "9 to 5" });
  check("form save again: the answers are replaced", s2.status === 200 && JSON.parse(form(F).answers).cafe === "40 seats" && JSON.parse(form(F).answers).hours === "9 to 5");

  const C = seedForm({ status: "closed", answers: { cafe: "20" }, submitted: day(-1) });
  const c1 = await save(C, { cafe: "99" });
  const cp = await call(flink(C));
  check("closed form: save 409, nothing changed; page says closed with no boxes", c1.status === 409 && c1.data.error.includes("closed")
    && JSON.parse(form(C).answers).cafe === "20" && cp.status === 200 && cp.text.includes("This form is closed") && !cp.text.includes("<textarea"));
}

console.log(ok ? "\nAll sign Worker checks passed." : "\nSome sign Worker checks FAILED.");
process.exit(ok ? 0 : 1);

// Leads: the pure part (no network). A lead is one List item; this is the record in its Task column, how a new
// contact becomes one or joins one, and which group of the Leads page it is in. What staff pressed is its "state",
// kept in Notes: {lost: {by, at, reason}} or {not_lead: {by, at}}.

export const LOST_REASONS = ["price", "no_reply", "elsewhere", "not_for_us"];
const MAX = { name: 120, email: 200, phone: 40, postcode: 12, wants: 5000, service: 120, form: 120 };
const BLANKS = ["name", "email", "phone", "postcode", "wants", "service", "way", "source"];   // filled by a later contact

const WRITTEN = ["website", "email", "portal", "social"];   // ways in where the contact itself needs an answer
const MAX_RECORD = 60000;      // the Task column holds up to 63,999 characters
const text = (v) => (typeof v === "string" || typeof v === "number" ? String(v) : "");

// A field as it is kept: newlines are the only control characters left (a tab becomes a space).
const clip = (data, key, max = MAX[key]) => (typeof data?.[key] === "string" ? data[key].replace(/\r\n?/g, "\n").replace(/\t/g, " ")
  .replace(/[\x00-\x09\x0B-\x1F\x7F-\x9F]/g, "").trim().slice(0, max).trim() : "");

// As calls.norm_phone: '07700 900461', '+44 7700 900461', '(01632) 960555' -> '07700900461'; anything else -> ''.
// Also '+44 (0)7700 900461', which calls.norm_phone does not read.
export function normPhone(s) {
  let d = text(s).replace(/\D/g, "");
  if (d.startsWith("44") && (d.length === 12 || d.length === 13)) d = "0" + d.slice(2).replace(/^0/, "");
  if (d.startsWith("0044")) d = "0" + d.slice(4).replace(/^0/, "");
  return d.startsWith("0") && (d.length === 10 || d.length === 11) ? d : "";
}

export function leadGroup(lead, state) {
  if (state?.lost) return "lost";
  if (state?.not_lead) return "hidden";
  if (lead.needs_reply === false) return "alerts";
  return lead.auto?.status === "replied" ? "replied" : "to_reply";
}

function record({ name, email = "", phone = "", postcode = "", wants = "", service = "", way, source = "", at, needs_reply = true }, id) {
  return { name, email, phone, postcode, wants, service, way, source, at, needs_reply, check: false, dry: false,
    auto: { status: "to_reply", at: "" }, touches: [{ id, way, at, wants }] };
}

const hex = (bytes) => [...new Uint8Array(bytes)].map((b) => b.toString(16).padStart(2, "0")).join("");

// What a form asks besides the message and their details, under the website's field names. The service is on the lead
// too, but a later form may be about another one. No form asks how they heard of us, so a website lead's source stays
// blank. The page sent from is not an answer.
const ANSWERS = [["property", "Property"], ["service", "Service"], ["what_happened", "What happened"], ["from", "Company or authority"],
  ["signed", "Signed anything"], ["interest", "Interested in"], ["best_time", "Best time to call"], ["prefer_email", "Prefers email"]];

// Everything the visitor told us: the message, then each answer on its own labelled line. When it is too long,
// room goes to the property first, then the message, and an answer that no longer fits is left out whole.
function told(data) {
  const lines = [clip(data, "message", MAX.wants),
    ...ANSWERS.map(([key, label]) => { const v = clip(data, key, MAX.wants); return v ? `${label}: ${v}` : ""; })];
  let room = MAX.wants;
  for (const i of [1, 0, ...ANSWERS.slice(1).map((_, n) => n + 2)]) {
    if (i > 1 && lines[i].length > room) lines[i] = "";
    lines[i] = lines[i].slice(0, Math.max(room, 0)).trim();
    if (lines[i]) room -= lines[i].length + 1;
  }
  return lines.filter(Boolean).join("\n");
}

// A website form's fields -> a lead. Its id comes from what was sent and the day, so the same form arriving
// twice is seen to be the same.
export async function fromForm(data, at) {
  const form = clip(data, "form");
  const f = { name: clip(data, "name"), email: clip(data, "email"), phone: clip(data, "phone"), postcode: clip(data, "postcode"),
    service: clip(data, "service"), way: "website", at, needs_reply: form !== "Property alerts", wants: told(data) };
  const key = [form, f.name, f.email, f.phone, f.service, f.wants, at.slice(0, 10)].join("|");
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(key));
  return record(f, hex(digest).slice(0, 24));
}

// What staff typed into Add lead -> a lead, or null without a name and a real phone number.
export function fromStaff(body, at) {
  const name = clip(body, "name"), phone = clip(body, "phone");
  if (!name || !normPhone(phone)) return null;
  return record({ name, phone, service: clip(body, "service"), way: "in_person", at,
    source: body.word_of_mouth === true ? "word of mouth" : "" }, hex(crypto.getRandomValues(new Uint8Array(12))));
}

const low = (s) => text(s).trim().toLowerCase().replace(/\s+/g, " ");
const post = (s) => text(s).replace(/\s+/g, "").toUpperCase();

// The same person: same email, same phone, or same name and postcode.
export function sameLead(a, b) {
  const both = (x, y) => x !== "" && x === y;
  return both(low(a.email), low(b.email)) || both(normPhone(a.phone), normPhone(b.phone))
    || (both(low(a.name), low(b.name)) && both(post(a.postcode), post(b.postcode)));
}

// Keeps the record small enough to save. Every contact's id, way and time stay, so nothing seen before is added
// again: the words of the oldest contacts after the first go first, and only then whole contacts.
function fit(lead) {
  const tooBig = () => JSON.stringify(lead).length >= MAX_RECORD;
  for (let i = 1; i < lead.touches.length; i++) {
    if (!lead.touches[i].wants) continue;
    if (!tooBig()) break;
    lead.touches[i] = { ...lead.touches[i], wants: "" };
  }
  while (lead.touches.length > 1 && tooBig()) lead.touches.splice(1, 1);
  return lead;
}

// A new contact from someone already on the page: blanks filled, nothing overwritten, the contact added, with its
// own name, email and phone where they are not the lead's (a household or office number).
// A contact that still needs an answer puts them back under To reply: anything written (a website form, email,
// property website or social media), or a call where something is owed.
export function mergeLead(old, fresh) {
  const out = { ...old };
  for (const k of BLANKS) if (!text(out[k])) out[k] = fresh[k] || "";     // an odd value (not text) counts as blank
  const own = {};
  for (const [k, same] of [["name", low], ["email", low], ["phone", normPhone]]) {
    if (fresh[k] && same(fresh[k]) !== same(out[k])) own[k] = fresh[k];
  }
  const touches = (Array.isArray(old.touches) ? old.touches : []).filter((t) => t && typeof t === "object");
  out.touches = [...touches, ...fresh.touches.filter((t) => !touches.some((o) => o.id === t.id)).map((t) => ({ ...t, ...own }))];
  const owed = WRITTEN.includes(fresh.way) || (fresh.way === "phone" && fresh.auto?.status === "to_reply");
  if (fresh.needs_reply && owed && old.auto?.status !== "to_reply") {
    out.auto = { status: "to_reply", at: "" };
  }
  return fit(out);
}

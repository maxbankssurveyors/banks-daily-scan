// Leads: the pure part (no network). A lead is one List item; this is the record in its Task column, how a new
// contact becomes one or joins one, and which group of the Leads page it is in. What staff pressed is its "state",
// kept in Notes: {lost: {by, at, reason}} or {not_lead: {by, at}}.

export const LOST_REASONS = ["price", "no_reply", "elsewhere", "not_for_us"];
const MAX = { name: 120, email: 200, phone: 40, postcode: 12, wants: 1000, service: 120, form: 120 };
const BLANKS = ["name", "email", "phone", "postcode", "wants", "service", "way", "source"];   // filled by a later contact

const clip = (data, key, max = MAX[key]) => (typeof data?.[key] === "string" ? data[key].trim().slice(0, max).trim() : "");

// As calls.norm_phone: '07700 900461', '+44 7700 900461', '(01632) 960555' -> '07700900461'; anything else -> ''.
export function normPhone(s) {
  let d = String(s || "").replace(/\D/g, "");
  if (d.startsWith("44") && (d.length === 12 || d.length === 13)) d = "0" + d.slice(2);
  if (d.startsWith("0044")) d = "0" + d.slice(4);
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

// A website form's fields -> a lead. Its id comes from what was sent and the day, so the same form arriving
// twice is seen to be the same.
export async function fromForm(data, at) {
  const form = clip(data, "form");
  const f = { name: clip(data, "name"), email: clip(data, "email"), phone: clip(data, "phone"), postcode: clip(data, "postcode"),
    service: clip(data, "service"), way: "website", at, needs_reply: form !== "Property alerts",
    wants: ["message", "what_happened", "property", "interest"].map((k) => clip(data, k, MAX.wants)).find(Boolean) || "" };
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

const low = (s) => String(s || "").trim().toLowerCase().replace(/\s+/g, " ");
const post = (s) => String(s || "").replace(/\s+/g, "").toUpperCase();

// The same person: same email, same phone, or same name and postcode.
export function sameLead(a, b) {
  const both = (x, y) => x !== "" && x === y;
  return both(low(a.email), low(b.email)) || both(normPhone(a.phone), normPhone(b.phone))
    || (both(low(a.name), low(b.name)) && both(post(a.postcode), post(b.postcode)));
}

// A new contact from someone already on the page: blanks filled, nothing overwritten, the contact added.
// A website form or email that needs a reply puts them back under To reply.
export function mergeLead(old, fresh) {
  const out = { ...old };
  for (const k of BLANKS) if (!out[k]) out[k] = fresh[k] || "";
  const touches = Array.isArray(old.touches) ? old.touches : [];
  out.touches = [...touches, ...fresh.touches.filter((t) => !touches.some((o) => o.id === t.id))];
  if (fresh.needs_reply && (fresh.way === "website" || fresh.way === "email") && old.auto?.status !== "to_reply") {
    out.auto = { status: "to_reply", at: "" };
  }
  return out;
}

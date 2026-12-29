// The signed PDF, made in the staff member's browser (desk/sign/README.md, "The signed PDF").
// Every page of the original gets a small grey footer; then a Signatures page; then a Signing certificate page
// (the audit trail and the original PDF's SHA-256). The record that counts is the database and the original PDF;
// this PDF shows it.
//
// pdf-lib 1.17.1 (vendor/, MIT) is loaded only when a PDF is built. Only the standard PDF fonts are used, so nothing
// is downloaded; any character those fonts cannot show is swapped for a near one (or "?"), so building never fails.

const PDF_LIB = "./vendor/pdf-lib-1.17.1.min.js";
let loading = null;

// window.PDFLib, loading the vendored file once on first use
export function loadPdfLib() {
  if (globalThis.PDFLib) return Promise.resolve(globalThis.PDFLib);
  if (typeof document === "undefined") return Promise.reject(new Error("pdf-lib is not loaded."));
  return (loading ||= new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = new URL(PDF_LIB, import.meta.url).href;
    s.onload = () => (globalThis.PDFLib ? resolve(globalThis.PDFLib) : reject(new Error("The PDF tool did not start.")));
    s.onerror = () => { loading = null; s.remove(); reject(new Error("The PDF tool could not be loaded. Check your connection and try again.")); };
    document.head.append(s);
  }));
}

const A4 = [595.28, 841.89];
const M = 56;                          // page margin
const W = A4[0] - 2 * M;               // text width on the added pages
const TZ = "Europe/London";

// "14 Dec 2026, 10:32" (UK time); with seconds on the certificate
export function ukTime(iso, seconds = false) {
  if (!iso) return "";
  const d = new Date(iso);
  if (isNaN(d)) return String(iso);
  return d.toLocaleString("en-GB", { timeZone: TZ, day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", ...(seconds ? { second: "2-digit" } : {}) });
}

const WHAT = {
  created: "Sent for signing", viewed: "Opened the signing link", signed: "Signed", declined: "Declined to sign",
  completed: "Everyone has signed", voided: "Withdrawn", downloaded: "Signed PDF saved by staff",
  emailed: "Signing link emailed", email_failed: "Signing email not sent", saved: "Saved to the job folder", save_failed: "Not saved to the job folder",
};

// characters the standard fonts (WinAnsi) cannot show, and what to show instead
const SWAP = {
  "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2212": "-", "\u2043": "-", "\u00ad": "",
  "\u2192": "->", "\u2190": "<-", "\u2713": "v", "\u2714": "v", "\u2717": "x", "\u2715": "x",
  "\u0141": "L", "\u0142": "l", "\u0110": "D", "\u0111": "d", "\u0131": "i", "\u0126": "H", "\u0127": "h",
  "\u2032": "'", "\u2033": "\"", "\u201b": "'", "\u201f": "\"", "\u2007": " ", "\u2009": " ", "\u200a": " ", "\u202f": " ",
  "\u200b": "", "\u200c": "", "\u200d": "", "\u2060": "", "\ufeff": "",
};

// text -> text the font can draw: one line, nothing it cannot encode
export function cleaner(font) {
  const known = new Map();
  const can = (ch) => {
    if (!known.has(ch)) { let ok = true; try { font.widthOfTextAtSize(ch, 10); } catch { ok = false; } known.set(ch, ok); }
    return known.get(ch);
  };
  return (s) => {
    let out = "";
    for (const ch of String(s ?? "").replace(/\s+/g, " ")) {
      if (ch < " " || (ch >= "\u007f" && ch < "\u00a0")) continue;            // control characters
      if (can(ch)) { out += ch; continue; }
      const swap = ch in SWAP ? SWAP[ch] : ch.normalize("NFKD").replace(/[\u0300-\u036f]/g, "");
      if (swap === "") continue;
      out += [...swap].every(can) ? swap : "?";
    }
    return out;
  };
}

// cleaned text -> lines no wider than width; a word too long for a line (a hash, a browser name) is broken
export function wrap(text, font, size, width) {
  const fits = (t) => font.widthOfTextAtSize(t, size) <= width;
  const lines = [];
  let line = "";
  for (let w of text.split(" ")) {
    while (w && !fits(w)) {
      let i = w.length - 1;
      while (i > 1 && !fits(w.slice(0, i))) i--;
      if (line) { lines.push(line); line = ""; }
      lines.push(w.slice(0, i)); w = w.slice(i);
    }
    const t = line ? `${line} ${w}` : w;
    if (fits(t)) line = t; else { lines.push(line); line = w; }
  }
  if (line || !lines.length) lines.push(line);
  return lines;
}

/**
 * originalBytes: the original PDF (Uint8Array or ArrayBuffer), from GET {api}/agreements/{id}/document.pdf
 * agreement, events: from GET {api}/agreements/{id} (signers there include `signature`)
 * -> Uint8Array, the signed PDF
 */
export async function buildSignedPdf(originalBytes, agreement, events = []) {
  const { PDFDocument, StandardFonts, rgb, degrees, PDFName } = await loadPdfLib();
  let pdf;
  try { pdf = await PDFDocument.load(originalBytes, { updateMetadata: false }); }
  catch (err) {
    if (/encrypt/i.test(err?.message || "")) throw new Error("The original PDF is locked with a password, so the signed copy cannot be made here.");
    throw new Error("The original PDF could not be read, so the signed copy cannot be made.");
  }
  const helv = await pdf.embedFont(StandardFonts.Helvetica);
  const bold = await pdf.embedFont(StandardFonts.HelveticaBold);
  const ital = await pdf.embedFont(StandardFonts.TimesRomanItalic);
  const font = new Map([[helv, cleaner(helv)], [bold, cleaner(bold)], [ital, cleaner(ital)]]);
  const clean = (f, s) => font.get(f)(s);

  const navy = rgb(0x17 / 255, 0x0e / 255, 0x45 / 255);
  const plum = rgb(0x28 / 255, 0x1a / 255, 0x39 / 255);
  const grey = rgb(0.42, 0.42, 0.45);
  const rule = rgb(0.8, 0.79, 0.83);

  const a = agreement || {};
  const id8 = String(a.id || "").slice(0, 8);
  const signers = [...(a.signers || [])].sort((x, y) => x.position - y.position);

  // 1. a footer on every original page, along the bottom as the page is shown (rotated pages included)
  const originals = pdf.getPages(), n = originals.length;
  originals.forEach((page, i) => {
    const text = clean(helv, `Signed electronically. Agreement ${id8}. Page ${i + 1} of ${n}.`);
    const size = 7, tw = helv.widthOfTextAtSize(text, size), inset = 12;
    const { x, y, width: w, height: h } = page.getCropBox();
    const turn = (((page.getRotation().angle || 0) % 360) + 360) % 360;
    const at = {
      0: { x: x + (w - tw) / 2, y: y + inset, r: 0 },
      90: { x: x + w - inset, y: y + (h - tw) / 2, r: 90 },
      180: { x: x + (w + tw) / 2, y: y + h - inset, r: 180 },
      270: { x: x + inset, y: y + (h + tw) / 2, r: 270 },
    }[turn] || { x: x + (w - tw) / 2, y: y + inset, r: 0 };
    page.drawText(text, { x: at.x, y: at.y, size, font: helv, color: grey, rotate: degrees(at.r) });
  });

  // 1b. a PDF made from a Banks template says where its signature boxes are (template-pdf.js): each signer's
  // signature, name and date go in their box. Boxes are grouped by party ("client", "tenant"...); a signer takes the
  // group whose party matches their role, else the next unclaimed group in the document's order. Witness boxes stay
  // blank (a witness signs on paper).
  const embedSig = async (s) => {
    if (!s.signature) return null;
    try { return /^data:image\/jpe?g/i.test(s.signature) ? await pdf.embedJpg(s.signature) : await pdf.embedPng(s.signature); }
    catch { return null; }
  };
  let boxes = [];
  try {
    const raw = pdf.getInfoDict().lookup(PDFName.of("BanksSignBoxes"));
    const parsed = raw ? JSON.parse(raw.decodeText()) : [];
    if (Array.isArray(parsed)) boxes = parsed.filter((b) => b && Number.isInteger(b.page) && b.page >= 0 && b.page < n && b.who !== "witness");
  } catch { boxes = []; }
  if (boxes.length) {
    const groups = [];
    for (const b of boxes) { let g = groups.find((x) => x.who === b.who); if (!g) groups.push(g = { who: b.who, label: b.label, boxes: [] }); g.boxes.push(b); }
    const said = (v) => String(v || "").toLowerCase();
    for (const s of signers.filter((x) => x.status === "signed")) {
      const role = said(s.role);
      let g = role && groups.find((x) => !x.taken && (role.includes(x.who) || x.who.includes(role) || said(x.label).includes(role)));
      g ||= groups.find((x) => !x.taken);
      if (!g) break;
      g.taken = true;
      const img = await embedSig(s);
      for (const b of g.boxes) {
        const p = originals[b.page];
        if (img) {
          const k = Math.min((b.w - 40) / img.width, 34 / img.height, 1);   // sits on the signature line, 56 up the box
          p.drawImage(img, { x: b.x + 16, y: b.y + 58, width: img.width * k, height: img.height * k });
        } else {
          const typed = clean(ital, s.typed_name || s.name || "");
          const size = Math.min(20, 20 * (b.w - 40) / Math.max(b.w - 40, ital.widthOfTextAtSize(typed, 20)));
          p.drawText(typed, { x: b.x + 16, y: b.y + 61, size, font: ital, color: navy });
        }
        p.drawText(clean(helv, s.name || "").slice(0, 40), { x: b.x + 42, y: b.y + 19, size: 8.5, font: helv, color: plum });
        p.drawText(clean(helv, ukTime(s.signed_at).split(",")[0]), { x: b.x + 212, y: b.y + 19, size: 8.5, font: helv, color: plum });
      }
    }
  }

  // a simple writer for the added pages: moves down the page, starts a new page when it runs out of room
  let page, y, kind;
  const footer = () => {
    const t = clean(helv, `Signed electronically. Agreement ${id8}. ${kind}.`);
    page.drawText(t, { x: (A4[0] - helv.widthOfTextAtSize(t, 7)) / 2, y: 24, size: 7, font: helv, color: grey });
  };
  const tan = rgb(0x86 / 255, 0x77 / 255, 0x60 / 255), tanLight = rgb(0xa3 / 255, 0x95 / 255, 0x80 / 255);
  const newPage = (k) => {   // the job board's letterhead band (template-pdf.js), smaller
    kind = k; page = pdf.addPage(A4); footer();
    page.drawRectangle({ x: 0, y: A4[1] - 74, width: A4[0], height: 74, color: navy });
    page.drawText("BANKS", { x: M, y: A4[1] - 38, size: 17, font: bold, color: rgb(1, 1, 1), characterSpacing: 3 });
    page.drawText("CHARTERED SURVEYORS", { x: M + 1, y: A4[1] - 50, size: 6, font: bold, color: tanLight, characterSpacing: 1.3 });
    const tag = clean(bold, `BANKS-E-SIGN  \u00b7  ${String(k).toUpperCase()}`);
    page.drawText(tag, { x: A4[0] - M - bold.widthOfTextAtSize(tag, 7) - tag.length * 0.8, y: A4[1] - 41, size: 7, font: bold, color: tanLight, characterSpacing: 0.8 });
    y = A4[1] - 74 - 30;
  };
  const room = (h) => { if (y - h < M) { newPage(kind); return true; } return false; };
  const write = (s, { f = helv, size = 10, color = plum, x = M, width = W, gap = 1.35 } = {}) => {
    for (const line of wrap(clean(f, s), f, size, width)) {
      room(size * gap);
      y -= size * gap;
      page.drawText(line, { x, y: y + size * (gap - 1), size, font: f, color });
    }
  };
  const space = (h) => { y -= h; };
  const hr = () => { room(10); y -= 6; page.drawLine({ start: { x: M, y }, end: { x: M + W, y }, thickness: 0.6, color: rule }); y -= 6; };
  const heading = (t) => {
    write(t, { f: bold, size: 20, color: navy }); space(6);
    page.drawRectangle({ x: M, y, width: 30, height: 1.8, color: tan }); space(10);
  };

  // 2. Signatures
  newPage("Signatures");
  heading("Signatures");
  write(a.title || "Agreement", { size: 12 });
  write(`Agreement ${a.id || ""}${a.file_name ? `, ${a.file_name}` : ""}`, { size: 9, color: grey });
  hr();
  for (const s of signers) {
    room(150);
    space(10);
    const cardTop = y + 4, cardPage = page;
    write(`Signer ${s.position}${s.role ? `: ${s.role}` : ""}`, { f: bold, size: 11, color: navy });
    write(s.name || "", { size: 11 });
    space(8);
    let drawn = false;
    if (s.signature && s.status === "signed") {
      try {
        const img = /^data:image\/jpe?g/i.test(s.signature) ? await pdf.embedJpg(s.signature) : await pdf.embedPng(s.signature);
        const k = Math.min(240 / img.width, 70 / img.height, 1);
        const w = img.width * k, h = img.height * k;
        page.drawImage(img, { x: M, y: y - h, width: w, height: h });
        y -= h; drawn = true;
      } catch { /* a signature we cannot read: the typed name stands */ }
    }
    if (!drawn && s.status === "signed") {
      const typed = clean(ital, s.typed_name || s.name || "");
      const size = Math.min(26, 26 * 260 / Math.max(260, ital.widthOfTextAtSize(typed, 26)));
      page.drawText(typed, { x: M, y: y - size, size, font: ital, color: navy });
      y -= size + 4;
    }
    if (s.status !== "signed") space(30);
    y -= 4;
    page.drawLine({ start: { x: M, y }, end: { x: M + 260, y }, thickness: 0.6, color: grey });
    space(2);
    const said = s.status === "signed" ? `Signed ${ukTime(s.signed_at)} (UK time)${s.signature ? "" : ", by typing their name"}`
      : s.status === "declined" ? `Declined${s.decline_reason ? `: ${s.decline_reason}` : ""}` : "Not signed";
    write(said, { size: 9, color: grey });
    if (page === cardPage) page.drawRectangle({ x: M - 12, y: y - 2, width: 3, height: cardTop - y + 2, color: s.status === "signed" ? tan : rule });
    space(8);
  }

  // 3. Signing certificate
  newPage("Signing certificate");
  heading("Signing certificate");
  write("How this agreement was signed. Times are UK time. Banks Chartered Surveyors keeps the original PDF and this record; a copy of the original whose SHA-256 matches the one below is the exact document the signers were shown.", { size: 9, color: grey });
  hr();
  const kv = (label, value, size = 10) => {
    if (value == null || value === "") return;
    const lines = wrap(clean(helv, value), helv, size, W - 130);
    room(lines.length * 13.5 + 2);
    page.drawText(clean(bold, label), { x: M, y: y - 10, size: 9, font: bold, color: grey });
    for (const l of lines) { y -= 13.5; page.drawText(l, { x: M + 130, y: y + 3.5, size, font: helv, color: plum }); }
    space(3);
  };
  const STATUS = { out: "Out for signing", completed: "Signed by everyone", declined: "Declined", voided: "Withdrawn" };
  kv("Agreement", a.title);
  kv("Agreement ID", a.id);
  kv("File", [a.file_name, a.file_size ? `${Math.max(1, Math.round(a.file_size / 1024)).toLocaleString("en-GB")} KB` : "", `${n} ${n === 1 ? "page" : "pages"}`].filter(Boolean).join(", "));
  kv("Original SHA-256", a.file_sha256, 9);
  kv("Job", a.job_ref);
  kv("Sent by", [a.created_by, ukTime(a.created_at, true)].filter(Boolean).join(", "));
  kv("Completed", ukTime(a.completed_at, true));
  if (a.status !== "completed") kv("Status", STATUS[a.status] || a.status);
  if (a.voided_at) kv("Withdrawn", [a.voided_by, ukTime(a.voided_at, true), a.void_reason].filter(Boolean).join(", "));

  space(10);
  write("Signers", { f: bold, size: 13, color: navy });
  space(2);
  for (const s of signers) {
    room(50);
    space(4);
    write(`${s.position}. ${s.name || ""}${s.role ? ` (${s.role})` : ""}${s.email ? `, ${s.email}` : ""}`, { f: bold, size: 10 });
    const bits = [];
    if (s.viewed_at) bits.push(`First opened the link ${ukTime(s.viewed_at, true)}.`);
    if (s.status === "signed") bits.push(`Signed ${ukTime(s.signed_at, true)}${s.typed_name ? `, typing the name "${s.typed_name}"` : ""}${s.signature ? " and drawing a signature" : ""}.`);
    if (s.status === "declined") bits.push(`Declined${s.decline_reason ? `: "${s.decline_reason}"` : ""}.`);
    if (s.status === "waiting") bits.push("Has not signed.");
    if (s.ip) bits.push(`IP address ${s.ip}${s.country ? ` (${s.country})` : ""}.`);
    if (s.user_agent) bits.push(`Browser: ${s.user_agent}`);
    write(bits.join(" "), { size: 8.5, color: grey });
  }

  space(10);
  write("What happened", { f: bold, size: 13, color: navy });
  space(4);
  const cols = [["Time (UK)", 112], ["Who", 128], ["What", 128], ["IP address", W - 368]];
  const size = 8.5, lh = 11;
  const headRow = () => {
    room(lh + 6);
    let x = M;
    for (const [t, w] of cols) { page.drawText(clean(bold, t), { x, y: y - size, size, font: bold, color: grey }); x += w; }
    y -= lh + 2;
    page.drawLine({ start: { x: M, y }, end: { x: M + W, y }, thickness: 0.6, color: rule });
    y -= 3;
  };
  headRow();
  const rows = [...(events || [])].sort((p, q) => String(p.at).localeCompare(String(q.at)));
  if (!rows.length) write("No events were recorded.", { size, color: grey });
  for (const e of rows) {
    const cells = [ukTime(e.at, true), e.who, WHAT[e.what] || e.what, e.ip].map((v, i) => wrap(clean(helv, v ?? ""), helv, size, cols[i][1] - 8));
    const h = Math.max(...cells.map((c) => c.length)) * lh + 3;
    if (room(h)) { write("Signing certificate, continued", { f: bold, size: 10, color: navy }); space(4); headRow(); }
    let x = M;
    cells.forEach((c, i) => {
      c.forEach((l, j) => page.drawText(l, { x, y: y - size - j * lh, size, font: helv, color: plum }));
      x += cols[i][1];
    });
    y -= h;
  }

  pdf.setTitle(`${a.title || "Agreement"} - signed`);
  pdf.setProducer("Banks Chartered Surveyors job board (pdf-lib)");
  pdf.setModificationDate(new Date());
  return pdf.save();
}

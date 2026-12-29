// Agreement templates -> a PDF in the job board's design (desk/sign/README.md, "Templates").
// A template is JSON (its format: "BanksSign templates/SPEC.md", kept out of this repo with the templates themselves):
// {id, kind, title, fields: [{key, label, from, type, required}], blocks: [{t: "h1"|"h2"|"h3"|"p"|"li"|"bullet"|
// "table"|"blank"|"sign"|"pagebreak", ...}]}. {{key}} in a block's text is swapped for the value typed or pre-filled.
// Where each signature box landed is written into the PDF (info dict "BanksSignBoxes"), so the signed copy can put
// each signer's signature in their box (signed-pdf.js).

import { loadPdfLib, cleaner, wrap } from "./signed-pdf.js";

const A4 = [595.28, 841.89];
const M = 56, W = A4[0] - 2 * M;
const BOTTOM = 62;                      // the footer sits below this
const C = {                             // board.css tokens
  navy: [0x17, 0x0e, 0x45], indigo: [0x14, 0x1d, 0x77], plum: [0x28, 0x1a, 0x39], muted: [0x5b, 0x50, 0x68],
  tan: [0x86, 0x77, 0x60], tanLight: [0xa3, 0x95, 0x80], line: [0xdc, 0xd8, 0xe2], soft: [0xf1, 0xef, 0xf4],
  onNavy: [0xd9, 0xd4, 0xe8], note: [0xec, 0xe8, 0xe1],
};
export const BOXES_KEY = "BanksSignBoxes";

// "15 December 2026"
export const longDate = (d = new Date()) =>
  new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "Europe/London" }).format(d);

// the template's text with {{key}} swapped: a value, or a blank line to write on (an unknown key is left as a blank too)
export function fillText(text, values = {}) {
  return String(text ?? "").replace(/\{\{\s*([a-z0-9_]+)\s*\}\}/gi, (_, k) => {
    const v = values[k];
    return v == null || String(v).trim() === "" ? " ________________ " : String(v).trim();
  });
}

// every {{key}} a template (and what it includes) uses
export function usedKeys(tpls) {
  const keys = new Set();
  const scan = (s) => { for (const m of String(s ?? "").matchAll(/\{\{\s*([a-z0-9_]+)\s*\}\}/gi)) keys.add(m[1]); };
  for (const t of tpls) for (const b of t.blocks || []) { scan(b.text); scan(b.label); for (const r of b.rows || []) r.forEach(scan); }
  return keys;
}

/**
 * tpls: the template, or for one that includes others (terms of business and form of appointment) those, in order
 * values: {key: text}; meta: {title, kind, ref, client}
 * -> {bytes: Uint8Array, boxes: [{page, x, y, w, h, who, label}]}
 */
export async function renderTemplate(tpls, values, meta = {}) {
  const { PDFDocument, StandardFonts, rgb, PDFName, PDFString } = await loadPdfLib();
  const pdf = await PDFDocument.create();
  const reg = await pdf.embedFont(StandardFonts.Helvetica);
  const bold = await pdf.embedFont(StandardFonts.HelveticaBold);
  const ital = await pdf.embedFont(StandardFonts.HelveticaOblique);
  const cl = new Map([[reg, cleaner(reg)], [bold, cleaner(bold)], [ital, cleaner(ital)]]);
  const clean = (f, s) => cl.get(f)(s);
  const col = (k) => rgb(...C[k].map((v) => v / 255));
  const title = meta.title || tpls[0]?.title || "Agreement";

  let page, y, first = true;
  const pages = [];
  const boxes = [];
  const newPage = () => {
    page = pdf.addPage(A4); pages.push(page);
    if (first) {   // the letterhead band, on the first page only
      first = false;
      const h = 118;
      page.drawRectangle({ x: 0, y: A4[1] - h, width: A4[0], height: h, color: col("navy") });
      page.drawText("BANKS", { x: M, y: A4[1] - 50, size: 24, font: bold, color: rgb(1, 1, 1), characterSpacing: 4 });
      page.drawText("CHARTERED SURVEYORS", { x: M + 1, y: A4[1] - 64, size: 7.5, font: bold, color: col("tanLight"), characterSpacing: 1.6 });
      page.drawRectangle({ x: M, y: A4[1] - 74, width: 30, height: 1.6, color: col("tan") });
      const kind = clean(bold, String(meta.kind || "").toUpperCase());
      if (kind) page.drawText(kind, { x: A4[0] - M - bold.widthOfTextAtSize(kind, 7.5) - kind.length * 1.2, y: A4[1] - 50, size: 7.5, font: bold, color: col("tanLight"), characterSpacing: 1.2 });
      const ref = clean(reg, [meta.ref, meta.date || longDate()].filter(Boolean).join("  ·  "));
      page.drawText(ref, { x: A4[0] - M - reg.widthOfTextAtSize(ref, 9), y: A4[1] - 64, size: 9, font: reg, color: col("onNavy") });
      y = A4[1] - h - 34;
    } else {       // later pages: a slim running head
      page.drawText("BANKS CHARTERED SURVEYORS", { x: M, y: A4[1] - 34, size: 6.5, font: bold, color: col("tan"), characterSpacing: 1.2 });
      const t = clean(reg, title);
      page.drawText(t, { x: A4[0] - M - reg.widthOfTextAtSize(t, 7.5), y: A4[1] - 34, size: 7.5, font: reg, color: col("muted") });
      page.drawLine({ start: { x: M, y: A4[1] - 42 }, end: { x: A4[0] - M, y: A4[1] - 42 }, thickness: 0.5, color: col("line") });
      y = A4[1] - 66;
    }
  };
  const room = (h) => { if (y - h < BOTTOM) { newPage(); return true; } return false; };

  // text with **bold** runs, wrapped to width, drawn from x; returns the lines drawn
  const runs = (s) => {
    const out = [];
    String(s).split(/(\*\*[^*]+\*\*)/).forEach((part) => {
      if (!part) return;
      const b = /^\*\*[^*]+\*\*$/.test(part);
      out.push({ text: b ? part.slice(2, -2) : part, f: b ? bold : reg });
    });
    return out;
  };
  const para = (s, { x = M, width = W, size = 10, f = null, color = col("plum"), lead = 1.42, keep = 0 } = {}) => {
    const words = [];
    for (const r of runs(fillText(s, values))) {
      const font = f || r.f;
      clean(font, r.text).split(" ").forEach((w, i, all) => { if (w || i < all.length - 1) words.push({ w, font }); });
    }
    // lay words into lines
    const lines = [[]];
    let lw = 0;
    const space = (font) => font.widthOfTextAtSize(" ", size);
    for (const wd of words) {
      if (!wd.w) continue;
      let ww = wd.font.widthOfTextAtSize(wd.w, size);
      if (ww > width) {   // a word wider than the line: break it
        for (const piece of wrap(wd.w, wd.font, size, width)) {
          if (lines.at(-1).length) { lines.push([]); lw = 0; }
          lines.at(-1).push({ w: piece, font: wd.font }); lw = wd.font.widthOfTextAtSize(piece, size);
        }
        continue;
      }
      const add = lines.at(-1).length ? space(wd.font) + ww : ww;
      if (lw + add > width && lines.at(-1).length) { lines.push([wd]); lw = ww; }
      else { lines.at(-1).push(wd); lw += add; }
    }
    const lh = size * lead;
    room(Math.min(lines.length, 2) * lh + keep);   // never a single orphan line at the foot
    let firstAt = null;
    for (const line of lines) {
      room(lh);
      y -= lh;
      firstAt ||= { page, y: y + size * (lead - 1) * 0.5 };
      let cx = x;
      line.forEach((wd, i) => {
        if (i) cx += space(wd.font);
        page.drawText(wd.w, { x: cx, y: y + size * (lead - 1) * 0.5, size, font: wd.font, color });
        cx += wd.font.widthOfTextAtSize(wd.w, size);
      });
    }
    return firstAt || { page, y };
  };

  const blocks = [];
  tpls.forEach((t, i) => {
    if (i) blocks.push({ t: "pagebreak" }, { t: "h1", text: t.title });
    blocks.push(...(t.blocks || []));
  });
  newPage();
  let prev = null;
  for (const b of blocks) {
    const t = b.t;
    if (t === "pagebreak") { if (prev && prev.t !== "pagebreak") newPage(); prev = b; continue; }
    if (t === "h1") {
      if (prev && prev.t !== "pagebreak") y -= 10;
      para(b.text, { size: 21, f: bold, color: col("indigo"), lead: 1.2, keep: 40 });
      y -= 8; page.drawRectangle({ x: M, y, width: 34, height: 2, color: col("tan") }); y -= 16;
    } else if (t === "h2" || t === "h3") {
      const size = t === "h2" ? 12.5 : 11;
      y -= t === "h2" ? 14 : 8;
      room(size * 3 + 30);
      if (b.n) {
        const n = clean(bold, b.n), nw = Math.max(30, bold.widthOfTextAtSize(n, size) + 10);
        const at = para(b.text, { x: M + nw, width: W - nw, size, f: bold, color: col("indigo"), lead: 1.3 });
        at.page.drawText(n, { x: M, y: at.y, size, font: bold, color: col("tan") });
      } else para(b.text, { size, f: bold, color: col("indigo"), lead: 1.3 });
      y -= 4;
    } else if (t === "p") {
      if (b.style === "firm") { para(b.text, { size: 8.5, color: col("muted") }); y -= 8; }
      else { para(b.text); y -= 6; }
    } else if (t === "li" || t === "bullet") {
      const level = Math.max(1, Math.min(3, b.level || 1));
      const ind = (level - 1) * 26, numW = t === "bullet" ? 14 : Math.max(26, bold.widthOfTextAtSize(clean(bold, b.n || ""), 10) + 8);
      const label = t === "bullet" ? "\u2022" : clean(bold, b.n || "");
      const at = para(b.text, { x: M + ind + numW, width: W - ind - numW });   // the number level with its first line
      if (label) at.page.drawText(label, { x: M + ind, y: at.y, size: 10, font: t === "bullet" ? reg : bold, color: col("tan") });
      y -= 5;
    } else if (t === "table") {
      const rows = (b.rows || []).filter((r) => Array.isArray(r) && r.length);
      if (!rows.length) continue;
      const n = Math.max(...rows.map((r) => r.length)), cw = W / n, size = 9, pad = 5, lh = size * 1.35;
      const drawRow = (r, head) => {
        const cells = Array.from({ length: n }, (_, i) => wrap(clean(head ? bold : reg, fillText(r[i] ?? "", values)), head ? bold : reg, size, cw - 2 * pad));
        const h = Math.max(...cells.map((c) => c.length)) * lh + 2 * pad;
        if (room(h)) { if (!head && b.head) drawRow(rows[0], true); }
        if (head) page.drawRectangle({ x: M, y: y - h, width: W, height: h, color: col("soft") });
        cells.forEach((c, i) => c.forEach((l, j) => page.drawText(l, { x: M + i * cw + pad, y: y - pad - (j + 1) * lh + size * 0.3, size, font: head ? bold : reg, color: head ? col("indigo") : col("plum") })));
        page.drawLine({ start: { x: M, y: y - h }, end: { x: M + W, y: y - h }, thickness: 0.5, color: col("line") });
        y -= h;
      };
      y -= 4;
      page.drawLine({ start: { x: M, y }, end: { x: M + W, y }, thickness: 0.5, color: col("line") });
      rows.forEach((r, i) => drawRow(r, i === 0 && !!b.head));
      y -= 12;
    } else if (t === "blank") {
      const lines = Math.max(1, Math.min(30, b.lines || 3));
      room(22 + lines * 22);
      if (b.label) para(b.label, { size: 9, f: bold, color: col("muted") });
      for (let i = 0; i < lines; i++) { y -= 22; page.drawLine({ start: { x: M, y }, end: { x: M + W, y }, thickness: 0.5, color: col("line") }); }
      y -= 12;
    } else if (t === "sign") {
      const h = 112, w = 300;
      room(h + 16);
      y -= 8;
      const top = y;
      page.drawRectangle({ x: M, y: top - h, width: w, height: h, borderColor: col("line"), borderWidth: 0.8, color: rgb(1, 1, 1) });
      page.drawRectangle({ x: M, y: top - h, width: 3, height: h, color: col("tan") });
      const lab = clean(bold, fillText(b.label || "Signature", values));
      page.drawText(lab, { x: M + 14, y: top - 18, size: 9.5, font: bold, color: col("indigo") });
      const sigY = top - h + 56;          // signed-pdf.js draws the signature just above this line
      page.drawLine({ start: { x: M + 14, y: sigY }, end: { x: M + w - 14, y: sigY }, thickness: 0.6, color: col("muted") });
      page.drawText("Signature", { x: M + 14, y: sigY - 11, size: 7, font: reg, color: col("muted") });
      page.drawText("Name", { x: M + 14, y: top - h + 18, size: 7, font: reg, color: col("muted") });
      page.drawText("Date", { x: M + 190, y: top - h + 18, size: 7, font: reg, color: col("muted") });
      page.drawLine({ start: { x: M + 40, y: top - h + 16 }, end: { x: M + 180, y: top - h + 16 }, thickness: 0.4, color: col("line") });
      page.drawLine({ start: { x: M + 210, y: top - h + 16 }, end: { x: M + w - 14, y: top - h + 16 }, thickness: 0.4, color: col("line") });
      const tag = b.who === "witness" ? "Witness: sign on paper" : "Signed online through Banks-E-Sign";
      page.drawText(tag, { x: M + w - 14 - ital.widthOfTextAtSize(tag, 6.5), y: top - 18, size: 6.5, font: ital, color: col("tanLight") });
      boxes.push({ page: pages.indexOf(page), x: M, y: top - h, w, h, who: String(b.who || "party").toLowerCase(), label: lab });
      y = top - h - 14;
    }
    prev = b;
  }

  // footers, now the page count is known
  pages.forEach((p, i) => {
    p.drawLine({ start: { x: M, y: 44 }, end: { x: A4[0] - M, y: 44 }, thickness: 0.5, color: col("line") });
    p.drawText("Banks Chartered Surveyors", { x: M, y: 30, size: 7, font: bold, color: col("tan") });
    const r = clean(reg, `${meta.ref ? `${meta.ref}  ·  ` : ""}Page ${i + 1} of ${pages.length}`);
    p.drawText(r, { x: A4[0] - M - reg.widthOfTextAtSize(r, 7), y: 30, size: 7, font: reg, color: col("muted") });
  });

  pdf.setTitle(title);
  pdf.setAuthor("Banks Chartered Surveyors");
  pdf.setProducer("Banks Chartered Surveyors job board (pdf-lib)");
  pdf.getInfoDict().set(PDFName.of(BOXES_KEY), PDFString.of(JSON.stringify(boxes)));
  return { bytes: await pdf.save(), boxes, pages: pages.length };
}

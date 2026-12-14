// Checks the signed-PDF builder (public/signed-pdf.js) in Node, with the vendored pdf-lib. No network.
//   node desk/test_agreements_pdf.mjs
// Prints PASS or FAIL for each check and ends with ALL PASS.

import { readFileSync } from "node:fs";
import { runInThisContext } from "node:vm";
import { deflateSync, crc32 } from "node:zlib";

const here = new URL(".", import.meta.url);
runInThisContext(readFileSync(new URL("public/vendor/pdf-lib-1.17.1.min.js", here), "utf8"));   // sets globalThis.PDFLib
const { PDFDocument, StandardFonts, degrees } = globalThis.PDFLib;
const { buildSignedPdf } = await import(new URL("public/signed-pdf.js", here));

let failed = 0;
const check = (name, ok) => { console.log(`${ok ? "PASS" : "FAIL"} ${name}`); if (!ok) failed++; };

// a small RGBA PNG: a diagonal stroke, like a drawn signature
function png(w, h) {
  const chunk = (type, data) => {
    const len = Buffer.alloc(4); len.writeUInt32BE(data.length);
    const td = Buffer.concat([Buffer.from(type), data]);
    const crc = Buffer.alloc(4); crc.writeUInt32BE(crc32(td) >>> 0);
    return Buffer.concat([len, td, crc]);
  };
  const ihdr = Buffer.alloc(13); ihdr.writeUInt32BE(w, 0); ihdr.writeUInt32BE(h, 4); ihdr[8] = 8; ihdr[9] = 6;
  const raw = Buffer.alloc((w * 4 + 1) * h);
  for (let yy = 0; yy < h; yy++) for (let xx = 0; xx < w; xx++) {
    if (Math.abs(xx * h / w - yy) < 2) { const o = yy * (w * 4 + 1) + 1 + xx * 4; raw[o] = 23; raw[o + 1] = 14; raw[o + 2] = 69; raw[o + 3] = 255; }
  }
  const bytes = Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk("IHDR", ihdr), chunk("IDAT", deflateSync(raw)), chunk("IEND", Buffer.alloc(0))]);
  return `data:image/png;base64,${bytes.toString("base64")}`;
}

async function original(pages, rotate = []) {
  const d = await PDFDocument.create();
  const f = await d.embedFont(StandardFonts.Helvetica);
  for (let i = 0; i < pages; i++) {
    const p = d.addPage([595.28, 841.89]);
    p.drawText(`Made-up agreement, page ${i + 1}`, { x: 72, y: 760, size: 14, font: f });
    if (rotate[i]) p.setRotation(degrees(rotate[i]));
  }
  return d.save();
}

const id = "6f1c2b9e-0d4a-4c1e-9b7a-2f3e4d5c6b02";
const agreement = {
  id, job_ref: "C150-4", title: "Access licence for the site survey", file_name: "Access licence.pdf",
  file_sha256: "a".repeat(64), file_size: 2048, status: "completed", created_by: "Luke",
  created_at: "2026-12-01T09:00:00Z", expires_at: "2026-12-31T09:00:00Z", completed_at: "2026-12-02T15:20:00Z",
  signers: [
    { position: 1, name: "John Bleasdale", role: "Landowner", status: "signed", signed_at: "2026-12-02T10:01:00Z", typed_name: "John Bleasdale", signature: png(180, 60), ip: "203.0.113.24", country: "GB", user_agent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", viewed_at: "2026-12-02T09:58:00Z" },
    { position: 2, name: "Luke", role: "For Banks", status: "signed", signed_at: "2026-12-02T15:20:00Z", typed_name: "Luke Banks", signature: null, ip: "198.51.100.7" },
  ],
};
const events = [
  { at: "2026-12-01T09:00:00Z", who: "Luke", what: "created", ip: null },
  { at: "2026-12-02T09:58:00Z", who: "John Bleasdale", what: "viewed", ip: "203.0.113.24" },
  { at: "2026-12-02T10:01:00Z", who: "John Bleasdale", what: "signed", ip: "203.0.113.24" },
  { at: "2026-12-02T15:20:00Z", who: "Luke", what: "signed", ip: "198.51.100.7" },
  { at: "2026-12-02T15:20:00Z", who: "Luke", what: "completed", ip: null },
];

// 1. two-page original, two signers: 2 + Signatures + Signing certificate
const out = await buildSignedPdf(await original(2), agreement, events);
check("returns a Uint8Array", out instanceof Uint8Array);
const back = await PDFDocument.load(out);
check("page count is 2 + 2", back.getPageCount() === 4);
check("title set", back.getTitle() === "Access licence for the site survey - signed");

// 2. awkward text never throws, a long event list adds pages, rotated pages get a footer
const odd = {
  ...agreement, title: "Žluťoučký kůň — “Glebe Farm” ✓ łąka 🐑 ‐ 漢字", file_name: "Łąka\tfile\n.pdf",
  signers: [
    { ...agreement.signers[0], name: "Zoë Ångström-Łukasz 🐄", typed_name: "Zoë 🐄", signature: "data:image/png;base64,not-a-png" },
    { ...agreement.signers[1], user_agent: "X".repeat(600), ip: "2001:0db8:85a3:0000:0000:8a2e:0370:7334" },
  ],
};
const many = Array.from({ length: 120 }, (_, i) => ({ at: new Date(Date.parse("2026-12-01T09:00:00Z") + i * 6e4).toISOString(), who: i % 2 ? "Zoë 🐄 Łukasz" : "Luke", what: i % 3 ? "viewed" : "something new", ip: i % 2 ? "2001:0db8:85a3:0000:0000:8a2e:0370:7334" : "" }));
let ok = true, big;
try { big = await PDFDocument.load(await buildSignedPdf(await original(3, [0, 90, 270]), odd, many)); } catch (e) { ok = false; console.error(e); }
check("odd characters and a bad signature image do not throw", ok);
check("a long audit trail runs onto more pages", ok && big.getPageCount() > 5);

// 3. ten signers spill the Signatures page over
const ten = { ...agreement, signers: Array.from({ length: 10 }, (_, i) => ({ position: i + 1, name: `Signer ${i + 1}`, role: "Tenant", status: "signed", signed_at: "2026-12-02T10:01:00Z", typed_name: `Signer ${i + 1}` })) };
const t = await PDFDocument.load(await buildSignedPdf(await original(1), ten, events));
check("ten signers fit (more than one Signatures page)", t.getPageCount() >= 4);

console.log(failed ? `${failed} FAILED` : "ALL PASS");
process.exit(failed ? 1 : 0);

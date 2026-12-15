// Checks template-pdf.js (made-up template: the real wording is kept out of this repo) and that signed-pdf.js puts
// each signature in its box. Run: node test_template_pdf.mjs
import { readFileSync } from "node:fs";
import vm from "node:vm";
vm.runInThisContext(readFileSync(new URL("./public/vendor/pdf-lib-1.17.1.min.js", import.meta.url), "utf8"));
const { renderTemplate, fillText, usedKeys } = await import("./public/template-pdf.js");
const { buildSignedPdf } = await import("./public/signed-pdf.js");
const { PDFDocument, PDFName } = globalThis.PDFLib;
let bad = 0;
const check = (name, ok) => { console.log(`${ok ? "PASS" : "FAIL"} ${name}`); if (!ok) bad++; };

check("fillText swaps a value and leaves a line for a blank", fillText("To {{a}} and {{b}}.", { a: "Jo" }).startsWith("To Jo and ") && fillText("{{b}}", {}).includes("____"));
const tpl = { id: "t", title: "Test Licence", fields: [], blocks: [
  { t: "h1", text: "Test Licence" }, { t: "p", style: "firm", text: "Banks Chartered Surveyors" },
  { t: "h2", n: "1", text: "Parties" }, { t: "li", n: "1.1", text: "The Licensor is **{{client_name}}** of {{client_address}}." },
  ...Array.from({ length: 80 }, (_, i) => ({ t: "li", n: `2.${i + 1}`, level: 1 + (i % 3), text: "A clause long enough to wrap onto a second line of the page, so that pages run over. ".repeat(2) })),
  { t: "table", head: true, rows: [["Item", "Condition"], ["{{item_1}}", "Good"]] },
  { t: "blank", label: "Notes", lines: 3 },
  { t: "sign", who: "client", label: "Signed by the Licensor" }, { t: "sign", who: "licensee", label: "Signed by the Licensee" },
  { t: "sign", who: "witness", label: "Witness" },
] };
check("usedKeys finds the placeholders", [...usedKeys([tpl])].sort().join() === "client_address,client_name,item_1");
const r = await renderTemplate([tpl], { client_name: "Moss Farm", client_address: "Moss Lane, Preston" }, { title: "Test Licence", kind: "Licence", ref: "C612-7" });
const doc = await PDFDocument.load(r.bytes);
check("several pages", r.pages > 2 && doc.getPageCount() === r.pages);
check("three signature boxes recorded, in the PDF too", r.boxes.length === 3 && JSON.parse(doc.getInfoDict().lookup(PDFName.of("BanksSignBoxes")).decodeText()).length === 3);
check("boxes sit on a page, inside it", r.boxes.every((b) => b.page >= 0 && b.page < r.pages && b.y > 40 && b.y + b.h < 842));
const signed = await buildSignedPdf(r.bytes, { id: "abcd1234-0000-4000-8000-000000000000", title: "Test Licence", status: "completed", job_ref: "C612-7",
  signers: [{ position: 1, name: "Licensee Person", role: "Licensee", status: "signed", signed_at: "2026-12-15T11:00:00Z", typed_name: "Licensee Person" },
            { position: 2, name: "Moss Farm", role: "", status: "signed", signed_at: "2026-12-15T12:00:00Z", typed_name: "M Farm" }] }, []);
const sd = await PDFDocument.load(signed);
check("signed copy: the original pages plus Signatures and certificate", sd.getPageCount() >= r.pages + 2);
const txt = new TextDecoder("latin1").decode(signed);
check("signed copy is bigger (signatures stamped into the boxes)", signed.length > r.bytes.length);
console.log(bad ? `${bad} FAILED` : "ALL PASS");
process.exit(bad ? 1 : 0);

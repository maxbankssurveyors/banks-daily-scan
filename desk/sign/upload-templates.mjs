// Uploads the agreement templates to the board Worker's KV (FILES): tpl:index and tpl:{id}.
// The templates hold the firm's own and licensed model wording, so they are NOT in this public repo: they live in
// Maxwell's private "BanksSign templates" folder. Usage (from desk/worker):
//   node ../sign/upload-templates.mjs "<path to BanksSign templates>"
// Reads <folder>/templates/*.json and <folder>/staff.json (optional: {"Luke": {"name": "...", "quals": "..."}}).
import { readFileSync, readdirSync, writeFileSync, existsSync, mkdtempSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { execFileSync } from "node:child_process";

const dir = process.argv[2];
if (!dir || !existsSync(join(dir, "templates"))) { console.error("Give the BanksSign templates folder."); process.exit(1); }
const ID = /^[a-z0-9-]{1,60}$/;
const all = readdirSync(join(dir, "templates")).filter((f) => f.endsWith(".json"))
  .map((f) => JSON.parse(readFileSync(join(dir, "templates", f), "utf8")))
  .filter((t) => ID.test(t.id || ""));
const byId = new Map(all.map((t) => [t.id, t]));
const fieldsOf = (t) => (t.includes ? t.includes.flatMap((i) => byId.get(i)?.fields || []) : t.fields || [])
  .filter((f, i, a) => a.findIndex((g) => g.key === f.key) === i);
const staff = existsSync(join(dir, "staff.json")) ? JSON.parse(readFileSync(join(dir, "staff.json"), "utf8")) : {};
const index = {
  updated: new Date().toISOString(), staff,
  templates: all.map((t) => ({ id: t.id, kind: t.kind, title: t.title, level: t.level || "job", new: !!t.new,
    includes: t.includes || null, fields: fieldsOf(t), parties: [...new Set((t.includes ? t.includes.flatMap((i) => byId.get(i)?.blocks || []) : t.blocks || [])
      .filter((b) => b.t === "sign" && b.who !== "witness" && !b.optional).map((b) => `${b.who}|${b.label || ""}`))] })),
};
const bulk = [{ key: "tpl:index", value: JSON.stringify(index) }, ...all.map((t) => ({ key: `tpl:${t.id}`, value: JSON.stringify(t) }))];
const file = join(mkdtempSync(join(tmpdir(), "tpl-")), "bulk.json");
writeFileSync(file, JSON.stringify(bulk));
execFileSync("npx", ["wrangler", "kv", "bulk", "put", file, "--binding", "FILES", "--remote"], { stdio: "inherit", shell: true,
  env: { ...process.env, WRANGLER_HIDE_BANNER: "true" } });
console.log(`Uploaded ${all.length} templates.`);

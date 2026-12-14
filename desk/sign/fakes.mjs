// Test stand-ins for Cloudflare D1 and KV, used by desk/sign/test.mjs and desk/worker/test.mjs.
// D1 runs on Node's built-in SQLite (node:sqlite, Node 22.5+), so SQL behaves as it will in D1.
// No packages.
import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";

const SCHEMA = new URL("./schema.sql", import.meta.url);

// A fake D1 binding with the signing schema loaded: prepare().bind().first()/all()/run(), and batch().
export function fakeD1() {
  const db = new DatabaseSync(":memory:");
  db.exec(readFileSync(SCHEMA, "utf8"));
  const statement = (sql, args = []) => ({
    bind: (...a) => statement(sql, a),
    async first(col) {
      const row = db.prepare(sql).get(...args);
      if (!row) return null;
      return col ? row[col] : { ...row };
    },
    async all() { return { results: db.prepare(sql).all(...args).map((r) => ({ ...r })), success: true }; },
    async run() {
      const r = db.prepare(sql).run(...args);
      return { success: true, meta: { changes: Number(r.changes), last_row_id: Number(r.lastInsertRowid) } };
    },
  });
  return {
    sqlite: db,
    prepare: (sql) => statement(sql),
    async batch(stmts) {   // D1 runs a batch as one transaction
      db.exec("BEGIN");
      try {
        const out = [];
        for (const s of stmts) out.push(await s.run());
        db.exec("COMMIT");
        return out;
      } catch (e) { db.exec("ROLLBACK"); throw e; }
    },
  };
}

// A fake KV binding: get(key, "arrayBuffer" | "text" | "json"), put, delete.
export function fakeKV() {
  const map = new Map();
  return {
    map,
    async get(key, type = "text") {
      if (!map.has(key)) return null;
      const v = map.get(key);
      const bytes = typeof v === "string" ? new TextEncoder().encode(v) : new Uint8Array(v);
      if (type === "arrayBuffer") return bytes.slice().buffer;
      const text = new TextDecoder().decode(bytes);
      return type === "json" ? JSON.parse(text) : text;
    },
    async put(key, value) {
      if (typeof value === "string") map.set(key, value);
      else if (value instanceof ArrayBuffer) map.set(key, new Uint8Array(value).slice());
      else map.set(key, new Uint8Array(value.buffer, value.byteOffset, value.byteLength).slice());
    },
    async delete(key) { map.delete(key); },
  };
}

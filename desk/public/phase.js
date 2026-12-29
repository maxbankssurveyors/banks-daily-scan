// Where each job is up to: one colour. red urgent (a deadline of ours within 7 days or passed) · orange in progress ·
// gold work done, waiting to be paid · green done · grey on hold. An unpaid invoice is a marker beside the colour, never
// the colour of a job with work still to do (Luke, 28 Dec 2026).
import { completed, archived } from "./day.js";
export const PHASES = {
  urgent: { label: "Urgent", col: "#B42318" },
  doing: { label: "In progress", col: "#D9730D" },
  invoice: { label: "Waiting for invoice to be paid", col: "#B08D2E" },
  done: { label: "Done", col: "#1E7B3A" },
  hold: { label: "Quiet / on hold", col: "#7A7287" },
};
export function phaseOf(r, today) {
  const st = String(r["Job status"] || "").toLowerCase();
  if (completed(r)) return archived(r) ? "done" : "invoice";
  if (st === "complete" || st === "completed") return "done";
  const d = /^\d{4}-\d{2}-\d{2}/.exec(String(r.Deadline || "")), now = today || new Date().toISOString().slice(0, 10);
  const left = d ? Math.round((Date.parse(d[0]) - Date.parse(now)) / 864e5) : null;
  const near = left != null && left <= 7 && r["Deadline kind"] !== "theirs"    // someone else's target is not urgent for us
    && !(r.Hold > now && r["Deadline kind"] !== "fixed");                           // nor is a date behind a chase due later on
  const billed = st === "awaiting payment" || st === "payment not confirmed", us = r.Court === "us" || /^us\b/i.test(r["Waiting on"] || "");
  if (near && (left >= 0 || !billed)  && !/^(on hold|paused|quiet|dormant)/.test(st)) return "urgent";
  if (near && left >= 0 && r["Deadline kind"] === "fixed") return "urgent";     // even on hold
  if (billed && !us) return "invoice";
  return /^(on hold|paused|quiet|dormant)/.test(st) ? "hold" : "doing";
}

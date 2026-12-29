// Plain node test for the Leads page's helpers (no browser): node desk/test_leads.mjs
import { readFileSync } from "node:fs";
import { sortLeads, waited, countLeads, telHref } from "./public/leads.js";

let failed = 0;
function check(name, got, want) {
  if (got === want) console.log(`PASS ${name}`);
  else { failed++; console.log(`FAIL ${name}: got ${JSON.stringify(got)}, want ${JSON.stringify(want)}`); }
}

check("oldest first", sortLeads([{ at: "2026-12-29T09:00:00Z" }, { at: "2026-12-27T09:00:00Z" }])[0].at, "2026-12-27T09:00:00Z");
const given = [{ at: "2026-12-29T09:00:00Z" }, { at: "2026-12-27T09:00:00Z" }];
sortLeads(given);
check("sorting leaves the list given alone", given[0].at, "2026-12-29T09:00:00Z");

check("today", waited("2026-12-29T08:00:00Z", "2026-12-29T15:00:00Z"), "today");
check("one day", waited("2026-12-28T08:00:00Z", "2026-12-29T15:00:00Z"), "1 day ago");
check("days", waited("2026-12-26T08:00:00Z", "2026-12-29T15:00:00Z"), "3 days ago");
// calendar days, not 24-hour spans
check("late last night is 1 day ago", waited("2026-12-28T23:00:00Z", "2026-12-29T01:00:00Z"), "1 day ago");
// in British Summer Time 23:30 UTC is already the next day in the UK
check("UK days in summer", waited("2026-06-01T23:30:00Z", "2026-06-02T10:00:00Z"), "today");
check("a date ahead of now is today", waited("2026-12-30T08:00:00Z", "2026-12-29T15:00:00Z"), "today");
check("no date says nothing", waited("", "2026-12-29T15:00:00Z"), "");

// dry-run leads are shown to the checker but never counted
const some = [{ group: "to_reply" }, { group: "to_reply", dry: true }, { group: "to_reply", dry: false }, { group: "lost", dry: true }];
check("counts leave dry leads out", countLeads(some, "to_reply"), 2);
check("a tab of only dry leads counts none", countLeads(some, "lost"), 0);
// the (0) in an international number cannot be dialled
check("+44 (0) drops the (0)", telHref("+44 (0)7700 900461"), "tel:+447700900461");
check("a UK number keeps its 0", telHref("(0)7700 900461"), "tel:07700900461");
check("spaces and brackets go", telHref("07700 900 461"), "tel:07700900461");
check("no number, no link", telHref(""), "");

// what a visitor told us is several lines: the list row shows them as lines, and only the first two
const rule = readFileSync(new URL("./public/board.css", import.meta.url), "utf8").match(/\.lead-wants \{([^}]*)\}/)?.[1] || "";
check("the row keeps the lines", /white-space: pre-line/.test(rule), true);
check("the row stays short", /line-clamp: 2/.test(rule) && /overflow: hidden/.test(rule), true);

if (failed) { console.log(`${failed} FAILED`); process.exit(1); }
console.log("ALL PASS");

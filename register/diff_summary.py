"""Compare the live workbook with the new build: tabs, columns, row counts, changed rows, flags by type, the test cases."""
import collections
from openpyxl import load_workbook
TEST_CASES = ["C309-4", "C197-1", "C145-6", "C80-4", "C346-2", "C209-1", "C49-15", "C86-3", "C353-1"]
SHOW = ["Stage (auto)", "Job status", "Ball in court (thread)", "Linked refs", "Unsent drafts (count | oldest)", "Unread important",
        "External deadline (date | source)", "Script flags", "Cross-reference detail", "Days since client contact"]
def load(p):
    wb = load_workbook(p, read_only=True); out = {}
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        out[ws.title] = (list(rows[0]) if rows else [], rows[1:])
    return out
def summary(old_path, new_path, extra=None):
    new = load(new_path); old = load(old_path) if old_path else {}
    L = ["# Register diff summary", ""]
    L.append(f"Tabs added: {', '.join(t for t in new if t not in old) or 'none'}")
    L.append(f"Tabs removed: {', '.join(t for t in old if t not in new) or 'none'}"); L.append("")
    L.append("| Tab | Rows before | Rows after | Columns added | Rows changed |"); L.append("|---|---|---|---|---|")
    for t, (h, rows) in new.items():
        if t.startswith("_"): continue
        oh, orows = old.get(t, ([], []))
        added = [c for c in h if c not in oh]
        common = [c for c in h if c in oh and c]
        key = h[0] if h else None
        om = {r[oh.index(key)]: r for r in orows if key in oh and r and r[oh.index(key)] is not None} if key in oh else {}
        changed = 0
        for r in rows:
            if not r or key not in h: continue
            o = om.get(r[h.index(key)])
            if o is None: continue
            if any(str(r[h.index(c)] or "") != str(o[oh.index(c)] or "") for c in common): changed += 1
        L.append(f"| {t} | {len(orows)} | {len(rows)} | {len(added)}{': ' + ', '.join(str(a) for a in added[:6]) + ('...' if len(added) > 6 else '') if added else ''} | {changed} |")
    h, rows = new.get("Jobs", ([], []))
    if "Script flags" in h:
        c = collections.Counter(f for r in rows for f in str(r[h.index("Script flags")] or "").split(";") if f)
        L += ["", "## Script flags raised", ""] + [f"- {k}: {v}" for k, v in c.most_common()]
        L += ["", "## Test cases", ""]
        for jr in TEST_CASES:
            r = next((r for r in rows if r and r[h.index("Job ref")] == jr), None)
            if not r: L.append(f"- **{jr}**: not found"); continue
            L.append(f"- **{jr}**")
            for col in SHOW:
                if col in h and r[h.index(col)] not in (None, ""): L.append(f"  - {col}: {str(r[h.index(col)])[:160]}")
    d = new.get("Unsent drafts", ([], []))
    if d[0]:
        ann = [r for r in d[1] if r and "Marsh Drive" in str(r[d[0].index("Subject")] or "")]
        L.append(f"- **Ann Errington draft**: {'found in Unsent drafts' if ann else 'not found'}")
    if extra: L += ["", "## Run notes", ""] + [f"- {x}" for x in extra]
    return "\n".join(L)

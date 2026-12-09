"""Planning Tracker.xlsx (library root) -> output/planning_tracker.csv. Read-only.
Downloaded only when its SharePoint eTag has changed since the last run."""
import csv, json
from openpyxl import load_workbook
from common import OUT, WORK, d

COLS = ["Client ref", "Client", "Site", "LPA", "Application ref", "Portal ref", "Public access URL", "Type", "Category", "Received date",
        "Validated date", "Target/determination date", "EoT agreed to", "Key date (calc)", "Case officer", "Live?", "Last status", "Last checked", "Notes"]

def fetch(sp, cfg, log):
    lib = cfg.get("CLIENTS_PATH", "Banks Chartered surveyors/Clients").rsplit("/", 1)[0]
    path = cfg.get("PLANNING_TRACKER_PATH", f"{lib}/Planning Tracker.xlsx")
    state_p = WORK / "tracker_state.json"
    state = json.loads(state_p.read_text()) if state_p.exists() else {}
    it = sp.item(path)
    if not it:
        log("  planning tracker not found: " + path); return False
    if it.get("eTag") == state.get("etag") and (OUT / "planning_tracker.csv").exists():
        log("  planning tracker unchanged"); return False
    tmp = WORK / "planning_tracker.xlsx"
    sp.download(path, tmp)
    parse(tmp)
    state_p.write_text(json.dumps({"etag": it.get("eTag")}))
    log("  planning tracker read (changed since last run)")
    return True

def parse(xlsx):
    wb = load_workbook(xlsx, read_only=True, data_only=True)
    ws = wb["Tracker"] if "Tracker" in wb.sheetnames else wb.worksheets[0]
    it = ws.iter_rows(values_only=True); h = [str(c or "") for c in next(it, ())]
    out = []
    for r in it:
        if not r or not any(r): continue
        row = {h[i]: r[i] for i in range(min(len(h), len(r))) if h[i]}
        for k, v in row.items():
            if hasattr(v, "isoformat"): row[k] = d(v).isoformat()
        out.append({c: ("" if row.get(c) is None else str(row.get(c))) for c in COLS})
    with open(OUT / "planning_tracker.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS); w.writeheader(); w.writerows(out)
    return len(out)

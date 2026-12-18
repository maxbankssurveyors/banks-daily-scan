"""Pack templates: every kit has one, it passes the needs check, and it accounts for every fact row in the kit's
facts.md. No network. Run for some kits only: python tests/test_pack_templates.py class_q part6_prior_approval"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from register import pack_needs as N  # noqa: E402

ok = True
def check(name, cond, detail=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (f": {detail}" if detail and not cond else ""))
    ok = ok and bool(cond)

KITS = ROOT / "agents" / "kits"
TPL = ROOT / "config" / "report_packs"
if not KITS.is_dir():   # the kits live in a private repo
    print("SKIP agents/kits not here (kept in the private repo)"); sys.exit(0)
_norm = lambda s: re.sub(r"[^a-z0-9]+", " ", re.sub(r"\*\*|`", "", s.lower())).strip()


def fact_rows(path):
    """facts.md -> the Fact column of every table row (the column whose header starts with 'Fact')."""
    out, col = [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            col = None; continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-+:?", c) for c in cells if c): continue
        heads = [i for i, c in enumerate(cells) if c.lower().startswith("fact")]
        if heads and col is None and any(c.lower() in ("source", "fallback") or c.lower().startswith("source") or "fallback" in c.lower() for c in cells):
            col = heads[0]; continue
        if col is not None and col < len(cells) and cells[col]: out.append(cells[col])
    return out


def old_ids(ty):
    try:
        text = subprocess.run(["git", "show", f"HEAD:config/report_packs/{ty}.json"], cwd=ROOT, capture_output=True,
                              text=True, encoding="utf-8", check=True).stdout
        return {q["id"] for q in json.loads(text).get("questions", [])}
    except Exception:  # noqa: BLE001 - new template, nothing to keep
        return set()


kits = sorted(p.name for p in KITS.iterdir() if p.is_dir() and not p.name.startswith("_"))
only = sys.argv[1:]
check("17 kits", len(kits) == 17, str(len(kits)))
for ty in (only or kits):
    path = TPL / f"{ty}.json"
    if not path.exists():
        check(f"{ty}: template exists", False); continue
    t = json.loads(path.read_text(encoding="utf-8"))
    qs = t.get("questions") or []
    check(f"{ty}: type matches", t.get("type") == ty)
    probs = N.validate(t)
    check(f"{ty}: needs check", not probs, "; ".join(probs[:6]))
    check(f"{ty}: every question has who and get or judgement", all("who" in q and ("get" in q or q.get("judgement")) for q in qs))
    refs = set()
    for q in qs:
        kr = q.get("kit_ref") or []
        for r in ([kr] if isinstance(kr, str) else kr): refs.add(_norm(re.sub(r"^facts:\s*", "", r)))
    not_asked = {_norm(k) for k in (t.get("not_asked") or {})}
    rows = fact_rows(KITS / ty / "facts.md")
    missing = [r for r in rows if _norm(r) not in refs and _norm(r) not in not_asked]
    check(f"{ty}: facts.md read ({len(rows)} rows)", len(rows) >= 10)
    check(f"{ty}: every facts.md row is a question or listed in not_asked", not missing, " | ".join(missing[:8]))
    gone = old_ids(ty) - {q["id"] for q in qs} - set(t.get("retired") or [])
    check(f"{ty}: earlier question ids kept or retired", not gone, ", ".join(sorted(gone)))
    check(f"{ty}: photos kept", isinstance(t.get("photos"), list))
    size = len(json.dumps(t, ensure_ascii=False, separators=(",", ":")))
    check(f"{ty}: template small enough for the List with answers ({size} chars)", size < 30000)

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

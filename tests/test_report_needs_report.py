"""Report needs report: counts per kit and the sources kits name that no code reads. No network."""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import report_needs_report as R  # noqa: E402

ok = True
def check(name, cond, detail=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (f": {detail}" if detail and not cond else ""))
    ok = ok and bool(cond)

with tempfile.TemporaryDirectory() as d:
    kits = Path(d)
    (kits / "demo").mkdir()
    (kits / "demo" / "facts.md").write_text("| Fact | Source | Fallback | Who answers |\n|---|---|---|---|\n"
                                            "| Energy rating | EPC register (A) | Client | Client |\n"
                                            "| Flood zone | EA flood map | - | Surveyor |\n", encoding="utf-8")
    tpl = {"demo": {"type": "demo", "report": "Demo", "photos": [], "questions": [
        {"id": "flood", "q": "Flood zone", "who": "surveyor", "get": [{"from": "public", "topic": "flood"}]},
        {"id": "epc", "q": "Energy rating", "who": "office", "get": []}]}}
    out = R.render(tpl, kits)
    check("row with counts", "| demo | 2 | 1 | 1 | 0 | 0 | 0 | 1 / 1 / 0 |" in out, out)
    check("names the EPC register as a source not reached", "EPC register" in out, out)
    check("does not list a source the kit does not name", "Companies House" not in out.split("## Sources")[-1], out)
    tpl["demo"]["questions"].append({"id": "price", "q": "Surveyor to decide: guide price", "who": "surveyor", "judgement": True})
    check("judgement counted", "| demo | 3 | 1 | 1 | 0 | 0 | 1 | 1 / 1 / 0 |" in R.render(tpl, kits))

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

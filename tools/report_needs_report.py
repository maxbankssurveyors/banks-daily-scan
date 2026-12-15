"""
report_needs_report.py - writes docs/report-needs.md: for every report pack, how many of its needs the agent tries to
get itself and how many go to the office, the surveyor or the client, and the sources the kits name that no code
reads yet (so nobody thinks the agent checks them).

Run from the repo folder: python tools/report_needs_report.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from register.pack_needs import start_status  # noqa: E402

# sources kits name that no reader covers (name shown, pattern in facts.md). Read now: EPC, planning.data.gov.uk
# (listed buildings, designations), GOV.UK scheme pages, postcodes.io, Companies House, Natural England, MAGIC layers.
NOT_READ = [
    ("HM Land Registry titles (paid) and INSPIRE polygons", r"HMLR|Land Registry|INSPIRE"),
    ("Valuation Office (VOA)", r"\bVOA\b"),
    ("Aerial imagery", r"(?i)aerial imagery"),
    ("Rural Payments service / Land Viewer (parcel areas and covers)", r"(?i)rural payments|land viewer"),
    ("Council websites", r"(?i)council website"),
    ("Property portals (Rightmove, Zoopla)", r"(?i)rightmove|zoopla"),
]
# where each question can be answered from, as shown in the second table
SOURCE_COLS = (("master", "Master"), ("evidence", "Emails and files"), ("documents", "Documents"),
               ("public", "Public data"), ("firm", "Firm standard"), ("past_jobs", "Earlier jobs"),
               ("visit_notes", "Visit notes"), ("client_form", "Client form"), ("photos", "Photos"))
COLS = ("agent", "office", "surveyor", "client", "judgement")


def counts(tpl):
    c = dict.fromkeys(COLS, 0)
    falls = dict.fromkeys(("office", "surveyor", "client"), 0)
    for q in tpl.get("questions") or []:
        c[start_status(q)] += 1
        if not q.get("judgement") and q.get("who") in falls: falls[q["who"]] += 1
    return c, falls


def by_source(tpl):
    """-> {source kind: how many questions list it}."""
    c = dict.fromkeys((k for k, _ in SOURCE_COLS), 0)
    for q in tpl.get("questions") or []:
        for kind in {s.get("from") for s in q.get("get") or [] if isinstance(s, dict)}:
            if kind in c: c[kind] += 1
    return c


def not_read(facts_text):
    return [name for name, rx in NOT_READ if re.search(rx, facts_text)]


def render(templates, kits_dir):
    """-> the report as markdown."""
    kits_dir = Path(kits_dir)
    lines = ["# What the agent gets itself, and what it asks", "",
             "Made by `tools/report_needs_report.py` from `config/report_packs/*.json`. Before any job is researched:",
             "**Agent tries** = needs the agent looks for itself (master, the job's emails and files, its documents,",
             "public records); anything it cannot find on a job moves to the person named in the template.",
             "**Office / Surveyor / Client** = needs only a person can answer, from the start.",
             "**Surveyor decides** = fees, values, opinions and other judgement: never drafted.",
             "**If not found, asks** = who gets each need when the agent finds nothing on the job.", "",
             "| Kit | Needs | Agent tries | Office | Surveyor | Client | Surveyor decides | If not found, asks office / surveyor / client |",
             "|---|---|---|---|---|---|---|---|"]
    gaps = []
    for ty in sorted(templates):
        c, falls = counts(templates[ty])
        n = sum(c.values())
        lines.append(f"| {ty} | {n} | " + " | ".join(str(c[k]) for k in COLS) + " | "
                     + " / ".join(str(falls[k]) for k in ("office", "surveyor", "client")) + " |")
        f = kits_dir / ty / "facts.md"
        g = not_read(f.read_text(encoding="utf-8")) if f.exists() else []
        if g: gaps.append((ty, g))
    lines += ["", "## Where the agent looks", "",
              "How many questions list each source (a question can list several).", "",
              "| Kit | " + " | ".join(name for _, name in SOURCE_COLS) + " |",
              "|---|" + "---|" * len(SOURCE_COLS)]
    for ty in sorted(templates):
        s = by_source(templates[ty])
        lines.append(f"| {ty} | " + " | ".join(str(s[k]) for k, _ in SOURCE_COLS) + " |")
    lines += ["", "## Sources the kits name that no code reads yet", "",
              "The agent never claims these. Facts that depend only on them go to a person.", ""]
    for ty, g in gaps: lines.append(f"- **{ty}**: " + "; ".join(g))
    if not gaps: lines.append("- None.")
    return "\n".join(lines) + "\n"


def main():
    tpls = {}
    for p in sorted((ROOT / "config" / "report_packs").glob("*.json")):
        t = json.loads(p.read_text(encoding="utf-8"))
        tpls[t["type"]] = t
    out = ROOT / "docs" / "report-needs.md"
    out.write_text(render(tpls, ROOT / "agents" / "kits"), encoding="utf-8")
    print(f"Wrote {out.relative_to(ROOT)} ({len(tpls)} report packs)")


if __name__ == "__main__":
    main()

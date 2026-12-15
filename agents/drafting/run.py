"""
run.py - draft one document for one job.

  python -m agents.drafting.run --ref C378-1 --doc planning_statement [--dry-run] [--site site.json] [--template x.docx]
  python -m agents.drafting.run --ref C378-1 --doc planning_statement --draft

Looks the document up in catalogue.csv, gathers the job's facts from the master (--master, default
output/register/live.xlsx, read only), calls the service module agents/<service>/<doc_type>.py draft(facts, extra,
run_claude), runs the [check] guard, renders the draft and its RICS AI reliability record, saves both and prints the
[check] list.

  dry-run (default)  saves in output/drafts/<ref>/. --template PATH uses a local house template; without it the draft
                     is plain Arial and the review list says so. Nothing is uploaded.
  --draft            refuses unless agent_<service>_mode is "draft". Downloads the house template from SharePoint and
                     uploads both files to the job folder's "Drafts for review/" (never overwriting).
Nothing is sent, submitted or signed.
"""
import argparse
import csv
import datetime as dt
import importlib
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))

from agents.drafting import blocks as B, facts as F, jobdocs, record, render, store   # noqa: E402

CATALOGUE = Path(__file__).resolve().parent / "catalogue.csv"
NO_TEMPLATE = "No house template was used: the draft is a plain Arial document. Move it onto the firm's template before use [check]"

def catalogue(path=CATALOGUE):
    with open(path, encoding="utf-8") as f:
        return {r["doc_type"]: r for r in csv.DictReader(f)}

def service_module(service, doc_type):
    return importlib.import_module(f"agents.{service}.{doc_type}")

def load_extra(site=None, brief=None):
    """extra inputs: site -> the planning site check's site.json, with rules.json beside it when there is one;
    brief -> the job's planning brief (planning/brief.schema.json), which also gives the proposal wording."""
    extra = {}
    if brief:
        extra["brief"] = json.loads(Path(brief).read_text(encoding="utf-8"))
        d = (extra["brief"].get("proposal") or {}).get("description")
        if d: extra["proposal"] = d
    if site:
        p = Path(site)
        extra["site"] = json.loads(p.read_text(encoding="utf-8"))
        r = p.with_name("rules.json")
        if r.exists() and r != p: extra["rules"] = json.loads(r.read_text(encoding="utf-8"))
    return extra

def default_gather(master, ref, today):
    cards = str(ROOT / "cards")
    if cards not in sys.path: sys.path.insert(0, cards)
    import openpyxl, digest                                   # noqa: E401
    p = Path(master)
    if not p.exists(): raise SystemExit(f"master copy not found: {p} (give --master)")
    wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
    return F.gather(digest.Sources(wb), ref, today)

def settings():
    sys.path.insert(0, str(ROOT / "cards"))
    import common
    return common.settings()

def main(argv=None, run_claude=None, gather=None, cfg=None, sp=None, catalogue_path=CATALOGUE, out_root=None,
         today=None, log=print):
    ap = argparse.ArgumentParser(prog="python -m agents.drafting.run")
    ap.add_argument("--ref", required=True)
    ap.add_argument("--doc", required=True)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--dry-run", action="store_true", help="default: save in output/drafts/<ref>/")
    g.add_argument("--draft", action="store_true", help="upload to the job folder's Drafts for review/")
    ap.add_argument("--site", help="the planning site check's site.json")
    ap.add_argument("--docs", help="dry-run: a local folder holding the job folder's documents (job card, drawings, reports)")
    ap.add_argument("--brief", help="the job's planning brief JSON (proposal, site address)")
    ap.add_argument("--template", help="dry-run only: a local copy of the house template")
    ap.add_argument("--master", default=str(ROOT / "output" / "register" / "live.xlsx"), help="a copy of the master (read only)")
    a = ap.parse_args(argv)
    mode = "draft" if a.draft else "dry-run"
    today = today or dt.date.today()
    ref = a.ref.strip().upper()

    cat = catalogue(catalogue_path)
    if a.doc not in cat: raise SystemExit(f"unknown document {a.doc!r}; known: {', '.join(sorted(cat))}")
    row = cat[a.doc]; service = row["service"]; title = row["title"]
    cfg = settings() if cfg is None else cfg
    if mode == "draft": store.check_mode(service, cfg)        # refuse before doing any work

    facts = (gather or (lambda r, t: default_gather(a.master, r, t)))(ref, today)
    if run_claude is None:
        from register.briefs import claude_runner
        run_claude = claude_runner(cfg)
    module = service_module(service, a.doc)
    extra = load_extra(a.site, a.brief)
    if mode == "draft" and sp is None:
        sys.path.insert(0, str(ROOT / "cards"))
        from run_cards import make_sp
        sp = make_sp(cfg, log)
    if a.docs: extra["documents"] = jobdocs.read_local(a.docs)                     # dry-run: a local copy of the folder
    elif mode == "draft" and F.value(facts, "job_folder", ""):
        extra["documents"] = jobdocs.read_sharepoint(sp, F.value(facts, "job_folder", ""))
    if extra.get("documents"): log(f"  read {len(extra['documents'])} job document(s): " + "; ".join(d["name"] for d in extra["documents"]))
    doc_blocks = B.validate(module.draft(facts, extra, run_claude))
    doc_blocks = B.guard_blocks(doc_blocks, facts, extra, getattr(module, "REFERENCE", ""))

    work = Path(tempfile.mkdtemp(prefix="drafting_"))
    template = None
    if mode == "draft":
        template = work / "template.docx"
        if not sp.download(row["template_path"], template):
            log(f"  house template not found on SharePoint: {row['template_path']}"); template = None
    elif a.template:
        template = Path(a.template)
        if not template.exists(): raise SystemExit(f"template not found: {template}")

    doc_path = render.render(doc_blocks, template, work / "doc.docx")
    notes = [] if doc_path["template"] else [NO_TEMPLATE]
    review = B.checks(doc_blocks)
    used = {k: f for k, f in facts.items() if k != "today"}
    for d in extra.get("documents") or []: used["document: " + d["name"]] = F.Fact("read", d["source"])
    surveyor = F.value(facts, "owner")
    rec_blocks = record.reliability_record(ref, title, surveyor, used, B.ai_sections(doc_blocks), review,
                                           drafted=today, notes=notes)
    render.render(rec_blocks, template, work / "record.docx")

    job_folder = None
    if mode == "draft":
        folder = F.value(facts, "job_folder", "")
        if not folder: raise store.Refused("no single job folder for this job on SharePoint; nothing uploaded")
        job_folder = f"{cfg.get('CLIENTS_PATH', 'Banks Chartered surveyors/Clients')}/{folder}"
    saved = store.save(ref, [(title, work / "doc.docx"), (f"{title} - AI reliability record", work / "record.docx")],
                       mode=mode, sp=sp, job_folder=job_folder, agent=service, settings=cfg, out_root=out_root, log=log)
    log(f"{ref} {title}: {len(review) + len(notes)} item(s) to check, {B.decisions(doc_blocks)} for the surveyor to decide")
    for line in review + notes: log(f"  - {line}")
    return {"saved": saved, "checks": review + notes, "template": doc_path["template"], "blocks": doc_blocks}

if __name__ == "__main__":
    try: main(sys.argv[1:])
    except store.Refused as e: sys.exit(str(e))

"""Copy first-pass data + this run's scan outputs into the build folder, in the formats build.py expects."""
import csv, json, re, shutil
from pathlib import Path

def clean_invoice(r: dict) -> dict:
    """One row of the scan's invoices.csv, in the shape the build expects.
    Rows saved by the first pass (before the daily scan) call the total "total_gbp" and write dates as dd/mm/yyyy;
    rows read by the daily scan say "total" and use ISO dates. Without this the first-pass totals came out blank
    (Invoices tab "Total £" and Jobs "Invoiced £" empty), and mixed date formats broke "Last invoice"."""
    r["total"] = r.get("total") or r.get("total_gbp") or ""
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", (r.get("date") or "").strip())
    if m: r["date"] = f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    return r

def prepare(out_dir: Path, work: Path, data: Path):
    work.mkdir(parents=True, exist_ok=True)
    for f in data.iterdir():                       # first-pass (white) data
        shutil.copy(f, work / f.name)
    def rows(name):
        p = out_dir / name
        return list(csv.DictReader(open(p, encoding="utf-8"))) if p.exists() else []
    def write(name, rows_, cols, delim=","):
        with open(work / name, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols, delimiter=delim, extrasaction="ignore"); w.writeheader(); w.writerows(rows_)
    cad = out_dir.parent / "config" / "chase_cadence.csv"   # the one cadence table (Chase cadence tab), also used by jobcalc.py
    if cad.exists(): shutil.copy(cad, work / "chase_cadence.csv")
    for name in ("files_index.csv", "job_timeline.csv", "jobs_progress.csv", "facts.csv", "grant_docs.csv", "duplicates.csv", "chase_status.csv", "contact_updates.csv"):
        if (out_dir / name).exists(): shutil.copy(out_dir / name, work / name)
    # invoices -> invoices_clean.tsv (adds the client ref column)
    inv = rows("invoices.csv")
    for r in inv:
        m = re.match(r"C\d+", r.get("job_ref") or ""); r["ref"] = m.group(0) if m else ""
        clean_invoice(r)
    write("invoices_clean.tsv", inv, ["invoice_no", "job_ref", "ref", "date", "billed_to", "address", "postcode", "service", "fee", "vat", "total", "file"], "\t")
    # addresses found in letters / attachments
    write("scan_addresses2.csv", rows("addresses.csv"), ["client_ref", "job_ref", "name_on_document", "address", "postcode", "file", "modified", "kind"])
    # phones from job contacts (clients only)
    jc = [dict(client_ref=c["job_ref"].split("-")[0], job_ref=c["job_ref"], address=c["email"], party="client", phones=c.get("phone", ""), postcode="", date=c.get("last_seen", ""))
          for c in rows("job_contacts.csv") if c.get("role") in ("client", "client?") and c.get("phone")]
    write("email_contacts.csv", jc, ["client_ref", "job_ref", "address", "party", "phones", "postcode", "date"])
    # drafts in the format the register's Unsent drafts tab uses
    dr = [dict(mailbox=d["mailbox"], modified=d["modified"], subject=d["subject"], to=d["to"], tags=d.get("tags", ""), job_or_client=d.get("job_ref") or d.get("client_ref") or d.get("job_or_client") or ("lead" if d.get("lead") else ""),
               preview=d.get("preview", "")) for d in rows("drafts.csv")]
    write("drafts.csv", dr, ["mailbox", "modified", "subject", "to", "tags", "job_or_client", "preview"])
    # client folders: first-pass list + any new client folder seen in the file index
    names = set(l.strip() for l in open(work / "sp_folders.txt", encoding="utf-8") if l.strip())
    for r in rows("files_index.csv"):
        top = r["path"].split("/")[0]
        if re.match(r"^C\d+\s*-", top): names.add(top)
    (work / "sp_folders.txt").write_text("\n".join(sorted(names)) + "\n", encoding="utf-8")
    # live monday data replaces the first-pass snapshot when phase 3 has fetched it
    if (out_dir / "monday.json").exists(): shutil.copy(out_dir / "monday.json", work / "monday.json")
    return work

"""
jobdocs.py - the job's own documents as facts: the job card PDF and supporting reports and drawings in the job folder.

  pick(names)                       which files in a job folder are worth reading (job card, drawings, assessments);
                                    never an existing planning report or statement (the draft must not copy one),
                                    money files or earlier drafts
  read_local(folder)                -> [{"name", "source", "text"}] from a local folder (dry-run, tests)
  read_sharepoint(sp, job_folder)   the same from SharePoint, read only (lists the folder, downloads to a temp dir)

Each document's text is capped (PER_DOC) and the set is capped (TOTAL), so one prompt stays a sensible size. The
engine's [check] guard accepts numbers and dates found in these texts, because they are in the job's own records.
"""
import re
import tempfile
from pathlib import Path
from urllib.parse import quote

PER_DOC, TOTAL = 8000, 40000
CLIENTS = "Banks Chartered surveyors/Clients/"

READ = re.compile(r"job card|proposed|elevation|floor plan|site plan|block plan|location plan|needs? assessment|"
                  r"agricultural|desk.based|archaeolog|heritage|ecolog|bat survey|biodiversity|bng|flood|\bfra\b|"
                  r"drainage|highway|transport|noise|odour|structural|landscape|lvia|tree|arboricult|"
                  r"design and access|questionnaire|instruction", re.I)
SKIP = re.compile(r"planning (report|statement)|draft v\d|drafts for review|transaction|invoice|deposit|receipt|"
                  r"fee proposal|terms of (business|engagement)|\.xlsx?$|\.dwg$|\.jpe?g$|\.png$", re.I)
ORDER = re.compile(r"job card")                       # the job card first: it is the summary of everything else

def pick(names):
    """-> the names to read, job card first, then the rest in name order."""
    keep = sorted(n for n in names if READ.search(n) and not SKIP.search(n) and n.lower().endswith((".pdf", ".docx")))
    return sorted(keep, key=lambda n: (not ORDER.search(n.lower()), n.lower()))

def text_of(path):
    p = Path(path)
    try:
        if p.suffix.lower() == ".pdf":
            from pypdf import PdfReader
            return "\n".join((pg.extract_text() or "") for pg in PdfReader(str(p)).pages)
        if p.suffix.lower() == ".docx":
            from docx import Document
            d = Document(str(p))
            cells = [c.text for t in d.tables for r in t.rows for c in r.cells]
            return "\n".join([x.text for x in d.paragraphs] + cells)
    except Exception as e:                            # a scanned or broken file: say so, never guess its contents
        return f"[could not read: {type(e).__name__}]"
    return ""

def _clean(t):
    t = re.sub(r"[ \t]+", " ", t or "")
    return re.sub(r"\n\s*\n+", "\n", t).strip()

def collect(files):
    """files: [(name, local path)] already picked -> [{"name", "source", "text"}], capped."""
    out, used = [], 0
    for name, path in files:
        if used >= TOTAL: break
        t = _clean(text_of(path))
        if not t: t = "[no text: a drawing or scan; read it by eye]"
        t = t[:min(PER_DOC, TOTAL - used)]
        used += len(t)
        out.append({"name": name, "source": f"job folder: {name}", "text": t})
    return out

def read_local(folder):
    f = Path(folder)
    if not f.is_dir(): return []
    names = pick([p.name for p in f.iterdir() if p.is_file()])
    return collect([(n, f / n) for n in names])

def children(sp, path):
    """Names of the files in a SharePoint folder (read only)."""
    import requests
    from register.sp_sync import G
    url, names = f"{G}/drives/{sp.drive}/root:/{quote(path)}:/children?$select=name,file&$top=200", []
    while url:
        r = requests.get(url, headers=sp._h(), timeout=60)
        if r.status_code != 200: return names
        j = r.json()
        names += [x["name"] for x in j.get("value", []) if "file" in x]
        url = j.get("@odata.nextLink")
    return names

def read_sharepoint(sp, job_folder):
    base = CLIENTS + job_folder.strip("/")
    work = Path(tempfile.mkdtemp(prefix="jobdocs_"))
    files = []
    for n in pick(children(sp, base)):
        dest = work / n
        if sp.download(f"{base}/{n}", dest): files.append((n, dest))
    return collect(files)

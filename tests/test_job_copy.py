"""Job copy: full text, cached by id + modified date, the whole client folder, an index line for everything.
Fake Graph, made-up data. No network."""
import io
import json
import sys
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import requests  # noqa: E402
from register import job_copy as JC  # noqa: E402
from register import pack_research as PR  # noqa: E402

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok = ok and bool(cond)

def docx(text):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("word/document.xml", f"<w:document><w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>")
    return b.getvalue()

BIG = "abcdefghij" * 2000   # 20,000 characters
CONTENT = {"I1": ("Survey report.docx", docx(BIG)), "I2": ("Other job letter.docx", docx("other job text")),
           "I3": ("Site photo.jpg", b"\xff\xd8jpeg"), "I4": ("Scan.pdf", b"%PDF-1.4 nothing here")}
gets = []
class Resp:
    def __init__(self, c): self.status_code = 200 if c is not None else 404; self.content = c or b""
def fake_get(url, headers=None, timeout=None, **kw):
    gets.append(url)
    iid = url.split("/items/")[1].split("/")[0]
    return Resp(CONTENT[iid][1] if iid in CONTENT else None)
requests.get = fake_get

def frow(i, ref, job, mod="2026-01-01"):
    n = CONTENT[i][0]
    return {"ref": ref, "job_ref": job, "path": f"C1 - Example/{n}", "name": n, "size": "100", "modified": mod, "id": i}
FILES = [frow("I1", "C1", "C1-2"), frow("I2", "C1", "C1-2"), frow("I3", "C1", "C1-2"), frow("I4", "C1", "C1-3")]

class Src:
    def __init__(self):
        mk = lambda mid, j, d, dr, sub: {"message_id": mid, "job_ref": j, "date": d, "direction": dr, "frm": "a@example.com",
                                          "to": "b@example.com", "subject": sub, "is_draft": "False", "link_confidence": "high"}
        self.msgs = {"C1-2": [mk("M1", "C1-2", "2026-02-01", "in", "Hello there")], "C1-3": [mk("M2", "C1-3", "2026-02-02", "out", "Re: Hello")],
                     "C9-1": [mk("M9", "C9-1", "2026-02-03", "in", "Other client")]}
        self.attachments = {"C1-2": [{"key": "att:M1/plan.pdf", "name": "plan.pdf", "readable": "yes"}]}
        self.invoices = {"C1-2": [{"invoice_no": "X1"}], "C9-1": [{"invoice_no": "Z"}]}
        mk2 = lambda mid, cr, d, frm, sub, mb="luke@example.com": {"message_id": mid, "job_ref": "", "client_ref": cr, "date": d, "direction": "in",
                                                                  "frm": frm, "to": "luke@example.com", "subject": sub, "is_draft": "False", "mailbox": mb}
        self.client_emails = {"C1": {"client@example.com"}}
        self.all_msgs = [mk2("M3", "C1", "2026-02-04", "x@example.com", "Client level by ref"),
                         mk2("M4", "", "2026-02-05", "Client@Example.com", "Client level by address"),
                         mk2("M5", "C1", "2026-02-06", "luke@example.com", "A call", "calls"),
                         mk2("M6", "", "2026-02-07", "stranger@example.com", "Unrelated"),
                         mk2("M7", "C9", "2026-02-08", "x@example.com", "Other client level")]
        self._bodies = {"M3": {"body": "b3"}, "M4": {"body": "b4"}, "M5": {"body": "call text"}, "M1": {"body": "Full body one. " * 500}, "M2": {"body": "Body two"}, "M9": {"body": "no"}}
        self._att_text = {"att:M1/plan.pdf": "Plan text " * 3000}
    def load_bodies(self, ids): pass
    def load_attachment_texts(self, keys): pass

tmp = Path(tempfile.mkdtemp()); root = tmp / "job_copy"
tok = lambda: "t"
src = Src()
from collections import defaultdict  # noqa: E402
class FakeScan: pass
fs = FakeScan(); fs.grant = defaultdict(list, {"C1-2": [{"file": "agr.pdf"}], "C9-1": [{"file": "no"}]}); fs.facts = defaultdict(list, {"C1-3": [{"kind": "acres", "value": "42"}]})
p = JC.build("C1-3", "C1", FILES, src, tok, "drive1", root=root, log=lambda *_: None, scan=fs)
check("scan tables facts and grant_docs copied for the client", (p / "records" / "grant_docs.jsonl").read_text(encoding="utf-8").count("\n") == 1
      and "acres" in (p / "records" / "facts.jsonl").read_text(encoding="utf-8"))
check("originals cached outside text_cache", not list((tmp / "text_cache").glob("*.orig")) and len(list((tmp / "job_copy_orig").glob("*.orig"))) == 2)
check("copy writes full text, nothing cut", (p / "files" / "Survey report.docx.txt").read_text(encoding="utf-8").strip() == BIG)
check("client folder: a file of job C1-2 is in the copy for C1-3", (p / "files" / "Other job letter.docx.txt").exists())
check("image original kept", (p / "files" / "Site photo.jpg").exists())
check("scanned pdf original kept", (p / "files" / "Scan.pdf").exists())
em = sorted(x.name for x in (p / "emails").iterdir())
check("emails of the whole client incl. client-level mail and calls, not other clients",
      em == ["2026-02-01_in_Hello there.txt", "2026-02-02_out_Re Hello.txt", "2026-02-04_in_Client level by ref.txt",
             "2026-02-05_in_Client level by address.txt", "2026-02-06_in_A call.txt"])
body = (p / "emails" / em[0]).read_text(encoding="utf-8")
check("email has full body and full attachment text", "Full body one. " * 500 in body and "Plan text " * 3000 in body and "=== Attachment: plan.pdf" in body)
check("records only for the client", (p / "records" / "invoices.jsonl").read_text(encoding="utf-8").count("\n") == 1)
idx = (p / "index.md").read_text(encoding="utf-8").splitlines()
check("index has one line per file and email", sum(l.startswith("- file") for l in idx) == 4 and sum(l.startswith("- email") for l in idx) == 5)
check("questions.json exists", (p / "questions.json").exists())

n = len(gets)
JC.build("C1-3", "C1", FILES, src, tok, "drive1", root=root, log=lambda *_: None)
check("second build calls Graph 0 times", len(gets) == n and n == 4)
FILES[0]["modified"] = "2026-03-01"
JC.build("C1-3", "C1", FILES, src, tok, "drive1", root=root, log=lambda *_: None)
check("changed modified date is read again", len(gets) == n + 1)

# text that failed to read is not cached; a text-less PDF is re-read from its kept original with no download
import readers  # noqa: E402
real = readers.text_from_bytes
def boom(name, b, maxpages=8): raise RuntimeError("x")
readers.text_from_bytes = boom
tmp2 = Path(tempfile.mkdtemp()); root2 = tmp2 / "job_copy"; gets.clear()
JC.build("C1-3", "C1", FILES[:1], src, tok, "drive1", root=root2, log=lambda *_: None)
check("failed read is not cached", not list((tmp2 / "text_cache").glob("*.txt")) if (tmp2 / "text_cache").exists() else True)
readers.text_from_bytes = real
p2 = JC.build("C1-3", "C1", FILES[:1], src, tok, "drive1", root=root2, log=lambda *_: None)
check("fixed reader is used on the next build", (p2 / "files" / "Survey report.docx.txt").read_text(encoding="utf-8").strip() == BIG)
readers.text_from_bytes = lambda name, b, maxpages=8: ""
gets.clear()
JC.build("C1-3", "C1", FILES[3:], src, tok, "drive1", root=root2, log=lambda *_: None)
k = len(gets)
readers.text_from_bytes = lambda name, b, maxpages=8: "OCR text now"
p3 = JC.build("C1-3", "C1", FILES[3:], src, tok, "drive1", root=root2, log=lambda *_: None)
check("empty read of a PDF not cached; re-read from kept original, no download", k == 1 and len(gets) == 1
      and (p3 / "files" / "Scan.pdf.txt").read_text(encoding="utf-8") == "OCR text now" and not (p3 / "files" / "Scan.pdf").exists())
readers.text_from_bytes = real

# Scan.client_files
PR._csv = lambda name: (FILES + [dict(FILES[0]), {"ref": "C10", "job_ref": "C10-1", "id": "I9", "name": "x.pdf"},
                                  {"ref": "C1-9", "job_ref": "", "id": "I8", "name": "y.pdf"}]) if name == "files_index.csv" else []
cf = PR.Scan().client_files("C1")
check("client_files: this client only, deduped by id", sorted(r["id"] for r in cf) == ["I1", "I2", "I3", "I4", "I8"])

import re  # noqa: E402
st = open(Path(__file__).resolve().parent.parent / "state_sync.py", encoding="utf-8").read()
check("state_sync skips job_copy, keeps text_cache", '"output/job_copy/"' in st and '"output/job_copy_orig/"' in st and "text_cache" not in re.search(r"SKIP = .*", st).group(0))

# the master spreadsheet: no monday.com tables or columns, no money columns in the job rows
src = Src()
src.jobs = {"C1-3": [{"Job ref": "C1-3", "Fee / value £": 500, "Stage (monday)": "x", "Monday link": "u", "Deadline": "",
                      "Instruction name": "Example barn"}]}
src.mupdates = {"C1-3": [{"text": "monday"}]}; src.mextra = src.mupdates; src.mtasks = src.mupdates
p4 = JC.build("C1-3", "C1", [], src, tok, "drive1", root=Path(tempfile.mkdtemp()) / "job_copy", log=lambda *_: None)
check("no monday.com record tables", not [x.name for x in (p4 / "records").glob("m*.jsonl")])
check("job rows without money, monday or empty columns", json.loads((p4 / "records" / "jobs.jsonl").read_text(encoding="utf-8"))
      == {"Job ref": "C1-3", "Instruction name": "Example barn"})
check("master_row keeps other columns", JC.master_row({"SBI number(s)": "1", "Total invoiced £": 9, "Fee estimate £": 1,
      "Guide price": 1, "Value": 2, "Monday name": "n", "Notes": " ", "Last invoice": "2026-01-01"})
      == {"SBI number(s)": "1", "Last invoice": "2026-01-01"})

# two jobs copied side by side share the digest sources and the text cache
class SlowSrc(Src):
    """Like digest.Sources: a text is marked as tried before it has been read."""
    def __init__(self):
        super().__init__(); self._att_text, self.tried = {}, set()
    def load_attachment_texts(self, keys):
        need = set(keys) - self.tried
        if not need: return
        self.tried |= need
        time.sleep(0.3)
        for k in need: self._att_text[k] = "Plan text"
shared, sroot = SlowSrc(), Path(tempfile.mkdtemp()) / "job_copy"
gets.clear()
def slow_get(url, headers=None, timeout=None, **kw):
    time.sleep(0.2); return fake_get(url)
requests.get = slow_get
with ThreadPoolExecutor(2) as ex:
    both = list(ex.map(lambda jr: JC.build(jr, "C1", FILES[:1], shared, tok, "drive1", root=sroot, log=lambda *_: None), ("C1-2", "C1-3")))
requests.get = fake_get
check("side by side: both copies get the attachment text", all("Plan text" in (b / "emails" / "2026-02-01_in_Hello there.txt").read_text(encoding="utf-8") for b in both))
check("side by side: a shared file is downloaded once", len(gets) == 1)

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

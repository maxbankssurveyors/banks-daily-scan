"""No limits on reading: the caps that clipped evidence are gone. No network."""
import inspect
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cards"))
import digest  # noqa: E402
from register import pack_research as PR  # noqa: E402

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok = ok and bool(cond)

def test_no_limits():
    check("report research asks for every attachment in full", "full_attachments = True" in inspect.getsource(PR.digests_for))
    check("daily cards keep the attachment caps", digest.Sources.full_attachments is False)
    check("digest keeps clip for card summary lines", callable(getattr(digest, "clip", None)))
    check("pack_research has no MAX_EVIDENCE", not hasattr(PR, "MAX_EVIDENCE"))
    params = inspect.signature(PR.read_docs).parameters
    check("read_docs has no chars or total", "chars" not in params and "total" not in params)

def test_job_attachments_returns_all():
    src = digest.Sources.__new__(digest.Sources)
    src.attachments = {"C1": [{"key": f"k{i}", "name": f"f{i}.pdf", "date": f"2026-01-{i + 1:02d}"} for i in range(12)]}
    check("daily cards: the newest few attachments", len(src.job_attachments("C1")) == digest.ATT_PER_JOB)
    src.full_attachments = True
    check("report research: every readable attachment", len(src.job_attachments("C1")) == 12)

test_no_limits(); test_job_attachments_returns_all()
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

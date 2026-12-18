"""test_status.py - a job is live only when its master Job status is Active (shared/status.py). No data, no network:
python tests/test_status.py
"""
import sys, re, datetime as dt
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R)); sys.path.insert(0, str(R / "cards"))
from shared import status as ST
from shared import paid as P
import mail_layer as ML
import digest

def check(ok, name):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok: raise SystemExit(1)

# ---- 1 is_live: Active only, case and whitespace ignored
check(ST.is_live("Active") and ST.is_live(" active ") and ST.is_live("ACTIVE\n"), "Active in any case/spacing is live")
for s in ("Quiet (3-12 months)", "Dormant", "Dormant (no activity 12 months+)", "Complete", "Unknown", "", None,
          "To invoice", "Awaiting payment", "Payment not confirmed", "Live", "Waiting", "Quote", "Inactive"):
    check(not ST.is_live(s), f"{s!r} is not live")
check(ST.is_live({"Job status": "Active"}) and ST.is_live({"status": " Active"}), "register row and scan dict both read")
check(not ST.is_live({"Job status": "Quiet (3-12 months)", "status": "Active"}), "Job status wins over status")
check(not ST.is_live({"stage": "Live"}) and not ST.is_live({}), "monday Stage never makes a job live")

# ---- 2 one vocabulary: payment statuses agree with shared/paid.py
check(tuple(ST.PAYMENT_STATUSES) == tuple(P.PAYMENT_STATUSES), "PAYMENT_STATUSES match shared/paid.py")

# ---- 3 mail matching is deliberately wider than live, and named so
TODAY = dt.date(2026, 12, 8)
check(ML.takes_mail({"status": "Quiet (3-12 months)"}) and not ST.is_live("Quiet (3-12 months)"), "Quiet takes mail but is not live")
check(ML.takes_mail({"status": " Active "}), "takes_mail tolerates spacing")
check(not hasattr(ML, "live") and not hasattr(ML, "LIVE_COMPLETE_DAYS"), "mail_layer no longer calls its wider set 'live'")

# ---- 4 cards: which jobs get a card is not 'live', and the dead monday stage set is gone
check(digest.CARD_STATUSES == ("Active",) + tuple(P.PAYMENT_STATUSES), "cards: Active plus owed-money jobs")
check(not hasattr(digest, "LIVE_STAGES"), "cards: monday LIVE_STAGES removed")

# ---- 5 register build: liveness from Job status, roles not names
src = (R / "register" / "build.py").read_text(encoding="utf-8")
check("('Live','Waiting','To invoice'" not in src, "build.py: no monday-stage liveness")
check("is_live(" in src, "build.py: uses is_live")
check("Decide with Luke" not in src and "Luke review" not in src, "build.py: tasks say a role, not a name")
check("Decide with the surveyor" in src and "Surveyor review of a draft" in src, "build.py: surveyor role wording")

# ---- 6 jobcalc: monday Done is a label, never the Complete status (only shared/paid.py sets Complete)
ns = {"jobs": [], "grant_by_ref": {}, "TODAY": TODAY, "_dt": dt}
exec(compile((R / "register" / "jobcalc.py").read_text(encoding="utf-8"), "jobcalc.py", "exec"), ns)
stage = ns["jobcalc"]({"ref": "C905-1", "updated": "2026-11-01", "created": "2026-01-01", "stage": "Done", "deadline": None, "value": ""})[0]
check(stage == "Done in monday" and stage != ST.COMPLETE, "monday Done -> 'Done in monday', not Complete")

# ---- 7 no stray "== 'Active'" liveness left in the modules moved onto is_live
for f in ("register/run_report.py", "register/briefs.py", "register/fees.py", "register/report_packs.py", "cards/digest.py"):
    t = (R / f).read_text(encoding="utf-8")
    check(not re.search(r"""[!=]=\s*["']Active["']|LIVE\s*=\s*["']Active["']""", t), f"{f}: liveness via shared/status.py")
print("all status tests passed")

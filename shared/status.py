"""shared/status.py - the one definition of a "live" job.

Rule (Maxwell): a job is live ONLY when its Job status on the master spreadsheet is "Active". Never monday's Stage,
never Quiet, never a blank status. Complete comes only from shared/paid.py (every invoice fully paid in Xero).

Some code deliberately looks wider than live jobs for another purpose (which job a new email belongs to, which jobs
get a Context File). Those places keep their own wider sets, are not called "live", and say why.
"""

ACTIVE = "Active"
QUIET = "Quiet (3-12 months)"
DORMANT = "Dormant"
DORMANT_LONG = "Dormant (no activity 12 months+)"
UNKNOWN = "Unknown"
COMPLETE = "Complete"   # set only by shared/paid.py
# Payment statuses (shared/paid.py PAYMENT_STATUSES): a job past its last task but not yet fully paid. Kept here as
# plain text so this module has no imports; tests/test_status.py checks the two lists agree.
PAYMENT_STATUSES = ("To invoice", "Awaiting payment", "Payment not confirmed")

_KEYS = ("Job status", "status")


def job_status(row_or_status):
    """The Job status text of a register row / job dict ("Job status" or "status" key) or of a plain string, stripped."""
    if isinstance(row_or_status, dict):
        for k in _KEYS:
            if row_or_status.get(k) is not None:
                return str(row_or_status.get(k)).strip()
        return ""
    return str(row_or_status or "").strip()


def is_live(row_or_status):
    """True only when the Job status is Active (case and whitespace ignored)."""
    return job_status(row_or_status).lower() == ACTIVE.lower()

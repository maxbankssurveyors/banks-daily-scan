"""
record.py - the RICS AI reliability record that goes beside every draft.

It says what the AI drafted, which facts it was given and where each came from, lists every [check], and leaves
"Reviewed by / Signature / Date" blank for the job's surveyor. The engine never fills those in or signs anything.
"""
import datetime as dt

from . import blocks as B
from .facts import CHECK, Fact

MODEL = "Claude (Sonnet) via Claude Code"
BLANK = "______________________________"

def _show(v, n=160):
    s = "; ".join(map(str, v)) if isinstance(v, (list, tuple)) else str(v)
    return s if len(s) <= n else s[:n - 1] + "…"

def reliability_record(job_ref, doc_title, surveyor, facts_used, ai_sections, checks, drafted=None, notes=()):
    """-> blocks. facts_used: {name: Fact}. ai_sections: headings of the AI-drafted sections. checks: the [check] list.
    drafted: the date drafted (default today). notes: extra review lines (e.g. no house template was used)."""
    drafted = drafted or dt.date.today()
    day = drafted.strftime("%d %B %Y").lstrip("0") if hasattr(drafted, "strftime") else str(drafted)
    rows = []
    for name, f in (facts_used or {}).items():
        f = f if isinstance(f, Fact) else Fact(f, "")
        rows.append([name.replace("_", " "), _show(f.value), f.source or CHECK])
    out = [
        B.title(f"AI reliability record: {doc_title}", fixed=True),
        B.table(["Item", "Detail"], [["Job reference", job_ref], ["Document", doc_title], ["Date drafted", day],
                                     ["AI model", MODEL], ["Job surveyor", surveyor or CHECK]], fixed=True),
        B.heading("What the AI drafted", 1, fixed=True),
        B.para("The AI wrote first-draft prose for the sections below, only from the facts listed in this record. "
               "It did not give any value, opinion, declaration or statement of truth: those are marked "
               f"{B.DECIDE} for the surveyor.", fixed=True),
        B.bullets(ai_sections or ["None: the document is fixed wording and facts only."], fixed=True),
        B.heading("Facts used and their sources", 1, fixed=True),
        B.table(["Fact", "Value", "Source"], rows or [["None", "", ""]], fixed=True),
        B.heading("Items to check", 1, fixed=True),
        B.para(f"Every {CHECK} in the draft is listed here. Each must be checked against the source and corrected "
               "before the document is used.", fixed=True),
        B.bullets(list(checks or []) + list(notes or []) or ["None found."], fixed=True),
        B.heading("Surveyor review", 1, fixed=True),
        B.para(f"I have read the whole draft, checked each item above and take responsibility for the final document. "
               f"To be completed by the job's surveyor ({surveyor or CHECK}), not by the AI.", fixed=True),
        B.para(f"Reviewed by: {BLANK}", fixed=True),
        B.para(f"Signature: {BLANK}", fixed=True),
        B.para(f"Date: {BLANK}", fixed=True),
    ]
    return out

"""Record answers: each rule proves a thing or says nothing (both ways), missing files, judgement never answered, and
every mapped question id exists in its report template. All data here is invented. No network."""
import csv
import datetime as dt
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from register import record_answers as RA  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TODAY = dt.date(2026, 12, 22)
ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok = ok and bool(cond)

JOB = {"Job ref": "C900-1", "Client ref": "C900"}
CLIENT = {"Client ref": "C900", "Email": "pat@example.com; pat.work@example.org"}

def src(files=(), messages=(), drafts=(), grants=()):
    other = {"ref": "C900", "job_ref": "C900-1", "name": "Site notes.docx", "modified": "2026-01-01"}
    return {"job_ref": "C900-1", "client_ref": "C900", "job": JOB, "client": CLIENT, "invoices": [],
            "files": None if files is None else [other, *files], "messages": None if messages is None else list(messages),
            "drafts": list(drafts), "grants": list(grants)}

def f(name, modified="2026-11-02", job="C900-1"):
    return {"ref": "C900", "job_ref": job, "name": name, "modified": modified}

def m(subject, date="2026-12-10", direction="out", to="pat@example.com", frm="sam@firm.example", job="C900-1", **kw):
    return {"job_ref": job, "client_ref": "C900", "date": date, "direction": direction, "frm": frm, "to": to,
            "subject": subject, "is_draft": "False", "link_confidence": "high", "mailbox": "sam@firm.example", **kw}

def g(no="1234567", job="C900-1", **kw):
    return {"client_ref": "C900", "job_ref": job, "agreement_no": no, "agreement_type": "SFI", "start": "2026-01-01",
            "end": "2028-12-31", "draft": "", "file": f"Agreement {no}.pdf", "agreement_total": "9999.00", **kw}

def ask(ty, qid, sources, **q):
    pack = {"type": ty, "job_ref": "C900-1", "questions": [{"id": qid, "q": "x", **q}]}
    got = RA.answer(pack, sources, TODAY)
    return got[0] if got else None

# signed terms on file
a = ask("terms_of_business", "earlier_terms", src([f("Terms of Business - signed.pdf")]))
check("signed terms found, quoting the file", a and a["sure"] and "Terms of Business - signed.pdf" in a["quote"])
check("signed terms: CoE_signed matches", ask("terms_of_business", "earlier_terms", src([f("C900_CoE_signed.pdf")]))["sure"])
a = ask("terms_of_business", "earlier_terms", src([f("Terms of Business - unsigned.pdf"), f("ToB to be signed.docx")]))
check("unsigned terms are not signed terms", a["answer"] == "None found on file" and a["sure"] is False)
check("signed terms: no file list, say nothing", ask("terms_of_business", "earlier_terms", src(None)) is None)
s = src(); s["files"] = []
check("signed terms: client has no files at all, say nothing", ask("terms_of_business", "earlier_terms", s) is None)

# quote on file
a = ask("terms_of_business", "fee_letter", src([f("Fee proposal £1,500.pdf")]))
check("fee letter file found, money blanked", a["sure"] and a["answer"].startswith("Yes") and "1,500" not in a["answer"] + a["quote"])
a = ask("terms_of_business", "fee_letter", src(messages=[m("Fee quote for the barn")]))
check("fee letter found as a sent email, date and subject quoted", a["sure"] and "10 December 2026: Fee quote for the barn" in a["quote"])
a = ask("terms_of_business", "fee_letter", src([f("Supplier quote.pdf")], [m("Fee quote", direction="in")]))
check("no fee letter: none found, unsure", a["answer"] == "None found on file" and not a["sure"])
a = ask("terms_of_business", "fee_letter", src(drafts=[{"job_ref": "C900-1", "client_ref": "C900", "subject": "Fee proposal"}]))
check("fee letter only as an unsent draft is not a yes", not a["sure"] and "unsent draft" in a["answer"])
check("fee letter: emails not read, say nothing", ask("terms_of_business", "fee_letter", src(messages=None)) is None)

# last contact
a = ask("fee_proposal", "last_contact", src(messages=[m("Old", "2026-11-01"), m("New", "2026-12-12", "in", "sam@firm.example", "pat@example.com")]))
check("last contact: newest, from the client", "email from the client on 12 December 2026: New" in a["answer"])
a = ask("fee_proposal", "last_contact", src(messages=[m("Call with Pat", mailbox="calls", to="", frm="tel:000")]))
check("last contact: a phone call", "phone call" in a["answer"])
check("last contact: none for drafts, others, weak links", ask("fee_proposal", "last_contact", src(messages=[
    m("d", direction="draft", is_draft="True"), m("council", to="x@council.example"), m("weak", link_confidence="low"),
    m("other job", job="C900-2")])) is None)

# emailed today
a = ask("fee_proposal", "same_day_email", src(messages=[m("This morning", "2026-12-22")]))
check("emailed today", a["sure"] and "This morning" in a["quote"])
check("not emailed today: says nothing", ask("fee_proposal", "same_day_email", src(messages=[m("Yesterday", "2026-12-21")])) is None)

# sender
a = ask("accountants_letter", "sender", src(messages=[m("Claim")]))
check("sender from the latest email to the client", a["answer"].startswith("sam@firm.example"))
check("sender: nothing sent to the client", ask("accountants_letter", "sender", src(messages=[m("x", to="rpa@example.net")])) is None)

# agreements
for ty, qid in (("sfi_advice_letter", "existing_agreements"), ("sales_particulars", "agreements"), ("valuation_redbook", "grant_schemes")):
    a = ask(ty, qid, src(grants=[g()]))
    check(f"{ty}: agreement listed with dates, no money", a["sure"] and "SFI 1234567, 1 January 2026 to 31 December 2028" in a["answer"]
          and "9999" not in json.dumps(a) and "Agreement 1234567.pdf" in a["quote"])
    check(f"{ty}: no agreement, or only a draft, says nothing", ask(ty, qid, src()) is None and ask(ty, qid, src(grants=[g(draft="yes")])) is None)
check("ended agreement says so", "(ended)" in ask("sales_particulars", "agreements", src(grants=[g(end="2026-06-30")]))["answer"])
check("another client's agreement ignored", ask("sales_particulars", "agreements",
      src(grants=[g(job="C901-1", client_ref="C901")])) is None)

# one agreement for a grant letter
check("one agreement on the job", "1234567" in ask("grant_award_letter", "scheme_agreement_no", src(grants=[g(), g()]))["answer"])
check("two agreements: says nothing", ask("grant_award_letter", "scheme_agreement_no", src(grants=[g(), g("7654321")])) is None)
check("agreement on another job: says nothing", ask("grant_award_letter", "scheme_agreement_no", src(grants=[g(job="C900-2")])) is None)

# CSF support letter
for ty, qid in (("sfi_advice_letter", "csf_visit"), ("cs_advice_letter", "csf_letter")):
    a = ask(ty, qid, src([f("CSF support letter.pdf")]))
    check(f"{ty}: CSF support letter on file", a["sure"] and "CSF support letter.pdf" in a["quote"])
    check(f"{ty}: a request form or an old letter is not proof, and never 'none'",
          ask(ty, qid, src([f("CSF support request form.docx"), f("CSF support letter.pdf", "2020-01-01")])) is None)

# CSF history
a = ask("csf_support_request", "earlier_csf", src([f("CSF form 2025.docx")], [m("CSF visit")],
        [{"job_ref": "C900-1", "client_ref": "C900", "subject": "Catchment Sensitive Farming form"}]))
check("CSF history lists files, emails and unsent drafts", a["sure"] and all(x in a["answer"] for x in
      ("CSF form 2025.docx", "10 December 2026: CSF visit", "unsent drafts: Catchment")))
a = ask("csf_support_request", "earlier_csf", src())
check("no CSF history: none found, unsure", a["answer"] == "None found on file" and not a["sure"])
check("CSF history: nothing read, say nothing", ask("csf_support_request", "earlier_csf", src(None, None)) is None)

# job ref
for ty, qid in (("accountants_letter", "job_ref"), ("fetf_claim_pack", "job_ref"), ("grant_award_letter", "job_ref"), ("form_of_appointment", "footer_ref")):
    s = src(); s["job"] = {}
    check(f"{ty}: job ref from the master, else nothing", ask(ty, qid, src())["answer"] == "C900-1" and ask(ty, qid, s) is None)

# judgement and unmapped questions are never answered
good = src([f("Terms signed.pdf")])
check("judgement never answered", ask("terms_of_business", "earlier_terms", good, judgement=True) is None)
check("'Surveyor to decide' never answered", RA.answer({"type": "terms_of_business", "job_ref": "C900-1", "questions": [
    {"id": "earlier_terms", "q": "Surveyor to decide: terms"}]}, good, TODAY) == [])
check("unmapped question never answered", ask("terms_of_business", "signer", good) is None)
check("sources for another job: nothing", RA.answer({"type": "terms_of_business", "job_ref": "C901-1", "questions": [
    {"id": "earlier_terms", "q": "x"}]}, good, TODAY) == [])

# the table against the real templates
templates = {t["type"]: {q["id"]: q for q in t["questions"]} for t in
             (json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "config" / "report_packs").glob("*.json"))}
missing = [k for k in RA.RULES if k[1] not in templates.get(k[0], {})]
check("every mapped question id exists in its template " + str(missing or ""), not missing)
check("no judgement question is mapped", not [k for k in RA.RULES if k not in missing and (
    templates[k[0]][k[1]].get("judgement") or RA.NEVER.match(templates[k[0]][k[1]]["q"]))])

# fill
def filled(q, sure):
    p = {"questions": [dict({"id": "a", "q": "x"}, **q)]}
    RA.fill(p, [{"id": "a", "answer": "new", "source": "S", "quote": "Q", "sure": sure}])
    return p["questions"][0].get("answer")
check("fill: blank gets it; unsure is [check]", filled({}, True) == "new" and filled({}, False) == "[check] new")
check("fill: master and firm answers stay", filled({"answer": "m", "source": "the master spreadsheet (Jobs tab)"}, True) == "m"
      and filled({"answer": "f", "source": "Firm standard: x"}, True) == "f")
check("fill: sure replaces job card and research, unsure does not", filled({"answer": "c", "source": "the job card"}, True) == "new"
      and filled({"answer": "r", "source": "Email E1"}, False) == "r")

# load_sources
with tempfile.TemporaryDirectory() as d:
    empty = RA.load_sources("C900-1", "C900", d, JOB, CLIENT)
    check("missing files are None and nothing is claimed", all(empty[k] is None for k in ("messages", "drafts", "files", "invoices", "grants"))
          and RA.answer({"type": "terms_of_business", "job_ref": "C900-1", "questions": [{"id": "earlier_terms", "q": "x"},
              {"id": "fee_letter", "q": "x"}]}, empty, TODAY) == [])
    with open(Path(d) / "files_index.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["ref", "job_ref", "name", "modified"]); w.writeheader()
        w.writerow(f("Signed ToB.pdf")); w.writerow({"ref": "C901", "job_ref": "C901-1", "name": "Signed terms.pdf"})
        w.writerow({"ref": "C9001", "job_ref": "", "name": "Signed terms other.pdf"})
    got = RA.load_sources("C900-1", "C900", d, JOB, CLIENT)
    check("load_sources keeps only this client's rows", [r["name"] for r in got["files"]] == ["Signed ToB.pdf"] and got["messages"] is None)

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

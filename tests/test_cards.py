"""Job card checks. Run from the emailsync folder: python tests/test_cards.py"""
import sys, json, datetime as dt
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cards"))
import digest, validate, to_register
from openpyxl import Workbook
ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

# 1. digest drops noise: shop receipts and round-up lines about other jobs
src = digest.Sources(Workbook())
check("noise regex catches receipts", digest.NOISE.search("update@orders.footasylum.com") and digest.NOISE.search("no-reply@accounts.google.com"))
check("noise regex keeps a council officer", not digest.NOISE.search("planning@ribblevalley.gov.uk"))
check("quoted reply cut from body", "Original" not in digest.body_text("Thanks, see attached plan for the site visit.\n\n-----Original Message-----\nFrom: x", 500))

# 2. validator
dg = {"today": "2026-11-30", "events": [{"id": "E1", "date": "2026-11-27", "src": "LUKE", "text": "Ribble Valley asked for BNG; fee £1,000; ref 3/2026/0999"}],
      "people": [{"name": "Pat Officer"}]}
card = {"job_title": "Planning application for a farm shed", "summary": "Alan farms near Clitheroe. We are getting planning permission for his new shed.",
        "status_now": "The council wants a wildlife report.",
        "steps": [{"step": "Application sent", "status": "done", "date": "1 Nov 2026"}, {"step": "Wildlife report", "status": "now", "date": ""}],
        "waiting_for": {"party": "COUNCIL", "who": "Ribble Valley Council", "what": "The council is checking the application.", "since": ""},
        "done_so_far": [{"date": "27 Nov 2026", "text": "Luke answered the council about wildlife.", "cites": ["E1"]},
                        {"date": "1 Nov 2026", "text": "Made up item", "cites": ["E9"]}],
        "next_steps": [{"who": "Luke", "action": "Send the wildlife report.", "by": "8 Dec 2026", "by_sort": "2026-12-08", "cites": ["E1"]}],
        "watch_out": ["Fee £1,000 and £9,999 owed."],
        "references": [{"what": "Application", "ref": "3/2026/0999"}, {"what": "Old application", "ref": "22/01042/FUL"}],
        "history": [{"date": "27 Nov 2026", "sort": "2026-11-27", "src": "LUKE", "text": "Council asked for wildlife information", "cites": ["E1"]},
                    {"date": "1 Nov 2026", "sort": "2026-11-01", "src": "LUKE", "text": "Made up row", "cites": ["E9"]}],
        "people": [{"name": "Pat Officer"}, {"name": "John Invented"}], "terms": []}
c, probs = validate.check(json.loads(json.dumps(card)), dg)
check("history row citing missing evidence is dropped", len(c["history"]) == 1 and any("E9" in p for p in probs))
check("'done so far' item citing missing evidence is dropped", len(c["done_so_far"]) == 1)
check("invented amount flagged", any("9,999" in p for p in probs) and not any("1,000" in p for p in probs))
check("invented reference flagged", any("22/01042/FUL" in p for p in probs) and not any("3/2026/0999" in p for p in probs))
check("invented person flagged", any("John Invented" in p for p in probs) and not any("Pat Officer" in p for p in probs))
check("plain card raises no readability problem", not any("abbreviation" in p or "sentence" in p for p in probs))
bad = dict(card, history=[{"date": "1 Jan 2026", "sort": "2026-01-01", "src": "LUKE", "text": "x", "cites": ["E1"]}])
_, probs2 = validate.check(bad, dg)
check("history date far from its evidence flagged", any("does not match" in p for p in probs2))
good = dict(card, history=[{"date": "8 Dec 2026", "sort": "2026-12-08", "src": "LUKE", "text": "promised", "cites": ["E1"]}], people=[], watch_out=[])
_, probs3 = validate.check(good, dg)
check("future promised date allowed", not any("does not match" in p for p in probs3))
jargon = dict(card, status_now="The RPA wants the SSAFO letter from CLIENT then US.", terms=[{"term": "SSAFO", "meaning": "rules for manure stores"}])
_, probs4 = validate.check(json.loads(json.dumps(jargon)), dg)
check("unexplained abbreviations flagged for a newcomer", any("RPA" in p and "CLIENT" in p and "US" in p and "SSAFO" not in p for p in probs4 if "abbreviation" in p))
spelled = dict(card, status_now="The Rural Payments Agency (RPA) wants photos. The RPA has not replied.")
_, probs5 = validate.check(json.loads(json.dumps(spelled)), dg)
check("abbreviation spelled out on the card is fine", not any("abbreviation" in p for p in probs5))
lettered = dict(card, status_now="Bob must send the SSAFO letter.", terms=[{"term": "SSAFO letter", "meaning": "a manure store approval"}])
check("'SSAFO letter' in the terms explains SSAFO", not any("abbreviation" in p for p in validate.check(json.loads(json.dumps(lettered)), dg)[1]))
check("readability notes are marked as wording (logged, not shown to staff)", all(p.startswith("wording:") for p in probs4 if "abbreviation" in p))
gl = to_register.glossary_lookup([], [{"term": "Rural Payments Agency (RPA)", "meaning": "pays farm grants"}, {"term": "RPA", "meaning": "same"},
                                     {"term": "CS", "meaning": "Countryside Stewardship"}], ["The RPA wants photos."])
check("terms: duplicate RPA and unused CS left out", gl == "Rural Payments Agency (RPA): pays farm grants")
check("empty 'what happens next' flagged", any("happens next" in p for p in validate.check(dict(json.loads(json.dumps(card)), next_steps=[]), dg)[1]))

# 3. register: day counts are formulas (stay right every day without a rewrite); human columns survive
wb = Workbook(); wb.active.title = "Jobs"; wb["Jobs"].append(["Job ref"]); wb["Jobs"].append(["C1-1"])
dgx = {"ref": "C1-1", "hash": "h", "facts": {"client": "A", "job_name": "B", "service": "S", "fee": 500, "deadline": "2026-05-19", "last_file": "2026-05-12",
       "last_email_in": "", "last_email_out": ""}, "people": [], "events": []}
cells = to_register.ai_cells(dgx, dict(card, history=[]), [], [], dt.date(2026, 11, 30))
to_register.write(wb, {"C1-1": {"dg": dgx, "cells": cells}}, {"C1-1": {"Human note": "Client on holiday until 5 Jan"}}, [], dt.date(2026, 11, 30))
ws = wb["Job cards"]; h = [c.value for c in ws[1]]
row = {h[i]: ws.cell(row=2, column=i + 1).value for i in range(len(h))}
check("days late is a TODAY() formula", str(row["Days late"]).startswith("=IF(") and "TODAY()" in str(row["Days late"]))
check("human note carried", row["Human note"] == "Client on holiday until 5 Jan")
check("waiting on prefixed with party", str(row["Waiting on"]).startswith("COUNCIL"))
check("newcomer sections land on the register", row["What we've done so far"].startswith("27 Nov 2026 – Luke") and row["Next action"].startswith("1. Luke:")
      and row["Steps"].startswith("Done: Application sent") and row["In plain English"].startswith("Alan farms"))
fb = to_register.fallback_cells(dict(dgx, facts=dict(dgx["facts"], register_waiting_on="client", register_next_action="Chase", stage_auto="x", internal_deadline="")),
                                dt.date(2026, 12, 3), "Basic card only")
check("basic card: no PDF link and no raw event list", fb["Card PDF"] is None and fb["Card timeline"] == "" and fb["Where it's at"] == to_register.NOT_YET)
import render, tempfile, os
pdf = os.path.join(tempfile.mkdtemp(), "c.pdf"); render.card_pdf(dict(row, **{"Job ref": "C1-1"}), {}, pdf)
check("card PDF renders in the new layout", os.path.getsize(pdf) > 2000)

# 4. bigger changes go to the AI first
import run_cards
T = dt.date(2026, 12, 3)
none_h = {"override_waiting_on": "", "override_next_action": "", "human_note": ""}
busy = {"events": [{"id": "E1", "date": "2026-12-02"}, {"id": "X1", "date": "2026-12-02"}, {"id": "E2", "date": "2026-10-01"}], "human": none_h}
photos = {"events": [{"id": "F1", "date": "2026-12-02"}], "human": none_h}
prev = {"Evidence hash": "abc", "Card updated": "2026-11-30"}
check("new email + deadline outrank a photo upload", run_cards.change_size(busy, prev, T) == 7 and run_cards.change_size(photos, prev, T) == 1)
check("never-AI job counts its last 30 days", run_cards.change_size(busy, {}, T) == 7)
check("staff note puts a job near the front", run_cards.change_size(dict(photos, human=dict(none_h, human_note="ring client")), prev, T) == 21)
check("only a current-format card counts as written (older AI cards and basic cards come out of the folders)",
      run_cards.current_format({"Evidence hash": f"v{digest.CARD_FORMAT}-abc"}) and not run_cards.current_format({"Evidence hash": "0123456789abcdef"})
      and not run_cards.current_format({"Evidence hash": ""}) and not run_cards.current_format(None))
# 5. Context File, validator and fallback cards use the shared next-step resolver (fictional data)
from shared.next_step import resolve
SVC = "Planning - Test service"
CH = {(SVC, "chase signed terms"): (1, "Draw the site plan"), (SVC, "draw the site plan"): (2, "")}
TD = dt.date(2026, 12, 18)
jb = {"Job ref": "C900-1", "Service (standard)": SVC, "Next action": "Draw the site plan",
      "Next action (specific)": "1. Ann: Phone the council about access. (by 20 Dec 2026)",
      "Last deep check": "2026-12-01", "Last evidence update": "2026-12-15", "Confidence": "high"}
crow = {"Job ref": "C900-1", "Next steps (Context File)": "Phone the council about access ¦ The council asked ¦ 20 Dec 2026 ¦ Ring the planning officer · Note the call ¦ Done when the call is noted"}
stale = render._next_step(crow, jb, CH, TD)
check("PDF step matches the board when the card is stale", stale[0] == resolve(jb, crow, CH, TD)["text"] == "Draw the site plan"
      and stale[1] == "From the job's standard steps." and stale[3] == [])
fresh_job = dict(jb, **{"Last deep check": "2026-12-16"})
fresh = render._next_step(crow, fresh_job, CH, TD)
check("a fresh card keeps its rich detail in the PDF", fresh[0] == "Phone the council about access" and fresh[3] == ["Ring the planning officer", "Note the call"]
      and fresh[4].startswith("Done when"))
check("a staff override shows its source note", render._next_step(dict(crow, **{"Override: next action": "Call the client"}), jb, CH, TD)[1] == "Set by staff on the master spreadsheet.")
check("no Jobs row: the card row alone is used", render._next_step(crow, None, CH, TD)[0] == "Phone the council about access")

# validator: no draft step, no step led by a staff name from config/staff.csv
import copy
tmp = tempfile.mkdtemp()
with open(os.path.join(tmp, "staff.csv"), "w", encoding="utf-8") as f: f.write("name,role\nAlex,surveying\nSam,admin\n")
fic = validate.staff_names(tmp)
check("staff names read from a staff file", fic == {"alex", "sam"})
def with_action(a): return dict(copy.deepcopy(card), next_steps=[{"who": "surveyor", "action": a, "by": "", "cites": ["E1"]}])
def wording(a): return [p for p in validate.check(with_action(a), dg, None, fic)[1] if p.startswith(validate.REFUSED)]
check("validate rejects a draft step", any("draft" in p for p in wording("Check the draft in Drafts")) and any("draft" in p for p in wording("Send the draft")))
check("validate rejects a step led by a person's name", any("staff" in p for p in wording("Alex to phone the council")) and any("staff" in p for p in wording("Ask Alex to phone the council")))
check("a name inside another word is not a staff name", not wording("Send the council the same plan"))
check("validate accepts a clean step", not wording("Send the council an email about the wildlife report because they asked for it"))
check("validate accepts a draft document step", not wording("Draft the wildlife report"))

# a refused card: next step blanked, problem kept in Checks, hash blanked so the next run asks again
bad_c, bad_p = validate.check(with_action("Check the draft in Drafts"), dg, None, fic)
rc_ = to_register.ai_cells(dgx, bad_c, bad_p, [], dt.date(2026, 12, 18))
check("refused card: next step blanked, Checks keeps the problem, hash blanked",
      rc_["Next action"] == "" and rc_["Next steps (Context File)"] == "" and "next step refused" in rc_["Checks"] and rc_["Evidence hash"] == digest.REFUSED_HASH
      and rc_["Job in short"] == bad_c.get("job_title") and rc_["Action owner"] == "")
ok_c, ok_p = validate.check(with_action("Send the council an email about the wildlife report because they asked"), dg, None, fic)
check("a clean card keeps its hash and step", to_register.ai_cells(dgx, ok_c, ok_p, [], dt.date(2026, 12, 18))["Evidence hash"] == "h")
import run_cards
dg_real = "v%d-kabc" % digest.CARD_FORMAT
rrow = dict(rc_, **{"Job ref": "C1-1", "Card PDF": "x"})
import tempfile as _tf
check("a refused card is current format, so its PDF renders and publishes", run_cards.current_format(rrow) and not run_cards.old_hash(rrow))
_pd = os.path.join(_tf.mkdtemp(), "r.pdf"); render.card_pdf(rrow, {}, _pd, dict(jb, **{"Next action (specific)": ""}), CH)
check("the refused card's PDF is made, next step from the chain", os.path.getsize(_pd) > 2000
      and render._next_step(rrow, dict(jb, **{"Next action (specific)": ""}), CH, TD)[0] == "Draw the site plan")
check("a refused card is a candidate next run (its hash never equals a real digest hash)", rc_["Evidence hash"] != dgx["hash"] and rc_["Evidence hash"] != dg_real)

# 4. the digest keeps matched mail: medium links stay, CC counts, noise still goes
def _m(mid, frm, to="staff@banks.example.com", cc="", rule="3 client address", conf="medium"):
    return dict(message_id=mid, job_ref="C900-1", frm=frm, to=to, cc=cc, link_rule=rule, link_confidence=conf, is_draft="False", mailbox="x")
srcx = digest.Sources(Workbook())
srcx.msgs = {"C900-1": [_m("a", "someone@example.com"), _m("b", "noreply@example.com"), _m("c", "other@example.com", cc="client@example.com", rule="5 property name", conf="high"),
                        _m("d", "other@example.com", rule="6 signals", conf="high"), _m("e", "someone@example.com", conf="low")]}
srcx.client_calls = {}
kept = {m["message_id"] for m in srcx.job_emails("C900-1")}
check("test_digest_keeps_medium_freemail_client", "a" in kept)
check("test_digest_drops_noise", "b" not in kept)
check("a high weak link with no party address is kept", "d" in kept)
check("low links are still dropped", "e" not in kept)
srcx.msgs = {"C900-1": [_m("q", "someone@example.com", rule="3 client address (quiet job)", conf="low"), _m("r", "someone@example.com", rule="3 client address", conf="low")]}
kq = {m["message_id"]: m for m in srcx.job_emails("C900-1")}
check("a low (quiet job) email is kept on the job's digest, marked weak; a plain low link is not", "q" in kq and kq["q"].get("weak_link") and "r" not in kq)
srcx.msgs = {"C900-1": [{k: v for k, v in _m("f", "other@example.com", rule="6 signals", conf="low").items() if k != "cc"}]}
check("an index row with no cc column does not crash", srcx.job_emails("C900-1") == [])

fb2 = to_register.fallback_cells(dict(dgx, facts=dict(dgx["facts"], register_waiting_on="client", register_next_action="Chase", stage_auto="x", internal_deadline="")),
                                 dt.date(2026, 12, 3), "Basic card only")
check("fallback cells carry Confidence 'fallback'", fb2["Confidence"] == "fallback")

# 10. the digest reads document text and client-level Monday updates; Monday text is clipped once
import collections
def doc_src(status="Active"):
    s = digest.Sources(Workbook())
    for a in ("files", "msgs", "drafts", "notes", "deadlines", "refs", "contacts", "background", "invoices", "mupdates", "mextra", "mtasks",
              "attachments", "docfacts", "docgrant", "mclient"):
        setattr(s, a, collections.defaultdict(list))
    s.client_emails = collections.defaultdict(set)
    s.tracker, s.minstr, s.dupes, s.cards, s.progress, s.clients = [], {}, {}, {}, {}, {}
    s._bodies, s._att_text, s._att_tried = {}, {}, set()
    s.jobs = collections.defaultdict(list, {"C900-1": [{"Job ref": "C900-1", "Instruction name": "Top Barn", "Job status": status}]})
    return s
T = dt.date(2026, 12, 8)
sd = doc_src()
for i in range(7):
    sd.docfacts["C900-1"].append(dict(client_ref="C900", job_ref="C900-1", kind="fee", value=f"{i}00", evidence="Fee agreed " + "x" * 900,
                                      file=f"C900/C900-1/doc{i}.docx", modified=f"2026-12-0{i + 1}"))
sd.docgrant["C900-1"].append(dict(client_ref="C900", job_ref="C900-1", file="C900/C900-1/agreement.pdf", modified="2026-12-07", agreement_no="AG900", sbi="", start=""))
ev = digest.build(sd, "C900-1", T)["events"]
docs = [e for e in ev if e["id"].startswith("DOC")]
check("digest includes up to 5 DOC events, newest first", len(docs) == 5 and docs[-1]["date"] == "2026-12-07" and "AG900" in docs[-1]["text"])
check("DOC text is clipped to 800 characters", all(len(e["text"].split(": ", 1)[1]) <= 800 for e in docs))
check("no facts.csv rows: no DOC events, no crash", not [e for e in digest.build(doc_src(), "C900-1", T)["events"] if e["id"].startswith("DOC")])
sd2 = doc_src()
for i in range(60): sd2.mupdates["C900-1"].append(dict(date=f"2026-12-{i % 7 + 1:02d}", author="A", text=f"update {i}"))
for i in range(3): sd2.docfacts["C900-1"].append(dict(kind="fee", value="1", evidence="", file=f"d{i}", modified="2026-12-07"))
# DOC events share the 45 cap: 3 DOC rows dated before 50 newer updates are pushed out of the recent 45
sd2 = doc_src()
for i in range(50): sd2.mupdates["C900-1"].append(dict(date="2026-12-07", author="A", text=f"update {i}"))
for i in range(3): sd2.docfacts["C900-1"].append(dict(kind="fee", value="1", evidence="", file=f"d{i}", modified="2026-12-01"))
n2 = digest.build(sd2, "C900-1", T)
check("DOC events count toward the 45 cap: older DOC pushed out", sum(1 for e in n2["events"] if e["id"].startswith("M")) >= 45
      and n2["older_not_shown"].get("DOC", 0) + sum(1 for e in n2["events"] if e["id"].startswith("DOC")) == 3
      and sum(1 for e in n2["events"] if e["id"].startswith("M")) + n2["older_not_shown"].get("M", 0) == 50)
sd3 = doc_src()
for i in range(50): sd3.mupdates["C900-1"].append(dict(date="2026-12-07", author="A", text=f"update {i}"))
sd3.docfacts["C900-1"].append(dict(kind="fee", value="1", evidence="", file="d", modified=""))
check("undated DOC row is trimmed like the oldest", not [e for e in digest.build(sd3, "C900-1", T)["events"] if e["id"].startswith("DOC")])
se = doc_src(); se.docfacts["C900-1"].append(dict(kind="fee", value="1", evidence="e", file="email: Re plans", modified="2026-12-05"))
se.docgrant["C900-1"].append(dict(file="attachment: a.pdf", modified="2026-12-05", agreement_no="AG1"))
check("facts/grant rows from emails and attachments make no DOC event", not [e for e in digest.build(se, "C900-1", T)["events"] if e["id"].startswith("DOC")])

sc = doc_src()
for i in range(8): sc.mclient["C900"].append(dict(job_ref="", client_ref="C900", date=f"2026-12-0{i + 1}", author="Pat", text=f"client note {i}"))
cl = [e for e in digest.build(sc, "C900-1", T)["events"] if "client-level" in e["text"]]
check("client-level Monday update on an Active job: newest 6, marked", len(cl) == 6 and "client note 7" in cl[-1]["text"] and cl[-1]["id"].startswith("M"))
sc2 = doc_src("Dormant"); sc2.mclient["C900"].append(dict(job_ref="", client_ref="C900", date="2026-12-01", author="Pat", text="x"))
check("client-level update not added to a job that is not Active", not [e for e in digest.build(sc2, "C900-1", T)["events"] if "client-level" in e["text"]])

sm = doc_src(); sm.mupdates["C900-1"].append(dict(date="2026-12-05", author="Pat", text="w " * 1000))
mt = next(e for e in digest.build(sm, "C900-1", T)["events"] if e["id"].startswith("M"))["text"]
check("Monday text clipped once, at 1,500 (not 500)", 1000 < len(mt.split(": ", 1)[1]) <= 1500)
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

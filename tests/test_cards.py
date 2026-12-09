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
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

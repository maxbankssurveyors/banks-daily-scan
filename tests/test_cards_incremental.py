"""Job cards only rewrite what changed: evidence-only hash, no daily draft age, attachment text as evidence, the old-hash
switch, AI cache pruning, PDF uploads only when the card text changed, glossary terms count as explained.
No network, made-up data. Run from the emailsync folder: python tests/test_cards_incremental.py"""
import sys, json, copy, tempfile, collections, datetime as dt
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cards"))
import digest, validate, run_cards
from openpyxl import Workbook
ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

T1, T2 = dt.date(2026, 12, 8), dt.date(2026, 12, 9)
REF = "C901-2"

def fake_src():
    """A Sources with nothing from output/: only the made-up rows below."""
    s = digest.Sources(Workbook())
    for a in ("files", "msgs", "drafts", "notes", "deadlines", "refs", "contacts", "background", "invoices", "mupdates",
              "mextra", "mtasks", "attachments"):
        setattr(s, a, collections.defaultdict(list))
    s.client_emails = collections.defaultdict(set)
    s.tracker, s.minstr, s.dupes, s.cards, s.progress, s.clients = [], {}, {}, {}, {}, {}
    s._bodies, s._att_text, s._att_tried = {}, {}, set()
    s.jobs = collections.defaultdict(list, {REF: [{"Job ref": REF, "Instruction name": "Top Barn", "Service (standard)": "Planning",
             "Stage (monday)": "Working on it", "Fee / value £": 1200, "Deadline": dt.datetime(2026, 12, 20), "Job status": "Active",
             "Invoiced £ (inc VAT)": 600, "Internal deadline": "overdue by 3 day(s)", "Next action": "Chase", "Stage (auto)": "Plans"}]})
    s.contacts[REF] = [{"name": "Ann Example", "email": "ann@example.com", "role": "client", "last_seen": "2026-12-01"}]
    s.drafts[REF] = [{"modified": "2026-12-01", "age_days": "7", "mailbox": "luke@x", "to": "ann@example.com", "subject": "Plans", "preview": "Dear Ann"}]
    s.mupdates[REF] = [{"date": "2026-11-20", "author": "Luke", "text": "Plans sent to the client 4 weeks ago."}]
    return s

# ---- 1. the hash is the evidence only ----
s = fake_src(); h0 = digest.build(s, REF, T1)["hash"]
check("hash has the evidence-only prefix", h0.startswith(digest.HASH_PREFIX) and run_cards.current_format({"Evidence hash": h0}))
check("same evidence, next day: same hash", digest.build(fake_src(), REF, T2)["hash"] == h0)
s = fake_src(); j = s.jobs[REF][0]
j.update({"Invoiced £ (inc VAT)": 1440, "Internal deadline": "overdue by 4 day(s)", "Next action": "Ring Ann", "Stage (auto)": "Sent",
          "Last invoice": "INV-0042", "Job status": "Waiting"})
s.jobs["C901-1"] = [{"Job ref": "C901-1", "Instruction name": "Another job"}]
check("register figures (invoiced, day counts, next action, related jobs) do not change the hash", digest.build(s, REF, T1)["hash"] == h0)
s = fake_src(); s.contacts[REF][0]["last_seen"] = "2026-12-07"
check("a person's last_seen does not change the hash", digest.build(s, REF, T1)["hash"] == h0)
s = fake_src(); s.mupdates[REF][0]["text"] = "Plans sent to the client 5 weeks ago."
check("a day or week count inside evidence text does not change the hash", digest.build(s, REF, T1)["hash"] == h0)
for k, v in (("Service (standard)", "Grants"), ("Stage (monday)", "Done"), ("Deadline", dt.datetime(2027, 1, 5)), ("Fee / value £", 1500)):
    s = fake_src(); s.jobs[REF][0][k] = v
    check(f"the story's fact '{k}' changes the hash", digest.build(s, REF, T1)["hash"] != h0)
s = fake_src(); s.mupdates[REF].append({"date": "2026-12-07", "author": "Jessica", "text": "Client rang."})
check("a new event changes the hash", digest.build(s, REF, T1)["hash"] != h0)
s = fake_src(); s.cards[REF] = {"Human note": "ring first"}
check("a staff note changes the hash", digest.build(s, REF, T1)["hash"] != h0)
check("day-count regex", digest.DAYCOUNT.sub("", "342 days late, 3 day(s), 2 weeks, 1 day") == " late, , , ")

# ---- 2. the unsent draft's age is not in its text ----
dg = digest.build(fake_src(), REF, T1)
d = next(e for e in dg["events"] if e["id"].startswith("D"))
check("unsent draft: no 'days old' in the text, still dated", "days old" not in d["text"] and "UNSENT DRAFT" in d["text"] and d["date"] == "2026-12-01")
s = fake_src(); s.drafts[REF][0]["age_days"] = "8"
check("draft a day older: same hash", digest.build(s, REF, T2)["hash"] == h0)

# ---- 3. attachment text from read_cache.jsonl ----
tmp = Path(tempfile.mkdtemp())
atts = [{"key": f"att:m{i}/doc{i}.pdf", "job_ref": REF, "client_ref": "C901", "email_subject": f"Re: plans {i}",
         "date": f"2026-11-{10 + i:02d}", "name": f"doc{i}.pdf", "readable": "yes"} for i in range(7)]
atts.append(dict(atts[6], key="att:old/doc6.pdf", date="2026-10-01"))   # the same file on an older email
lines = [json.dumps([a["key"], f"Text   of\n\n doc {a['key']} " + "word " * 600]) for a in atts]
lines += [json.dumps(["some/file.docx@2026", "not an attachment"]), json.dumps(["att:other/x.pdf", "another job"])]
(tmp / "read_cache.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
real_out = digest.OUT; digest.OUT = tmp
try:
    s = fake_src(); s.attachments[REF] = list(atts)
    s.preload([REF])
    check("read_cache streamed once, only the wanted keys kept", set(s._att_text) == {f"att:m{i}/doc{i}.pdf" for i in range(2, 7)})
    dg = digest.build(s, REF, T1)
    a_ev = [e for e in dg["events"] if e["id"].startswith("A")]
    check("at most 5 attachment events, newest first, one per file name", len(a_ev) == 5 and {e["date"] for e in a_ev} == {f"2026-11-{x}" for x in (12, 13, 14, 15, 16)})
    check("attachment excerpt clipped (~1500 chars) and whitespace collapsed",
          all(len(e["text"]) < 1700 and "\n" not in e["text"] and "Text of doc" in e["text"] and "doc" in e["text"] for e in a_ev))
    h_att = dg["hash"]
    s2 = fake_src(); s2.attachments[REF] = list(atts)
    s2.preload([REF])
    check("same attachments next day: same hash", digest.build(s2, REF, T2)["hash"] == h_att and h_att != h0)
    new = {"key": "att:m9/new.pdf", "job_ref": REF, "date": "2026-12-05", "name": "new.pdf", "readable": "yes", "email_subject": "New"}
    with open(tmp / "read_cache.jsonl", "a", encoding="utf-8") as f: f.write(json.dumps([new["key"], "Decision notice"]) + "\n")
    s3 = fake_src(); s3.attachments[REF] = list(atts) + [new]; s3.preload([REF])
    check("a new attachment changes the hash", digest.build(s3, REF, T1)["hash"] != h_att)
    s4 = fake_src(); s4.attachments[REF] = list(atts) + [dict(new, key="att:m0/zzz.pdf", date="2026-01-01", name="zzz.pdf")]; s4.preload([REF])
    check("an old attachment (not in the newest 5) does not change the hash", digest.build(s4, REF, T1)["hash"] == h_att)
finally:
    digest.OUT = real_out

# ---- 4. the previous card's wording goes to the AI, and is not evidence ----
s = fake_src(); s.cards[REF] = {"Evidence hash": "v3-k0", "In plain English": "Ann farms beef.", "Where it's at": "Plans drawn.",
                                "What we've done so far": "1 Dec – Luke sent the plans.", "Waiting on": "CLIENT"}
pc = digest.build(s, REF, T1)["previous_card"]
check("previous card passes its text columns and the keep-wording rule", pc["In plain English"] == "Ann farms beef." and pc["Where it's at"] == "Plans drawn."
      and "word for word" in pc["keep_wording"])
s.cards[REF] = {"Evidence hash": "", "Where it's at": "Full card not written yet", "Waiting on": "CLIENT"}
check("a basic card does not pass its text", "Where it's at" not in digest.build(s, REF, T1)["previous_card"])

# ---- 6. AI cache: only today's hash kept for jobs processed today ----
cache = Path(tempfile.mkdtemp())
for n in ("C901-2-v2-old.json", "C901-2-v3-knew.json", "C901-20-v2-kx.json", "C77-1-v2-kold.json"): (cache / n).write_text("{}")
run_cards.prune_cache(cache, {"C901-2": {"hash": "v3-knew"}})
check("cache pruned by hash, not file date; other jobs kept", sorted(p.name for p in cache.iterdir()) == ["C77-1-v2-kold.json", "C901-2-v3-knew.json", "C901-20-v2-kx.json"])

# ---- one-off switch: an unchanged card with an old-style hash just takes the new hash ----
check("old-style hash recognised", run_cards.old_hash({"Evidence hash": "v3-0123456789abcdef"}) and not run_cards.old_hash({"Evidence hash": "v3-k0123"})
      and not run_cards.old_hash({"Evidence hash": "0123456789abcdef"}))

# ---- 5. PDFs: no upload when the card text is unchanged ----
class SP:
    def __init__(self): self.up = []
    def upload_small(self, path, data): self.up.append(path)
link = "https://x.sharepoint.com/sites/T/Shared Documents/Clients/F/00 Job card - C901-2.pdf"
row = {"Job ref": REF, "Evidence hash": "v3-k1", "Where it's at": "Plans drawn.", "Card updated": dt.datetime(2026, 12, 8), "Card PDF": link, "Checks": ""}
rows = {REF: row}
real = (run_cards.card_rows, run_cards.render.card_pdf, run_cards.WORK)
work = Path(tempfile.mkdtemp())
run_cards.card_rows = lambda x: (rows, {})
run_cards.step_inputs = lambda x: ({}, {})
run_cards.render.card_pdf = lambda r, c, p, job=None, chain=None: Path(p).write_bytes(b"%PDF " + json.dumps(r, default=str).encode())
run_cards.WORK = work
try:
    cfg = {"WRITE_CARDS_TO_SHAREPOINT": "yes"}; sp = SP(); m = work / "pdf_manifest.json"; quiet = lambda s: None
    run_cards.publish_pdfs("x", [REF], cfg, sp, quiet, manifest_path=m)
    check("first time: uploaded and recorded", len(sp.up) == 1 and REF in json.loads(m.read_text()))
    row.update({"Card updated": dt.datetime(2026, 12, 9), "Evidence hash": "v3-k2", "Checks": "x"})
    run_cards.publish_pdfs("x", [REF], cfg, sp, quiet, manifest_path=m)
    check("same card text next day: not uploaded again", len(sp.up) == 1)
    row["Where it's at"] = "Application sent."
    run_cards.publish_pdfs("x", [REF], cfg, sp, quiet, manifest_path=m)
    check("changed card text: uploaded", len(sp.up) == 2)
    class Bad(SP):
        def upload_small(self, path, data): raise OSError("down")
    row["Where it's at"] = "Decision received."
    run_cards.publish_pdfs("x", [REF], cfg, Bad(), quiet, manifest_path=m)
    run_cards.publish_pdfs("x", [REF], cfg, sp, quiet, manifest_path=m)
    check("a failed upload is retried next run", len(sp.up) == 3)
finally:
    run_cards.card_rows, run_cards.render.card_pdf, run_cards.WORK = real

# ---- 8. glossary terms count as explained ----
vdg = {"today": "2026-12-08", "events": [{"id": "E1", "date": "2026-12-01", "src": "LUKE", "text": "x"}], "people": []}
card = {"summary": "Ann farms.", "status_now": "The LPA has the CS claim and the RPA wants photos.",
        "waiting_for": {"party": "COUNCIL", "who": "the council", "what": "A decision."},
        "done_so_far": [{"text": "Sent.", "cites": ["E1"]}], "next_steps": [{"who": "Luke", "action": "Ring.", "cites": ["E1"]}], "terms": []}
gl = [{"term": "LPA", "meaning": "the council planning team", "also": "local planning authority"},
      {"term": "Countryside Stewardship", "meaning": "a grant scheme", "also": "CS;stewardship"}]
probs = [p for p in validate.check(copy.deepcopy(card), vdg, gl)[1] if "abbreviation" in p]
check("glossary term and its alternative name count as explained; others still flagged", probs and "RPA" in probs[0] and "LPA" not in probs[0] and "CS" not in probs[0])
check("without the glossary they are flagged as before", "LPA" in [p for p in validate.check(copy.deepcopy(card), vdg)[1] if "abbreviation" in p][0])
vdg2 = dict(vdg, previous_card={"Watch out": "£7,777 owed"})
check("the previous card's words are not evidence", any("7,777" in p for p in validate.check(dict(copy.deepcopy(card), watch_out=["£7,777 owed."]), vdg2)[1]))

# ---- cards_step end to end: the old-hash switch sends only cards with new evidence to the AI ----
def step(card_updated):
    wb = Workbook(); wb.active.title = "Jobs"; wb["Jobs"].append(["Job ref"]); wb["Jobs"].append([REF])
    ws = wb.create_sheet("Job cards"); ws.append(["Job ref", "Evidence hash", "Card updated", "Where it's at"])
    ws.append([REF, "v3-0123456789abcdef", card_updated, "Plans drawn."])
    p = Path(tempfile.mkdtemp()) / "new.xlsx"; wb.save(p)
    sent = []
    saved = (digest.Sources, run_cards.ai_step.run, run_cards.WORK)
    fs = fake_src(); digest.Sources = lambda wb, wl=None: fs
    run_cards.ai_step.run = lambda dgs, cfg, log: (sent.extend(d["ref"] for d in dgs), ({}, {"calls": 0}))[1]
    run_cards.WORK = p.parent
    try: res = run_cards.cards_step(p, None, {}, lambda s: None, today=T1)
    finally: digest.Sources, run_cards.ai_step.run, run_cards.WORK = saved
    from openpyxl import load_workbook
    w = load_workbook(p)["Job cards"]; h = [c.value for c in w[1]]
    return sent, res, {h[i]: w.cell(row=2, column=i + 1).value for i in range(len(h))}
sent, res, row = step(dt.datetime(2026, 12, 8))
check("old-style hash, no evidence since the card: no AI call, card kept, new hash stamped",
      sent == [] and res["changed"] == [] and row["Where it's at"] == "Plans drawn." and str(row["Evidence hash"]).startswith(digest.HASH_PREFIX))
sent, res, row = step(dt.datetime(2026, 11, 25))
check("old-style hash with evidence since the card: sent to the AI", sent == [REF])

# ---- CC people: a CC'd address shows as a person; a contact with no email never does ----
s = fake_src()
s.contacts[REF] += [{"name": "Cara Copied", "email": "cara@example.com", "role": "other", "last_seen": "2026-12-02"},
                    {"name": "No Email", "email": "", "role": "other", "last_seen": "2026-12-03"},
                    {"name": "Not Involved", "email": "zed@example.com", "role": "other", "last_seen": "2026-12-04"}]
s.msgs[REF] = [dict(message_id="cc1", job_ref=REF, frm="ann@example.com", to="staff@banks.example.com", cc="cara@example.com", direction="in", date="2026-12-02",
                    subject="Plans", link_rule="6 signals", link_confidence="high", is_draft="False", mailbox="x")]
names = {p["name"] for p in digest.build(s, REF, T1)["people"]}
check("a CC'd address shows up as a person on the card", "Cara Copied" in names)
check("a contact with no email is not shown, and an uninvolved other is not shown", "No Email" not in names and "Not Involved" not in names)

# ---- the daily limit takes the oldest cards first (three changed jobs, a limit of two) ----
def step_many(cards_by_ref, cfg):
    wb = Workbook(); wb.active.title = "Jobs"; wb["Jobs"].append(["Job ref"])
    ws = wb.create_sheet("Job cards"); ws.append(["Job ref", "Evidence hash", "Card updated", "Where it's at"])
    for r, upd in cards_by_ref.items():
        wb["Jobs"].append([r]); ws.append([r, digest.HASH_PREFIX + "stale", upd, "Plans drawn."])
    p = Path(tempfile.mkdtemp()) / "new.xlsx"; wb.save(p)
    sent = []
    saved = (digest.Sources, run_cards.ai_step.run, run_cards.WORK)
    fs = fake_src()
    for r in cards_by_ref:
        if r != REF: fs.jobs[r] = [dict(fs.jobs[REF][0], **{"Job ref": r})]
    digest.Sources = lambda wb, wl=None: fs
    run_cards.ai_step.run = lambda dgs, cfg, log: (sent.extend(d["ref"] for d in dgs), ({}, {"calls": 0}))[1]
    run_cards.WORK = p.parent
    try: run_cards.cards_step(p, None, cfg, lambda s: None, only_refs=list(cards_by_ref), today=T1)
    finally: digest.Sources, run_cards.ai_step.run, run_cards.WORK = saved
    return sent
sent = step_many({"C901-2": dt.datetime(2026, 12, 5), "C901-1": dt.datetime(2026, 11, 1), "C901-3": dt.datetime(2026, 12, 1)},
                 {"cards_ai_per_run": "2"})
check("deferred_oldest_first: the two oldest cards are done first", sent == ["C901-1", "C901-3"])
# ---- trim counts, for the Missed tab ----
check("a small job: nothing trimmed", digest.build(fake_src(), REF, T1)["trimmed"] == {"events_dropped": 0, "emails_cut": 0})
s = fake_src(); s.mupdates[REF] = [{"date": f"2026-12-{1 + i % 7:02d}", "author": "Sam", "text": f"Update number {i}."} for i in range(60)]
tr = digest.build(s, REF, T1)["trimmed"]
g = digest.build(s, REF, T1)
check("more than 45 recent events: the ones left out are counted", tr["events_dropped"] >= 1 and tr["events_dropped"] == 61 - len(g["events"]) and tr["emails_cut"] == 0)

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

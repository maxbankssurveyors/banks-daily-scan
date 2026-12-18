"""test_scan_incremental.py - the scan reads only what changed and does no needless work (no data, no network):
python tests/test_scan_incremental.py
- postcode and curated-note matching still work with the text upper-cased once
- one process() pass with a callback gives the same tables as the old two passes
- role_of gives the same roles with its patterns built once
- only client folders ("C12 - ...") count as changed client files; the pipeline's own files do not
- attachments over 15 MB or gone from the mailbox get a cache marker, unless Microsoft gave up
- OCR returns "" without the tools; the OCR catch-up picks unreadable PDFs once, up to its batch size
- an evidence pack that differs only in its "generated" date is not rewritten
- no chase date from an outbound email more than 60 days old
"""
import sys, io, copy, json, datetime as dt
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R))
import mail_layer as ML
import readers

def check(ok, name):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok: raise SystemExit(1)

TODAY = dt.date(2026, 12, 8)
OWN = "banks-surveyors.co.uk"
def msg(mid, frm, to, subject, body, sent, conv=None, **kw):
    m = dict(id=mid, conversation_id=conv or mid, mailbox="luke@" + OWN, folder="Inbox", sent=sent, received=sent, frm=frm, frm_name="",
             to=to, cc=[], subject=subject, body=body, is_draft=False, is_read=True, has_attachments=False, attachments=[], importance="normal",
             categories=[], flag="")
    m.update(kw); return m

jobs = {
    "C1-1": dict(client="C1", service="Planning", stage="", status="Active", files=[dict(path="C1 - A/C1-1/x.pdf", name="Decision 07/2026/00794/FUL.pdf", modified="2026-11-01")],
                 words=set(), known_refs=[]),
    "C2-1": dict(client="C2", service="Planning", stage="", status="Active", files=[], words=set(), known_refs=[]),
    "C3-1": dict(client="C3", service="Planning", stage="", status="Active", files=[], words=set(), known_refs=[]),
}
clients = {"C1": dict(emails={"ann@farm.co.uk"}, postcode="PR3 1AB"), "C2": dict(emails=set(), postcode="LA2 9XY"), "C3": dict(emails={"old@client.com"}, postcode="")}
config = dict(own_domain=OWN, aliases=[], keywords=[("planning", "validated")], roles=[("*.gov.uk", "council"), ("*solicitors*", "solicitor"), ("farm.co.uk", "client co")],
              cadence={"default": 14, "council": 21}, deep_check_per_run=15, rules={})
messages = {
    "m1": msg("m1", "ann@farm.co.uk", ["luke@" + OWN], "Your application", "Validated today.", "2026-12-01T09:00:00Z"),
    "m2": msg("m2", "bob@gmail.com", ["luke@" + OWN], "Field at la2 9xy", "Please call about the land at LA2 9XY.", "2026-12-02T09:00:00Z"),
    "m3": msg("m3", "luke@" + OWN, ["luke@" + OWN], "Week ahead", "Chase council on 07/2026/00794/FUL this week\nnothing here", "2026-12-03T09:00:00Z"),
    "m4": msg("m4", "luke@" + OWN, ["old@client.com"], "C3-1 report", "Report attached.", "2024-05-01T09:00:00Z"),
    "m5": msg("m5", "luke@" + OWN, ["planning@fylde.gov.uk"], "C1-1 extension", "Can we extend?", "2026-12-05T09:00:00Z"),
}

# 1 upper-casing once: postcode link and curated note by reference still work
res = ML.process(copy.deepcopy(messages), jobs, clients, config, TODAY)
check(res["links"]["m2"][0] == "C2-1" and res["links"]["m2"][2].startswith("4 postcode"), "a postcode in the text still links the email to its client's only job")
check(any(c["job_ref"] == "C1-1" and "07/2026/00794/FUL" in c["line"] for c in res["curated"]), "a week-ahead line quoting a known reference is still a curated note")

# 2 one pass with a callback == old two passes
seen = {}
def cb(r0):
    seen.update(r0); return {"C1-1": {"new email in"}}
one = ML.process(copy.deepcopy(messages), jobs, clients, config, TODAY, prev_queue=[], run_changes=cb)
first = ML.process(copy.deepcopy(messages), jobs, clients, config, TODAY)
two = ML.process(copy.deepcopy(messages), jobs, clients, config, TODAY, prev_queue=[], run_changes={"C1-1": {"new email in"}})
check(seen["links"] == first["links"] and seen["fields"] == first["fields"], "the callback sees the same links and flags the first pass gave")
check(json.dumps(one, default=str, sort_keys=True) == json.dumps(two, default=str, sort_keys=True), "one pass gives the same tables, queue and packs as two")

# 3 role_of with cached patterns
def old_role(addr, roles, client_emails, own):
    import re
    a = (addr or "").lower(); dom = a.split("@")[-1]
    if dom == own: return "internal"
    if a in client_emails: return "client"
    for pat, role in roles:
        p = pat.lower().strip(); rx = "^" + re.escape(p).replace(r"\*", ".*") + "$"
        if re.match(rx, dom) or (p.startswith("*") and p.endswith("*") and p.strip("*") in dom): return role
    if dom in ML.FREEMAIL: return "client?"
    return "other"
roles = config["roles"] + [("*", "any"), ("Enwl.co.uk ", "electricity (ENWL)")]
addrs = ["a@fylde.gov.uk", "b@smithsolicitors.co.uk", "c@farm.co.uk", "d@gmail.com", "e@" + OWN, "ann@farm.co.uk", "f@enwl.co.uk", "", None, "g@x.org"]
check(all(ML.role_of(a, r, {"ann@farm.co.uk"}, OWN) == old_role(a, r, {"ann@farm.co.uk"}, OWN) for a in addrs for r in (config["roles"], roles, [])),
      "role_of gives the same role for every address as before")

# 4 only client folders count as changed client files
check(readers.is_client_path("C12 - Smith/C12-1 - Planning/plan.pdf") and readers.is_client_path("C7/letter.docx"), "files in client folders count")
check(not readers.is_client_path("Banks Client Records List/BANKS CLIENT MASTER SPREADSHEET/Evidence packs/C12-1.json"), "evidence packs are not client files")
check(not readers.is_client_path("Banks Client Records List/BANKS CLIENT MASTER SPREADSHEET/Banks Client Register - (MASTER SPREADSHEET).xlsx"), "the master register is not a client file")
check(not readers.is_client_path("Clients archive/x.pdf") and not readers.is_client_path("") and not readers.is_client_path("state.zip"), "other top-level files and folders are not client files")

# 5 markers for attachments never read
cache = {"att:m9/done.pdf": "text"}
mk = readers.attachment_markers("m9", ["big.pdf", "photo.jpg", "done.pdf", "read.docx", "Plan.PDF"], {"read.docx"}, cache)
check(mk == ["att:m9/big.pdf", "att:m9/Plan.PDF"], "an attachment over 15 MB or gone gets an att: marker in the usual key format")
check(readers.attachment_markers("m9", ["big.pdf"], set(), cache, listing_ok=False) == [], "no marker when Microsoft gave up: tried again next run")
check(readers.attachment_markers("m404", ["a.pdf", "b.xlsx"], set(), {}) == ["att:m404/a.pdf", "att:m404/b.xlsx"], "a message that now 404s gets markers for all its readable attachments")

# 6 OCR: silent without tools, used when it finds more text, catch-up batch picked once
from pypdf import PdfWriter
w = PdfWriter(); w.add_blank_page(200, 200); buf = io.BytesIO(); w.write(buf); blank = buf.getvalue()
real_which = readers.shutil.which
readers.shutil.which = lambda name: None
check(readers.ocr_available() is False and readers.ocr_pdf(blank) == "", "OCR returns \"\" when pdftoppm / tesseract are missing")
check(readers.text_from_bytes("scan.pdf", blank) == "", "a scanned PDF without OCR tools still reads as \"\"")
check(readers.text_from_bytes("broken.pdf", b"not a pdf") == "", "a broken PDF still reads as \"\"")
readers.shutil.which = real_which
real_ocr = readers.ocr_pdf; calls = []
readers.ocr_pdf = lambda b, maxpages=8: calls.append(maxpages) or "Agreement Number: 1234567 for land at Grange Farm, Hutton"
check(readers.text_from_bytes("scan.pdf", blank, maxpages=3).startswith("Agreement Number") and calls == [3], "a PDF with no text is read with OCR, same page limit")
readers.ocr_pdf = real_ocr
links = {"a1": ("C1-1", "C1", "1 job ref", "high"), "a2": ("C1-1", "C1", "1 job ref", "high"), "a3": ("", "", "unmatched", "none"), "a4": ("C2-1", "C2", "x", "low")}
store = {"a1": dict(attachments=["s1.pdf", "s2.PDF", "w.docx", "ok.pdf"]), "a2": dict(attachments=["s3.pdf", "s4.pdf"]), "a3": dict(attachments=["u.pdf"]), "a4": dict(attachments=["l.pdf"])}
cache = {"att:a1/s1.pdf": "", "att:a1/s2.PDF": "", "att:a1/w.docx": "", "att:a1/ok.pdf": "text", "att:a2/s3.pdf": "", "att:a2/s4.pdf": "", "ocr:att:a2/s4.pdf": "2026-12-08",
         "att:a3/u.pdf": "", "att:a4/l.pdf": ""}
got = readers.ocr_retry_candidates(store, links, cache, 10)
check(got == [("a1", "C1-1", {"s1.pdf", "s2.PDF"}), ("a2", "C1-1", {"s3.pdf"})], "catch-up picks cached-empty PDFs on job emails, skipping ones already tried")
check(sum(len(n) for _, _, n in readers.ocr_retry_candidates(store, links, cache, 2)) == 2, "catch-up stops at its batch size")
check(readers.ocr_retry_candidates(store, links, cache, 0) == [], "a batch size of 0 turns the catch-up off")
for _mid, _j, _names in got:   # the run marks each one tried ("ocr:" key): the next run finds nothing left, so it stops for good
    for _n in _names: cache[f"ocr:att:{_mid}/{_n}"] = "2026-12-09"
check(readers.ocr_retry_candidates(store, links, cache, 150) == [], "once every old scan has been tried, the catch-up does nothing")

# 7 evidence pack: the date alone does not rewrite it
pack = dict(job_ref="C1-1", generated="2026-12-07", reason="new email in", messages=[dict(date="2026-12-01", subject="x")])
old_text = json.dumps(pack, indent=1, default=str)
check(ML.pack_json(dict(pack, generated="2026-12-08"), old_text) is None, "a pack that differs only in its date is left as it is")
check(ML.pack_json(dict(pack, generated="2026-12-08", reason="flag raised"), old_text) is not None, "a pack whose content changed is rewritten")
check(json.loads(ML.pack_json(pack, None))["generated"] == "2026-12-07" and ML.pack_json(pack, "not json") is not None, "a new pack, or a broken old file, is written")
check(ML.pack_json(dict(pack, d=dt.date(2026, 1, 2)), json.dumps(dict(pack, d="2026-01-02"), indent=1)) is None, "dates in a pack compare as written (default=str)")

# 8 chase dates only from recent outbound emails
f = res["fields"]
check(f["C3-1"]["last_outbound"].startswith("2024-05-01") and f["C3-1"]["next_chase_due"] == "", "no chase date from a 2024 email")
check(f["C1-1"]["next_chase_due"] == "2026-12-26", "a recent email to the council still sets a chase date (+21 days)")

# 9 CC is written to the messages index
cc_msgs = copy.deepcopy(messages); cc_msgs["m5"]["cc"] = ["pat@example.com", "sam@example.com"]
cc_res = ML.process(cc_msgs, jobs, clients, config, TODAY)
cc_rows = {r["message_id"]: r for r in cc_res["messages"]}
check(cc_rows["m5"]["cc"] == "pat@example.com;sam@example.com" and cc_rows["m1"]["cc"] == "", "test_cc_written: CC addresses reach the messages index, blank when none")
# 10 learn client and contact addresses
tab = ML.tab_client_emails([{"Client ref": "C2", "Email": "Pat <pat@example.com>; pat2@example.com"}, {"Client ref": "C1", "Email": "shared@example.com"},
                            {"Client ref": "C3", "Email": "shared@example.com, luke@" + OWN}], OWN, {"pat2@example.com"})
check(tab == {"pat@example.com": "C2"}, "test_client_emails_from_master_clients_tab: own, shared and already-known addresses are left out")
cl2 = copy.deepcopy(clients); cl2["C2"]["emails"] |= set(tab)
r10 = ML.process({"t1": msg("t1", "pat@example.com", ["luke@" + OWN], "Hello", "Nothing to name.", "2026-12-02T09:00:00Z")}, jobs, cl2, config, TODAY)
check(r10["links"]["t1"][0] == "C2-1" and r10["links"]["t1"][2].startswith("3 client address"), "a Clients-tab address links by rule 3")
check(ML.tab_client_emails([{"Client ref": "C2", "Email": "orders@example.com; amazon.fan@example.com"}], OWN) == {"amazon.fan@example.com": "C2"},
      "only a no-reply style local part is noise: a brand word in a staff-entered address is kept")
cfg2 = dict(config, contact_job={"sam@example.org": "C1-1"})
r11 = ML.process({"t2": msg("t2", "sam@example.org", ["luke@" + OWN], "Hello", "Nothing to name.", "2026-12-02T09:00:00Z")}, jobs, clients, cfg2, TODAY)
check(r11["links"]["t2"][0] == "C1-1" and r11["links"]["t2"][2].startswith("3 job contact"), "a job contact still links by rule 3")
# 12 refs found before matching (task 8): forwarded text, attachment names, 3-digit job numbers, attachment text on unmatched mail
jobs8 = {"C900-1": dict(client="C900", service="Planning", stage="", status="Active", files=[], words=set(), known_refs=[]),
         "C900-123": dict(client="C900", service="Planning", stage="", status="Active", files=[], words=set(), known_refs=[])}
clients8 = {"C900": dict(emails=set(), postcode="")}
ctx8 = dict(jobs=jobs8, clients=clients8, aliases=[], ref_index={}, contact_job={}, addr_client={}, word_job={}, postcode_client={}, classify=None, today=TODAY)
fwd_raw = "Please see below.\n\nFrom: Someone <a@example.com>\nSent: 1 December 2026\nSubject: query\n\nRegarding C900-1 and the field."
m_f = msg("f1", "x@example.com", ["staff@" + OWN], "Fwd: query", ML.trim_body(fwd_raw), "2026-12-01T09:00:00Z", body_refs=ML.body_refs(fwd_raw))
check("C900-1" not in m_f["body"], "the trimmed body has lost the forwarded ref")
check(ML.link_message(m_f, ctx8)[:3:2] == ("C900-1", "1 job ref"), "test_ref_in_forwarded_text")
m_n = msg("n1", "x@example.com", ["staff@" + OWN], "Plans", "See attached.", "2026-12-01T09:00:00Z", has_attachments=True, attachments=["C900-1 site plan.pdf"])
check(ML.link_message(m_n, ctx8)[0] == "C900-1", "test_ref_in_attachment_name")
m_3 = msg("t3", "x@example.com", ["staff@" + OWN], "Re C900-123 survey", "Hello.", "2026-12-01T09:00:00Z")
check(ML.link_message(m_3, ctx8)[0] == "C900-123", "test_three_digit_job_ref")
check(ML.JOBREF_RX.findall("C12-2026") == [], "a year after the dash is not a job number")
m_u = msg("u1", "x@example.com", ["staff@" + OWN], "Documents", "See attached.", "2026-12-10T09:00:00Z", has_attachments=True, attachments=["scan.pdf"], att_refs="C900-1")
lk = ML.link_message(m_u, ctx8)
check(lk[0] == "C900-1" and lk[2] == "1a attachment ref" and lk[3] == "medium", "test_unmatched_attachment_ref_links_medium")
jobs8["C900-5"] = dict(client="C900", service="Planning", stage="", status="Complete", last_activity="2026-06-01", files=[], words=set(), known_refs=[])
m_c = msg("c1", "x@example.com", ["staff@" + OWN], "Documents", "See attached.", "2026-12-10T09:00:00Z", has_attachments=True, attachments=["scan.pdf"], att_refs="C900-5")
lc = ML.link_message(m_c, ctx8)
check(lc[0] == "C900-5" and lc[2] == "1a attachment ref (quiet job)" and lc[3] == "low", "1a ref to a Complete job older than 90 days links low")
# the plan: recent unmatched mail is read, old mail, junk senders, drafts and linked mail are not; cached mail costs no download; cap holds
pm = {"p1": msg("p1", "x@example.com", [], "a", "", "2026-12-10T09:00:00Z", has_attachments=True, attachments=["a.pdf"]),
      "p2": msg("p2", "x@example.com", [], "b", "", "2026-08-01T09:00:00Z", has_attachments=True, attachments=["b.pdf"]),
      "p3": msg("p3", "no-reply@example.com", [], "c", "", "2026-12-10T09:00:00Z", has_attachments=True, attachments=["c.pdf"]),
      "p4": msg("p4", "x@example.com", [], "d", "", "2026-12-10T09:00:00Z", has_attachments=True, attachments=["d.pdf"], folder="Junk Email"),
      "p5": msg("p5", "x@example.com", [], "e", "", "2026-12-10T09:00:00Z", has_attachments=True, attachments=["e.pdf"]),
      "p6": msg("p6", "x@example.com", [], "f", "", "2026-12-10T09:00:00Z", has_attachments=True, attachments=["f.png"]),
      "p7": msg("p7", "x@example.com", [], "g", "", "2026-12-09T09:00:00Z", has_attachments=True, attachments=["g.pdf"]),
      "p8": msg("p8", "x@example.com", [], "h", "", "2026-12-10T09:00:00Z", has_attachments=True, attachments=["h.pdf"], is_draft=True)}
plinks = {k: ("", "", "x", "none") for k in pm}; plinks["p5"] = ("C900-1", "C900", "1 job ref", "high")
pcache = {"att:p7/g.pdf": "Our ref C900-123 applies"}
cached, to_read = ML.unmatched_attachment_plan(pm, plinks, pcache, TODAY, 200)
check(to_read == ["p1"] and cached == {"p7": "C900-123"}, "test_attachment_older_than_90_days_not_read: only recent, unmatched, non-junk mail is read; cached mail is not downloaded")
pm["p9"] = msg("p9", "x@example.com", [], "i", "", "2026-12-11T09:00:00Z", has_attachments=True, attachments=["i.pdf"]); plinks["p9"] = ("", "", "x", "none")
check(ML.unmatched_attachment_plan(pm, plinks, pcache, TODAY, 1)[1] == ["p9"], "the cap keeps the newest")
pm["pa"] = msg("pa", "x@example.com", [], "Automatic reply: away", "", "2026-12-10T09:00:00Z", has_attachments=True, attachments=["a.pdf"]); plinks["pa"] = ("", "", "x", "none")
check("pa" not in ML.unmatched_attachment_plan(pm, plinks, pcache, TODAY, 200)[1], "an auto-reply is not read")
# a ref that names no job is never linked and is listed
m_x = msg("x1", "x@example.com", ["staff@" + OWN], "Re C900-99", "Forwarded C5-123 too", "2026-12-01T09:00:00Z", att_refs="C900-98", body_refs="C900-97")
lx = ML.link_message(m_x, ctx8)
check(not lx[0], "test_unknown_ref_not_linked")
ur = ML.unknown_refs({"x1": m_x, "f1": m_f}, {"x1": lx, "f1": ML.link_message(m_f, ctx8)}, jobs8, [])
check({(r["ref"], r["where_found"]) for r in ur} == {("C900-99", "subject"), ("C5-123", "body"), ("C900-97", "forwarded text"), ("C900-98", "attachment text")}, "unknown refs listed with where they were found; linked mail not listed")
m_old = msg("o1", "x@example.com", [], "Re C900-98", "", "2026-08-01T09:00:00Z")
m_zero = msg("z1", "x@example.com", [], "Re C900-97", "", "2026-12-01T09:00:00Z")
ur2 = ML.unknown_refs({"o1": m_old, "z1": m_zero, "x1": m_x}, {"o1": ("", "", "x", "none"), "z1": ("", "", "0 staff (client-level)", "low"), "x1": lx}, jobs8, [], TODAY)
check({r["message_id"] for r in ur2} == {"x1"}, "unknown refs: mail older than 90 days and mail placed by rule 0 are skipped")
# review fixes: unmatched text cached, mail linked by 1a next run still gets attachment rows; two jobs in a forward link none by rule 1
ucache = {"att:u2/s.pdf": "Our ref C900-1", "unm:att:u2/s.pdf": "2026-12-18"}
check(not ML.attachments_done("u2", ["s.pdf"], {}, ucache), "cached by the unmatched path, no rows yet: the job pass still runs (from cache, no download)")
check(ML.attachments_done("u2", ["s.pdf"], {"att:u2/s.pdf": {}}, ucache), "once the rows exist the mail is not passed again")
check(ML.attachments_done("u3", ["s.pdf"], {}, {"att:u3/s.pdf": "x"}), "text cached by the normal path stays done")
m_2 = msg("two", "x@example.com", ["staff@" + OWN], "Fwd: list", ML.trim_body("See below\n\nFrom: A <a@example.com>\nSent: 1 Dec\n\nC900-1 and C900-123"), "2026-12-01T09:00:00Z",
          body_refs="C900-1 C900-123")
check(not ML.link_message(m_2, ctx8)[0], "forwarded text naming two known jobs links by no rule 1")
print("ALL PASS")

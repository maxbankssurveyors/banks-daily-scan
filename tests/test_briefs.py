"""Job board brief checks: facts gathered from a tiny made-up master, the how-to library, Claude's reply checked and
trimmed, the fallback when Claude fails, the cap, and parallel workers. No network, no real Claude call, made-up data.
Run from the emailsync folder: python tests/test_briefs.py"""
import sys, json, re, time, threading, tempfile, subprocess, datetime as dt
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import openpyxl
from register import briefs as B
from shared import board_list as BL

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

TODAY = dt.date(2027, 1, 11)
SP = "https://example.sharepoint.com/sites/Test/Shared Documents/Banks Chartered surveyors/Clients"
GLOSSARY = [{"term": "Class Q", "meaning": "A rule that lets some farm buildings become houses.", "also": []},
            {"term": "Prior approval", "meaning": "The council's quicker yes or no under a rule like Class Q.", "also": ["prior notification"]}]
STAFF = ["Ann", "Luke"]

def master():
    wb = openpyxl.Workbook(); wb.remove(wb.active)
    def tab(name, head, data):
        ws = wb.create_sheet(name); ws.append(head)
        for r in data: ws.append([r.get(h) for h in head])
    tab("Clients", ["Client ref", "Folder name (SharePoint)", "Company", "Client type (guess)", "Address", "Billing address (latest invoice)",
                    "Contact people", "Enterprise (from files)", "Land area (from files)", "Live jobs", "SharePoint folder"],
        [{"Client ref": "C901", "Folder name (SharePoint)": "Testfold Farm", "Company": "Testfold Farm Partnership", "Client type (guess)": "Farmer",
          "Enterprise (from files)": "beef and sheep", "Land area (from files)": "120 acres", "Contact people": "Ann Example",
          "SharePoint folder": f"{SP}/Testfold Farm"},
         {"Client ref": "C774", "Company": "Mrs Q Sample", "Address": "1 Lane, Testtown, TT1 1TT"}])
    tab("Jobs", ["Job ref", "Client ref", "Client (folder)", "Instruction name", "Service (standard)", "Fee / value £", "Owner", "Created",
                 "Stage (auto)", "Job status", "Waiting on / whose court", "Next action", "Notes", "Waiting on (who + why)",
                 "Last outbound (date | to | role)", "Last inbound (date | from | role)", "Ball in court (thread)", "Next action (specific)"],
        [{"Job ref": "C901-2", "Client ref": "C901", "Instruction name": "Class Q Top Barn", "Service (standard)": "Planning", "Owner": "Ann",
          "Created": dt.datetime(2019, 5, 1), "Stage (auto)": "Plans drawn", "Job status": "Active", "Waiting on / whose court": "us (reply owed to client)"},
         {"Job ref": "C901-1", "Client ref": "C901", "Instruction name": "Grazing licence", "Job status": "Active"},
         {"Job ref": "C901-3", "Client ref": "C901", "Instruction name": "Old valuation", "Job status": "Complete"},
         {"Job ref": "C774-5", "Client ref": "C774", "Instruction name": "SFI application", "Service (standard)": "Grants - SFI",
          "Fee / value £": 400, "Job status": "Active", "Next action": "Raise fee account"},
         {"Job ref": "C902-1", "Client ref": "C902", "Instruction name": "Barn conversion", "Service (standard)": "Planning",
          "Job status": "Active", "Waiting on / whose court": "them (council)", "Ball in court (thread)": "them (council: jt@example.gov.uk)",
          "Waiting on (who + why)": "COUNCIL – Jane Tucker, case officer at Testshire Council: Jane is reviewing the file. "
                                    "We need the decision date on application 3/2026/0931 before we can tell the client. Waiting since 20 Oct 2026.",
          "Last outbound (date | to | role)": "2026-10-25 | jt@example.gov.uk | council",
          "Next action (specific)": "1. Ann: Chase Jane Tucker for the decision date.\n2. Ann: Tell the client."}]
        + [{"Job ref": f"C8{i:02d}-1", "Client ref": f"C8{i:02d}", "Instruction name": f"Job {i}", "Job status": "Active"} for i in range(1, 13)])
    tab("Job cards", ["Job ref", "Job in short", "In plain English", "Where it's at", "Waiting on", "Next action", "Action owner",
                      "Override: next action", "Human note", "Card PDF"],
        [{"Job ref": "C901-2", "Job in short": "Barn to house", "In plain English": "We are applying for Class Q prior approval to turn the Top Barn into a house.",
          "Where it's at": "Plans drawn; the client asked about the footpath.", "Waiting on": "US – reply to client",
          "Next action": "Reply to the client about the footpath", "Action owner": "Ann", "Override: next action": "Reply by Friday",
          "Human note": "Client prefers a phone call first", "Card PDF": f"{SP}/Testfold Farm/C901-2 Class Q/00 Job card - C901-2.pdf"}])
    tl = [{"Job ref": "C901-2", "Date": f"2026-12-0{d}", "Event": ev, "Detail": det, "Who / party": party, "Mailbox": mb,
           "One-line summary": summ}
          for d, ev, det, party, mb, summ in [
              (1, "file", "C901-2 Class Q checklist.docx", None, None, None),
              (2, "email out", "Plans attached", "client", "luke@example.co.uk", None),
              (3, "file", "Top Barn plans rev B.pdf", None, None, None),
              (4, "email in", "Barn and the footpath", "client", "ann@example.co.uk", "Asks whether the footpath could stop approval")]]
    tl += [{"Job ref": "C902-1", "Date": d, "Event": "email out", "Detail": det, "Who / party": party, "Mailbox": "ann@example.co.uk"}
           for d, det, party in [("2026-10-25", "Decision date for 3/2026/0931", "council"), ("2026-10-26", "Note to self", "internal")]]
    tab("Timeline", ["Job ref", "Client ref", "Date", "Event", "Stage it marks", "Detail", "Who / party", "Mailbox", "One-line summary"], tl)
    return wb

def task(job, kind="respond", title=None, value=1350, estimated=True, source="court"):
    return {"id": f"{job}|{kind}|{source}", "job": job, "client_ref": job.split("-")[0], "client": "Folder " + job, "task": title or f"Reply to the client on {job}",
            "kind": kind, "source": source, "score": 300, "effort": 0.25, "why": "The client has waited 6 days.", "value": value,
            "estimated": estimated, "fee_basis": "median job", "service": "", "due": None, "waited": 6, "party": "client"}

wb = master()
ix = B.Index(wb)
reply_t = task("C901-2")
bill_t = task("C774-5", kind="bill", title="Raise fee account", value=400, estimated=False, source="next")

# ---------------------------------------------------------------- gather
f = B.gather(reply_t, ix, GLOSSARY, STAFF, TODAY)
check("gather: client row (name, type, farming, land)", f["client"]["name"] == "Testfold Farm Partnership" and f["client"]["type"] == "Farmer"
      and f["client"]["enterprise"] == "beef and sheep" and f["client"]["land_area"] == "120 acres")
check("gather: job row and other live jobs (not complete ones)", f["job"]["name"] == "Class Q Top Barn" and f["job"]["service"] == "Planning"
      and f["client"]["other_live_jobs"] == ["C901-1 Grazing licence"])
check("gather: Job card text, staff override and note", f["job_card"]["what_this_job_is"].startswith("We are applying")
      and f["job_card"]["staff_override_next_action"] == "Reply by Friday" and f["job_card"]["staff_note"] == "Client prefers a phone call first")
check("gather: latest Timeline events, file names, latest email in", [e["date"] for e in f["timeline_latest"]] == ["2026-12-02", "2026-12-04"]
      and f["files_latest"] == ["C901-2 Class Q checklist.docx", "Top Barn plans rev B.pdf"]
      and f["latest_email_in"]["subject"] == "Barn and the footpath" and f["latest_email_in"]["mailbox_owner"] == "Ann")
check("gather: job folder is the folder the Job card PDF is in", f["job_folder"] == f"{SP}/Testfold Farm/C901-2 Class Q")
check("gather: glossary terms that appear", {g["term"] for g in f["glossary"]} >= {"Class Q", "Prior approval"})
fb = B.gather(bill_t, ix, GLOSSARY, STAFF, TODAY)
check("gather: missing facts stay missing", "job_folder" not in fb and "client_folder" not in fb and "job_card" not in fb
      and "latest_email_in" not in fb and "type" not in fb["client"] and fb["client"]["address"] == "1 Lane, Testtown, TT1 1TT")
check("gather: address only for a bill", "address" not in f["client"])

# ---------------------------------------------------------------- the how-to library
kinds = ["reply", "chase", "bill", "check", "review", "draft", "admin", "service"]
hs = {k: B.load_howto(k) for k in kinds}
check("how-to: one file per kind, each with the draft note and 2+ real steps (no generic 'find out' or 'check ready' step)",
      all(h["kind"] == k and h["note"].startswith("Draft by Claude, 7 Dec 2026") and len(h["steps"]) >= 2
          and not any(s["do"].lower().startswith(("find out what", "check everything")) for s in h["steps"])
          and all(s["do"] and s["clicks"] and s["check"] for s in h["steps"]) and h["you_need"] and h["done"]
          for k, h in hs.items()))
check("how-to: no generic About paragraph, short steps", all(not h["about"] and "## About" not in h["text"] for h in hs.values())
      and all(len(c) <= 320 for h in hs.values() for s in h["steps"] for c in s["clicks"]))
check("how-to: task kinds map to files", B.howto_kind(reply_t) == "reply" and B.howto_kind(bill_t) == "bill"
      and B.howto_kind(task("C1-1", kind="build")) == "draft" and B.howto_kind(task("C1-1", kind="check", source="service")) == "service")

# ---------------------------------------------------------------- fake Claude
def good_reply(prompt, extra_clicks=None):
    tid = re.search(r"TASK ID: (\S+)", prompt).group(1)
    return "```json\n" + json.dumps({
        "about_task": [f"Write back to the client about {tid}."],
        "you_need": ["Outlook open."],
        "steps": [{"do": "Read the email.", "why": "To know the question.", "clicks": ["Search Outlook for C901-2."], "check": "You know the question."},
                  {"do": "Draft the reply.", "why": "Luke checks first.",
                   "clicks": extra_clicks or ["Explain prior approval for the barn.", "Mention the £1,350 fee and a refund of £9,999.",
                                              "Say the plans of 2026-12-02 are attached and the meeting is on 2027-03-03.", "Refer to C123-4."],
                   "check": "The draft is in Drafts."}, "Send it once Luke says yes."],
        "done_looks_like": "The client has an answer.",
        "words": [{"term": "Outlook", "meaning": "Email."}, {"term": "junk"}],
        "client": {"name": "Invented Ltd"}, "why": "Invented why"}) + "\n```"

def run(fake, board, **kw):
    logs = []
    out = B.write_briefs(board, ix, run_claude=fake, log=logs.append, today=TODAY, glossary=GLOSSARY, staff=STAFF, **kw)
    return out, logs

st = {}
out, logs = run(good_reply, [reply_t], stats=st)
b = out[reply_t["id"]]
check("good JSON: written by Claude, steps in {do, why, clicks, check} shape", b["brief_by"] == "claude" and len(b["steps"]) == 3
      and all(set(s) == {"do", "why", "clicks", "check"} for s in b["steps"]) and b["steps"][2]["do"] == "Send it once Luke says yes.")
check("client and job panels come from the master and Job card, not Claude", b["client"]["name"] == "Testfold Farm Partnership"
      and b["client"]["since"] == "2019" and b["client"]["other_jobs"] == ["C901-1 Grazing licence"]
      and b["job"].startswith("We are applying for Class Q") and "why" not in b and b["ask"] == "Surveyor")
check("links and email panel from the facts", b["links"][0] == {"label": "Job folder", "href": f"{SP}/Testfold Farm/C901-2 Class Q", "kind": "folder"}
      and b["links"][1]["kind"] == "card" and b["email"]["owner"] == "Ann" and b["email"]["date"] == "2026-12-04")
words = {w["term"]: w["meaning"] for w in b["words"]}
check("a term in the text gets a words entry (glossary meaning)", words.get("Prior approval") == GLOSSARY[1]["meaning"]
      and "Class Q" in words and "junk" not in words)
check("house words: glossary-less office terms explained", "Outlook" in words and words["Outlook"] == "Email.")
clicks = " ".join(b["steps"][1]["clicks"])
check("amounts, dates and refs not in the facts get [check]; known ones do not",
      "£9,999 [check]" in clicks and "£1,350 [check]" not in clicks and "2027-03-03 [check]" in clicks
      and "2026-12-02 [check]" not in clicks and "C123-4 [check]" in clicks and "C901-2 [check]" not in b["steps"][0]["clicks"][0])
check("prompt and reply characters counted", st["calls"] == 1 and st["prompt_chars"] > 1000 and st["reply_chars"] > 100
      and "prompt characters" in logs[-1])
page = json.loads(BL.page_task(dict(reply_t, score=300), b))
check("page_task takes the brief: steps, words, client, task's own why kept", page["steps"][0]["do"] == "Read the email."
      and page["client"]["name"] == "Testfold Farm Partnership" and page["why"] == reply_t["why"] and page["kind"] == "reply")

# junk, then exceptions, then timeouts
calls = []
def junk(prompt): calls.append(1); return "Sorry, I can't help with that."
out, logs = run(junk, [reply_t])
check("junk reply: retried once, then a fallback brief", len(calls) == 2 and out[reply_t["id"]]["brief_by"] == "facts"
      and any("not usable" in l for l in logs))
def no_steps(prompt): return json.dumps({"about_task": "x", "steps": [{"why": "no do"}, 7]})
check("JSON with no usable steps is junk too", run(no_steps, [reply_t])[0][reply_t["id"]]["brief_by"] == "facts")
def timeout(prompt): raise subprocess.TimeoutExpired("claude", 300)
out, logs = run(timeout, [reply_t])
check("timeout: fallback brief, logged", out[reply_t["id"]]["brief_by"] == "facts" and any("call failed" in l for l in logs))
def boom(prompt): raise OSError("pipe broke")
check("exception: fallback brief", run(boom, [reply_t])[0][reply_t["id"]]["brief_by"] == "facts")
calls = []
def signed_out(prompt): calls.append(1); raise RuntimeError("Not logged in · Please run /login")
out, _ = run(signed_out, [task(f"C8{i:02d}-1") for i in range(1, 7)], workers=1)
check("not signed in: stops calling Claude, every task still gets a brief", len(calls) == 1 and len(out) == 6
      and all(x["brief_by"] == "facts" for x in out.values()))

# over-long output
huge = lambda p: good_reply(p, extra_clicks=["x" * 5000] * 40).replace('"steps": [', '"steps": [' + ",".join(
    [json.dumps({"do": "y" * 900, "why": "w" * 900, "clicks": ["z" * 900] * 30, "check": "c" * 900})] * 40) + ",")
b = run(huge, [reply_t])[0][reply_t["id"]]
n = len(json.dumps(b, ensure_ascii=False))
page = BL.page_task(dict(reply_t, score=300), b)
check("over-long reply: trimmed under the brief limit, the card keeps its steps", b["brief_by"] == "claude" and n <= B.BRIEF_MAX
      and len(page) < BL.TASK_JSON_MAX and isinstance(json.loads(page)["steps"][0], dict) and len(b["steps"]) <= 10)

# missing folder
b = run(good_reply, [bill_t])[0][bill_t["id"]]
check("missing folder: marked [check], no folder link", b["you_need"][0].startswith("[check] The job folder is not on the master")
      and not any(l["kind"] == "folder" for l in b["links"]) and b["ask"] == "Surveyor" and b["email"] is None)

# fallback invents nothing
fbf = B.gather(reply_t, ix, GLOSSARY, STAFF, TODAY)
fbb = B.fallback_brief(reply_t, fbf, hs["reply"], GLOSSARY, STAFF)
known = B.Known(fbf, hs["reply"]["text"])
texts = fbb["about_task"] + fbb["you_need"] + [fbb["done_looks_like"]] + [x for s in fbb["steps"] for x in [s["do"], s["why"], s["check"], *s["clicks"]]]
check("fallback: only facts and the how-to (no amount, date or ref from nowhere)", all(known.flag(x) == x for x in texts)
      and fbb["steps"] == hs["reply"]["steps"] and fbb["client"]["name"] == "Testfold Farm Partnership")
check("fallback: says in one short line it is from the facts only", fbb["about_task"][-1] == B.FACTS_ONLY and len(B.FACTS_ONLY) < 80)
about = " ".join(fbb["about_task"])
check("fallback reply: names who, what they asked and the date, no general text",
      about.startswith('Reply to the client about "Barn and the footpath", their email of 4 Dec 2026 (in Ann\'s mailbox).')
      and "Asks whether the footpath could stop approval." in about and len(fbb["about_task"]) == 3)
check("fallback: none of the how-to's old About text", "Clients judge us on how quickly" not in json.dumps(fbb, ensure_ascii=False))

chase_t = dict(task("C902-1", kind="chase", title="Chase Jane Tucker for the decision date", source="card"), party="council")
cf = B.gather(chase_t, ix, GLOSSARY, STAFF, TODAY)
cb = B.fallback_brief(chase_t, cf, hs["chase"], GLOSSARY, STAFF)
cl = cb["about_task"]
check("fallback chase: names the party, what we need, our last email's date and subject",
      cl[0] == "Chase Jane Tucker, case officer at Testshire Council. We need the decision date on application 3/2026/0931 before we can tell the client."
      and cl[1] == 'Our last email: 25 Oct 2026, to jt@example.gov.uk (council) ("Decision date for 3/2026/0931"), in Ann\'s mailbox. Waiting since 20 Oct 2026.'
      and len(cl) == 3 and "[check]" not in " ".join(cl[:2]))
check("fallback chase: no How-to About text", "gone quiet" not in json.dumps(cb) and "stalled job" not in json.dumps(cb)
      and cb["steps"] == hs["chase"]["steps"])
ck = B.Known(cf, hs["chase"]["text"])
check("fallback chase: every date in it is in the facts", all(ck.flag(x) == x for x in cl))
bare = dict(task("C801-1", kind="chase", title="Chase the other side: no reply in 30 days"), party="other")
bl = B.fallback_brief(bare, B.gather(bare, ix, GLOSSARY, STAFF, TODAY), hs["chase"], GLOSSARY, STAFF)["about_task"]
check("fallback chase with no facts: says plainly which are missing, marked [check]",
      "Who we are waiting for is not on the master [check]" in bl and "Our last email to them is not on the master [check]" in bl
      and not any(x.startswith("Chase") for x in bl))
nr = task("C801-1")
check("fallback reply with no email: says so", "The email we owe a reply to is not on the master [check]"
      in B.fallback_brief(nr, B.gather(nr, ix, GLOSSARY, STAFF, TODAY), hs["reply"], GLOSSARY, STAFF)["about_task"])

# the prompt: who/what/when, no generic text, a draft for chase and reply only
pc = B.build_prompt(chase_t, cf, hs["chase"])
pb = B.build_prompt(bill_t, fb, hs["bill"])
check("prompt: asks for who, what and since when in at most 40 words, bans generic explanation",
      "at most 40 words" in pc and "Never explain what a chase" in pc and "not on the master [check]" in pc
      and cl[0] in pc and "TASK KIND: chase" in pc)
check("prompt: a ready-to-send draft for chase and reply, naming the thing and the last email's date; none for a bill",
      'Write the "draft"' in pc and "refers to the last email by its date" in pc and "2 to 4 plain sentences" in pc
      and 'Write the "draft"' in B.build_prompt(reply_t, fbf, hs["reply"]) and '"draft" is ""' in pb and "TASK KIND: bill" in pb)
def with_draft(prompt):
    return json.dumps({"about_task": ["Chase Jane Tucker at Testshire Council for the decision date; our last email was 25 Oct 2026."],
                       "draft": "Dear Jane, I am following up our email of 25 Oct 2026 about application 3/2026/0931. "
                                "Please could you confirm the decision date by 2027-01-30? Kind regards,",
                       "steps": [{"do": "Open our last email.", "why": "", "clicks": ["Search Outlook."], "check": "Open."},
                                 {"do": "Write the chase as a reply.", "why": "", "clicks": ["Click Reply."], "check": "Written."}]})
db = run(with_draft, [chase_t])[0][chase_t["id"]]
check("Claude's draft goes into the writing step, unknown dates flagged", db["brief_by"] == "claude"
      and db["steps"][1]["clicks"][0].startswith('Type this, changing anything marked [check]: "Dear Jane')
      and "2027-01-30 [check]" in db["draft"] and "25 Oct 2026 [check]" not in db["draft"] and db["steps"][0]["clicks"] == ["Search Outlook."])
blob = json.dumps(fbf, ensure_ascii=False) + hs["reply"]["text"]
names = set(re.findall(r"\b[A-Z][a-z]+ [A-Z][a-z]+\b", " ".join(texts)))
check("fallback: every two-word name in it is in the facts or the how-to", all(x in blob for x in names - {"This task", "This brief"}))

# cap and parallel workers
board = [task(f"C8{i:02d}-1") for i in range(1, 13)]
calls = []
def counted(prompt): calls.append(1); return good_reply(prompt)
st = {}
out, logs = run(counted, board[:10], cap=4, stats=st)
check("cap: only the first 4 go to Claude, the rest get a facts brief", len(calls) == 4 and len(out) == 10 and st["claude"] == 4 and st["facts"] == 6
      and [out[t["id"]]["brief_by"] for t in board[:10]] == ["claude"] * 4 + ["facts"] * 6)
live, peak, lk = [0], [0], threading.Lock()
def slow(prompt):
    with lk: live[0] += 1; peak[0] = max(peak[0], live[0])
    time.sleep(0.05)
    with lk: live[0] -= 1
    return good_reply(prompt)
out, _ = run(slow, board, workers=6)
check("parallel workers: several at once, every task gets its own brief", peak[0] > 1 and peak[0] <= 6 and list(out) == [t["id"] for t in board]
      and all(x["brief_by"] == "claude" and x["about_task"][0] == f"Write back to the client about {tid}." for tid, x in out.items()))

# the default runner: same safety flags as the Job cards, no real call
ai_step, _ = B._cards_modules()
seen = {}
def fake_run(args, **kw):
    seen["args"], seen["kw"] = args, kw
    return subprocess.CompletedProcess(args, 0, json.dumps({"result": '{"steps": ["a"]}', "usage": {"input_tokens": 5, "output_tokens": 7}}), "")
real_find, real_run, real_work = ai_step.find_claude, B.subprocess.run, B.WORK
try:
    ai_step.find_claude = lambda cfg: "claude-test"
    B.subprocess.run = fake_run
    B.WORK = Path(tempfile.mkdtemp())
    r = B.claude_runner({})
    reply = r("hello")
finally:
    ai_step.find_claude, B.subprocess.run, B.WORK = real_find, real_run, real_work
a = seen["args"]
check("default runner: claude -p headless with no tools, strict MCP, no settings, no session saved",
      a[:2] == ["claude-test", "-p"] and a[a.index("--tools") + 1] == "" and "--strict-mcp-config" in a
      and a[a.index("--setting-sources") + 1] == "" and "--no-session-persistence" in a and a[a.index("--model") + 1] == "sonnet"
      and seen["kw"]["input"] == "hello" and reply == '{"steps": ["a"]}' and r.usage == {"input_tokens": 5, "output_tokens": 7})

check("prompt: steps are this job's real actions; the draft never mentions colleagues or invented dates",
      "Never a step to read the card" in B.RULES and "never mention colleagues" in B.RULES and "never a named person" in B.RULES and "ask Luke" not in B.RULES and "Do not invent a date" in B.RULES)

# the brief's step is the task's own, never a card step the board did not pick
step_t = task("C902-1", kind="admin", title="Send the terms", source="next")
fs = B.gather(step_t, ix, GLOSSARY, STAFF, TODAY)
check("brief step matches the task: a differing card step is not shown",
      "Chase Jane Tucker" not in " ".join(B.task_lines(step_t, fs)))
step_t["detail"] = "Send the terms to the client with the standard cover note"
fs = B.gather(step_t, ix, GLOSSARY, STAFF, TODAY)
ln = " ".join(B.task_lines(step_t, fs))
check("brief step shows the task's own longer line", "standard cover note" in ln and "Chase Jane Tucker" not in ln)
step_t["detail"] = "Send the terms"
check("brief step left out when it equals the title",
      "Next step" not in " ".join(B.task_lines(step_t, B.gather(step_t, ix, GLOSSARY, STAFF, TODAY))))

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

"""Report pack photos as an answer source: the pack's slotted photos are written to a temp folder (at most 12, each
under 1.5 MB) and read by a Read-only Claude call; answers are [check] unless a plate is legible, their source is
"Site photo: ...", and tried says how many were read. No network, no Claude."""
import base64
import json
import os
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from register import job_copy as JC  # noqa: E402
from register import pack_needs as PN  # noqa: E402
from register import pack_plan as PP  # noqa: E402
from register import pack_research as PR  # noqa: E402

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok = ok and bool(cond)

JPEG = b"\xff\xd8\xff\xe0" + b"fake jpeg" * 20
URL = "data:image/jpeg;base64," + base64.b64encode(JPEG).decode()
URL2 = "data:image/jpeg;base64," + base64.b64encode(JPEG + b"2").decode()

# ---------------------------------------------------------------- pack_needs
check("photos is a get source", "photos" in PN.KINDS)
tpl = {"questions": [{"id": "floor", "q": "Is the floor under the new roof concrete?", "who": "client",
                      "get": [{"from": "evidence"}, {"from": "photos"}]}]}
check("a template with a photos source is valid", PN.validate(tpl) == [])

# ---------------------------------------------------------------- pack_plan reasons
src = {"from": "photos"}
check("plan: photos not read yet", PP._reason(src, {}) == "photos not read yet")
check("plan: no photos added yet", PP._reason(src, {"photos": 0}) == "no photos added yet")
check("plan: not visible in the photos added", PP._reason(src, {"photos": 3}) == "not visible in the photos added")
check("plan: why the photos could not be read", PP._reason(src, {"photos": "photos could not be read this run"})
      == "photos could not be read this run")

# ---------------------------------------------------------------- research
def new_pack(jr="C5-1"):
    return {"id": f"{jr}|fetf_claim_pack", "job_ref": jr, "type": "fetf_claim_pack", "report": "FETF claim pack", "stage": "s",
            "questions": [
                {"id": "agr", "q": "Agreement number", "who": "office", "get": [{"from": "evidence"}]},
                {"id": "floor", "q": "Is the floor under the new roof concrete?", "who": "client",
                 "get": [{"from": "evidence"}, {"from": "photos"}]},
                {"id": "serial", "q": "Serial number of the item", "who": "client", "get": [{"from": "photos"}]},
                {"id": "count", "q": "How many units are shown?", "who": "office", "get": [{"from": "photos"}]},
                {"id": "dup", "q": "Any duplicate photos?", "who": "surveyor", "get": [{"from": "photos"}]},
                {"id": "fee", "q": "Fee", "who": "surveyor", "judgement": True}],
            "photos": [{"id": "after", "area": "Each item", "shot": "Completed item, general view"},
                       {"id": "plate", "area": "Each item", "shot": "Serial plate close up"},
                       {"id": "floor", "area": "Roofed area", "shot": "Floor under the roof"},
                       {"id": "gone", "area": "Roofed area", "shot": "Could not get"}]}

def notes(photos):
    return {"_report|C5-1|fetf_claim_pack": {"Notes": json.dumps({"photos": photos})}}

STATE = {"after": {"key": "a|1|1", "name": "IMG_1.jpg", "thumb": URL, "taken": "2026-12-01", "warn": []},
         "plate": {"key": "b|1|1", "name": "IMG_2.jpg", "thumb": URL2, "taken": "2026-12-01", "warn": ["No location"]},
         "floor": {"key": "c|1|1", "name": "IMG_3.jpg", "thumb": URL, "taken": "2026-12-01"},
         "gone": {"na": True, "reason": "client away"}}


# the job copy is stubbed: a small temp folder, so nothing is downloaded and nothing under output/ is read
TMP = Path(tempfile.mkdtemp())
DOCS, built = {}, []                       # DOCS: job ref -> {file name: text}
def fake_build(job_ref, client_ref, files, src, token_fn, drive, root=None, log=print, scan=None):
    built.append((job_ref, client_ref, files))
    base = TMP / job_ref
    (base / "files").mkdir(parents=True, exist_ok=True)
    for n, t in DOCS.get(job_ref, {}).items(): (base / "files" / (n + ".txt")).write_text(t, encoding="utf-8")
    (base / "index.md").write_text(f"# Job copy for {job_ref}\n\n1 files.\n\n- file | made-up\n", encoding="utf-8")
    (base / "records").mkdir(exist_ok=True); (base / "records" / "quoted.jsonl").write_text("AGR-1 | laid 2025", encoding="utf-8")     # what the made-up answers quote
    return base
JC.build = fake_build
PR.review = lambda *a, **k: {}          # never the real claude program
PR.RESEARCH_TYPES = "all"

class FakeScan:
    def __init__(self): self.files = {"C5-1": []}
    def found(self, jr): return {}
    def client_files(self, cref): return []
PR.Scan = FakeScan
PR.digests_for = lambda refs, wb, today, log: {r: {"ref": r, "hash": "h1", "events": []} for r in refs}
rows = lambda wb, tab: {"Jobs": [{"Job ref": "C5-1", "Client ref": "K5"}], "Clients": [{"Client ref": "K5"}]}.get(tab, [])
ref = lambda s: s

main_calls, photo_calls = [], []
def fake_ask(payload, cfg, log, read_dir=None):
    main_calls.append(payload)
    return {"answers": [{"id": "agr", "answer": "AGR-1", "source": "E1", "quote": "AGR-1", "sure": True}]}

def fake_photos(payload, folder, cfg, log):
    files = sorted(os.listdir(folder))
    photo_calls.append({"payload": payload, "folder": folder, "files": files,
                        "bytes": [(Path(folder) / f).read_bytes() for f in files]})
    return {"answers": [
        {"id": "floor", "answer": "Concrete floor, power floated", "source": "Floor under the roof", "sure": True},
        {"id": "serial", "answer": "SN 12345", "source": "Site photo: Serial plate close up", "sure": True, "plate": True},
        {"id": "count", "answer": "Two units", "source": "Site photo: Completed item, general view", "sure": True},
        {"id": "dup", "answer": "photo_03.jpg is the same image as photo_01.jpg", "source": "Site photo: Floor under the roof"},
        {"id": "agr", "answer": "Wrong", "source": "Site photo", "sure": True},          # not a photo question
        {"id": "fee", "answer": "£500", "source": "Site photo", "sure": True}]}         # never a fee

packs = {"C5-1|fetf_claim_pack": new_pack()}
cur = PR.research(packs, notes(STATE), None, rows, ref, {}, log=lambda *_: None, ask=fake_ask, ask_photos=fake_photos)
q = {x["id"]: x for x in packs["C5-1|fetf_claim_pack"]["questions"]}
pc = photo_calls[0] if photo_calls else {"payload": {"photos": [], "pack": {"questions": []}}, "files": [], "bytes": [], "folder": ""}
check("research is current", cur == {"C5-1|fetf_claim_pack"})
check("photo-only questions are not sent to the main call",
      [x["id"] for x in main_calls[0]["pack"]["questions"]] == ["agr", "floor"])
check("the photo call gets only photo questions", [x["id"] for x in pc["payload"]["pack"]["questions"]] == ["floor", "serial", "count", "dup"])
check("three slotted photos written, can't-get slot skipped", pc["files"] == ["photo_01.jpg", "photo_02.jpg", "photo_03.jpg"])
check("photo files are the thumbnails' bytes", pc["bytes"][0] == JPEG and pc["bytes"][1] == JPEG + b"2")
check("slot names, dates and warnings go with each photo",
      [p["slot"] for p in pc["payload"]["photos"]] == ["Completed item, general view", "Serial plate close up", "Floor under the roof"]
      and pc["payload"]["photos"][1]["warn"] == ["No location"] and pc["payload"]["photos"][0]["taken"] == "2026-12-01")
check("the same image twice is marked", pc["payload"]["photos"][2].get("same_as") == "photo_01.jpg")
check("the temp folder is removed afterwards", pc["folder"] and not os.path.exists(pc["folder"]))
check("photo answer is [check] even when Claude says sure", q["floor"]["answer"] == "[check] Concrete floor, power floated")
check("photo source starts 'Site photo: <slot>'", q["floor"]["source"] == "Site photo: Floor under the roof")
check("a legible serial plate may be sure", q["serial"]["answer"] == "SN 12345")
check("a count is [check]", q["count"]["answer"] == "[check] Two units")
check("photos never answer a non-photo question", q["agr"]["answer"] == "AGR-1" and q["agr"]["source"] == "E1")
check("never a fee from photos", "answer" not in q["fee"])
check("tried records how many photos were read", packs["C5-1|fetf_claim_pack"]["research"]["tried"]["photos"] == 3)

# main research answer wins over a photo answer for the same question
def ask_floor(payload, cfg, log, read_dir=None):
    return {"answers": [{"id": "floor", "answer": "Concrete, laid 2025", "source": "Invoice (F3)", "quote": "laid 2025", "sure": True}]}
packs = {"C5-1|fetf_claim_pack": new_pack()}
PR.research(packs, notes(STATE), None, rows, ref, {}, log=lambda *_: None, ask=ask_floor, ask_photos=fake_photos)
q = {x["id"]: x for x in packs["C5-1|fetf_claim_pack"]["questions"]}
check("the main research answer stands over the photo one", q["floor"]["answer"] == "Concrete, laid 2025")

# no photos added: Claude is not asked to look, tried says 0, the plan says so
photo_calls.clear()
packs = {"C5-1|fetf_claim_pack": new_pack()}
PR.research(packs, {}, None, rows, ref, {}, log=lambda *_: None, ask=fake_ask, ask_photos=fake_photos)
pk = packs["C5-1|fetf_claim_pack"]
check("no photos: no photo call", not photo_calls)
check("no photos: tried photos is 0", pk["research"]["tried"]["photos"] == 0)
PP.plan(pk, True)
check("no photos: plan says no photos added yet", {x["id"]: x for x in pk["questions"]}["serial"]["tried"] == ["no photos added yet"])

# photos added but not answered: plan says not visible
packs = {"C5-1|fetf_claim_pack": new_pack()}
PR.research(packs, notes(STATE), None, rows, ref, {}, log=lambda *_: None, ask=fake_ask,
            ask_photos=lambda payload, folder, cfg, log: {"answers": []})
pk = packs["C5-1|fetf_claim_pack"]
PP.plan(pk, True)
check("photos not answering: plan says not visible", {x["id"]: x for x in pk["questions"]}["serial"]["tried"] == ["not visible in the photos added"])

# the photo call failing records why, and the main research still goes in
packs = {"C5-1|fetf_claim_pack": new_pack()}
cur = PR.research(packs, notes(STATE), None, rows, ref, {}, log=lambda *_: None, ask=fake_ask,
                  ask_photos=lambda payload, folder, cfg, log: None)
pk = packs["C5-1|fetf_claim_pack"]
check("photo call failed: research still current with the main answers", cur == {"C5-1|fetf_claim_pack"}
      and {x["id"]: x for x in pk["questions"]}["agr"]["answer"] == "AGR-1")
check("photo call failed: tried says why", pk["research"]["tried"]["photos"] == "photos could not be read this run")

# a pack whose only researchable questions are photo questions makes no main call
main_calls.clear()
only = new_pack(); only["questions"] = [x for x in only["questions"] if x["id"] in ("serial", "count")]
packs = {"C5-1|fetf_claim_pack": only}
PR.research(packs, notes(STATE), None, rows, ref, {}, log=lambda *_: None, ask=fake_ask, ask_photos=fake_photos)
check("photo-only pack: no main call", not main_calls)

# at most 12 photos, each under 1.5 MB
many = new_pack()
many["photos"] = [{"id": f"s{i}", "shot": f"Shot {i}"} for i in range(20)]
big = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff" + b"x" * PR.PHOTO_BYTES).decode()
st = {f"s{i}": {"key": f"k{i}", "name": f"P{i}.jpg", "thumb": big if i == 0 else URL} for i in range(20)}
photo_calls.clear()
PR.research({"C5-1|fetf_claim_pack": many}, notes(st), None, rows, ref, {}, log=lambda *_: None, ask=fake_ask, ask_photos=fake_photos)
check("at most 12 photos sent, a too-big one skipped", photo_calls and len(photo_calls[0]["files"]) == 12
      and photo_calls[0]["payload"]["photos"][0]["slot"] == "Shot 1"
      and all(len(b) < PR.PHOTO_BYTES for b in photo_calls[0]["bytes"]))

# photos change the fingerprint of a pack with photo questions, and not of one without
p = new_pack()
check("photos change the fingerprint", PR.fingerprint(p, {"hash": "h"}, "", PR.photo_keys(p, {"photos": STATE}))
      != PR.fingerprint(p, {"hash": "h"}, "", ()))
check("no photos: fingerprint as before", PR.fingerprint(p, {"hash": "h"}, "") == PR.fingerprint(p, {"hash": "h"}, "", ()))

# a full-size copy in the job folder is read (read only, GET) instead of the preview
gets = []
fake_req = types.ModuleType("requests")
def fake_get(url, headers=None, timeout=None):
    gets.append(url); return types.SimpleNamespace(status_code=200, content=JPEG + b"FULL")
fake_req.get = fake_get
real_req = sys.modules.get("requests")
sys.modules["requests"] = fake_req
try:
    class ScanWithFiles(FakeScan):
        def __init__(self): self.files = {"C5-1": [{"name": "img_1.JPG", "id": "ITEM1"}]}
    PR.Scan = ScanWithFiles
    photo_calls.clear()
    PR.research({"C5-1|fetf_claim_pack": new_pack()}, notes(STATE), None, rows, ref, {}, log=lambda *_: None,
                ask=fake_ask, ask_photos=fake_photos, token_fn=lambda: "T")
finally:
    if real_req is not None: sys.modules["requests"] = real_req
    else: sys.modules.pop("requests", None)
    PR.Scan = FakeScan
check("full-size photo fetched read only from the job folder", len(gets) == 1
      and gets[0].startswith("https://graph.microsoft.com/v1.0/drives/") and gets[0].endswith("/items/ITEM1/content"))
check("full-size photo used and marked", photo_calls and photo_calls[0]["payload"]["photos"][0]["full_size"] is True
      and photo_calls[0]["payload"]["photos"][1]["full_size"] is False)

# the board's reading copy (ref) is fetched read only with PHOTO_KEY; without the key, the thumb as before
REF = "0123456789abcdef0123456789abcdef"
KEY = "photo-key-for-tests-" * 3
REFSTATE = {k: (dict(v, ref=REF) if k == "after" else v) for k, v in STATE.items()}
board_gets, logged = [], []
def board_get(url, headers=None, timeout=None, **kw):
    board_gets.append({"url": url, "headers": headers or {}, "timeout": timeout, "kw": kw})
    return types.SimpleNamespace(status_code=200, content=JPEG + b"BOARD")
fake_req.get = board_get
sys.modules["requests"] = fake_req
try:
    photo_calls.clear()
    PR.research({"C5-1|fetf_claim_pack": new_pack()}, notes(REFSTATE), None, rows, ref, {"PHOTO_KEY": KEY},
                log=lambda *a: logged.append(" ".join(map(str, a))), ask=fake_ask, ask_photos=fake_photos)
    with_key = photo_calls[0] if photo_calls else None
    gets_with_key = list(board_gets)
    board_gets.clear(); photo_calls.clear()
    PR.research({"C5-1|fetf_claim_pack": new_pack()}, notes(REFSTATE), None, rows, ref, {},
                log=lambda *_: None, ask=fake_ask, ask_photos=fake_photos)
    no_key = photo_calls[0] if photo_calls else None
    gets_no_key = list(board_gets)
    board_gets.clear(); photo_calls.clear()
    PR.research({"C5-1|fetf_claim_pack": new_pack()}, notes(REFSTATE), None, rows, ref,
                {"PHOTO_KEY": KEY, "BOARD_ORIGIN": "https://board.example.test/"}, log=lambda *_: None, ask=fake_ask,
                ask_photos=fake_photos)
    gets_origin = list(board_gets)
    def failing_get(url, headers=None, timeout=None, **kw):
        board_gets.append(url); return types.SimpleNamespace(status_code=404, content=b'{"error": "nothing"}')
    fake_req.get = failing_get
    photo_calls.clear()
    PR.research({"C5-1|fetf_claim_pack": new_pack()}, notes(REFSTATE), None, rows, ref, {"PHOTO_KEY": KEY},
                log=lambda *_: None, ask=fake_ask, ask_photos=fake_photos)
    failed = photo_calls[0] if photo_calls else None
finally:
    if real_req is not None: sys.modules["requests"] = real_req
    else: sys.modules.pop("requests", None)
g = gets_with_key[0] if gets_with_key else {"url": "", "headers": {}, "timeout": None, "kw": {}}
check("ref: one GET to the board's internal photo address, pack id encoded",
      len(gets_with_key) == 1 and g["url"] == f"https://board.banks-surveyors.co.uk/internal/photos/C5-1%7Cfetf_claim_pack/{REF}")
check("ref: sent with X-Internal-Key = PHOTO_KEY, short timeout, no redirects",
      g["headers"] == {"X-Internal-Key": KEY} and g["timeout"] and g["timeout"] <= 30 and g["kw"].get("allow_redirects") is False)
check("ref: the board's copy is the photo read, marked full size", with_key and with_key["bytes"][0] == JPEG + b"BOARD"
      and with_key["payload"]["photos"][0]["full_size"] is True and with_key["bytes"][1] == JPEG + b"2")
check("ref: PHOTO_KEY never logged", not any(KEY in line for line in logged))
check("no PHOTO_KEY: nothing fetched, the thumb is read as before", not gets_no_key and no_key
      and no_key["bytes"][0] == JPEG and no_key["payload"]["photos"][0]["full_size"] is False)
check("BOARD_ORIGIN setting is used", gets_origin and gets_origin[0]["url"].startswith("https://board.example.test/internal/photos/"))
check("board copy not found: falls back to the thumb", failed and failed["bytes"][0] == JPEG
      and failed["payload"]["photos"][0]["full_size"] is False)

# the photo call may use only the Read tool, in the photo folder, with no MCP or settings
runs = []
fake_ai = types.ModuleType("ai_step"); fake_ai.find_claude = lambda cfg: "claude"
sys.modules["ai_step"] = fake_ai
real_run = PR.subprocess.run
def fake_run(args, **kw):
    runs.append((args, kw)); return types.SimpleNamespace(stdout=json.dumps({"result": '{"answers": []}'}))
PR.subprocess.run = fake_run
try:
    d = tempfile.mkdtemp()
    PR.ask_claude_photos({"x": 1}, d, {}, lambda *_: None)
    PR.ask_claude({"x": 1}, {}, lambda *_: None)
finally:
    PR.subprocess.run = real_run
args, kw = runs[0]
val = lambda a, flag: a[a.index(flag) + 1] if flag in a else None
check("photo call: Read is the only tool", val(args, "--tools") == "Read" and val(args, "--allowedTools") == "Read")
check("photo call: restricted, no prompts, no MCP, no settings", "--restricted" in args and val(args, "--permission-prompts") == "none"
      and "--strict-mcp-config" in args and val(args, "--setting-sources") == "" and "--mcp-config" not in args
      and "--add-dir" not in args and "--dangerously-skip-permissions" not in args)
check("photo call: runs in the photo folder with the photo prompt", str(kw["cwd"]) == d
      and val(args, "--system-prompt-file").endswith("pack_photos_prompt.md"))
check("a call with no folder has no tools", val(runs[1][0], "--tools") == "" and "--restricted" not in runs[1][0]
      and val(runs[1][0], "--system-prompt-file").endswith("pack_research_prompt.md"))
check("the photo prompt exists", PR.PHOTO_PROMPT.exists())

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

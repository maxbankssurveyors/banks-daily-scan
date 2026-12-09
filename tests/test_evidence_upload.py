"""test_evidence_upload.py - evidence packs upload only when their content changed (no data, no network)."""
import sys, json, tempfile, threading, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "register"))
from evidence_upload import upload_changed

def check(ok, name):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok: raise SystemExit(1)

d = Path(tempfile.mkdtemp()); ev = d / "evidence"; ev.mkdir(); man = d / "uploaded.json"
for i in range(20): (ev / f"C{i}-1.json").write_text(json.dumps({"i": i}))
calls = []; lock = threading.Lock(); fail = {"C3-1.json"}
def up(path, data):
    with lock: calls.append(path)
    name = path.split("/")[-1]
    if name in fail: fail.discard(name); raise RuntimeError("boom")
quiet = lambda s: None

check(upload_changed(up, ev, man, "DEST", quiet) == 19, "first run uploads every pack except the one that failed")
calls.clear(); n = upload_changed(up, ev, man, "DEST", quiet)
check(n == 1 and calls == ["DEST/C3-1.json"], "a failed pack is retried next run, the rest are skipped")
(ev / "C5-1.json").write_text(json.dumps({"i": 99})); (ev / "C20-1.json").write_text("{}")
calls.clear(); upload_changed(up, ev, man, "DEST", quiet)
check(sorted(calls) == ["DEST/C20-1.json", "DEST/C5-1.json"], "only changed and new packs upload")
calls.clear(); check(upload_changed(up, ev, man, "DEST", quiet) == 0 and calls == [], "nothing changed: nothing uploads")
os.utime(ev / "C7-1.json", None); calls.clear(); upload_changed(up, ev, man, "DEST", quiet)
check(calls == [], "a re-dated file with the same content (state unzip) is skipped")
man.write_text("not json"); calls.clear(); upload_changed(up, ev, man, "DEST", quiet)
check(len(calls) == 21, "a broken manifest means upload everything once")
def denied(path, data): raise PermissionError("no write access")
(ev / "C8-1.json").write_text('{"x":1}')
try:
    upload_changed(denied, ev, man, "DEST", quiet); check(False, "no write access stops the step")
except PermissionError:
    check(True, "no write access stops the step")
print("ALL PASS")

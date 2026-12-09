"""evidence_upload.py - upload only the evidence packs whose content changed since they were last uploaded, several at once.

Why: the state zip is unpacked fresh each run, which stamps every file with today's date, so the old
"modified in the last day" test uploaded every pack (683 packs, about 8 minutes, on 7 Dec 2026).
A small manifest (pack name -> SHA-1 of what is in SharePoint) is kept in output/, which the state zip carries
to the next run. The first run after this change has no manifest, so it uploads every pack once.
"""
import json, hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed


def _sha1(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def upload_changed(upload, ev_dir: Path, manifest_path: Path, dest: str, log, workers: int = 8) -> int:
    """upload(path, data) uploads one file. Returns the number of packs uploaded.
    The manifest records only packs that uploaded successfully, so a failed pack is retried next run."""
    try:
        done = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    except (ValueError, OSError):
        done = {}
    todo = []
    for f in sorted(ev_dir.glob("*.json")):
        data = f.read_bytes(); h = _sha1(data)
        if done.get(f.name) != h: todo.append((f.name, data, h))
    ok, failed = 0, []
    if todo:
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            futs = {pool.submit(upload, f"{dest}/{name}", data): (name, h) for name, data, h in todo}
            for fut in as_completed(futs):
                name, h = futs[fut]
                try:
                    fut.result(); done[name] = h; ok += 1
                except PermissionError:
                    raise
                except Exception as e:
                    failed.append(f"{name}: {str(e)[:120]}")
    manifest_path.write_text(json.dumps(done, sort_keys=True), encoding="utf-8")
    skipped = len(list(ev_dir.glob("*.json"))) - len(todo)
    log(f"  {ok} evidence packs uploaded ({skipped} unchanged, skipped)")
    for p in failed[:10]: log(f"  evidence upload problem (retried next run): {p}")
    return ok

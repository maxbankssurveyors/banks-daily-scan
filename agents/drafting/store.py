"""
store.py - where drafts go. Never overwrites: each save takes the next free version, shared by the files saved together
(the draft and its reliability record keep the same v<k>).

  dry-run (default)  output/drafts/<ref>/
  draft              <job folder>/Drafts for review/ on SharePoint, only when shared.agents.mode(<agent>) == "draft"

File names: "<ref> - <Title> (draft v<k>).docx".
"""
import re
import shutil
from pathlib import Path

from shared import agents as A

ROOT = Path(__file__).resolve().parent.parent.parent
OUT = ROOT / "output" / "drafts"
SUBFOLDER = "Drafts for review"
UNSAFE = re.compile(r'[\\/:*?"<>|#%]+')

class Refused(RuntimeError):
    pass

def file_name(ref, title, k):
    return f"{ref} - {UNSAFE.sub('-', title).strip()} (draft v{k}).docx"

def _next_local(folder, ref, titles):
    k = 1
    for t in titles:
        pat = re.compile(re.escape(file_name(ref, t, 0)).replace(r"v0", r"v(\d+)"))
        for p in folder.glob("*.docx"):
            m = pat.fullmatch(p.name)
            if m: k = max(k, int(m.group(1)) + 1)
    while any((folder / file_name(ref, t, k)).exists() for t in titles): k += 1
    return k

def _next_sp(sp, folder, ref, titles):
    k = 1
    while any(sp.item(f"{folder}/{file_name(ref, t, k)}") for t in titles): k += 1
    return k

def check_mode(agent, settings=None):
    """Raise Refused unless the agent's send mode is exactly 'draft'."""
    m = A.mode(agent, settings)
    if m != "draft": raise Refused(f"draft mode refused: agent '{agent}' is in mode '{m}' (needs agent_{agent}_mode=draft)")

def save(ref, files, mode="dry-run", sp=None, job_folder=None, agent="planning", settings=None, out_root=None, log=print):
    """files: [(title, local .docx path)]. -> [saved paths] (local paths in dry-run, SharePoint paths in draft mode)."""
    titles = [t for t, _ in files]
    if mode == "dry-run":
        folder = Path(out_root or OUT) / ref; folder.mkdir(parents=True, exist_ok=True)
        k = _next_local(folder, ref, titles)
        saved = []
        for t, p in files:
            dest = folder / file_name(ref, t, k)
            shutil.copyfile(p, dest); saved.append(dest)
        log(f"  dry-run: {len(saved)} file(s) saved in {folder} (draft v{k}); nothing uploaded")
        return saved
    if mode != "draft": raise Refused(f"unknown mode {mode!r}")
    check_mode(agent, settings)
    if sp is None or not job_folder: raise Refused("draft mode needs SharePoint and the job folder")
    folder = f"{job_folder.rstrip('/')}/{SUBFOLDER}"
    k = _next_sp(sp, folder, ref, titles)
    saved = []
    for t, p in files:
        path = f"{folder}/{file_name(ref, t, k)}"
        if sp.item(path): raise Refused(f"{path} already exists; not overwritten")
        sp.upload_small(path, Path(p).read_bytes()); saved.append(path)
    log(f"  draft: {len(saved)} file(s) uploaded to {folder} (draft v{k})")
    return saved

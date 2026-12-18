"""
ai_step.py - turns digests into card text with Claude Code in headless mode (`claude -p`), on the firm's existing
Claude plan: no API key and no extra cost. Only jobs whose evidence changed are sent.

Safety: the call runs with no tools (--tools ""), no MCP servers, no settings or hooks, in an empty folder, so it can
only read the digests it is given and reply with text. It cannot reach email, SharePoint or Monday.
Sign-in: once, run `claude setup-token` and paste the token into settings.env as CLAUDE_CODE_OAUTH_TOKEN=...
"""
import os, re, json, glob, shutil, subprocess, time
from pathlib import Path
from common import CARDS, WORK

def find_claude(cfg):
    if cfg.get("CLAUDE_EXE") and Path(cfg["CLAUDE_EXE"]).exists(): return cfg["CLAUDE_EXE"]
    p = shutil.which("claude")
    if p: return p
    # the copy bundled with the Claude desktop app (the version folder changes when the app updates)
    found = glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Claude-Data\*\claude-code\*\*\claude.exe"))
    def ver(p):
        m = re.search(r"claude-code[\\/](\d+)\.(\d+)\.(\d+)", p)
        return tuple(int(x) for x in m.groups()) if m else (0,)
    return max(found, key=ver) if found else None

def batches(digests, max_jobs=8, max_chars=70000):
    cur, size = [], 0
    for dg in digests:
        n = len(json.dumps(dg, ensure_ascii=False))
        if cur and (len(cur) >= max_jobs or size + n > max_chars):
            yield cur; cur, size = [], 0
        cur.append(dg); size += n
    if cur: yield cur

def parse_cards(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    i, j = text.find("["), text.rfind("]")
    if i < 0 or j < 0: raise ValueError("no JSON array in reply")
    return json.loads(text[i:j + 1])

def run(digests, cfg, log):
    """-> ({ref: card}, usage dict). Cards missing from the result were not produced (the caller keeps the old card)."""
    exe = find_claude(cfg)
    if not exe:
        log("  AI step skipped: Claude Code not found (install it or set CLAUDE_EXE in settings.env)"); return {}, {"skipped": "no claude"}
    model = "sonnet"   # always Sonnet (Maxwell, 1 Dec 2026); not changeable from settings
    effort = cfg.get("cards_effort") or cfg.get("CARDS_EFFORT") or "medium"   # pinned so every run behaves the same
    cwd = WORK / "ai_cwd"; cwd.mkdir(exist_ok=True)
    env = dict(os.environ)
    for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"): env.pop(k, None)
    if cfg.get("CLAUDE_CODE_OAUTH_TOKEN"): env["CLAUDE_CODE_OAUTH_TOKEN"] = cfg["CLAUDE_CODE_OAUTH_TOKEN"]
    sysprompt = CARDS / "prompt.md"
    out, usage = {}, {"calls": 0, "input_tokens": 0, "output_tokens": 0, "failed": 0}
    import threading
    from concurrent.futures import ThreadPoolExecutor
    lock, stop = threading.Lock(), threading.Event()
    def one(b):   # one batch of jobs -> one `claude -p` call (one retry)
        refs = [dg["ref"] for dg in b]
        payload = "DIGESTS:\n" + json.dumps([{k: v for k, v in dg.items() if k not in ("hash", "today", "trimmed")} | {"today": dg["today"]} for dg in b], ensure_ascii=False)
        args = [exe, "-p", "--model", model, "--effort", effort, "--tools", "", "--strict-mcp-config", "--setting-sources", "",
                "--system-prompt-file", str(sysprompt), "--no-session-persistence", "--output-format", "json"]
        for attempt in range(2):
            if stop.is_set(): break
            with lock: usage["calls"] += 1
            try:
                r = subprocess.run(args, input=payload, capture_output=True, text=True, encoding="utf-8", cwd=cwd, env=env, timeout=900)
            except subprocess.TimeoutExpired:
                log(f"  AI timeout for {', '.join(refs)}"); continue
            raw = (r.stdout or "").strip()
            try:
                res = json.loads(raw)
                u = res.get("usage") or {}
                with lock:
                    usage["input_tokens"] += int(u.get("input_tokens") or 0) + int(u.get("cache_read_input_tokens") or 0) + int(u.get("cache_creation_input_tokens") or 0)
                    usage["output_tokens"] += int(u.get("output_tokens") or 0)
                if res.get("is_error"): raise ValueError(str(res.get("result"))[:200])
                cards = parse_cards(res.get("result") or "")
                with lock:
                    for c in cards:
                        if isinstance(c, dict) and c.get("ref") in refs: out[c["ref"]] = c
                    done[0] += 1
                    if done[0] % 5 == 0: log(f"  AI: {done[0]} of {len(bs)} batches done, {len(out)} cards so far")
                return
            except Exception as e:
                msg = (str(e) or raw[:200] or (r.stderr or "")[:200]).replace("\n", " ")
                log(f"  AI reply problem for {', '.join(refs)} (attempt {attempt + 1}): {msg[:200]}")
                if "login" in msg.lower() or "logged in" in msg.lower() or "auth" in msg.lower():
                    with lock: usage["skipped"] = "not signed in"
                    stop.set(); break
                time.sleep(5)
        with lock: usage["failed"] += len(refs)
    # Several batches at once (cards_ai_parallel, default 6): a 300-card catch-up takes about an hour, not five.
    bs, done = list(batches(digests, max_jobs=int(cfg.get("cards_ai_batch") or 5))), [0]
    with ThreadPoolExecutor(max_workers=max(1, int(cfg.get("cards_ai_parallel") or 6))) as pool:
        list(pool.map(one, bs))
    return out, usage

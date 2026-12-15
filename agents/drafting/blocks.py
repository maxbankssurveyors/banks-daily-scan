"""
blocks.py - the document model every service module returns: a list of dicts.

  {"type": "title", "text": ...}
  {"type": "heading", "level": 1|2, "text": ...}
  {"type": "para", "text": ...}
  {"type": "bullets", "items": [...]}
  {"type": "table", "header": [...], "rows": [[...]]}
  {"type": "page_break"}

Text may hold the markers [check] and [surveyor to decide]; the renderer highlights them. A block the module wrote
itself (fixed wording, not Claude's) may carry "fixed": True, so the [check] guard leaves its numbers alone (an Act's
year, a fixed section number). Every other block counts as AI-drafted and is guarded.
"""
import re

from .facts import CHECK, Known, guard

DECIDE = "[surveyor to decide]"
TYPES = ("title", "heading", "para", "bullets", "table", "page_break")

def title(text, **kw): return dict(type="title", text=text, **kw)
def heading(text, level=1, **kw): return dict(type="heading", level=level, text=text, **kw)
def para(text, **kw): return dict(type="para", text=text, **kw)
def bullets(items, **kw): return dict(type="bullets", items=list(items), **kw)
def table(header, rows, **kw): return dict(type="table", header=list(header), rows=[list(r) for r in rows], **kw)
def page_break(): return dict(type="page_break")

def validate(blocks):
    """Raise ValueError on a block the renderer cannot write."""
    for i, b in enumerate(blocks):
        t = b.get("type") if isinstance(b, dict) else None
        if t not in TYPES: raise ValueError(f"block {i}: unknown type {t!r}")
        if t in ("title", "heading", "para") and not isinstance(b.get("text"), str): raise ValueError(f"block {i}: {t} needs text")
        if t == "heading" and b.get("level", 1) not in (1, 2): raise ValueError(f"block {i}: heading level must be 1 or 2")
        if t == "bullets" and not isinstance(b.get("items"), list): raise ValueError(f"block {i}: bullets need items")
        if t == "table" and not isinstance(b.get("rows"), list): raise ValueError(f"block {i}: table needs rows")
    return blocks

def texts(b):
    """Every piece of text in one block."""
    t = b.get("type")
    if t in ("title", "heading", "para"): return [b.get("text") or ""]
    if t == "bullets": return [str(x) for x in b.get("items") or []]
    if t == "table": return [str(c) for c in b.get("header") or []] + [str(c) for r in b.get("rows") or [] for c in r]
    return []

def _map(b, fn):
    b = dict(b); t = b.get("type")
    if t in ("title", "heading", "para"): b["text"] = fn(b.get("text") or "")
    elif t == "bullets": b["items"] = [fn(str(x)) for x in b.get("items") or []]
    elif t == "table":
        b["header"] = [fn(str(c)) for c in b.get("header") or []]
        b["rows"] = [[fn(str(c)) for c in r] for r in b.get("rows") or []]
    return b

def guard_blocks(blocks, facts, extra=None, reference=""):
    """Run the [check] guard over every block that is not marked fixed. What the guard accepts: the facts, any extra
    inputs the module was given (e.g. the planning site check), the module's fixed REFERENCE text (statutes, policy
    editions) and the document's own section numbers, so 'section 4' cross-references pass."""
    own = " ".join(f"section {m.group(1)}" for b in blocks if b.get("type") == "heading"
                   for m in [re.match(r"\s*(\d+)\.", b.get("text") or "")] if m)
    k = Known({**facts, "_extra": extra or {}, "_reference": reference, "_sections": own})
    return [b if b.get("fixed") else _map(b, lambda s: guard(s, facts, k)) for b in blocks]

# A sentence, with any [...] marker kept whole (a [check: note] may hold full stops). Only those holding a check count.
_SENTENCE = re.compile(r"(?:\[[^\]]*\]|[^.!?\n\[]|\.(?=\d))+[.!?]?")
class _Sent:
    @staticmethod
    def finditer(s):
        return (m for m in _SENTENCE.finditer(s) if "[check" in m.group(0))
SENT = _Sent()

def checks(blocks):
    """-> the review list: each sentence (or cell) holding [check], with the heading it sits under, once each."""
    out, where = [], ""
    for b in blocks:
        if b.get("type") in ("title", "heading"): where = (b.get("text") or "").replace(CHECK, "").strip()
        for s in texts(b):
            for m in SENT.finditer(s):
                line = m.group(0).strip()
                if line:
                    item = f"{where}: {line}" if where and b.get("type") not in ("title", "heading") else line
                    if item not in out: out.append(item)
    return out

def decisions(blocks):
    """-> count of [surveyor to decide] markers."""
    return sum(s.count(DECIDE) for b in blocks for s in texts(b))

def ai_sections(blocks):
    """-> the headings whose sections hold AI-drafted (not fixed) text, in order. Text before any heading is 'Opening'."""
    out, where = [], "Opening"
    for b in blocks:
        if b.get("type") == "heading": where = b.get("text") or where; continue
        if b.get("type") in ("title", "page_break") or b.get("fixed"): continue
        if any(s.strip() for s in texts(b)) and where not in out: out.append(where)
    return out

"""
render.py - blocks -> a Word document, on the firm's house template when there is one.

render(blocks, template_docx, out) opens the template (keeping its styles, header, footer and letterhead), clears the
body and writes the blocks with the template's Title, Heading, Normal and List Bullet styles. Each [check] marker is
highlighted yellow and each [surveyor to decide] grey. Tables take the style of the template's own first table, else
"Table Grid". With no template the document is plain Arial; the result says so (render returns {"template": bool}).
"""
import re
from pathlib import Path

from docx import Document
from docx.enum.text import WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

from .blocks import DECIDE, validate
from .facts import CHECK

MARKS = re.compile(r"(\[check(?::[^\]]*)?\]|\[surveyor to decide\])")    # [check], [check: what to confirm]
HIGHLIGHT = {CHECK: WD_COLOR_INDEX.YELLOW, DECIDE: WD_COLOR_INDEX.GRAY_25}

def _style(doc, *names):
    for n in names:
        try: return doc.styles[n]
        except KeyError: continue
    return None

def write_runs(p, text):
    """Add `text` to paragraph p, splitting it on the markers so each marker is its own highlighted run."""
    for part in MARKS.split(text or ""):
        if not part: continue
        r = p.add_run(part)
        key = CHECK if part.startswith("[check") and part.endswith("]") else part
        if key in HIGHLIGHT: r.font.highlight_color = HIGHLIGHT[key]
    return p

def _clear_body(doc):
    """Remove everything in the body except the final section properties (which point at the header and footer).
    -> the style id of the template's first table, if it had one."""
    body = doc.element.body
    tstyle = None
    for el in list(body):
        if el.tag == qn("w:tbl") and tstyle is None:
            s = el.find(qn("w:tblPr") + "/" + qn("w:tblStyle"))
            if s is not None: tstyle = s.get(qn("w:val"))
        if el.tag != qn("w:sectPr"): body.remove(el)
    return tstyle

def _borders(table):
    """Plain single-line borders, for a template with no table style at all."""
    tblPr = table._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{edge}")
        for k, v in (("val", "single"), ("sz", "4"), ("space", "0"), ("color", "auto")): e.set(qn(f"w:{k}"), v)
        b.append(e)
    tblPr.append(b)

def _table_style(doc, style_id):
    if style_id:
        for s in doc.styles:
            if getattr(s, "style_id", None) == style_id: return s
    return _style(doc, "Table Grid")

def render(blocks, template_docx, out):
    validate(blocks)
    template_docx = Path(template_docx) if template_docx else None
    if template_docx and template_docx.exists():
        doc = Document(str(template_docx)); used = True
        tstyle_id = _clear_body(doc)
    else:
        doc = Document(); used = False; tstyle_id = None
        _clear_body(doc)
        normal = doc.styles["Normal"]; normal.font.name = "Arial"; normal.font.size = Pt(11)
        rpr = normal.element.get_or_add_rPr(); fonts = rpr.find(qn("w:rFonts"))
        if fonts is not None:
            for k in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"): fonts.set(qn(k), "Arial")
        for n in ("Title", "Heading 1", "Heading 2"):
            s = _style(doc, n)
            if s is not None: s.font.name = "Arial"
    st_title = _style(doc, "Title", "Heading 1")
    st_h = {1: _style(doc, "Heading 1"), 2: _style(doc, "Heading 2", "Heading 1")}
    st_normal = _style(doc, "Normal")
    st_bullet = _style(doc, "List Bullet", "List Paragraph")
    st_table = _table_style(doc, tstyle_id)
    for b in blocks:
        t = b["type"]
        if t == "title": write_runs(doc.add_paragraph(style=st_title), b["text"])
        elif t == "heading": write_runs(doc.add_paragraph(style=st_h[b.get("level", 1)]), b["text"])
        elif t == "para": write_runs(doc.add_paragraph(style=st_normal), b["text"])
        elif t == "bullets":
            for item in b["items"]:
                if st_bullet is not None and st_bullet.name == "List Bullet": write_runs(doc.add_paragraph(style=st_bullet), str(item))
                else: write_runs(doc.add_paragraph(style=st_bullet or st_normal), "• " + str(item))
        elif t == "table":
            header = [str(c) for c in b.get("header") or []]
            rows = [[str(c) for c in r] for r in b.get("rows") or []]
            ncols = max([len(header)] + [len(r) for r in rows] + [1])
            tbl = doc.add_table(rows=0, cols=ncols)
            if st_table is not None: tbl.style = st_table
            else: _borders(tbl)
            for i, r in enumerate(([header] if header else []) + rows):
                cells = tbl.add_row().cells
                for j in range(ncols):
                    p = cells[j].paragraphs[0]
                    write_runs(p, r[j] if j < len(r) else "")
                    if header and i == 0:
                        for run in p.runs: run.bold = True
            doc.add_paragraph(style=st_normal)      # a gap after the table
        elif t == "page_break": doc.add_page_break()
    out = Path(out); out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out))
    return {"template": used, "path": out}

def read_back(path):
    """-> [(style name, text)] for each body paragraph, and [[cell texts]] per table. For tests and quick checks."""
    doc = Document(str(path))
    return [(p.style.name if p.style is not None else "", p.text) for p in doc.paragraphs], \
           [[[c.text for c in r.cells] for r in t.rows] for t in doc.tables]

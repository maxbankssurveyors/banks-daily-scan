"""
render.py - Context File PDFs ("C12-3 Context File.pdf") from the Job cards tab of the register (ReportLab).
  card_pdf(row, client, path)        one Context File (the file saved in the job folder)
  pack_pdf(rows, clients, path, ...)  a grouped pack like the backlog review: cover, at a glance, then the cards
"""
import re, sys, datetime as dt
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # shared/ lives at the repo root
from xml.sax.saxutils import escape
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether, CondPageBreak
from common import d, uk, money
from shared.next_step import resolve

NAVY = colors.HexColor("#1F3864"); GREYBG = colors.HexColor("#F2F2F2"); LINE = colors.HexColor("#BFBFBF")
YEL = colors.HexColor("#FFF2CC"); REDBG = colors.HexColor("#F8CBAD")
PARTY = {"US": colors.HexColor("#C00000"), "CLIENT": colors.HexColor("#2E75B6"), "COUNCIL": colors.HexColor("#7030A0"),
         "THIRD PARTY": colors.HexColor("#BF8F00"), "UNCLEAR": colors.HexColor("#7F7F7F")}
CHIP = {"FILE": "#548235", "LUKE": "#1F3864", "JESS": "#C55A11", "MONDAY": "#7030A0", "TRACKER": "#2E75B6", "NOTE": "#7F7F7F", "EMAIL": "#7F7F7F"}
S = dict(
    ref=ParagraphStyle("ref", fontName="Helvetica-Bold", fontSize=16, leading=19, textColor=NAVY),
    sub=ParagraphStyle("sub", fontName="Helvetica", fontSize=10.5, leading=13),
    lab=ParagraphStyle("lab", fontName="Helvetica-Bold", fontSize=7.5, leading=9.5, textColor=colors.HexColor("#595959")),
    txt=ParagraphStyle("txt", fontName="Helvetica", fontSize=9, leading=11.5),
    small=ParagraphStyle("small", fontName="Helvetica", fontSize=8, leading=10),
    chip=ParagraphStyle("chip", fontName="Helvetica-Bold", fontSize=7, leading=9, textColor=colors.white, alignment=1),
    bar=ParagraphStyle("bar", fontName="Helvetica-Bold", fontSize=9.5, leading=12, textColor=colors.white),
    h1=ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=18, leading=22, textColor=NAVY, spaceAfter=6),
    h2=ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=NAVY, spaceBefore=6, spaceAfter=4),
)
W = A4[0] - 30 * mm

def P(text, style="txt"): return Paragraph(escape(str(text or "")).replace("\n", "<br/>"), S[style])

def party_of(waiting):
    w = str(waiting or "").upper()
    for p in ("THIRD PARTY", "COUNCIL", "CLIENT", "US", "UNCLEAR"):
        if w.startswith(p): return p
    for p in ("THIRD PARTY", "COUNCIL", "CLIENT"):
        if p in w: return p
    return "US" if w.startswith("US") else "UNCLEAR"

def _header(title):
    def draw(c, doc):
        c.saveState()
        c.setFillColor(NAVY); c.setFont("Helvetica-Bold", 13); c.drawString(15 * mm, A4[1] - 14 * mm, "BANKS")
        c.setFont("Helvetica", 8.5); c.drawString(33 * mm, A4[1] - 14 * mm, "CHARTERED SURVEYORS  ·  " + title)
        c.setFillColor(colors.HexColor("#C00000")); c.drawRightString(A4[0] - 15 * mm, A4[1] - 14 * mm, "Internal – not for clients")
        c.setStrokeColor(NAVY); c.line(15 * mm, A4[1] - 16 * mm, A4[0] - 15 * mm, A4[1] - 16 * mm)
        c.setFillColor(colors.HexColor("#7F7F7F")); c.setFont("Helvetica", 7)
        c.drawString(15 * mm, 9 * mm, "From the Banks Client Register (Job cards tab): SharePoint files, Luke's and Jessica's mailboxes, Monday.com and the Planning Tracker.")
        c.drawRightString(A4[0] - 15 * mm, 9 * mm, f"Page {doc.page}")
        c.restoreState()
    return draw

# ---- the card, written for someone on their first day (Maxwell, 3 Dec 2026) ----
# Order: what this job is -> where it's up to -> what we've done -> what we're waiting for -> what happens next ->
# watch out -> who's who -> words on this card; then the full history and reference numbers for anyone who wants detail.
ACCENT = colors.HexColor("#DEEAF6"); ACCENT_LINE = colors.HexColor("#2E75B6"); RED = colors.HexColor("#C00000"); MUTED = colors.HexColor("#595959")
R = dict(
    title=ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=17, leading=21, textColor=NAVY),
    meta=ParagraphStyle("meta", fontName="Helvetica", fontSize=10, leading=13, textColor=MUTED),
    sec=ParagraphStyle("sec", fontName="Helvetica-Bold", fontSize=11.5, leading=14, textColor=NAVY, spaceBefore=9, spaceAfter=3),
    body=ParagraphStyle("body", fontName="Helvetica", fontSize=10.5, leading=14),
    bullet=ParagraphStyle("bullet", fontName="Helvetica", fontSize=10.5, leading=14, leftIndent=12, bulletIndent=2),
    step=ParagraphStyle("step", fontName="Helvetica", fontSize=8.5, leading=10.5, alignment=1),
    stepnow=ParagraphStyle("stepnow", fontName="Helvetica-Bold", fontSize=8.5, leading=10.5, alignment=1, textColor=colors.white),
    small=ParagraphStyle("small2", fontName="Helvetica", fontSize=8.5, leading=11, textColor=MUTED),
    hist=ParagraphStyle("hist", fontName="Helvetica", fontSize=8.5, leading=11),
)
SOURCE = {"FILE": "File saved", "LUKE": "Email – Luke", "JESS": "Email – Jessica", "MONDAY": "Monday.com", "TRACKER": "Planning tracker",
          "NOTE": "Note", "EMAIL": "Email"}
CONFIDENCE = {"high": "The evidence is clear and recent.", "medium": "Check dates before acting on them.",
              "low": "There is little evidence: check with the surveyor before acting."}

def _e(t): return escape(str(t or "")).replace("\n", "<br/>")

def _lines(v): return [l.strip() for l in str(v or "").splitlines() if l.strip()]

def _job_name(row):
    name = str(row.get("Job in short") or "").strip()
    if name: return name
    job = re.sub(r"^C\d+-\d+\s*-\s*", "", str(row.get("Job") or "")).strip()
    return re.sub(r"\s*\(.*\)\s*$", "", job) or str(row.get("Service") or "Job")

def _step_strip(lines):
    cells, style = [], [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
    for i, line in enumerate(lines[:7]):
        status, _, text = line.partition(": ")
        status = status.lower()
        if status == "now":
            cells.append(Paragraph("<font size=7>NOW</font><br/>" + _e(text), R["stepnow"])); style += [("BACKGROUND", (i, 0), (i, 0), NAVY)]
        elif status == "done":
            cells.append(Paragraph("<font size=7 color='#595959'>DONE</font><br/>" + _e(text), R["step"])); style += [("BACKGROUND", (i, 0), (i, 0), GREYBG)]
        else:
            cells.append(Paragraph("<font size=7 color='#595959'>TO COME</font><br/>" + _e(text), R["step"])); style += [("BOX", (i, 0), (i, 0), 0.5, LINE)]
    if not cells: return None
    gap = 2
    return Table([cells], colWidths=[(W - gap * (len(cells) - 1)) / len(cells)] * len(cells), style=style + [("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)])

# ---- the Context File (Maxwell, 9 Dec 2026) ----
# Page 1, in this order: the job reference (big), the stages chart, WHAT WE NEED TO DO NEXT, the timeline of every
# point of contact (colour and label by kind), and "In plain English", the client's story. Page 2 on: everything else.
# Look: the firm's colourway (design-system/banks-chartered-surveyors/MASTER.md, as on the job board and website):
# navy letterhead with a tan rule, indigo headings, plum text, tan accent, Calibri (Carlito on the server).
import os
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Flowable, KeepInFrame
PAGE1_H = A4[1] - 24 * mm - 15 * mm - 14   # page 1's frame: top and bottom margins, frame padding

C_NAVY = colors.HexColor("#170E45"); C_INDIGO = colors.HexColor("#141D77"); C_PLUM = colors.HexColor("#281A39")
C_MUTED = colors.HexColor("#5B5068"); C_TAN = colors.HexColor("#867760"); C_TAN_DARK = colors.HexColor("#6F6350")
C_TAN_LIGHT = colors.HexColor("#A39580"); C_LINE = colors.HexColor("#DCD8E2"); C_NOTE = colors.HexColor("#ECE8E1")
C_SOFT = colors.HexColor("#F1EFF4"); C_ERROR = colors.HexColor("#B42318"); C_ONNAVY = colors.HexColor("#D9D4E8")


def _fonts():
    """Calibri on Windows, Carlito (metric-compatible, apt fonts-crosextra-carlito) on the server, else Helvetica."""
    for reg, bold, ital in (("C:/Windows/Fonts/calibri.ttf", "C:/Windows/Fonts/calibrib.ttf", "C:/Windows/Fonts/calibrii.ttf"),
                            ("/usr/share/fonts/truetype/crosextra/Carlito-Regular.ttf", "/usr/share/fonts/truetype/crosextra/Carlito-Bold.ttf",
                             "/usr/share/fonts/truetype/crosextra/Carlito-Italic.ttf")):
        if all(os.path.exists(p) for p in (reg, bold, ital)):
            try:
                pdfmetrics.registerFont(TTFont("Brand", reg)); pdfmetrics.registerFont(TTFont("Brand-Bold", bold))
                pdfmetrics.registerFont(TTFont("Brand-Italic", ital))
                pdfmetrics.registerFontFamily("Brand", normal="Brand", bold="Brand-Bold", italic="Brand-Italic", boldItalic="Brand-Bold")
                return "Brand", "Brand-Bold"
            except Exception:
                pass
    return "Helvetica", "Helvetica-Bold"


F, FB = _fonts()
X = dict(
    ref=ParagraphStyle("xref", fontName=FB, fontSize=40, leading=42, textColor=C_INDIGO),
    title=ParagraphStyle("xtitle", fontName=FB, fontSize=16, leading=19, textColor=C_PLUM),
    meta=ParagraphStyle("xmeta", fontName=F, fontSize=10.5, leading=14, textColor=C_MUTED),
    label=ParagraphStyle("xlabel", fontName=FB, fontSize=9, leading=11, textColor=C_TAN_DARK),
    h=ParagraphStyle("xh", fontName=FB, fontSize=14, leading=17, textColor=C_INDIGO, spaceBefore=10, spaceAfter=4),
    boxhead=ParagraphStyle("xbh", fontName=FB, fontSize=14, leading=16, textColor=colors.white),
    action=ParagraphStyle("xact", fontName=FB, fontSize=14, leading=17.5, textColor=C_PLUM),
    ctx=ParagraphStyle("xctx", fontName=F, fontSize=9.5, leading=12.2, textColor=C_MUTED),
    body=ParagraphStyle("xbody", fontName=F, fontSize=10.5, leading=14, textColor=C_PLUM, bulletIndent=2, leftIndent=0),
    story=ParagraphStyle("xstory", fontName=F, fontSize=10.5, leading=14, textColor=C_PLUM),
    small=ParagraphStyle("xsmall", fontName=F, fontSize=9, leading=12, textColor=C_MUTED),
    tl=ParagraphStyle("xtl", fontName=F, fontSize=9.5, leading=12, textColor=C_PLUM),
    tldate=ParagraphStyle("xtld", fontName=FB, fontSize=9, leading=12, textColor=C_PLUM),
    kicker=ParagraphStyle("xkick", fontName=FB, fontSize=8.5, leading=10, textColor=C_TAN_LIGHT),
    kicker2=ParagraphStyle("xkick2", fontName=FB, fontSize=8.5, leading=10, textColor=C_TAN_DARK),
    hero=ParagraphStyle("xhero", fontName=FB, fontSize=15, leading=18, textColor=colors.white),
    duelab=ParagraphStyle("xduel", fontName=FB, fontSize=7.5, leading=9, textColor=colors.white, alignment=1),
    dueval=ParagraphStyle("xduev", fontName=FB, fontSize=13, leading=15, textColor=colors.white, alignment=1),
    why=ParagraphStyle("xwhy", fontName=F, fontSize=10, leading=13, textColor=C_PLUM),
    howtxt=ParagraphStyle("xhow", fontName=F, fontSize=10, leading=13, textColor=C_PLUM),
    keydate=ParagraphStyle("xkd", fontName=F, fontSize=9.5, leading=12.5, textColor=C_INDIGO),
    keydate_late=ParagraphStyle("xkdl", fontName=F, fontSize=9.5, leading=12.5, textColor=C_ERROR),
    contact=ParagraphStyle("xcontact", fontName=F, fontSize=9, leading=11.5, textColor=C_MUTED),
    pill=ParagraphStyle("xpill", fontName=FB, fontSize=7.5, leading=9, textColor=colors.white, alignment=1),
    stepn=ParagraphStyle("xstepn", fontName=FB, fontSize=8, leading=10, alignment=1),
    step=ParagraphStyle("xstep", fontName=F, fontSize=9, leading=11, alignment=1, textColor=C_PLUM),
    stepnow=ParagraphStyle("xstepnow", fontName=FB, fontSize=9, leading=11, alignment=1, textColor=colors.white),
)
# the timeline's kinds of contact: each a colour AND a word, never colour alone. White text on each is 4.5:1 or more.
KIND = {"CALL": ("Call", "#0F6E66"), "EMAIL": ("Email", "#141D77"), "FILE": ("File", "#6F6350"), "MONDAY": ("Monday", "#6B2E8F"),
        "TRACKER": ("Council", "#9A4A00"), "INVOICE": ("Invoice", "#1E6B34"), "VISIT": ("Visit", "#8A1C4A"), "NOTE": ("Note", "#5B5068")}
KIND_ALIAS = {"LUKE": "EMAIL", "JESS": "EMAIL", "MAIL": "EMAIL", "PLANNING": "TRACKER", "COUNCIL": "TRACKER", "MEETING": "VISIT"}


def _x(t, style="body"): return Paragraph(_e(t), X[style])


def _kind(src):
    k = str(src or "NOTE").strip().upper()
    k = KIND_ALIAS.get(k, k)
    return k if k in KIND else "NOTE"


def _timeline(row):
    out = []
    for line in _lines(row.get("Card timeline")):
        parts = [p.strip() for p in line.split(" · ", 2)]
        if len(parts) < 3: parts = ["", "NOTE", line]
        out.append((parts[0], _kind(parts[1]), parts[2]))
    return out


SOURCE_NOTE = {"staff": "Set by staff on the master spreadsheet.", "next": "From the job's standard steps.", "monday": "From the job's standard steps."}

def _next_step(row, job, chain, today):
    """-> (action, context, by, [how], done_when) or None: the ONE next step (after it we normally wait for someone).
    The shared resolver decides it (the same step the board shows). Only when the job card leads does the card's own
    detail (context, how, done when) show; any other step is the resolver's text with a note saying where it came from.
    With no Jobs row (job is None) the card row alone is used, as before."""
    if job is None: return _card_step(row)
    r = resolve(job, row, chain or {}, today)
    if not r["text"]: return None
    if r["source"] == "card": return _card_step(row, r["text"])
    return (r["text"], SOURCE_NOTE.get(r["source"], ""), "", [], "")

def _card_step(row, action=None):
    """The card's own rich step. A format 2 card (no Next steps column) falls back to "Next action" with the name taken off."""
    if row.get("Override: next action"): return (str(row["Override: next action"]), "Set by staff on the master spreadsheet.", "", [], "")
    detail = _lines(row.get("Next steps (Context File)"))
    if detail:
        a, c, b, h, dw = (detail[0].split(" ¦ ") + [""] * 5)[:5]
        return (action or a), c, b, [x.strip() for x in h.split(" · ") if x.strip()], dw
    for l in _lines(row.get("Next action"))[:1]:
        m = re.match(r"^\d+\.\s*([^:]{1,40}):\s*(.*?)(?:\s*\(by ([^)]+)\))?$", l)
        return (action or m.group(2), "", m.group(3) or "", [], "") if m else (action or l, "", "", [], "")
    return (action, "", "", [], "") if action else None


class Num(Flowable):
    """A navy disc with a white step number (the How checklist)."""
    def __init__(self, n): super().__init__(); self.n = n
    def wrap(self, aw, ah): return 6 * mm, 5.2 * mm
    def draw(self):
        c = self.canv; c.setFillColor(C_INDIGO); c.circle(2.6 * mm, 2.4 * mm, 2.6 * mm, stroke=0, fill=1)
        c.setFillColor(colors.white); c.setFont(FB, 8.5); c.drawCentredString(2.6 * mm, 1.5 * mm, str(self.n))


class Stages(Flowable):
    """Every stage of the job as a row of boxes joined by arrows: done (tan tick), now (navy), still to come (outline),
    with "Stage 3 of 6" and a progress bar under them."""
    def __init__(self, steps, width):
        super().__init__()
        self.steps, self.width = steps[:8], width
        self.box_h = 19 * mm

    def wrap(self, aw, ah):
        return self.width, self.box_h + 11 * mm

    def draw(self):
        c, n = self.canv, len(self.steps)
        gap = 5 * mm
        bw = (self.width - gap * (n - 1)) / n
        y0 = 9 * mm
        for i, (status, text, date) in enumerate(self.steps):
            x = i * (bw + gap)
            if status == "now":
                c.setFillColor(C_NAVY); c.setStrokeColor(C_NAVY); fill, style, tag, tagc = 1, X["stepnow"], "NOW", C_TAN_LIGHT
            elif status == "done":
                c.setFillColor(C_NOTE); c.setStrokeColor(C_TAN); fill, style, tag, tagc = 1, X["step"], "DONE", C_TAN_DARK
            else:
                c.setFillColor(colors.white); c.setStrokeColor(colors.HexColor("#C3BDCD")); fill, style, tag, tagc = 1, X["step"], "TO DO", C_MUTED
            c.setLineWidth(1); c.setDash(2, 2) if status not in ("now", "done") else c.setDash()
            c.roundRect(x, y0, bw, self.box_h, 3 * mm, stroke=1, fill=fill); c.setDash()
            # number disc, top-left
            c.setFillColor(C_TAN if status == "done" else (C_TAN_LIGHT if status == "now" else colors.white))
            c.setStrokeColor(C_TAN if status != "next" else colors.HexColor("#C3BDCD"))
            c.circle(x + 4.2 * mm, y0 + self.box_h - 4.2 * mm, 2.6 * mm, stroke=1, fill=1)
            cx, cy = x + 4.2 * mm, y0 + self.box_h - 4.2 * mm
            if status == "done":   # a drawn tick
                c.setStrokeColor(colors.white); c.setLineWidth(1.3)
                c.line(cx - 1.3 * mm, cy, cx - 0.3 * mm, cy - 1.0 * mm); c.line(cx - 0.3 * mm, cy - 1.0 * mm, cx + 1.4 * mm, cy + 1.1 * mm)
                c.setLineWidth(1)
            else:
                c.setFillColor(colors.white if status == "now" else C_MUTED); c.setFont(FB, 8)
                c.drawCentredString(cx, cy - 0.9 * mm, str(i + 1))
            c.setFillColor(tagc); c.setFont(FB, 6.5); c.drawRightString(x + bw - 2.5 * mm, y0 + self.box_h - 5 * mm, tag)
            label = _e(text) + (f"<br/><font size=7.5 color='{'#D9D4E8' if status == 'now' else '#5B5068'}'>{_e(date)}</font>" if date else "")
            p = Paragraph(label, style)
            _, ph = p.wrap(bw - 3 * mm, self.box_h)
            if ph > self.box_h - 7 * mm:   # a long stage name: smaller type so it stays inside its box
                p = Paragraph(label, ParagraphStyle("s2", parent=style, fontSize=7.5, leading=8.8)); _, ph = p.wrap(bw - 3 * mm, self.box_h)
            p.drawOn(c, x + 1.5 * mm, y0 + (self.box_h - 7 * mm - ph) / 2 + 0.5 * mm)
            if i < n - 1:   # arrow to the next stage
                ax, ay = x + bw + 0.8 * mm, y0 + self.box_h / 2
                c.setFillColor(C_TAN if status == "done" else colors.HexColor("#C3BDCD"))
                pth = c.beginPath(); pth.moveTo(ax, ay + 2 * mm); pth.lineTo(ax + gap - 1.6 * mm, ay); pth.lineTo(ax, ay - 2 * mm); pth.close()
                c.drawPath(pth, stroke=0, fill=1)
        done = sum(1 for s in self.steps if s[0] == "done")
        now = next((i for i, s in enumerate(self.steps) if s[0] == "now"), None)
        at = (now + 1) if now is not None else done
        c.setFillColor(C_LINE); c.roundRect(0, 2.2 * mm, self.width, 2.2 * mm, 1.1 * mm, stroke=0, fill=1)
        c.setFillColor(C_TAN); c.roundRect(0, 2.2 * mm, max(self.width * (done + (0.5 if now is not None else 0)) / max(n, 1), 2.2 * mm), 2.2 * mm, 1.1 * mm, stroke=0, fill=1)
        c.setFillColor(C_MUTED); c.setFont(F, 8.5)
        c.drawRightString(self.width, -1.2 * mm, f"Stage {at} of {n}  ·  {done} done, {n - done - (1 if now is not None else 0)} still to come")


def _steps(row):
    out = []
    for l in _lines(row.get("Steps")):
        status, _, text = l.partition(": ")
        m = re.match(r"^(.*?)\s*\(([^()]*)\)\s*$", text)
        out.append((status.strip().lower() if status.strip().lower() in ("done", "now") else "next", m.group(1) if m else text, m.group(2) if m else ""))
    return out


def _pill(kind):
    word, col = KIND[kind]
    return Table([[Paragraph(word.upper(), X["pill"])]], colWidths=[17 * mm],
                 style=[("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(col)), ("ROUNDEDCORNERS", [6, 6, 6, 6]),
                        ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2), ("LEFTPADDING", (0, 0), (-1, -1), 1), ("RIGHTPADDING", (0, 0), (-1, -1), 1)])


def _timeline_table(items, today):
    data, style = [], [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                       ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5)]
    for i, (date, kind, text) in enumerate(items):
        col = colors.HexColor(KIND[kind][1])
        future = (d(date) or dt.date.min) > today
        data.append([Paragraph(_e(date) + ("<br/><font size=7.5 color='#5B5068'>to come</font>" if future else ""), X["tldate"]), _pill(kind), Paragraph(_e(text), X["tl"])])
        style += [("LINEBEFORE", (2, i), (2, i), 2.2, col), ("LINEBELOW", (0, i), (-1, i), 0.4, C_LINE)]
        if future: style += [("BACKGROUND", (0, i), (-1, i), C_SOFT)]
    return Table(data, colWidths=[24 * mm, 20 * mm, W - 44 * mm], style=style, repeatRows=0, splitByRow=1)


def _legend(kinds):
    cells = [_pill(k) for k in KIND if k in kinds]
    if not cells: return None
    return Table([cells], colWidths=[19 * mm] * len(cells), hAlign="RIGHT", style=[("LEFTPADDING", (0, 0), (-1, -1), 1), ("RIGHTPADDING", (0, 0), (-1, -1), 1)])


def _section_head(title, right=None):
    left = Paragraph(_e(title).upper(), X["label"])
    if right is None: return [Spacer(1, 7), left, Spacer(1, 3)]
    return [Spacer(1, 7), Table([[left, right]], colWidths=[W * 0.35, W * 0.65], style=[("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
                                ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]), Spacer(1, 3)]


def card_flow(row, client, job=None, chain=None):
    ref = str(row.get("Job ref") or "")
    today = d(row.get("Card updated")) or dt.date.today()
    out = []
    # 1. the job reference, big, top left; what the job is beside it
    meta = [str(row.get("Client") or "")]
    if money(row.get("Fee £")): meta.append("Fee " + money(row.get("Fee £")))
    if row.get("Deadline"): meta.append("Deadline " + uk(d(row.get("Deadline"))) if d(row.get("Deadline")) else "")
    right = [Paragraph(_e(_job_name(row)), X["title"]), Spacer(1, 2), Paragraph(_e("  ·  ".join(m for m in meta if m)), X["meta"])]
    # the client's basic details, small, under the job's name (from the Clients tab of the master)
    phone, email, addr = (str(client.get(k) or "").strip() for k in ("Phone", "Email", "Address"))
    contact = "  ·  ".join(x for x in (phone, email) if x)
    if contact or addr:
        right += [Spacer(1, 3), Paragraph(" <br/>".join(_e(x) for x in (contact, addr) if x), X["contact"])]
    out.append(Table([[Paragraph(_e(ref), X["ref"]), right]], colWidths=[62 * mm, W - 62 * mm],
                     style=[("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                            ("LINEBEFORE", (1, 0), (1, 0), 1.5, C_TAN), ("LEFTPADDING", (1, 0), (1, 0), 10)]))
    if row.get("Human note"):
        out += [Spacer(1, 6), Table([[Paragraph("<b>Note from staff:</b> " + _e(row["Human note"]), X["body"])]], colWidths=[W],
                                    style=[("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFF2CC")), ("LEFTPADDING", (0, 0), (-1, -1), 8),
                                           ("ROUNDEDCORNERS", [6, 6, 6, 6])])]
    # 2. where we are: every stage of the job
    steps = _steps(row)
    if steps:
        out += _section_head("Where we are") + [Stages(steps, W)]
        if row.get("Where it's at"): out += [Spacer(1, 6), _x(row["Where it's at"], "ctx")]
    # 3. WHAT WE NEED TO DO NEXT: one step, as a card. Navy top with the step itself and its due date; then
    # "Why now" beside a numbered "How" checklist; then a tan strip with "Done when" and the key date.
    nxt = _next_step(row, job, chain, today)
    key = str(row.get("Deadline note") or "")
    if nxt:
        a, c_, b, how, done_when = nxt
        done_when = re.sub(r"^done when\s*", "", done_when.strip(), flags=re.I)
        done_when = done_when[:1].upper() + done_when[1:]
        due = Table([[Paragraph("DUE", X["duelab"])], [Paragraph(_e(b or "Now"), X["dueval"])]], colWidths=[30 * mm],
                    style=[("BACKGROUND", (0, 0), (-1, -1), C_TAN), ("ROUNDEDCORNERS", [8, 8, 8, 8]), ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                           ("TOPPADDING", (0, 0), (-1, 0), 5), ("BOTTOMPADDING", (0, -1), (-1, -1), 6), ("TOPPADDING", (0, 1), (-1, 1), 0),
                           ("BOTTOMPADDING", (0, 0), (-1, 0), 0)])
        hero = Table([[[Paragraph("WHAT WE NEED TO DO NEXT", X["kicker"]), Spacer(1, 4), Paragraph(_e(a), X["hero"])], due]],
                     colWidths=[W - 42 * mm, 42 * mm],
                     style=[("BACKGROUND", (0, 0), (-1, -1), C_NAVY), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                            ("LEFTPADDING", (0, 0), (0, 0), 14), ("RIGHTPADDING", (1, 0), (1, 0), 12), ("TOPPADDING", (0, 0), (-1, -1), 11),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 12), ("LINEBELOW", (0, 0), (-1, 0), 3, C_TAN)])
        steps_ = []
        for i, h in enumerate(how, 1):
            steps_.append([Num(i), Paragraph(_e(h), X["howtxt"])])
        how_t = Table(steps_, colWidths=[8 * mm, None], style=[("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                                               ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                                                               ("TOPPADDING", (0, 0), (-1, -1), 0)]) if steps_ else Spacer(1, 1)
        left = [Paragraph("WHY NOW", X["kicker2"]), Spacer(1, 3), Paragraph(_e(c_ or "–"), X["why"])]
        right = [Paragraph("HOW", X["kicker2"]), Spacer(1, 4), how_t]
        mid = Table([[left, right]], colWidths=[W * 0.40, W * 0.60],
                    style=[("VALIGN", (0, 0), (-1, -1), "TOP"), ("BACKGROUND", (0, 0), (-1, -1), colors.white),
                           ("LEFTPADDING", (0, 0), (-1, -1), 14), ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                           ("TOPPADDING", (0, 0), (-1, -1), 11), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                           ("LINEAFTER", (0, 0), (0, 0), 0.8, C_LINE)])
        foot_l = [Paragraph("<font color='#1E6B34'>✔</font>  DONE WHEN" if F != "Helvetica" else "DONE WHEN", X["kicker2"]), Spacer(1, 2),
                  Paragraph(_e(done_when or "–"), X["why"])]
        foot_r = Paragraph(f"<b>KEY DATE</b><br/>{_e(key)}", X["keydate_late" if "passed" in key else "keydate"]) if key else Spacer(1, 1)
        foot = Table([[foot_l, foot_r]], colWidths=[W * 0.66, W * 0.34],
                     style=[("BACKGROUND", (0, 0), (-1, -1), C_NOTE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("LEFTPADDING", (0, 0), (-1, -1), 14), ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                            ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
                            ("LINEBEFORE", (1, 0), (1, 0), 0.8, C_TAN_LIGHT)])
        card = Table([[hero], [mid], [foot]], colWidths=[W],
                     style=[("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 0), ("BOX", (0, 0), (-1, -1), 0.8, C_NAVY), ("ROUNDEDCORNERS", [10, 10, 10, 10])])
    else:
        card = Table([[Paragraph("WHAT WE NEED TO DO NEXT", X["kicker"])], [_x("Nothing is written down yet: check the job folder and the latest emails.", "ctx")]],
                     colWidths=[W], style=[("BACKGROUND", (0, 0), (-1, 0), C_NAVY), ("LEFTPADDING", (0, 0), (-1, -1), 14),
                                           ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8), ("ROUNDEDCORNERS", [10, 10, 10, 10])])
    out += [Spacer(1, 10), card]
    # 4. the timeline: the newest points of contact (all of them on page 2)
    tl = _timeline(row)
    story = row.get("Client story") or row.get("In plain English")
    tail = []   # 5. in plain English: the client's story
    if story:
        tail = _section_head("In plain English") + [Table([[Paragraph(_e(story), X["story"])]], colWidths=[W],
                                                          style=[("BACKGROUND", (0, 0), (-1, -1), C_NOTE), ("LINEBEFORE", (0, 0), (0, -1), 3, C_TAN),
                                                                 ("LEFTPADDING", (0, 0), (-1, -1), 12), ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                                                                 ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)])]
    # the whole timeline, every point of contact (Maxwell, 9 Dec 2026); a long one runs on to page 2, the story after it
    mid = (_section_head("Timeline", _legend({k for _, k, _ in tl})) + [_timeline_table(tl, today)]) if tl else []
    out += mid + tail
    # page 1 holds everything up to "In plain English", always (Maxwell, 9 Dec 2026): shrunk to fit only when too long
    for f in out:
        if isinstance(f, Table): f.hAlign = "LEFT"   # stays lined up with the headings when shrunk
    out = [KeepInFrame(W, PAGE1_H, out, mode="shrink", hAlign="LEFT"), PageBreak()]
    # ---- page 2 on: everything else, plain and readable ----
    out.append(Paragraph(_e(f"{ref} – more context"), X["h"]))
    if row.get("Client story") and row.get("In plain English"): out += [Paragraph("What this job is", X["h"]), _x(row["In plain English"])]
    watch = _lines(row.get("Watch out")) + ([str(row["Register correction"])] if row.get("Register correction") else [])
    if watch: out += [Paragraph("Watch out", X["h"])] + [Paragraph("<font color='#B42318'><b>!</b></font>  " + _e(l), X["body"]) for l in watch]
    whos = _lines(row.get("Who's who"))
    if whos:
        data = []
        for l in whos:
            name, _, rest = l.partition(" – ")
            data.append([Paragraph(f"<b>{_e(name)}</b>", X["tl"]), Paragraph(_e(rest), X["tl"])])
        out += [Paragraph("Who's who", X["h"]), Table(data, colWidths=[W * 0.34, W * 0.66],
                style=[("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, C_LINE), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                       ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)])]
    terms = _lines(row.get("Terms explained"))
    if terms: out += [Paragraph("Words in this file", X["h"])] + [Paragraph(f"<b>{_e(t.partition(': ')[0])}</b> – {_e(t.partition(': ')[2])}", X["tl"]) for t in terms]
    refs = _lines(row.get("Reference numbers"))
    cl = " · ".join(x for x in [client.get("Address"), client.get("Phone"), client.get("Email")] if x)
    if refs or cl:
        out += [Paragraph("Reference numbers and contact details", X["h"])] + [_x(l, "tl") for l in refs + ([f"Client: {cl}"] if cl else [])]
    conf = str(row.get("Confidence") or "").lower()
    out += [Spacer(1, 12), _x(f"Written {uk(today)} from the job's emails, calls, files and Monday.com. {CONFIDENCE.get(conf, '')} "
                              "To correct it, type in the yellow columns of the Job cards tab on the master spreadsheet.", "small")]
    real_checks = [l for l in _lines(row.get("Checks")) if not l.startswith("wording:")]
    if real_checks:
        out += [Spacer(1, 3), Paragraph("<b>Points for staff to double-check:</b> " + _e("; ".join(real_checks)), X["small"])]
    return out


def _file_header(ref):
    def draw(c, doc):
        c.saveState()
        top = A4[1]
        if doc.page == 1:   # the letterhead band
            c.setFillColor(C_NAVY); c.rect(0, top - 17 * mm, A4[0], 17 * mm, stroke=0, fill=1)
            c.setFillColor(C_TAN); c.rect(0, top - 18.2 * mm, A4[0], 1.2 * mm, stroke=0, fill=1)
            c.setFillColor(colors.white); c.setFont(FB, 17); c.drawString(15 * mm, top - 10.5 * mm, "BANKS")
            c.setFillColor(C_TAN_LIGHT); c.setFont(F, 7.5); c.drawString(15 * mm, top - 14 * mm, "CHARTERED SURVEYORS")
            c.setFillColor(C_ONNAVY); c.setFont(FB, 11); c.drawRightString(A4[0] - 15 * mm, top - 9.5 * mm, "Context File")
            c.setFont(F, 8); c.drawRightString(A4[0] - 15 * mm, top - 13.5 * mm, "Internal – not for clients")
        else:
            c.setFillColor(C_INDIGO); c.setFont(FB, 9); c.drawString(15 * mm, top - 11 * mm, f"{ref} Context File")
            c.setFillColor(C_MUTED); c.setFont(F, 8); c.drawRightString(A4[0] - 15 * mm, top - 11 * mm, "Banks Chartered Surveyors · Internal – not for clients")
            c.setStrokeColor(C_LINE); c.line(15 * mm, top - 13 * mm, A4[0] - 15 * mm, top - 13 * mm)
        c.setFillColor(C_MUTED); c.setFont(F, 7.5)
        c.drawString(15 * mm, 9 * mm, f"{ref} Context File · from the master spreadsheet, job folders, emails, calls, Monday.com and the Planning Tracker")
        c.drawRightString(A4[0] - 15 * mm, 9 * mm, f"Page {doc.page}")
        c.restoreState()
    return draw


def card_pdf(row, client, path, job=None, chain=None):
    ref = row.get("Job ref")
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=24 * mm, bottomMargin=15 * mm,
                            title=f"{ref} Context File", author="Banks Chartered Surveyors")
    hdr = _file_header(ref)
    doc.build(card_flow(row, client, job, chain), onFirstPage=hdr, onLaterPages=hdr)

GROUPS = [("1. Overdue and in our court", "Past the deadline and waiting on us. These carry the most risk to client relationships."),
          ("2. Our court: work to progress", "Waiting on us, not yet past a deadline."),
          ("3. Waiting on others: chase", "Waiting on the client, the council or another firm. Chase when due."),
          ("4. Unclear: check the folder", "The evidence does not show who has the next move.")]

def group_of(row, today):
    p = party_of(row.get("Override: waiting on") or row.get("Waiting on"))
    dl = d(row.get("Deadline"))
    if p == "US" and dl and dl < today: return 0
    if p == "US": return 1
    if p in ("CLIENT", "COUNCIL", "THIRD PARTY"): return 2
    return 3

def _overview_step(row, jobs, chain, today):
    """The At a glance line: the same step the card shows."""
    job = (jobs or {}).get(str(row.get("Job ref") or ""))
    if job is None: return row.get("Override: next action") or row.get("Next action")
    n = _next_step(row, job, chain, today)
    return n[0] if n else ""

def pack_pdf(rows, clients, path, title=None, today=None, jobs=None, chain=None):
    today = today or dt.date.today()
    title = title or f"Job cards – {uk(today)}"
    grouped = [[] for _ in GROUPS]
    for r in rows: grouped[group_of(r, today)].append(r)
    for g in grouped: g.sort(key=lambda r: (d(r.get("Deadline")) or dt.date(2100, 1, 1)))
    flow = [P(title, "h1"), P(f"{len(rows)} jobs. Prepared {uk(today)}. Grouped by who has the next move, most pressing first.", "sub"), Spacer(1, 8)]
    fees = lambda g: sum(float(r.get("Fee £") or 0) for r in g if str(r.get("Fee £") or "").replace(".", "").isdigit())
    flow.append(Table([[P(n.split(". ", 1)[1], "small") for n, _ in GROUPS], [P(str(len(g)), "h1") for g in grouped],
                       [P("Fees recorded: " + (money(fees(g)) or "£0"), "small") for g in grouped]], colWidths=[W / 4] * 4,
                      style=[("BOX", (0, 0), (-1, -1), 0.5, LINE), ("INNERGRID", (0, 0), (-1, -1), 0.25, LINE), ("BACKGROUND", (0, 0), (-1, 0), GREYBG)]))
    flow += [Spacer(1, 10), P("At a glance", "h2")]
    head = [P(h, "lab") for h in ("Ref", "Client", "Job", "Fee", "Next action")]
    for gi, (name, _) in enumerate(GROUPS):
        if not grouped[gi]: continue
        data = [head] + [[P(r.get("Job ref"), "small"), P(r.get("Client"), "small"), P(r.get("Service") or r.get("Job"), "small"), P(money(r.get("Fee £")) or "–", "small"),
                          P(_overview_step(r, jobs, chain, today), "small")] for r in grouped[gi]]
        flow += [P(name, "h2"), Table(data, colWidths=[W * 0.09, W * 0.18, W * 0.2, W * 0.08, W * 0.45], repeatRows=1,
                                      style=[("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.25, LINE)])]
    for gi, (name, blurb) in enumerate(GROUPS):
        if not grouped[gi]: continue
        flow += [PageBreak(), P(name, "h1"), P(blurb, "sub"), Spacer(1, 6)]
        for i, r in enumerate(grouped[gi]):
            if i: flow += [CondPageBreak(120 * mm), Spacer(1, 10)]
            flow += card_flow(r, clients.get(str(r.get("Job ref") or "").split("-")[0], {}), (jobs or {}).get(str(r.get("Job ref") or "")), chain)
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=20 * mm, bottomMargin=14 * mm,
                            title=title, author="Banks Chartered Surveyors")
    hdr = _header(title)
    doc.build(flow, onFirstPage=hdr, onLaterPages=hdr)

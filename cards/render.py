"""
render.py - job card PDFs from the Job cards tab of the register (ReportLab).
  card_pdf(row, client, path)        one card (the file saved in the job folder)
  pack_pdf(rows, clients, path, ...)  a grouped pack like the backlog review: cover, at a glance, then the cards
"""
import re, datetime as dt
from xml.sax.saxutils import escape
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether, CondPageBreak
from common import d, uk, money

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
              "low": "There is little evidence: check with Luke before acting."}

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

def card_flow(row, client):
    ref = row.get("Job ref")
    asof = d(row.get("Card updated")) or dt.date.today()
    meta = [str(ref), str(row.get("Client") or "")]
    if money(row.get("Fee £")): meta.append("Fee " + money(row.get("Fee £")))
    out = [Paragraph(_e(_job_name(row)), R["title"]), Paragraph(_e("  ·  ".join(m for m in meta if m)), R["meta"])]
    def section(title, *flow): return [Paragraph(_e(title), R["sec"])] + [f for f in flow if f is not None]
    if row.get("Human note"):
        out += [Spacer(1, 6), Table([[Paragraph("<b>Note from staff:</b> " + _e(row["Human note"]), R["body"])]], colWidths=[W],
                                    style=[("BACKGROUND", (0, 0), (-1, -1), YEL), ("LEFTPADDING", (0, 0), (-1, -1), 6)])]
    # 1. what this job is
    if row.get("In plain English"): out += section("What this job is", Paragraph(_e(row["In plain English"]), R["body"]))
    # 2. where it's up to
    strip = _step_strip(_lines(row.get("Steps")))
    if strip or row.get("Where it's at"):
        out += section("Where it's up to", strip, Spacer(1, 4) if strip else None,
                       Paragraph(_e(row.get("Where it's at")), R["body"]) if row.get("Where it's at") else None)
    # 3. what we've done so far
    done = _lines(row.get("What we've done so far"))
    if done:
        items = []
        for l in done:
            date, sep, text = l.partition(" – ")
            items.append(Paragraph((f"<b>{_e(date)}</b> – {_e(text)}" if sep else _e(l)), R["bullet"], bulletText="•"))
        out += section("What we've done so far", *items)
    # 4. what we're waiting for (one coloured box)
    who = row.get("Override: waiting on") or re.sub(r"^(US|CLIENT|COUNCIL|THIRD PARTY|UNCLEAR)\s*[–-]\s*", "", str(row.get("Waiting on") or "")).strip()
    why = "Set by staff on the Job cards tab." if row.get("Override: waiting on") else (row.get("Waiting on (why)") or "")
    key = str(row.get("Deadline note") or "")
    if who or why:
        txt = f"<b>Waiting for: {_e(who or 'not clear – ask Luke')}</b>" + (f"<br/>{_e(why)}" if why else "")
        if key:
            colour = "#C00000" if "passed" in key else "#1F3864"
            txt += f"<br/><font color='{colour}'><b>Key date:</b> {_e(key)}</font>"
        out += section("What we're waiting for", Table([[Paragraph(txt, R["body"])]], colWidths=[W],
                       style=[("BACKGROUND", (0, 0), (-1, -1), ACCENT), ("LINEBEFORE", (0, 0), (0, -1), 3, ACCENT_LINE),
                              ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    # 5. what happens next
    if row.get("Override: next action"):
        out += section("What happens next", Paragraph(_e(row["Override: next action"]) + " <font color='#595959'>(set by staff)</font>", R["body"]))
    else:
        nxt = _lines(row.get("Next action"))
        if nxt:
            items = []
            for l in nxt:
                m = re.match(r"^(\d+)\.\s*([^:]{1,40}):\s*(.*)$", l)
                items.append(Paragraph(f"<b>{_e(m.group(2))}:</b> {_e(m.group(3))}" if m else _e(l), R["bullet"], bulletText=(m.group(1) + ".") if m else "•"))
            out += section("What happens next", *items)
    # 6. watch out
    watch = _lines(row.get("Watch out")) + ([str(row["Register correction"])] if row.get("Register correction") else [])
    if watch: out += section("Watch out", *[Paragraph(_e(l), R["bullet"], bulletText="!") for l in watch])
    # 7. who's who
    whos = _lines(row.get("Who's who"))
    if whos:
        data = []
        for l in whos:
            name, _, rest = l.partition(" – ")
            data.append([Paragraph(f"<b>{_e(name)}</b>", R["hist"]), Paragraph(_e(rest), R["hist"])])
        out += section("Who's who", Table(data, colWidths=[W * 0.32, W * 0.68], style=[("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.25, LINE),
                                                                                      ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    # 8. words on this card
    terms = _lines(row.get("Terms explained"))
    if terms:
        out += section("Words on this card", *[Paragraph(f"<b>{_e(t.partition(': ')[0])}</b> – {_e(t.partition(': ')[2])}", R["hist"]) for t in terms])
    # 9. detail: full history and reference numbers
    hist = []
    for line in _lines(row.get("Card timeline")):
        parts = [p.strip() for p in line.split(" · ", 2)]
        if len(parts) < 3: parts = ["", "NOTE", line]
        hist.append([Paragraph(_e(parts[0]), R["hist"]), Paragraph(_e(SOURCE.get(parts[1].upper(), parts[1].title())), R["small"]), Paragraph(_e(parts[2]), R["hist"])])
    if hist:
        out += [CondPageBreak(60 * mm)] + section("Full history (for detail)", Table(hist, colWidths=[W * 0.16, W * 0.16, W * 0.68],
                  style=[("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.25, LINE), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    refs = _lines(row.get("Reference numbers"))
    cl = " · ".join(x for x in [client.get("Address"), client.get("Phone"), client.get("Email")] if x)
    if refs or cl:
        out += section("Reference numbers and contact details", *[Paragraph(_e(l), R["hist"]) for l in refs + ([f"Client: {cl}"] if cl else [])])
    conf = str(row.get("Confidence") or "").lower()
    foot = f"Card written {uk(asof)} from the job's emails, files and Monday.com. {CONFIDENCE.get(conf, '')} " \
           "To correct it, type in the yellow columns of the Job cards tab on the master spreadsheet."
    out += [Spacer(1, 10), Paragraph(_e(foot), R["small"])]
    if row.get("Checks"):
        out += [Spacer(1, 3), Paragraph("<b>Points for staff to double-check:</b> " + _e("; ".join(_lines(row["Checks"]))), R["small"])]
    return out

def card_pdf(row, client, path):
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=20 * mm, bottomMargin=14 * mm,
                            title=f"Job card {row.get('Job ref')}", author="Banks Chartered Surveyors")
    hdr = _header(f"Job card {row.get('Job ref')}")
    doc.build(card_flow(row, client), onFirstPage=hdr, onLaterPages=hdr)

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

def pack_pdf(rows, clients, path, title=None, today=None):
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
                          P(r.get("Override: next action") or r.get("Next action"), "small")] for r in grouped[gi]]
        flow += [P(name, "h2"), Table(data, colWidths=[W * 0.09, W * 0.18, W * 0.2, W * 0.08, W * 0.45], repeatRows=1,
                                      style=[("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.25, LINE)])]
    for gi, (name, blurb) in enumerate(GROUPS):
        if not grouped[gi]: continue
        flow += [PageBreak(), P(name, "h1"), P(blurb, "sub"), Spacer(1, 6)]
        for i, r in enumerate(grouped[gi]):
            if i: flow += [CondPageBreak(120 * mm), Spacer(1, 10)]
            flow += card_flow(r, clients.get(str(r.get("Job ref") or "").split("-")[0], {}))
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=20 * mm, bottomMargin=14 * mm,
                            title=title, author="Banks Chartered Surveyors")
    hdr = _header(title)
    doc.build(flow, onFirstPage=hdr, onLaterPages=hdr)

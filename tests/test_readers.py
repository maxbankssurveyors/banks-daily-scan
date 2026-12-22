"""Readers read every page of every document: no page, sheet or row limit. Made-up files only. No network."""
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import readers  # noqa: E402

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok = ok and bool(cond)

def make_pdf(pages, last_text):
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); c = canvas.Canvas(buf)
    for i in range(1, pages + 1):
        c.drawString(72, 750, last_text if i == pages else f"Page {i} of a made-up long document with enough text to count as a text layer.")
        c.showPage()
    c.save()
    return buf.getvalue()

def blank_pdf(pages):
    from pypdf import PdfWriter
    w = PdfWriter()
    for _ in range(pages): w.add_blank_page(612, 792)
    buf = io.BytesIO(); w.write(buf)
    return buf.getvalue()

def test_long_pdf_all_pages():
    t = readers.text_from_bytes("a.pdf", make_pdf(30, "PAGE THIRTY MARKER"))
    check("long pdf: page 30 is read", "PAGE THIRTY MARKER" in t)

def test_scanned_pdf_all_pages():
    seen = []
    real = readers.ocr_pdf
    readers.ocr_pdf = lambda b, maxpages=None, timeout=120: seen.append(maxpages) or "Scanned page text from page 30"
    try:
        t = readers.text_from_bytes("scan.pdf", blank_pdf(3))   # no text layer: OCR runs
    finally:
        readers.ocr_pdf = real
    check("scanned pdf: OCR is called with maxpages=None", seen == [None])
    check("scanned pdf: OCR text returned", t.startswith("Scanned page text"))

def test_ocr_all_pages_signature():
    import inspect
    check("ocr_pdf default is every page", inspect.signature(readers.ocr_pdf).parameters["maxpages"].default is None)
    check("text_from_bytes default is every page", inspect.signature(readers.text_from_bytes).parameters["maxpages"].default is None)

def test_xlsx_all_sheets_and_rows():
    import openpyxl
    wb = openpyxl.Workbook(); wb.active.title = "s1"
    for n in range(2, 8): wb.create_sheet(f"s{n}")
    for i in range(1, 301): wb["s1"].append([f"row{i}", i])
    wb["s7"].append(["SEVENTH SHEET MARKER"])
    buf = io.BytesIO(); wb.save(buf)
    t = readers.text_from_bytes("a.xlsx", buf.getvalue())
    check("xlsx: row 300 is read", "row300" in t)
    check("xlsx: sheet 7 is read", "SEVENTH SHEET MARKER" in t)

test_long_pdf_all_pages(); test_scanned_pdf_all_pages(); test_ocr_all_pages_signature(); test_xlsx_all_sheets_and_rows()
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

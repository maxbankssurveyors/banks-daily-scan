"""test_invoices.py - invoice rows reach the register with their totals (no data, no network): python tests/test_invoices.py
- first-pass rows ("total_gbp", dd/mm/yyyy) keep their total and get an ISO date
- rows read by the daily scan ("total", ISO date) are unchanged
- the one-off re-read picks only first-pass rows not yet tried, up to the batch size
- a re-read keeps the first pass's job ref, invoice number and payer, and adds service and VAT
"""
import sys
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R)); sys.path.insert(0, str(R / "register"))
from prepare_inputs import clean_invoice
from readers import invoices_to_reread, merge_reread

def check(ok, name):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok: raise SystemExit(1)

old = dict(invoice_no="0137", job_ref="C10-1", date="02/10/2023", billed_to="W Taylor & Sons", total_gbp="432.0", file="2023/C10-1-A - Fee Account.docx", client_ref="", modified="")
new = dict(invoice_no="0690", job_ref="C1-4", date="2026-12-01", billed_to="Mr W Holloway", service="PLANNING", fee="350.0", vat="70.0", total="420.0", file="2026/C1-4 - Fee Account.docx")

r = clean_invoice(dict(old))
check(r["total"] == "432.0", "a first-pass row keeps its total")
check(r["date"] == "2023-10-02", "a first-pass date becomes ISO, so 'Last invoice' sorts right")
r = clean_invoice(dict(new))
check(r["total"] == "420.0" and r["date"] == "2026-12-01", "a daily-scan row is unchanged")
check(clean_invoice(dict(invoice_no="1", date=""))["total"] == "", "a row with no total stays blank, not an error")

inv = {f"2023/C{i}-1 - Fee Account.docx": dict(old, file=f"2023/C{i}-1 - Fee Account.docx") for i in range(5)}
inv["2026/C1-4 - Fee Account.docx"] = dict(new)
inv["2023/C3-1 - Fee Account.docx"]["reread"] = "2026-12-08"
picked = invoices_to_reread(inv, 3)
check(len(picked) == 3 and "2026/C1-4 - Fee Account.docx" not in picked, "only first-pass rows are picked, up to the batch size")
check("2023/C3-1 - Fee Account.docx" not in invoices_to_reread(inv, 99), "a row already tried is not picked again")
check(invoices_to_reread(inv, 0) == [], "a batch size of 0 turns the re-read off")

read = dict(invoice_no="137", job_ref="C97-1", date="2023-10-02", billed_to="", address="Moss Lane", postcode="LA5 0AA", service="COUNTRYSIDE STEWARDSHIP", fee="360.0", vat="72.0", total="432.0", file=old["file"], modified="2023-10-02")
m = merge_reread(dict(old, reread="2026-12-08"), read)
check(m["job_ref"] == "C10-1" and m["invoice_no"] == "0137" and m["billed_to"] == "W Taylor & Sons", "the first pass's job ref, invoice number and payer are kept")
check(m["service"] == "COUNTRYSIDE STEWARDSHIP" and m["vat"] == "72.0" and m["date"] == "2023-10-02", "service, VAT and an ISO date come from the re-read")
check("total_gbp" not in m and "reread" not in m, "the merged row is in the daily-scan shape, so it is not picked again")
m = merge_reread(old, dict(read, total=""))
check(m["total"] == "432.0", "if the re-read finds no total, the first-pass total is kept")
print("ALL PASS")

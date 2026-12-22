"""python tests/test_quotes_hold.py - a sure answer's quote must really be in the files."""
import sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from register import pack_research as PR, job_copy as JC
bad = 0
def check(name, ok):
    global bad
    print(("PASS " if ok else "FAIL ") + name); bad += not ok
with tempfile.TemporaryDirectory() as d:
    (Path(d) / "files").mkdir(); (Path(d) / "files" / "a.txt").write_text("The tenancy ends\non 1 March 2027. Rent review due.", encoding="utf-8")
    an = [{"id": i, "answer": "x", "sure": True, "quote": q} for i, q in
          (("wrap", "tenancy ends on 1 March 2027"), ("cut", "The tenancy ends ... Rent review due"), ("made_up", "tenancy ends on 1 May 2027"),
           ("site", "Flood Zone 1"), ("dots", "..."))]
    n = PR.quotes_hold(an, d, {"flood": "Flood zone 1"}); s = {a["id"]: a["sure"] for a in an}
    check("a quote split over lines, cut short, or from public records holds", s["wrap"] and s["cut"] and s["site"])
    check("a made-up or empty quote is for staff to check", n == 2 and not s["made_up"] and not s["dots"])
class Src: client_emails = {"C900": {"farmer@example.com", "office@banks-surveyors.co.uk"}}
row = lambda i, c, f: {"message_id": i, "client_ref": c, "job_ref": "", "frm": f, "to": "", "is_draft": "False"}
Src.all_msgs = [row("own", "C900", "x@example.org"), row("addr", "", "farmer@example.com"), row("other", "C901", "farmer@example.com"),
                row("staff", "", "office@banks-surveyors.co.uk")]
check("another client's email, or one matched only by our own address, stays out", [m["message_id"] for m in JC._client_level("C900", Src)] == ["own", "addr"])
ans = lambda t: PR.is_answer({"answer": t})
check("a reply that only says it is missing is not an answer", not any(map(ans, ("Flood zone not confirmed. Check the map.", "Not recorded", "Unknown",
      "To be confirmed", "[check] Tenancy end date not stated", ""))))
check("real answers stay, 'none' and 'not in' included", all(map(ans, ("None found on file", "Not in the Green Belt", "Owned, no tenancy", "South Ribble Borough Council",
      "The barn is of brick; the roof was not known to leak", "Not above the moorland line"))))
print("ALL PASS" if not bad else f"{bad} FAILED"); sys.exit(bool(bad))

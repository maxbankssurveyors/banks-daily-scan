"""council_register weekly-list readers (Preston HTML weekly lists, Ribble Valley PDF weekly lists): index parsing,
record parsing, merging registered + decided rows, text / postcode / grid-reference matching, cutoff, and the
list_search flow with a faked HTTP session. Invented data only; no network.
Run from the emailsync folder: python tests/test_facts_council_lists.py   (or pytest)"""
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from agents.facts import council_register as C  # noqa: E402

PRESTON_INDEX = """<div><a href="https://council.example.invalid/weekly-lists/Week-2">Week 2 - 14.01.27</a>
<p>Planning applications registered between 7 January 2027 and 14 January 2027</p>
<a href="/weekly-lists/Week-1">Week 1 - 07.01.27</a><a href="/other">Other page</a>
<a href="/weekly-lists/Week-9">Week 9 - 31.02.27</a></div>"""

PRESTON_WEEK = """<main><h1>Week 2 - 14.01.27</h1>
<h2>Application 06/2027/0001</h2><a href="x">View application details for 06/2027/0001</a>
<dl><dt>Ward:</dt><dd>Testward</dd><dt>Location:</dt><dd>Testfarm, Nowhere Lane, Exampleton, ZZ9 9ZZ</dd>
<dt>Proposal:</dt><dd>Erection of a test barn (pursuant to <a href="y">06/2020/0099</a> to vary condition 2)</dd>
<dt>Case Officer:</dt><dd>A Officer</dd><dt>Valid Date:</dt><dd>9 January 2027</dd></dl>
<h2>Application 06/2027/0002</h2><a href="x">View application details for 06/2027/0002</a>
<dl><dt>Ward:</dt><dd>Otherward</dd><dt>Location:</dt><dd>1 Sample Street, Exampleton, ZZ8 8ZZ</dd>
<dt>Proposal:</dt><dd>Single storey rear extension</dd><dt>Case Officer:</dt><dd>B Officer</dd>
<dt>Valid Date:</dt><dd>12 January 2027</dd></dl><footer>Contact us</footer></main>"""

RV_INDEX = """<a href="/downloads/file/9002/decided-list-14-january-2027">Decided List 14 January 2027</a>
<a href="/downloads/file/9001/decided-list-7-january-2027">x</a><a href="/downloads/file/1/annual-report">y</a>"""
RV_REG_INDEX = """<a href="/downloads/file/9000/weekly-list-7-january-2027">Weekly List 7 January 2027</a>"""

RV_DECIDED = """RIBBLE VALLEY BOROUGH COUNCIL
Council Offices
Church Walk
Clitheroe BB7 2RA
Planning Applications decided week ending:     14 January 2027
3/2027/0001
Proposed conversion of a test barn to one
dwelling.
Applications for full consent
Testparish
Decision Date:
Development Description:
Development Address:
Testfarm Nowhere Lane Exampleton
ZZ9 9ZZ
Grid Reference
A Officer
Officer:
Decision Type:
APPROVED WITH CONDITIONS
13/01/2027
370000
440000
3/2027/0002
Certificate of Lawfulness for proposed porch.
Certificate of Lawfulness - Proposed
Otherparish
Decision Date:
Development Description:
Development Address:
2 Sample Row Exampleton ZZ8 8ZZ
Grid Reference
B Officer
Officer:
Decision Type:
PERMISSION NOT
REQUIRED
12/01/2027
380000
450000
"""

RV_REGISTERED = """Ribble Valley Borough Council
Planning Applications received week ending:
7 January 2027
Comments By:     28 January 2027
3/2027/0001
05/01/2027
Proposed conversion of a test barn to one
dwelling.
Applications for full consent
DATE VALID:
Development Description:
Development Address:
Testfarm Nowhere Lane Exampleton
ZZ9 9ZZ
Grid Reference
A Officer
Officer:
01200 000000
370000
440000
"""


def test_preston_index():
    idx = C.parse_preston_index(PRESTON_INDEX, "https://council.example.invalid/weekly-lists")
    assert [w["title"] for w in idx] == ["Week 2 - 14.01.27", "Week 1 - 07.01.27"]   # bad date dropped
    assert idx[0]["to"] == "2027-01-14" and idx[0]["from"] == "2027-01-07"
    assert idx[1]["url"] == "https://council.example.invalid/weekly-lists/Week-1"


def test_preston_weekly_records():
    apps = C.parse_preston_weekly(PRESTON_WEEK, "https://council.example.invalid/w2")
    assert [a["ref"] for a in apps] == ["06/2027/0001", "06/2027/0002"]
    a = apps[0]
    assert a["ward"] == "Testward" and a["address"].endswith("ZZ9 9ZZ")
    assert "06/2020/0099" in a["proposal"] and a["proposal"].startswith("Erection of a test barn")
    assert a["validated"] == "2027-01-09" and a["case_officer"] == "A Officer"
    assert apps[1]["validated"] == "2027-01-12" and "Contact" not in (apps[1].get("validated") or "")


def test_rv_index():
    idx = C.parse_rv_index(RV_INDEX, "https://council.example.invalid/downloads/download/1/x")
    assert [x["date"] for x in idx] == ["2027-01-14", "2027-01-07"]
    assert idx[0]["url"] == "https://council.example.invalid/downloads/file/9002/decided-list-14-january-2027"


def test_rv_decided_records():
    apps = C.parse_rv_list(RV_DECIDED, "decided", "u", "2027-01-14")
    assert len(apps) == 2
    a, b = apps
    assert a["ref"] == "3/2027/0001" and a["proposal"] == "Proposed conversion of a test barn to one dwelling."
    assert a["application_type"] == "Applications for full consent" and a["parish"] == "Testparish"
    assert a["address"] == "Testfarm Nowhere Lane Exampleton ZZ9 9ZZ"
    assert a["decision"] == "APPROVED WITH CONDITIONS" and a["decision_date"] == "2027-01-13"
    assert (a["easting"], a["northing"]) == (370000, 440000) and a["case_officer"] == "A Officer"
    assert b["decision"] == "PERMISSION NOT REQUIRED" and b["application_type"].startswith("Certificate")
    assert C.flags(b)["certificate_of_lawfulness"]


def test_rv_registered_and_merge():
    reg = C.parse_rv_list(RV_REGISTERED, "registered", "ureg", "2027-01-07")
    assert reg[0]["validated"] == "2027-01-05" and reg[0]["application_type"] == "Applications for full consent"
    assert reg[0]["proposal"].startswith("Proposed conversion") and (reg[0]["easting"], reg[0]["northing"]) == (370000, 440000)
    dec = C.parse_rv_list(RV_DECIDED, "decided", "udec", "2027-01-14")
    m = {a["ref"]: a for a in C.merge_list_apps(reg + dec)}
    one = m["3/2027/0001"]
    assert one["validated"] == "2027-01-05" and one["decision"] == "APPROVED WITH CONDITIONS"
    assert one["url"] == "udec" and one["sources"] == ["udec", "ureg"] and one["status"] == "decided"
    assert m["3/2027/0002"].get("validated") is None


def test_rv_missing_label_is_flagged_not_guessed():
    apps = C.parse_rv_list("3/2027/0009\nsome text\n", "decided", "u")
    assert apps[0]["parse_error"] and "decision" not in apps[0]


RV_SPLIT = """3/2027/0003
Approval of details reserved by conditions 3 and 4 on planning permission
3/2026/0099
for a test barn.
Discharge of Conditions
Testparish
Decision Date:
Development Description:
Development Address:
Testfarm Nowhere Lane ZZ9 9ZZ
Grid Reference
C Officer
Officer:
Decision Type:
APPROVED NO CONDITIONS
10/01/2027
7430
4242
3/2027/0004
Variation of Condition
Bolton-by-Example, Testmoor Forest and Sampley
Decision Date:
Development Description:
Grid Reference
371000
441000
Variation of condition 2 (approved drawings) on a test
permission.
Development Address:
3 Sample Row ZZ8 8ZZ
Grid Reference
D Officer
Officer:
Decision Type:
REFUSED
11/01/2027
"""


def test_rv_ref_inside_description_and_bad_grid():
    apps = C.parse_rv_list(RV_SPLIT, "decided", "u")
    assert [a["ref"] for a in apps] == ["3/2027/0003", "3/2027/0004"]       # 3/2026/0099 is not a record
    a, b = apps
    assert "3/2026/0099" in a["proposal"] and a["proposal"].endswith("for a test barn.")
    assert a["application_type"] == "Discharge of Conditions" and a["decision"] == "APPROVED NO CONDITIONS"
    assert "easting" not in a and "looks wrong" in a["grid_note"]          # 7430 4242: never repaired
    assert b["application_type"] == "Variation of Condition"
    assert b["parish"] == "Bolton-by-Example, Testmoor Forest and Sampley"
    assert b["proposal"].startswith("Variation of condition 2") and (b["easting"], b["northing"]) == (371000, 441000)
    assert b["decision"] == "REFUSED" and b["decision_date"] == "2027-01-11"


def test_text_match():
    a = {"ref": "3/2027/0001", "address": "Testfarm Nowhere Lane Exampleton ZZ9 9ZZ", "proposal": "barn"}
    assert C.text_match(a, "zz99zz") and C.text_match(a, "ZZ9 9ZZ")
    assert C.text_match(a, "Testfarm nowhere") and not C.text_match(a, "Testfarm Elsewhere")
    assert C.text_match(a, "3/2027/0001") and not C.text_match(a, "ZZ8 8ZZ")
    assert C.looks_postcode("zz9 9zz") == "ZZ9 9ZZ" and C.looks_postcode("Testfarm") is None


class R:
    def __init__(self, text="", status=200, content=None):
        self.text, self.status_code = text, status
        self.content = content if content is not None else text.encode()

    def json(self):
        import json
        return json.loads(self.text)


class FakeGet:
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def get(self, url, timeout=None, headers=None, **kw):
        self.calls.append(url)
        for key, resp in self.routes:
            if key in url:
                return resp
        return R("missing", 404)


def _rv_session():
    return FakeGet([("download/235", R(RV_REG_INDEX)), ("download/249", R(RV_INDEX)),
                    ("file/9002", R(content=b"%PDF-dec14")), ("file/9001", R(content=b"%PDF-dec7")),
                    ("file/9000", R(content=b"%PDF-reg7")),
                    ("postcodes.io", R('{"result": {"eastings": 370050, "northings": 440020}}'))])


def _fake_pdf_text(data):
    return {b"%PDF-dec14": RV_DECIDED, b"%PDF-dec7": "", b"%PDF-reg7": RV_REGISTERED}[data]


def _with_rv(fn):
    C.COUNCILS["zzrv"] = dict(C.COUNCILS["ribble_valley"], lists={"registered": "https://x.invalid/download/235/a",
                                                                  "decided": "https://x.invalid/download/249/b"})
    orig_pdf, orig_pause, orig_cache = C.pdf_text, C.PAUSE, C.LIST_CACHE
    C.pdf_text, C.PAUSE = _fake_pdf_text, 0.0
    try:
        with tempfile.TemporaryDirectory() as td:
            C.LIST_CACHE = Path(td)
            return fn()
    finally:
        C.pdf_text, C.PAUSE, C.LIST_CACHE = orig_pdf, orig_pause, orig_cache
        C.COUNCILS.pop("zzrv")


def test_rv_search_by_postcode_point():
    def run():
        r = C.search("zzrv", "ZZ7 7ZZ", session=_rv_session(), radius=150, conditions=True)
        assert r["status"] == "ok", r
        assert [t["ref"] for t in r["table"]] == ["3/2027/0001"]          # 54 m away; the other is 14 km
        assert r["table"][0]["distance_m"] == 54 and r["table"][0]["decision"] == "APPROVED WITH CONDITIONS"
        assert r["applications"][0]["decision_notice"]["reason"] == "notice_not_reachable"
        assert r["coverage"]["earliest_list"] == "2027-01-07" and "not proof" in r["coverage"]["note"]
        return r
    _with_rv(run)


def test_rv_search_cutoff_hides_later_decision():
    def run():
        r = C.search("zzrv", "Testfarm Nowhere", cutoff="2027-01-10", session=_rv_session())
        row = r["table"][0]
        assert row["decision"] is None and row["status"] == "undecided at cutoff"
        r = C.search("zzrv", "Testfarm Nowhere", cutoff="2027-01-05", session=_rv_session())
        assert r["status"] == "not_found"
    _with_rv(run)


def test_preston_search_and_ref():
    C.COUNCILS["zzpr"] = dict(C.COUNCILS["preston"], weekly_url="https://x.invalid/weekly-lists")
    sess = FakeGet([("Week-2", R(PRESTON_WEEK)), ("Week-1", R("<p>No applications</p>")),
                    ("weekly-lists", R(PRESTON_INDEX))])
    orig = C.PAUSE
    C.PAUSE = 0.0
    try:
        r = C.search("zzpr", "zz9 9zz", session=sess)
        assert r["status"] == "ok" and [t["ref"] for t in r["table"]] == ["06/2027/0001"]
        assert "no decisions" in r["coverage"]["note"]
        r = C.search("zzpr", "zz9 9zz", cutoff="2027-01-08", session=sess)    # only Week 1 read; not in it
        assert r["status"] == "not_found"
        r = C.application("zzpr", ref="06/2027/0002", session=sess)
        assert r["status"] == "ok" and r["application"]["ward"]["value"] == "Otherward"
    finally:
        C.PAUSE = orig
        C.COUNCILS.pop("zzpr")


def test_list_index_failure_is_unavailable():
    C.COUNCILS["zzpr"] = dict(C.COUNCILS["preston"], weekly_url="https://x.invalid/weekly-lists")
    try:
        r = C.search("zzpr", "zz9 9zz", session=FakeGet([("weekly-lists", R("down", 503))]))
        assert r["status"] == "unavailable" and r["fallback"]
    finally:
        C.COUNCILS.pop("zzpr")


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print("ok  ", name)
            except Exception as e:  # noqa: BLE001
                fails += 1; print("FAIL", name, repr(e))
    sys.exit(1 if fails else 0)

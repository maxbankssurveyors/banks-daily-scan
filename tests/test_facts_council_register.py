"""council_register checks: Idox page parsers (results, summary, documents), dates, decision-notice picking, condition /
refusal-reason / PIP-note extraction, PD-rights risk, flags, cutoff, error and fallback paths, the session flow with a
faked HTTP session, and planning.data.gov.uk parsing.
Invented data only; no network (HTTP is faked).
Run from the emailsync folder: python tests/test_facts_council_register.py   (or pytest)"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from agents.facts import council_register as C  # noqa: E402

BASE = "https://idox.example.invalid/online-applications/"

RESULTS_OLD = """
<ul id="searchresults">
<li class="searchresult">
  <a href="/online-applications/applicationDetails.do?activeTab=summary&amp;keyVal=AAA111">Erection of a test barn</a>
  <p class="address">Testfarm, Nowhere Lane, Exampleton ZZ9 9ZZ</p>
  <p class="metaInfo">Ref. No: 99/00001/FUL <span class="divider">|</span> Received: Mon 03 Jan 2022
     <span class="divider">|</span> Validated: Wed 05 Jan 2022 <span class="divider">|</span> Status: Decided</p>
</li>
<li class="searchresult">
  <a href="/online-applications/applicationDetails.do?activeTab=summary&amp;keyVal=BBB222">Change of use of agricultural
   building to a dwelling (Class Q)</a>
  <p class="address">Testfarm, Nowhere Lane</p>
  <p class="metaInfo">Ref. No: 99/00002/PAQ | Received: 10 Feb 2024 | Validated: 12 Feb 2024 | Status: Awaiting decision</p>
</li>
</ul>
<p class="pager top"><span class="showing">Showing <strong>1-2</strong> of 2</span></p>
"""

RESULTS_BADGE = """
<li class="searchresult">
 <a href="applicationDetails.do?activeTab=summary&amp;keyVal=CCC333">Permission in principle for one dwelling</a>
 <p class="address">Plot A, Example Road</p>
 <p class="metaInfo">Ref. No: 2099/0003/PIP · Received: 01/02/2023 · Validated: 02/02/2023</p>
 <div class="badge-status"><div class="label">Status</div><div class="value">Decided</div></div>
</li>
"""

SUMMARY = """
<table id="simpleDetailsTable">
<tr><th>Reference</th><td>99/00001/FUL</td></tr>
<tr><th>Application Received</th><td>Mon 03 Jan 2022</td></tr>
<tr><th>Application Validated</th><td>Wed 05 Jan 2022</td></tr>
<tr><th>Address</th><td>Testfarm, Nowhere Lane</td></tr>
<tr><th>Proposal</th><td>Erection of a test barn</td></tr>
<tr><th>Status</th><td>Decided</td></tr>
<tr><th>Decision</th><td>Application Permitted</td></tr>
<tr><th>Decision Issued Date</th><td>Fri 01 Apr 2022</td></tr>
<tr><th>Appeal Status</th><td>Not Available</td></tr>
</table>"""

DETAILS = """<table id="applicationDetails"><tr><th>Application Type</th><td>Full Planning Permission</td></tr>
<tr><th>Case Officer</th><td>A N Officer</td></tr></table>"""

DOCS = """
<table id="Documents">
<tr><th>Select</th><th>Date Published</th><th>Document Type</th><th>Description</th><th>View</th></tr>
<tr><td><input type="checkbox"/></td><td>01 Apr 2022</td><td>Decision Notice</td><td>Decision Notice</td>
    <td><a href="/online-applications/files/ABC/pdf/99_00001_FUL-DN.pdf">View</a></td></tr>
<tr><td><input type="checkbox"/></td><td>30 Mar 2022</td><td>Report</td><td>Officer Decision Report</td>
    <td><a href="/online-applications/files/ABC/pdf/99_00001_FUL-REPORT.pdf">View</a></td></tr>
<tr><td><input type="checkbox"/></td><td>03 Jan 2022</td><td>Plans</td><td>Site Location Plan</td>
    <td><a href="/online-applications/files/ABC/pdf/99_00001_FUL-PLAN.pdf">View</a></td></tr>
</table>"""

NOTICE_CONDITIONS = """Page 1 of 2
EXAMPLE BOROUGH COUNCIL
Ref: 99/00001/FUL
The Council hereby grants permission subject to the following conditions:
1. The development must be begun not later than three years from the date of this permission.
Reason: Required by section 91 of the Act.
2. The building shall be used for the purposes of agriculture only and for no other purpose.
Reason: The site is in open countryside.
3. Notwithstanding the provisions of the Town and Country Planning (General Permitted Development) (England)
Order 2015, no extensions shall be erected without the express permission of the Council.
Reason: To control development.
Page 2 of 2
99/00001/FUL
INFORMATIVES
1. This is an informative, not a condition.
"""

NOTICE_SPLIT_REASONS = """Decision
subject to the conditions listed on the attached sheet.
Dated: 1 April 2022
Condition(s)
1.
The development must be begun within three years.
2.
No building shall be occupied until parking is laid out.
The reasons for the above conditions are:
1. To comply with section 91.
2. Highway safety.
Informatives
1. A note."""

NOTICE_REFUSAL = """The Council REFUSES permission for the following reasons:
1. The site lies in open countryside contrary to Policy X1.
2. The proposal would harm the character of the area.
Signed: Head of Planning"""

NOTICE_PIP = """PERMISSION IN PRINCIPLE
hereby grants permission in principle for up to 2 dwellings
Dated: 1 June 2023
Note(s)
1.
Apply for technical details consent within three years.
2.
The development shall accord with the site location plan.
Informatives
1. Something else."""

NOTICE_PA = """Notice of decision. Prior approval is not required for the proposed agricultural building."""


# ---------------------------------------------------------------- dates, tables, results
def test_dates():
    assert C.parse_idox_date("Mon 24 Apr 2017") == "2017-04-24"
    assert C.parse_idox_date("24 April 2017") == "2017-04-24"
    assert C.parse_idox_date("24/04/2017") == "2017-04-24"
    assert C.parse_idox_date("Not Available") is None
    assert C.parse_idox_date(None) is None


def test_results_old_skin():
    rows = C.parse_search_results(RESULTS_OLD, BASE + "simpleSearchResults.do")
    assert [r["ref"] for r in rows] == ["99/00001/FUL", "99/00002/PAQ"]
    assert rows[0]["received"] == "2022-01-03" and rows[0]["validated"] == "2022-01-05"
    assert rows[0]["status"] == "Decided" and rows[0]["keyval"] == "AAA111"
    assert rows[0]["url"].startswith("https://idox.example.invalid/online-applications/applicationDetails.do")
    assert "Class Q" in rows[1]["proposal"]
    assert C.parse_total(RESULTS_OLD) == 2


def test_results_badge_skin():
    rows = C.parse_search_results(RESULTS_BADGE, BASE + "pagedSearchResults.do")
    assert rows[0]["ref"] == "2099/0003/PIP" and rows[0]["status"] == "Decided"
    assert rows[0]["received"] == "2023-02-01"


def test_summary_and_details():
    s = C.parse_summary(SUMMARY)
    assert s["ref"] == "99/00001/FUL" and s["decision"] == "Application Permitted"
    assert s["decision_date"] == "2022-04-01" and s["received"] == "2022-01-03"
    assert s["appeal_status"] is None
    assert C.parse_summary(DETAILS)["application_type"] == "Full Planning Permission"


def test_documents_and_pick():
    d = C.parse_documents(DOCS, BASE + "applicationDetails.do?activeTab=documents&keyVal=AAA111")
    assert len(d["documents"]) == 3 and d["external"] is None
    picks = C.pick_decision_notices(d["documents"])
    assert len(picks) == 1 and picks[0]["url"].endswith("99_00001_FUL-DN.pdf")   # the report is not a notice
    assert picks[0]["date"] == "2022-04-01"
    # type and description both just "Decision"
    assert C.pick_decision_notices([{"type": "Decision", "description": "Decision", "url": "u"}])


def test_external_documents():
    h = '<p>Documents are held elsewhere. <a href="https://docs.example.invalid/view?id=1">View associated documents</a></p>'
    d = C.parse_documents(h, BASE)
    assert d["documents"] == [] and d["external"] == "https://docs.example.invalid/view?id=1"


# ---------------------------------------------------------------- page problems
def test_page_problems():
    assert C.page_problem("<html>ok</html>") is None
    assert C.page_problem("<div class='awswaf'>x</div>") == "bot_check"
    assert C.page_problem('<div class="g-recaptcha" data-sitekey="x"></div>') == "captcha"
    assert C.page_problem("We are performing some maintenance") == "maintenance"
    assert C.page_problem("", 503) == "server_unavailable"
    assert C.page_problem("", 404) == "not_found_page"
    assert C.page_problem("", 429) == "http_429"
    assert C.search_message("<p>Too many results found</p>") == "too_many_results"
    assert C.search_message("<p>No results found.</p>") == "no_results"


# ---------------------------------------------------------------- conditions
def test_conditions_inline_reasons_and_pd_risk():
    c = C.extract_conditions(NOTICE_CONDITIONS, "99/00001/FUL")
    assert c["status"] == "ok" and c["kind"] == "conditions"
    assert [i["number"] for i in c["items"]] == [1, 2, 3]      # informative 1 not counted
    assert c["items"][0]["reason"].startswith("Required by section 91")
    assert c["pd_risk_numbers"] == [2, 3]                       # agriculture-only use; GPDO removed


def test_conditions_after_cover_sheet_with_reasons_block():
    c = C.extract_conditions(NOTICE_SPLIT_REASONS)
    assert c["kind"] == "conditions" and len(c["items"]) == 2
    assert c["items"][1]["reason"] == "Highway safety."
    assert c["pd_risk_numbers"] == []                           # "No building shall be occupied" is not PD removal


def test_refusal_reasons():
    c = C.extract_conditions(NOTICE_REFUSAL)
    assert c["kind"] == "refusal_reasons" and len(c["items"]) == 2
    assert c["pd_risk_numbers"] == []


def test_pip_notes():
    c = C.extract_conditions(NOTICE_PIP)
    assert c["kind"] == "notes" and len(c["items"]) == 2 and "note" in c


def test_prior_approval_not_required_and_empty():
    assert C.extract_conditions(NOTICE_PA)["kind"] == "none"
    assert C.extract_conditions("")["reason"] == "no_text_layer"
    nf = C.extract_conditions("A notice with plenty of words but no numbered list anywhere in it at all.")
    assert nf["status"] == "not_found"


def test_numbers_must_run_in_order():
    c = C.extract_conditions("subject to the following conditions:\n1. First.\n3. Not two.\n2. Second.\n")
    assert [i["number"] for i in c["items"]] == [1, 2]


def test_merge_ocr_lines():
    raw = "100\t300\tThe development must begin\n102\t50\t1.\n200\t50\t2.\n201\t300\tSecond\n<<<PAGE>>>\n"
    assert C.merge_ocr_lines(raw).splitlines()[:2] == ["1. The development must begin", "2. Second"]


# ---------------------------------------------------------------- flags
def test_flags():
    f = C.flags({"ref": "99/00002/PAQ", "proposal": "Agricultural building to dwelling", "decision": "Refused"})
    assert f["class_q"] and f["prior_approval"] and f["refused"] and not f["approved"]
    f = C.flags({"ref": "2099/0003/PIP", "decision": "Permission in Principle Granted"})
    assert f["permission_in_principle"] and f["approved"]
    f = C.flags({"ref": "2099/0004/FUL", "decision": "Granted",
                 "proposal": "Technical Details Consent for 2 dwellings further to Permission in Principle 2099/0003/PIP"})
    assert f["technical_details_consent"] and not f["permission_in_principle"]
    f = C.flags({"ref": "99/00005/LDC", "proposal": "Certificate of lawfulness for existing use", "status": "Decided",
                 "decision": "Withdrawn"})
    assert f["certificate_of_lawfulness"] and f["withdrawn"] and not f["approved"]
    f = C.flags({"ref": "99/00006/AGR", "decision": "Prior Approval Not Required"})
    assert f["prior_approval"] and f["approved"]


# ---------------------------------------------------------------- cutoff
def test_cutoff():
    app = {"ref": "X", "received": "2022-01-03", "decision": "Permitted", "decision_date": "2022-04-01"}
    assert C.apply_cutoff(app, "2022-01-03") is None                        # received on the cutoff -> dropped
    hid = C.apply_cutoff(app, "2022-03-01T10:00:00Z")
    assert hid["decision"] is None and hid["status"] == "undecided at cutoff"
    assert C.apply_cutoff(app, "2023-01-01")["decision"] == "Permitted"
    assert "cutoff_note" in C.apply_cutoff({"ref": "Y"}, "2023-01-01")      # unknown received date flagged
    assert C.apply_cutoff(app, None) == app


def test_as_facts_and_compact():
    rec = C.as_facts({"ref": "99/00001/FUL", "decision": "Permitted", "keyval": "K", "url": "U", "status": None},
                     {"*": "https://idox.example.invalid/s"}, "2027-01-01T00:00:00+00:00")
    assert rec["ref"] == {"value": "99/00001/FUL", "source": "https://idox.example.invalid/s",
                          "retrieved": "2027-01-01T00:00:00+00:00"}
    assert "status" not in rec and rec["flags"]["value"]["approved"]
    row = C.compact(rec)
    assert row["ref"] == "99/00001/FUL" and "approved" in row["flags"]


# ---------------------------------------------------------------- councils and error paths
def test_council_keys():
    assert C.council_key("Wyre") == "wyre"
    assert C.council_key("Ribble Valley") == "ribble_valley"
    assert C.council_key("west lancs") == "west_lancashire"
    assert C.council_key("North Yorkshire") == "craven"
    assert C.council_key("Atlantis") is None


def test_unknown_and_not_idox():
    r = C.search("Atlantis", "anything")
    assert r["status"] == "unavailable" and r["reason"] == "unknown_council"
    C.COUNCILS["_other"] = {"name": "Other Test Council", "system": "other", "search_url": "https://x.invalid/",
                            "fallback": ["ask the council"]}
    try:
        r = C.search("_other", "anything")
        assert r["status"] == "unavailable" and r["reason"] == "not_idox" and r["fallback"]
        r = C.application("_other", ref="99/0001")
        assert r["reason"] == "not_idox"
    finally:
        C.COUNCILS.pop("_other")
    r = C.application("ribble_valley")                     # list councils need a ref
    assert r["status"] == "unavailable" and r["reason"] == "ref_needed"


# ---------------------------------------------------------------- faked session flow
class Resp:
    def __init__(self, text="", status=200, url="", ctype="text/html", content=None, headers=None):
        self.text, self.status_code, self.url = text, status, url
        self.headers = {"content-type": ctype, **(headers or {})}
        self.content = content if content is not None else text.encode()


FORM = (f'<form id="simpleSearchForm" action="/online-applications/simpleSearchResults.do?action=firstPage">'
        f'<input type="hidden" name="_csrf" value="tok"/></form>')


class FakeSession:
    def __init__(self, routes):
        self.routes, self.headers, self.calls = routes, {}, []

    def request(self, method, url, timeout=None, data=None, **kw):
        self.calls.append((method, url, data))
        for key, resp in self.routes:
            if key in url:
                r = resp(url) if callable(resp) else resp
                if not r.url: r.url = url
                return r
        return Resp("missing", 404, url)


def test_search_flow_with_fake_session():
    C.PAUSE = 0.0
    sess = FakeSession([
        ("action=simple", lambda u: Resp(FORM, url=u)),
        ("simpleSearchResults.do", lambda u: Resp(RESULTS_OLD, url=u)),
        ("activeTab=summary", lambda u: Resp(SUMMARY, url=u)),
        ("activeTab=details", lambda u: Resp(DETAILS, url=u)),
    ])
    cli = C.Idox("wyre", session=sess, pause=0)
    cli.base = BASE
    rows, total, url, msg = cli.search("ZZ9 9ZZ")
    assert total == 2 and len(rows) == 2 and msg is None
    post = [c for c in sess.calls if c[0] == "POST"][0]
    assert post[2]["_csrf"] == "tok" and post[2]["searchCriteria.simpleSearchString"] == "ZZ9 9ZZ"


def test_search_flow_bot_check_is_unavailable():
    sess = FakeSession([("action=simple", lambda u: Resp("<div class='awswaf'></div>", url=u))])
    C.COUNCILS["_test"] = {"name": "Test Council", "system": "idox", "base": BASE}
    try:
        orig = C.Idox.__init__

        def init(self, council, session=None, pause=0):
            orig(self, council, session=sess, pause=0)
        C.Idox.__init__ = init
        r = C.search("_test", "ZZ9 9ZZ")
    finally:
        C.Idox.__init__ = orig
        del C.COUNCILS["_test"]
    assert r["status"] == "unavailable" and r["reason"] == "bot_check" and r["fallback"]


def test_notice_flow_with_fake_session():
    sess = FakeSession([
        ("activeTab=documents", lambda u: Resp(DOCS, url=u)),
        ("FUL-DN.pdf", lambda u: Resp("", url=u, ctype="application/pdf", content=b"%PDF-fake")),
    ])
    cli = C.Idox("wyre", session=sess, pause=0)
    cli.base = BASE
    orig = C.pdf_text
    C.pdf_text = lambda data: NOTICE_CONDITIONS
    try:
        n = C._notice(cli, "AAA111", None, None, "99/00001/FUL", ocr_enabled=False)
        assert n["status"] == "ok" and len(n["conditions"]["value"]["items"]) == 3
        assert n["source"].endswith("FUL-DN.pdf")
        n2 = C._notice(cli, "AAA111", "2022-03-01", None, "99/00001/FUL", ocr_enabled=False)
        assert n2["status"] == "not_found"                      # notice dated after the cutoff is hidden
    finally:
        C.pdf_text = orig


def test_download_not_pdf():
    sess = FakeSession([("x.pdf", lambda u: Resp("<html>We are performing some maintenance</html>", url=u))])
    cli = C.Idox("wyre", session=sess, pause=0)
    try:
        cli.download("https://idox.example.invalid/x.pdf")
        assert False, "should raise"
    except C.RegisterError as e:
        assert e.reason == "maintenance"


def test_rate_limit_slows_down():
    n = {"i": 0}

    def flaky(u):
        n["i"] += 1
        return Resp("busy", 429, u, headers={"Retry-After": "0"}) if n["i"] == 1 else Resp("ok", 200, u)
    cli = C.Idox("wyre", session=FakeSession([("p", flaky)]), pause=0.01)
    r = cli._req("GET", "https://idox.example.invalid/p")
    assert r.status_code == 200 and cli.pause > 0.01


class SSLSession(FakeSession):
    """Fails with an SSL error unless the request itself passes verify= a CA bundle path."""
    verify = True

    def request(self, method, url, timeout=None, data=None, **kw):
        if not isinstance(kw.get("verify"), str):
            self.calls.append(("SSL", url, None))
            raise C.requests.exceptions.SSLError("certificate verify failed: unable to get local issuer certificate")
        self.calls.append(("VERIFY", url, kw["verify"]))
        kw.pop("verify")
        return super().request(method, url, timeout=timeout, data=data, **kw)

    def get(self, url, timeout=None, headers=None, **kw):
        return self.request("GET", url, timeout=timeout, **kw)


def test_ssl_error_retries_once_with_intermediate():
    orig = C.aia_bundle
    asked = []
    C.aia_bundle = lambda host, session=None, cert_der=None: asked.append(host) or "/invented/bundle.pem"
    try:
        sess = SSLSession([("p", lambda u: Resp("ok", 200, u))])
        cli = C.Idox("wyre", session=sess, pause=0)
        r = cli._req("GET", "https://idox.example.invalid/p")
        assert r.status_code == 200 and asked == ["idox.example.invalid"]
        assert sess.verify is True                      # the session itself is left alone ...
        assert ("VERIFY", "https://idox.example.invalid/p", "/invented/bundle.pem") in sess.calls  # ... per request
        assert cli._req("GET", "https://idox.example.invalid/p").status_code == 200 and len(asked) == 1
        sess2 = SSLSession([("p", lambda u: Resp("ok", 200, u))])
        assert C.ListReader("preston", session=sess2, pause=0).get("https://list.example.invalid/p") == "ok"
        assert sess2.verify is True
    finally:
        C.aia_bundle = orig


def test_ssl_error_without_fallback_is_clear_reason():
    orig = C.aia_bundle

    def refuse(host, session=None, cert_der=None):
        C.AIA_WHY[host] = "the fetched intermediate certificate is self-signed, so it was refused"
    C.aia_bundle = refuse
    C.COUNCILS["_test"] = {"name": "Test Council", "system": "idox", "base": BASE}
    orig_init = C.Idox.__init__

    def init(self, council, session=None, pause=0):
        orig_init(self, council, session=SSLSession([]), pause=0)
    C.Idox.__init__ = init
    try:
        r = C.search("_test", "ZZ9 9ZZ")
    finally:
        C.Idox.__init__ = orig_init
        C.aia_bundle = orig
        del C.COUNCILS["_test"]
        C.AIA_WHY.clear()
    assert r["status"] == "unavailable" and r["reason"] == "ssl_error" and "by hand" in r.get("detail", "")
    assert "self-signed" in r["detail"]


# ---------------------------------------------------------------- fetched intermediate certificate checks
def _have_crypto():
    try:
        import cryptography  # noqa: F401
        return True
    except ImportError:
        print("skip (cryptography not installed)")
        return False


def _ca(name, signer=None, ca=True, aia=None):
    """-> (cert, key). signer: (cert, key) of the issuer; None = self-signed."""
    import datetime as dt
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import AuthorityInformationAccessOID, NameOID
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    issuer_cert, issuer_key = signer if signer else (None, key)
    now = dt.datetime.now(dt.timezone.utc)
    b = (x509.CertificateBuilder().subject_name(subject)
         .issuer_name(issuer_cert.subject if issuer_cert else subject)
         .public_key(key.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=30))
         .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True))
    if aia:
        b = b.add_extension(x509.AuthorityInformationAccess([x509.AccessDescription(
            AuthorityInformationAccessOID.CA_ISSUERS, x509.UniformResourceIdentifier(aia))]), critical=False)
    return b.sign(issuer_key, hashes.SHA256()), key


def _der(cert):
    from cryptography.hazmat.primitives.serialization import Encoding
    return cert.public_bytes(Encoding.DER)


def test_intermediate_self_signed_is_refused():
    if not _have_crypto(): return
    root = _ca("Test Root CA")
    fake, _k = _ca("Test Intermediate CA")                         # self-signed "intermediate"
    pem, why = C.check_intermediate(_der(fake), roots=[root[0]])
    assert pem is None and "self-signed" in why


def test_intermediate_not_signed_by_a_root_is_refused():
    if not _have_crypto(): return
    root = _ca("Test Root CA")
    imposter = _ca("Test Root CA")                                 # same name as the trusted root, other key
    forged, _k = _ca("Test Intermediate CA", signer=imposter)
    pem, why = C.check_intermediate(_der(forged), roots=[root[0]])
    assert pem is None and "not signed by a trusted root" in why
    pem, why = C.check_intermediate(_der(forged), roots=[])        # no root of that name at all
    assert pem is None and "not signed by a trusted root" in why
    leafish, _k = _ca("Not A CA", signer=root, ca=False)
    assert C.check_intermediate(_der(leafish), roots=[root[0]])[0] is None
    assert C.check_intermediate(b"junk", roots=[root[0]])[0] is None


def test_intermediate_unverifiable_without_cryptography_is_refused():
    saved = {k: v for k, v in sys.modules.items() if k == "cryptography" or k.startswith("cryptography.")}
    for k in saved: del sys.modules[k]
    sys.modules["cryptography"] = None                             # import cryptography now fails
    try:
        pem, why = C.check_intermediate(b"-----BEGIN CERTIFICATE-----\n")
    finally:
        del sys.modules["cryptography"]
        sys.modules.update(saved)
    assert pem is None and "cryptography" in why and "not used" in why


def test_intermediate_signed_by_root_is_accepted():
    if not _have_crypto(): return
    root = _ca("Test Root CA")
    inter = _ca("Test Intermediate CA", signer=root)
    leaf, _k = _ca("idox.example.invalid", signer=inter, ca=False, aia="http://cacerts.example.invalid/Int.crt")
    pem, why = C.check_intermediate(_der(inter[0]), roots=[root[0]], server_der=_der(leaf))
    assert pem and pem.startswith("-----BEGIN CERTIFICATE-----") and why == ""
    other = _ca("Other Intermediate CA", signer=root)              # a real CA cert, but not the site's issuer
    assert C.check_intermediate(_der(other[0]), roots=[root[0]], server_der=_der(leaf))[0] is None


def test_aia_bundle_uses_only_a_checked_intermediate():
    if not _have_crypto(): return
    import tempfile
    root = _ca("Test Root CA")
    inter = _ca("Test Intermediate CA", signer=root)
    fake, _k = _ca("Test Intermediate CA")
    leaf, _k = _ca("idox.example.invalid", signer=inter, ca=False, aia="http://cacerts.example.invalid/Int.crt")

    class S:
        def __init__(self, body): self.body = body
        def get(self, url, timeout=None, headers=None):
            return Resp("", 200, url, content=self.body)
    orig_cache, orig_roots = C.CA_CACHE, C._certifi_roots
    with tempfile.TemporaryDirectory() as tmp:
        C.CA_CACHE, C._certifi_roots = Path(tmp), lambda: [root[0]]
        try:
            host = "idox.example.invalid"
            assert C.aia_bundle(host, S(_der(fake)), cert_der=_der(leaf)) is None
            assert "self-signed" in C.AIA_WHY[host] and not list(Path(tmp).glob("*"))
            out = C.aia_bundle(host, S(_der(inter[0])), cert_der=_der(leaf))
            assert out and "BEGIN CERTIFICATE" in Path(out).read_text(encoding="utf-8") and host not in C.AIA_WHY
            keep = Path(tmp) / f"{host}.intermediate.pem"
            assert keep.exists()
            keep.write_bytes(_der(fake))                           # a tampered cache entry is checked again ...
            assert C.aia_bundle(host, S(_der(fake)), cert_der=_der(leaf)) is None   # ... and not trusted
        finally:
            C.CA_CACHE, C._certifi_roots = orig_cache, orig_roots
            C.AIA_WHY.clear()


def test_aia_issuer_urls_from_certificate_bytes():
    der = b"\x30\x82junk\x86\x2bhttp://cacerts.example.invalid/TestCA.crt\x30more http://ocsp.example.invalid"
    assert C.aia_issuer_urls(der) == ["http://cacerts.example.invalid/TestCA.crt"]
    assert C.aia_issuer_urls(b"") == []


# ---------------------------------------------------------------- planning.data.gov.uk
def test_parse_pdata():
    js = {"entities": [{"entity": 1, "dataset": "article-4-direction-area", "reference": "A4-TEST",
                        "name": "Test Article 4", "start-date": "2020-01-01"}]}
    out = C.parse_pdata_entities(js, "https://pdata.example.invalid/q", "2027-01-01")
    assert out[0]["reference"]["value"] == "A4-TEST" and out[0]["entity"] == 1
    assert out[0]["name"]["source"] == "https://pdata.example.invalid/q"
    assert C.parse_pdata_entities({}, "u", "r") == []


class JResp:
    def __init__(self, js, status=200):
        self._js, self.status_code, self.text = js, status, str(js)

    def json(self):
        return self._js


def test_pdata_fallback_fake():
    class S:
        def get(self, url, **kw):
            if "dataset/planning-application.json" in url:
                return JResp({"entity-count": 0})
            if "dataset/article-4" in url:
                return JResp({"entity-count": 5})
            return JResp({"entities": [{"entity": 9, "dataset": "article-4-direction-area", "reference": "A",
                                         "start-date": "2030-01-01"}]})
    r = C.planning_data_fallback(53.9, -2.9, cutoff="2027-01-01", session=S())
    assert r["datasets"]["planning-application"]["reason"] == "dataset_empty"
    a4 = r["datasets"]["article-4-direction-area"]
    assert a4["status"] == "not_found"                         # the only entity starts after the cutoff


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print("ok  ", name)
            except Exception as e:  # noqa: BLE001
                fails += 1; print("FAIL", name, repr(e))
    sys.exit(1 if fails else 0)

"""Unit tests for agents.facts.scheme_pages. Fake HTTP only, no network.
Run from the emailsync folder: python tests/test_scheme_pages.py   (pytest also works)"""
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agents.facts import scheme_pages as SP  # noqa: E402

HTML = ("<h2>1. About</h2><p>Intro &amp; aims.</p><h3>1.1 Detail</h3><p>Fine print.</p>"
        "<h2>2. Rates</h2><table><tr><th>Code</th><th>Rate</th></tr><tr><td>AB1</td><td>&pound;10</td></tr></table>"
        "<ul><li>first</li><li>second</li></ul><script>var x=1;</script>"
        "<h2>Annex 2: Items</h2><h3>Table 1: CSF items</h3><p>RP15 Concrete yard renewal</p>"
        "<h3>Table 12: Other</h3><p>Not wanted</p>")


class Resp:
    def __init__(self, status, data=None):
        self.status_code, self._data = status, data

    def json(self):
        return self._data


class FakeHTTP:
    """Answers GET by URL from a dict {url_suffix: (status, json)}; counts calls."""
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def get(self, url, params=None, headers=None, auth=None, timeout=None):
        self.calls.append({"url": url, "params": params, "auth": auth})
        for suffix, (status, data) in self.routes.items():
            if url.endswith(suffix):
                return Resp(status, data)
        return Resp(404, {})


def page_json(title, html, updated="2026-09-01T10:00:00Z", **details):
    return {"title": title, "public_updated_at": updated, "document_type": "guidance",
            "details": {"body": html, **details}}


def with_http(fake, fn):
    saved = SP._http
    SP._http = lambda: fake
    try:
        return fn()
    finally:
        SP._http = saved


def tmp():
    return tempfile.mkdtemp(prefix="scheme_pages_test_")


def test_html_to_text():
    text = SP.html_text(HTML)
    assert "Intro & aims." in text and "£10" in text
    assert "Code | Rate" in text and "AB1 | £10" in text
    assert "- first" in text and "- second" in text
    assert "var x" not in text and "<" not in text


def test_body_as_list_and_parts():
    d = {"title": "Guide", "details": {"body": [{"content_type": "text/govspeak", "content": "## no"},
                                                 {"content_type": "text/html", "content": "<p>Body html</p>"}],
                                        "parts": [{"title": "Part two", "body": "<p>Part text</p>"}],
                                        "attachments": [{"title": "Item list"}]}}
    page = SP.page_from_api(d, "/guidance/x")
    text = SP.html_text(page["html"])
    assert "Body html" in text and "## no" not in text
    assert "Part two" in text and "Part text" in text and "Item list" in text
    assert page["url"] == "https://www.gov.uk/guidance/x"


def test_sections_pick_heading_and_children_only():
    lines = SP.html_lines(HTML)
    got = "\n".join(t for _, t in SP.pick_sections(lines, ["1."]))
    assert "Intro" in got and "1.1 Detail" in got and "Fine print" in got and "Rates" not in got
    got = "\n".join(t for _, t in SP.pick_sections(lines, ["Table 1"]))
    assert "RP15" in got and "Table 12" not in got and "Not wanted" not in got
    got = "\n".join(t for _, t in SP.pick_sections(lines, ["1.1"]))
    assert "Fine print" in got and "Intro" not in got


def test_page_cap_and_total_cap():
    big = "<p>" + "word " * 5000 + "</p>"
    cfg = {"k": [{"path": "/a"}, {"path": "/b"}, {"path": "/c"}]}
    fake = FakeHTTP({"/a": (200, page_json("A", big)), "/b": (200, page_json("B", big)),
                     "/c": (200, page_json("C", big))})
    d = tmp()
    try:
        r = with_http(fake, lambda: SP.scheme_text("k", cache_dir=d, config=cfg, page_cap=1000, total_cap=1500))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    assert len(r["pages"]) == 2
    assert len(r["pages"][0]["text"]) <= 1000 + 20 and r["pages"][0]["text"].endswith("[... cut to fit]")
    assert sum(len(p["text"]) for p in r["pages"]) <= 1500 + 20
    assert any("/c" in f["reason"] and "limit" in f["reason"] for f in r["failed"])
    assert not any(c["url"].endswith("/c") for c in fake.calls)      # not fetched once the cap is hit


def test_cache_reused_within_a_day():
    cfg = {"k": [{"path": "/guidance/a", "why": "test"}]}
    fake = FakeHTTP({"/guidance/a": (200, page_json("A", "<p>Hello</p>"))})
    d = tmp()
    try:
        r1 = with_http(fake, lambda: SP.scheme_text("k", cache_dir=d, config=cfg))
        r2 = with_http(fake, lambda: SP.scheme_text("k", cache_dir=d, config=cfg))
        assert len(fake.calls) == 1
        assert r1 == r2 and r1["pages"][0]["text"] == "Hello" and r1["pages"][0]["updated"] == "2026-09-01"
        # older than a day: fetched again; GOV.UK down: stale copy used
        cf = SP._cache_file(d, "/guidance/a")
        blob = json.loads(cf.read_text(encoding="utf-8"))
        blob["saved"] = time.time() - 2 * 86400
        cf.write_text(json.dumps(blob), encoding="utf-8")
        down = FakeHTTP({"/guidance/a": (503, {})})
        r3 = with_http(down, lambda: SP.scheme_text("k", cache_dir=d, config=cfg))
        assert len(down.calls) == 1 and r3["pages"][0]["text"] == "Hello" and not r3["failed"]
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_failed_page_gives_failed_entry():
    cfg = {"k": [{"path": "/gone"}, {"path": "/ok"}, {"path": "/moved"}]}
    fake = FakeHTTP({"/gone": (404, {}), "/ok": (200, page_json("OK", "<p>Fine</p>")),
                     "/moved": (200, {"schema_name": "redirect"})})
    d = tmp()
    try:
        r = with_http(fake, lambda: SP.scheme_text("k", cache_dir=d, config=cfg))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    assert [p["title"] for p in r["pages"]] == ["OK"]
    reasons = [f["reason"] for f in r["failed"]]
    assert all(f["topic"] == "schemes" for f in r["failed"])
    assert any("/gone" in x and "404" in x for x in reasons) and any("/moved" in x and "redirect" in x for x in reasons)


def test_network_error_and_unknown_kit_never_raise():
    class Down:
        def get(self, *a, **k):
            raise RuntimeError("no network")
    d = tmp()
    try:
        r = with_http(Down(), lambda: SP.scheme_text("k", cache_dir=d, config={"k": [{"path": "/a"}]}))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    assert r["pages"] == [] and "no network" in r["failed"][0]["reason"]
    r = SP.scheme_text("nope", config={})
    assert r["pages"] == [] and "no GOV.UK pages listed" in r["failed"][0]["reason"]


def test_config_lists_every_grant_kit():
    cfg = json.loads(SP.CONFIG.read_text(encoding="utf-8"))
    for kit in ("accountants_letter", "cs_advice_letter", "cs_annual_revenue_letter", "csf_support_request",
                "grant_award_letter", "fetf_claim_pack", "sfi_advice_letter", "rle1_answers"):
        assert cfg.get(kit), kit
        for e in cfg[kit]:
            assert e["path"].startswith("/") and e.get("why"), (kit, e)


# ------------------------------------------------------------------------------------------------ Companies House
PROFILE = {"company_number": "01234567", "company_name": "SMITH & SONS FARMS LIMITED", "company_status": "active",
           "date_of_creation": "1998-04-01",
           "registered_office_address": {"address_line_1": "1 Test Lane", "locality": "Testville",
                                         "postal_code": "ZZ9 9ZZ"}}
OFFICERS = {"items": [{"name": "SMITH, Ann", "officer_role": "director"},
                      {"name": "SMITH, Old", "officer_role": "director", "resigned_on": "2010-01-01"},
                      {"name": "CO SEC LTD", "officer_role": "secretary"}]}


def ch_fake(items):
    return FakeHTTP({"/search/companies": (200, {"items": items}), "/company/01234567": (200, PROFILE),
                     "/company/01234567/officers": (200, OFFICERS)})


def with_key(key, fn):
    saved = os.environ.get("COMPANIES_HOUSE_KEY")
    if key is None:
        os.environ.pop("COMPANIES_HOUSE_KEY", None)
    else:
        os.environ["COMPANIES_HOUSE_KEY"] = key
    try:
        return fn()
    finally:
        if saved is None:
            os.environ.pop("COMPANIES_HOUSE_KEY", None)
        else:
            os.environ["COMPANIES_HOUSE_KEY"] = saved


def test_no_key():
    fake = ch_fake([])
    r = with_key(None, lambda: with_http(fake, lambda: SP.companies("Smith Farms Ltd", cache_dir=tmp())))
    assert r["facts"] == [] and r["failed"] == [{"topic": "companies", "reason": "no Companies House key set"}]
    assert fake.calls == []


def test_norm_name():
    assert SP.norm_name("Smith & Sons Farms Ltd.") == SP.norm_name("SMITH AND SONS FARMS LIMITED")
    assert SP.norm_name("Hill Farm Limited Liability Partnership") == SP.norm_name("HILL FARM LLP")
    assert SP.norm_name("Hill Farm LLP") != SP.norm_name("Hill Farm Ltd")


def test_exact_match_gives_facts():
    items = [{"title": "SMITH & SONS FARMS LIMITED", "company_number": "01234567"},
             {"title": "SMITH & SONS FARMS (NORTH) LIMITED", "company_number": "07654321"}]
    fake = ch_fake(items)
    d = tmp()
    try:
        r = with_key("k3y", lambda: with_http(fake, lambda: SP.companies("Smith and Sons Farms Ltd", cache_dir=d)))
        again = with_key("k3y", lambda: with_http(fake, lambda: SP.companies("Smith and Sons Farms Ltd",
                                                                             cache_dir=d)))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    topics = {f["topic"]: f for f in r["facts"]}
    assert set(topics) == {"Company number", "Registered office", "Company status", "Incorporated", "Directors"}
    assert "01234567" in topics["Company number"]["text"]
    assert "1 Test Lane, Testville, ZZ9 9ZZ" in topics["Registered office"]["text"]
    assert "active" in topics["Company status"]["text"] and "1998-04-01" in topics["Incorporated"]["text"]
    assert "SMITH, Ann" in topics["Directors"]["text"] and "Old" not in topics["Directors"]["text"]
    assert "CO SEC" not in topics["Directors"]["text"]
    assert all(f["confidence"] == "high" and "Companies House" in f["source"] for f in r["facts"])
    assert fake.calls[0]["auth"] == ("k3y", "") and not r["failed"]
    assert again == r and len(fake.calls) == 3           # second call from cache


def test_fuzzy_match_gives_no_facts():
    fake = ch_fake([{"title": "SMITH & SONS FARMS (NORTH) LIMITED", "company_number": "07654321"},
                    {"title": "SMITHS FARMS LTD", "company_number": "07777777"}])
    r = with_key("k3y", lambda: with_http(fake, lambda: SP.companies("Smith & Sons Farms Ltd", cache_dir=tmp())))
    assert r["facts"] == [] and r["failed"][0]["reason"].startswith("no exact match")
    assert len(fake.calls) == 1                          # profile never fetched


def test_two_equal_names_is_no_match():
    item, why = SP.match_company("Hill Farm", [{"title": "HILL FARM LIMITED"}, {"title": "HILL FARM LLP"}])
    assert item is None and why.startswith("no exact match")
    item, why = SP.match_company("Hill Farm LLP", [{"title": "HILL FARM LIMITED"}, {"title": "HILL FARM LLP"}])
    assert item["title"] == "HILL FARM LLP"


def test_key_refused():
    fake = FakeHTTP({"/search/companies": (401, {})})
    r = with_key("bad", lambda: with_http(fake, lambda: SP.companies("Smith Farms Ltd", cache_dir=tmp())))
    assert r["facts"] == [] and "401" in r["failed"][0]["reason"]


if __name__ == "__main__":
    n = failed = 0
    for k, v in list(globals().items()):
        if k.startswith("test_") and callable(v):
            try:
                v()
                print(f"PASS {k}")
                n += 1
            except Exception as e:
                failed += 1
                print(f"FAIL {k}: {type(e).__name__}: {e}")
    print(f"{n} passed, {failed} failed")
    sys.exit(1 if failed else 0)

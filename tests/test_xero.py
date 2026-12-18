"""Xero reader checks against a fake Xero: one-time sign-in, token rotation, paging, rate limits, the read-only
guard and the fallback copy. No network, made-up invoices. Run from the emailsync folder: python tests/test_xero.py"""
import sys, os, time, datetime as dt, tempfile, shutil, json
from pathlib import Path
from urllib.parse import urlparse, parse_qs
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from shared import xero as X
from register import tasks as T

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

class Resp:
    def __init__(self, code, body=None, headers=None): self.status_code, self._b, self.headers, self.text = code, body if body is not None else {}, headers or {}, str(body)
    def json(self): return self._b

def inv(i, ref="C900-1", total=120.0):
    return {"Type": "ACCREC", "InvoiceNumber": f"INV-{i:04d}", "Reference": ref, "Contact": {"Name": "Test Farm"}, "Status": "PAID",
            "DateString": "2026-10-16T00:00:00", "SubTotal": total / 1.2, "TotalTax": total - total / 1.2, "Total": total, "AmountDue": 0}

class FakeXero:
    def __init__(self, n=103, limit_once=True, dead=()):
        self.n, self.calls, self.limit_once, self.dead, self.issued = n, [], limit_once, set(dead), 0
    def post(self, url, data=None, timeout=None, **kw):
        self.calls.append(("POST", url, data))
        if data.get("refresh_token") in self.dead: return Resp(400, {"error": "invalid_grant"})
        self.issued += 1
        return Resp(200, {"access_token": "tok", "refresh_token": f"rt-new-{self.issued}", "expires_in": 1800})
    def get(self, url, headers=None, params=None, timeout=None):
        self.calls.append(("GET", url, params, headers))
        if url == X.CONNECTIONS: return Resp(200, [{"tenantId": "T1", "tenantName": "Test Org", "tenantType": "ORGANISATION"}])
        if self.limit_once and params["page"] == 2:
            self.limit_once = False; return Resp(429, headers={"Retry-After": "7"})
        start = (params["page"] - 1) * params["pageSize"]
        rows = [inv(i) for i in range(start, min(start + params["pageSize"], self.n))]
        if start == 0:
            rows[0] = dict(rows[0], Reference="C3-14 - (0515)", DateString="", Date="/Date(1776297600000+0000)/")
            rows[1] = dict(rows[1], Type="ACCPAY")          # a supplier bill: not ours to count
            rows[2] = dict(rows[2], Status="VOIDED")
        return Resp(200, {"Invoices": rows})
    def put(self, *a, **k): raise AssertionError("put reached the fake Xero")
    def delete(self, *a, **k): raise AssertionError("delete reached the fake Xero")

tmp = Path(tempfile.mkdtemp())
tf = tmp / "state" / "xero_token.json"

# --- set-up and token rotation
check("no settings: Xero is skipped", X.fetch({}, token_file=tf) is None)
check("client id but no sign-in yet: skipped", X.fetch({"XERO_CLIENT_ID": "id"}, token_file=tf) is None)
fake, waits = FakeXero(), []
cfg = {"XERO_CLIENT_ID": "id", "XERO_REFRESH_TOKEN": "rt-first"}
rows = X.fetch(cfg, fake, wait=waits.append, token_file=tf)
check("first run uses the token from settings", fake.calls[0][2] == {"grant_type": "refresh_token", "client_id": "id", "refresh_token": "rt-first"})
saved = json.loads(tf.read_text())
check("the new refresh token and the organisation are saved at once", saved["refresh_token"] == "rt-new-1" and saved["tenant_id"] == "T1")
inv_calls = [c for c in fake.calls if c[0] == "GET" and c[1].endswith("/Invoices")]
check("invoice requests name the organisation", all(c[3]["xero-tenant-id"] == "T1" for c in inv_calls))
check("all pages read, 100 at a time; bills and voided invoices left out", len(rows) == 101 and [c[2]["page"] for c in inv_calls] == [1, 2, 2])
check("a rate limit waits as Xero asks", waits == [7])
q = inv_calls[0][2]
check("no where filter sent with summaryOnly (Xero refuses the pair)", "where" not in q and q["summaryOnly"] == "true")
check("job ref read from a messy reference", rows[0]["job"] == "C3-14" and rows[1]["job"] == "C900-1" and rows[1]["number"] == "INV-0003")
check("both Xero date formats are read", rows[0]["date"] == dt.date(2026, 4, 16) and rows[1]["date"] == dt.date(2026, 10, 16))
check("net and total kept", abs(rows[1]["net"] - 100) < 0.01 and rows[1]["total"] == 120)

fake2 = FakeXero(limit_once=False, dead={"rt-first"})
X.fetch(cfg, fake2, token_file=tf)
check("next run uses the saved token, not the used one in settings", fake2.calls[0][2]["refresh_token"] == "rt-new-1"
      and json.loads(tf.read_text())["refresh_token"] == "rt-new-1" and not any(c[1] == X.CONNECTIONS for c in fake2.calls))
fake3 = FakeXero(limit_once=False, dead={"rt-new-1"})
X.fetch(dict(cfg, XERO_REFRESH_TOKEN="rt-resigned", XERO_TENANT_ID="T1"), fake3, token_file=tf)
check("a dead saved token falls back to a new sign-in in settings", [c[2]["refresh_token"] for c in fake3.calls if c[0] == "POST"] == ["rt-new-1", "rt-resigned"])
try:
    X.fetch(cfg, FakeXero(dead={"rt-new-1", "rt-first"}), token_file=tf); raised = ""
except RuntimeError as e: raised = str(e)
check("all tokens dead: a clear message to sign in again", "python -m shared.xero signin" in raised)
class NoConnections(FakeXero):
    def get(self, url, **kw):
        if url == X.CONNECTIONS: self.calls.append(("GET", url)); return Resp(500, {})
        return super().get(url, **kw)
tf2 = tmp / "state2" / "xero_token.json"
try: X.fetch({"XERO_CLIENT_ID": "id", "XERO_REFRESH_TOKEN": "rt-first"}, NoConnections(), token_file=tf2); conn_err = False
except RuntimeError: conn_err = True
check("a failed /connections still keeps the new refresh token (saved first)", conn_err
      and json.loads(tf2.read_text())["refresh_token"] == "rt-new-1")
fake4 = FakeXero(limit_once=False)
X.fetch({"XERO_CLIENT_ID": "id", "XERO_REFRESH_TOKEN": "rt-first"}, fake4, token_file=tf2)
check("next run, no organisation saved yet: found then, and saved", json.loads(tf2.read_text())["tenant_id"] == "T1"
      and any(c[1] == X.CONNECTIONS for c in fake4.calls))

# --- read-only guard
guard = X.ReadOnly(FakeXero())
def refused(fn):
    try: fn(); return False
    except PermissionError: return True
check("guard refuses POST to the API", refused(lambda: guard.post(X.API + "/Invoices", json={})))
check("guard refuses PUT and DELETE", refused(lambda: guard.put(X.API + "/Invoices")) and refused(lambda: guard.delete(X.API + "/Invoices/1")))
check("guard refuses GET outside api.xero.com", refused(lambda: guard.get("https://example.com/x")))

# --- one-time sign-in
seen = {}
def browser(url): seen["url"] = url
def code(): return {"code": "abc", "state": parse_qs(urlparse(seen["url"]).query)["state"][0]}
fs = FakeXero()
name, lines = X.signin("id", fs, open_browser=browser, wait_for_code=code)
qs = parse_qs(urlparse(seen["url"]).query)
check("sign-in asks only for offline access and invoices read", qs["scope"] == ["offline_access accounting.invoices.read"]
      and qs["code_challenge_method"] == ["S256"] and qs["redirect_uri"] == [X.REDIRECT])
post = [c for c in fs.calls if c[0] == "POST"][0][2]
check("the code is swapped with its verifier, no secret", post["grant_type"] == "authorization_code" and post["code"] == "abc"
      and len(post["code_verifier"]) >= 43 and "client_secret" not in post)
check("sign-in prints the three settings lines", name == "Test Org" and lines == ["XERO_CLIENT_ID=id", "XERO_TENANT_ID=T1", "XERO_REFRESH_TOKEN=rt-new-1"])
try: X.signin("id", FakeXero(), open_browser=browser, wait_for_code=lambda: {"code": "abc", "state": "wrong"}); bad = False
except RuntimeError: bad = True
check("a sign-in answer for another request is refused", bad)

# --- the copy and the board's choice of source
X.save_csv(rows, tmp / "copy.csv")
back = T.read_xero(tmp / "copy.csv")
check("saved copy reads back the same", len(back) == 101 and back[0]["job"] == "C3-14" and back[1]["total"] == 120 and back[0]["date"] == dt.date(2026, 4, 16))
T.XERO_COPY = tmp / "state" / "xero_invoices.csv"
log = []
def boom(cfg): raise RuntimeError("Xero sign-in failed (400)")
got = T.xero_rows(settings_path=tmp / "none.env", log=log.append, fetch=lambda cfg: rows)
check("no copy today: read live and keep a copy", len(got) == 101 and T.XERO_COPY.exists())
got = T.xero_rows(settings_path=tmp / "none.env", log=log.append, fetch=boom)
check("today's copy is used without reading Xero again", len(got) == 101 and log[-1].startswith("Xero: using today's invoices")
      and X.fetched_file(T.XERO_COPY).name == "xero_fetched.txt" and X.fetched_at(T.XERO_COPY) is not None)
three_ago = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=3)
X.save_csv(rows, T.XERO_COPY, now=three_ago)           # read 3 days ago, but the state's unzip dated the file today
now_ = time.time(); os.utime(T.XERO_COPY, (now_, now_))
got = T.xero_rows(settings_path=tmp / "none.env", log=log.append, fetch=boom)
check("freshness from the time read, not the file date: an unzipped old copy is not today's", len(got) == 101
      and "3 days old" in log[-1] and three_ago.strftime("%Y-%m-%d") in log[-1])
X.fetched_file(T.XERO_COPY).unlink()
calls = []
got = T.xero_rows(settings_path=tmp / "none.env", log=log.append, fetch=lambda cfg: calls.append(1) or boom(cfg))
check("no record of when the copy was read: Xero is read again; if that fails, the copy is used and its age is unknown",
      calls == [1] and len(got) == 101 and "not known" in log[-1])
T.XERO_COPY.unlink()
check("no Xero and no copy: master only", T.xero_rows(settings_path=tmp / "none.env", log=log.append, fetch=lambda cfg: None) == [])
check("an export given on the command line wins", len(T.xero_rows(tmp / "copy.csv", fetch=boom)) == 101)

# --- token age: Xero drops a refresh token after 60 days unused, so a token not renewed for 45 days is flagged
ta = tmp / "age" / "xero_token.json"
now = dt.datetime(2026, 12, 18, 6, 0, tzinfo=dt.timezone.utc)
check("no saved token: its age is reported as not known", X.token_age(ta, now)[0] is None and "not recorded" in X.token_age_warning(ta, now))
ta.parent.mkdir(parents=True, exist_ok=True)
ta.write_text(json.dumps({"refresh_token": "r", "tenant_id": "T"}))
check("saved token with no date: age not known, said so", "not known" in X.token_age_warning(ta, now))
ta.write_text(json.dumps({"refresh_token": "r", "saved": (now - dt.timedelta(days=10)).isoformat()}))
check("renewed 10 days ago: no warning", X.token_age_warning(ta, now) == "" and int(X.token_age(ta, now)[0]) == 10)
ta.write_text(json.dumps({"refresh_token": "r", "saved": (now - dt.timedelta(days=50)).isoformat()}))
w = X.token_age_warning(ta, now)
check("renewed 50 days ago: a warning naming the age and the fix", w.startswith("WARNING") and "50 days" in w and "signin" in w)

# --- failure alert helper (shared/alert.py): names failed steps, warns without a webhook, never raises
from shared import alert as A
steps = json.dumps({"early": {"outcome": "success"}, "daily": {"outcome": "failure"}, "board": {"outcome": "skipped"}})
txt = A.failure_text("Daily", "https://github.com/x/y/actions/runs/1", steps)
check("alert text names the workflow, the failed step and the run link", "'Daily'" in txt and "daily" in txt and "board" not in txt and "runs/1" in txt)
check("webhook read from the SETTINGS_ENV text", A.webhook_url({"SETTINGS_ENV": "A=1\nTEAMS_WEBHOOK_URL=https://hook\n"}, tmp / "none.env") == "https://hook")
check("no webhook: not sent, no error", A.send("x", url="") is False)
posted = []
check("webhook set: posted once through runlog's poster", A.send("x", url="https://hook", post=lambda u, **k: posted.append(u)) and posted == ["https://hook"])

shutil.rmtree(tmp, ignore_errors=True)
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

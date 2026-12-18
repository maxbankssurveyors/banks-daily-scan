"""
xero.py - read the firm's sales invoices from Xero. Read only: the only requests this module can send are the
sign-in token request and GET requests to the Xero API. It never creates, changes, sends or approves anything.

Why: the master's Invoices tab is built from invoice files in the job folders and stops in May 2026, when the
firm moved to Xero. Without Xero, jobs billed since then look unbilled and the Job board shows false
"Raise fee account" tasks (86 of 107 on 30 Nov 2026).

Access, at no cost (Maxwell, 7 Dec 2026): a Xero app on the free plan, which allows the "Web + PKCE" sign-in
only (client credentials need a paid plan). Scopes: accounting.invoices.read, plus offline_access so the run
can stay signed in.
- Once, on his PC, Maxwell runs `python -m shared.xero signin`, signs in to Xero in the browser and approves
  read-only access to invoices. It prints three lines for the XERO_ENV secret:
      XERO_CLIENT_ID=...      XERO_TENANT_ID=...      XERO_REFRESH_TOKEN=...
- Each run swaps the refresh token for a new one (Xero rotates them) and saves the new one at once in
  output/xero_token.json, which travels in the SharePoint state, never in git. The token in XERO_ENV is only
  the first one; after that the saved one is used.
- A refresh token lapses after 60 days unused. If the saved token stops working (the state was not saved, or
  the app was disconnected), the run falls back to the last invoices read and says so; Maxwell signs in again.
- Run `python -m shared.xero fetch` in the daily workflow BEFORE the state is pushed, so the new token is saved.

With no XERO_CLIENT_ID, fetch() returns None and the board is built from the master alone.
The rows have the shape register.tasks.read_xero() reads from an export: job, date, net, total, number, status, due.
"""
import base64
import csv
import datetime as dt
import hashlib
import json
import re
import secrets
import sys
import time
from pathlib import Path
from urllib.parse import urlencode, urlparse, parse_qs

ROOT = Path(__file__).resolve().parent.parent
TOKEN_FILE = ROOT / "output" / "xero_token.json"
COPY = ROOT / "output" / "xero_invoices.csv"
AUTH_URL = "https://login.xero.com/identity/connect/authorize"
TOKEN_URL = "https://identity.xero.com/connect/token"
CONNECTIONS = "https://api.xero.com/connections"
API = "https://api.xero.com/api.xro/2.0"
SCOPES = "offline_access accounting.invoices.read"
REDIRECT = "http://localhost:8765/callback"
PAGE = 100
SKIP = ("DRAFT", "SUBMITTED", "DELETED", "VOIDED")     # only invoices that were really issued
FIELDS = ["invoice_number", "reference", "contact_name", "invoice_date", "status", "amount_net", "amount_tax",
          "amount_total", "amount_due"]
JOBREF = re.compile(r"\bC?\s?(\d{1,3})\s?-\s?(\d{1,3})\b", re.I)


class ReadOnly:
    """Wraps a requests-like session: GET only to api.xero.com, POST only to the sign-in token endpoint."""
    def __init__(self, session):
        self._s = session
    def get(self, url, **kw):
        if not url.startswith("https://api.xero.com/"): raise PermissionError(f"xero.py reads only from api.xero.com, not {url}")
        return self._s.get(url, **kw)
    def post(self, url, **kw):
        if url != TOKEN_URL: raise PermissionError("xero.py is read only: the only POST allowed is the sign-in token")
        return self._s.post(url, **kw)
    def __getattr__(self, name):
        if name in ("put", "patch", "delete", "request"): raise PermissionError(f"xero.py is read only: {name} refused")
        raise AttributeError(name)


def settings(path):
    cfg = {}
    p = Path(path)
    if not p.exists(): return cfg
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1); cfg[k.strip()] = v.strip()
    return cfg


# ---------------------------------------------------------------- tokens
def _token(session, data):
    r = session.post(TOKEN_URL, data=data, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"Xero sign-in failed ({r.status_code}): {r.text[:200]}")
    return r.json()

def refresh(session, client_id, refresh_token):
    """-> {'access_token', 'refresh_token', ...}. The old refresh token stops working soon after."""
    return _token(session, {"grant_type": "refresh_token", "client_id": client_id, "refresh_token": refresh_token})

def tenant_of(session, access_token):
    r = session.get(CONNECTIONS, headers={"Authorization": f"Bearer {access_token}"}, timeout=30)
    if r.status_code != 200: raise RuntimeError(f"Xero connections failed ({r.status_code})")
    orgs = [c for c in r.json() if c.get("tenantType", "ORGANISATION") == "ORGANISATION"]
    if not orgs: raise RuntimeError("the Xero sign-in has no organisation connected")
    return orgs[0]["tenantId"], orgs[0].get("tenantName", "")

def load_token(path=TOKEN_FILE):
    try: return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError): return {}

def save_token(tok, tenant, path=TOKEN_FILE):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps({"refresh_token": tok["refresh_token"], "tenant_id": tenant,
                                      "saved": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}), encoding="utf-8")


TOKEN_WARN_DAYS = 45   # Xero refresh tokens lapse after 60 days unused: warn with two weeks to spare

def token_age(path=TOKEN_FILE, now=None):
    """-> (days since the saved refresh token was last renewed, or None, and why it is not known)."""
    if not Path(path).exists(): return None, "no saved Xero token yet (the first run uses the one in XERO_ENV, whose date is not recorded)"
    saved = load_token(path).get("saved")
    if not saved: return None, "the saved Xero token has no date, so its age is not known"
    try: when = dt.datetime.fromisoformat(saved)
    except ValueError: return None, f"the saved Xero token's date ({saved[:40]}) cannot be read, so its age is not known"
    if when.tzinfo is None: when = when.replace(tzinfo=dt.timezone.utc)
    now = now or dt.datetime.now(dt.timezone.utc)
    return (now - when).total_seconds() / 86400, ""

def token_age_warning(path=TOKEN_FILE, now=None, warn_days=TOKEN_WARN_DAYS):
    """-> a warning line when the saved token was last renewed more than warn_days ago (or its age is unknown), else ""."""
    days, why = token_age(path, now)
    if days is None: return f"Xero token age: {why}"
    if days > warn_days:
        return (f"WARNING: the Xero refresh token was last renewed {int(days)} days ago; Xero drops it after 60 days unused. "
                "If this run cannot renew it, run `python -m shared.xero signin` and replace the XERO_ENV secret")
    return ""


# ---------------------------------------------------------------- invoices
def _date(inv):
    s = inv.get("DateString") or ""
    if s: return dt.date.fromisoformat(s[:10])
    m = re.search(r"/Date\((\d+)", str(inv.get("Date") or ""))
    return dt.datetime.fromtimestamp(int(m.group(1)) / 1000, dt.timezone.utc).date() if m else None

def _ref(s):
    m = JOBREF.search(str(s or ""))
    return f"C{int(m.group(1))}-{int(m.group(2))}" if m else None

def invoices(session, access_token, tenant, wait=time.sleep):
    """All issued sales invoices, oldest first, as rows (see the module notes)."""
    head = {"Authorization": f"Bearer {access_token}", "xero-tenant-id": tenant, "Accept": "application/json"}
    # Xero refuses a where filter together with summaryOnly, so sales invoices are picked out here
    out, page, tries = [], 1, 0
    while True:
        r = session.get(f"{API}/Invoices", headers=head, timeout=60,
                        params={"page": page, "pageSize": PAGE, "summaryOnly": "true"})
        if r.status_code == 429 and tries < 5:          # rate limit: wait as Xero asks, then try again
            tries += 1; wait(int(r.headers.get("Retry-After", "60"))); continue
        if r.status_code != 200:
            raise RuntimeError(f"Xero invoices page {page} failed ({r.status_code}): {r.text[:200]}")
        tries = 0
        got = r.json().get("Invoices") or []
        for inv in got:
            if inv.get("Type") != "ACCREC" or inv.get("Status") in SKIP: continue
            out.append({"job": _ref(inv.get("Reference")), "date": _date(inv), "number": inv.get("InvoiceNumber"),
                        "reference": inv.get("Reference") or "", "contact": (inv.get("Contact") or {}).get("Name", ""),
                        "status": inv.get("Status"), "net": float(inv.get("SubTotal") or 0),
                        "tax": float(inv.get("TotalTax") or 0), "total": float(inv.get("Total") or 0),
                        "due": float(inv.get("AmountDue") or 0)})
        if len(got) < PAGE: break
        page += 1
    return sorted(out, key=lambda x: (x["date"] or dt.date.min, x["number"] or ""))

def fetched_file(path=COPY):
    """output/xero_invoices.csv -> output/xero_fetched.txt: when the copy was read from Xero (UTC, ISO).
    A file date can't say this: the state's unzip re-dates every file to the time of the unzip."""
    return Path(path).with_name("xero_fetched.txt")

def fetched_at(path=COPY):
    """-> when the copy at `path` was read from Xero (aware UTC datetime), or None if not known."""
    try:
        t = dt.datetime.fromisoformat(fetched_file(path).read_text(encoding="utf-8").strip().replace("Z", "+00:00"))
    except (OSError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)

def save_csv(rows, path=COPY, now=None):
    """Keep a copy of what was read (in the state folder, never in git), in the export's column names, and the
    time it was read beside it (fetched_file)."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(FIELDS)
        for x in rows:
            w.writerow([x["number"], x["reference"], x["contact"], x["date"].isoformat() if x["date"] else "", x["status"],
                        x["net"], x["tax"], x["total"], x["due"]])
    now = now or dt.datetime.now(dt.timezone.utc)
    fetched_file(path).write_text(now.isoformat(timespec="seconds") + "\n", encoding="utf-8")   # only once the copy is whole

def fetch(cfg, session=None, wait=time.sleep, token_file=TOKEN_FILE):
    """-> invoice rows, or None when Xero is not set up. Saves the new refresh token before reading invoices."""
    cid = cfg.get("XERO_CLIENT_ID")
    if not cid: return None
    saved = load_token(token_file)
    tries = [(saved.get("refresh_token"), saved.get("tenant_id"))]
    tries.append((cfg.get("XERO_REFRESH_TOKEN"), cfg.get("XERO_TENANT_ID")))   # first token, or a new sign-in
    tries = [t for i, t in enumerate(tries) if t[0] and t[0] not in [u[0] for u in tries[:i]]]
    if not tries: return None
    if session is None:
        import requests
        session = requests.Session()
    s, err = ReadOnly(session), None
    for rt, tenant in tries:
        try: tok = refresh(s, cid, rt)
        except RuntimeError as e: err = e; continue
        tenant = tenant or cfg.get("XERO_TENANT_ID") or ""
        save_token(tok, tenant, token_file)        # at once: the old refresh token no longer works
        if not tenant:
            tenant = tenant_of(s, tok["access_token"])[0]
            save_token(tok, tenant, token_file)
        return invoices(s, tok["access_token"], tenant, wait)
    raise RuntimeError(f"{err}. The saved Xero sign-in no longer works: run `python -m shared.xero signin` and replace the XERO_ENV secret")


# ---------------------------------------------------------------- one-time sign-in (Maxwell, on his PC)
def pkce_pair():
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge

def auth_url(client_id, challenge, state):
    return AUTH_URL + "?" + urlencode({"response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT,
                                       "scope": SCOPES, "state": state, "code_challenge": challenge,
                                       "code_challenge_method": "S256"})

def signin(client_id, session=None, open_browser=None, wait_for_code=None):
    """Open the Xero sign-in, wait for the redirect to localhost, and return the XERO_ENV lines."""
    import http.server, webbrowser
    if session is None:
        import requests
        session = requests.Session()
    verifier, challenge = pkce_pair()
    state = secrets.token_urlsafe(16)
    (open_browser or webbrowser.open)(auth_url(client_id, challenge, state))

    def _wait():
        got = {}
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                got.update({k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()})
                self.send_response(200); self.send_header("Content-Type", "text/plain; charset=utf-8"); self.end_headers()
                self.wfile.write("Xero sign-in received. You can close this tab and go back to the terminal.".encode())
            def log_message(self, *a): pass
        srv = http.server.HTTPServer(("localhost", 8765), H)
        while "code" not in got and "error" not in got: srv.handle_request()
        srv.server_close()
        return got
    got = (wait_for_code or _wait)()
    if got.get("error"): raise RuntimeError(f"Xero sign-in was not completed: {got['error']}")
    if got.get("state") != state: raise RuntimeError("Xero sign-in answer did not match this request; try again")
    s = ReadOnly(session)
    tok = _token(s, {"grant_type": "authorization_code", "client_id": client_id, "code": got["code"],
                     "redirect_uri": REDIRECT, "code_verifier": verifier})
    tenant, name = tenant_of(s, tok["access_token"])
    return name, [f"XERO_CLIENT_ID={client_id}", f"XERO_TENANT_ID={tenant}", f"XERO_REFRESH_TOKEN={tok['refresh_token']}"]


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "signin":
        cid = argv[2] if len(argv) > 2 else input("Xero app client id: ").strip()
        name, lines = signin(cid)
        print(f"\nSigned in to {name}, read-only access to invoices.\nPut these three lines in a GitHub secret named XERO_ENV "
              "(Settings > Secrets and variables > Actions), then close this window. Do not run the board on this PC with them afterwards: the first run must be "
              "the one on GitHub.\n")
        print("\n".join(lines))
    elif cmd == "fetch":
        cfg = settings(ROOT / "settings.env")
        warn = token_age_warning() if cfg.get("XERO_CLIENT_ID") else ""
        if warn:
            print(warn)   # the step's log (output/ci_logs, saved with the state)
            if warn.startswith("WARNING"):
                from .alert import send
                send("Banks: " + warn, url=cfg.get("TEAMS_WEBHOOK_URL") or None)
        rows = fetch(cfg)
        if rows is None: print("Xero: not set up (no XERO_CLIENT_ID and refresh token); skipped"); return 0
        save_csv(rows, COPY)
        print(f"Xero: {len(rows)} invoices read (read only), saved to output/xero_invoices.csv (time read in output/xero_fetched.txt)")
    else:
        print("usage: python -m shared.xero signin [client id] | fetch"); return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

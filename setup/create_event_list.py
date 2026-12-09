"""
create_event_list.py - creates the "Agent events" list (the agents' noticeboard) on the Banks SharePoint site.
Run once, by Maxwell, from the emailsync folder:  python setup/create_event_list.py
It prints the site id and list id to add to settings (EVENTS_SITE_ID, EVENTS_LIST_ID).

It only creates a SharePoint list. It does not touch email, mailboxes or permissions. The app needs write
access to the site (Sites.Selected with a 'write' grant), as the daily run already has.
Settings used: CLIENT_ID, TENANT_ID, CLIENT_SECRET, and SITE (e.g. bankscharteredsurveyors.sharepoint.com:/sites/Banks).
"""
import sys, json
from pathlib import Path
import requests, msal
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cards"))
from common import settings

G = "https://graph.microsoft.com/v1.0"
COLUMNS = [
    {"name": "Agent", "text": {}, "indexed": True},
    {"name": "JobRef", "text": {}, "indexed": True},
    {"name": "Status", "choice": {"choices": ["new", "claimed", "done", "failed", "skipped"]}, "indexed": True, "defaultValue": {"value": "new"}},
    {"name": "Data", "text": {"allowMultipleLines": True, "linesForEditing": 6}},
    {"name": "Link", "text": {}},
    {"name": "Note", "text": {"allowMultipleLines": True}},
    {"name": "ClaimedBy", "text": {}},
]

def main():
    cfg = settings()
    site_path = cfg.get("SITE")
    if not site_path: sys.exit("Add SITE=<host>:/sites/<name> to settings.env first")
    app = msal.ConfidentialClientApplication(cfg["CLIENT_ID"], authority=f"https://login.microsoftonline.com/{cfg['TENANT_ID']}", client_credential=cfg["CLIENT_SECRET"])
    h = {"Authorization": "Bearer " + app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])["access_token"]}
    site = requests.get(f"{G}/sites/{site_path}", headers=h, timeout=60); site.raise_for_status(); sid = site.json()["id"]
    existing = requests.get(f"{G}/sites/{sid}/lists", headers=h, params={"$filter": "displayName eq 'Agent events'"}, timeout=60).json().get("value", [])
    if existing:
        print(f"Already there.\nEVENTS_SITE_ID={sid}\nEVENTS_LIST_ID={existing[0]['id']}"); return
    body = {"displayName": "Agent events", "description": "The Banks agents' noticeboard. Written by the agents: please do not edit.",
            "columns": COLUMNS, "list": {"template": "genericList"}}
    r = requests.post(f"{G}/sites/{sid}/lists", headers={**h, "Content-Type": "application/json"}, data=json.dumps(body), timeout=60)
    r.raise_for_status()
    print(f"Created.\nEVENTS_SITE_ID={sid}\nEVENTS_LIST_ID={r.json()['id']}")
    print("Also index the Title column (List settings > Indexed columns) so lookups by event type stay fast.")

if __name__ == "__main__":
    main()

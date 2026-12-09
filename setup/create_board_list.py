"""
create_board_list.py - creates the "Job board" List on the Banks SharePoint site (the team's daily board; see
shared/board_list.py). Run once, from the emailsync folder:  python setup/create_board_list.py
It prints the two lines to add to settings (BOARD_SITE_ID, BOARD_LIST_ID). Running it again changes nothing.

It only creates a SharePoint List, using the daily run's own sign-in (Sites.Selected with a 'write' grant on the
site). It does not touch email, mailboxes or permissions.
Settings used: CLIENT_ID, TENANT_ID, CLIENT_SECRET, and SITE if set (default: the Banks site).
"""
import sys
from pathlib import Path
import requests, msal
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "cards"))
from common import settings                         # noqa: E402
from shared.board_list import COLUMNS, G           # noqa: E402

NAME = "Job board"
SITE = "bankssurveyors.sharepoint.com:/sites/BanksCharteredSurveyors"


def main():
    cfg = settings()
    app = msal.ConfidentialClientApplication(cfg["CLIENT_ID"], authority=f"https://login.microsoftonline.com/{cfg['TENANT_ID']}",
                                             client_credential=cfg["CLIENT_SECRET"])
    h = {"Authorization": "Bearer " + app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])["access_token"]}
    site = requests.get(f"{G}/sites/{cfg.get('SITE') or SITE}", headers=h, timeout=60); site.raise_for_status()
    sid = site.json()["id"]
    have = requests.get(f"{G}/sites/{sid}/lists", headers=h, params={"$select": "id,displayName"}, timeout=60)
    have.raise_for_status()
    found = [x for x in have.json().get("value", []) if x.get("displayName") == NAME]
    if found:
        print(f"Already there.\nBOARD_SITE_ID={sid}\nBOARD_LIST_ID={found[0]['id']}"); return
    body = {"displayName": NAME, "columns": COLUMNS, "list": {"template": "genericList"},
            "description": "The team's daily Job board. Written by the morning run and by the board page: please do not edit here."}
    r = requests.post(f"{G}/sites/{sid}/lists", headers={**h, "Content-Type": "application/json"}, json=body, timeout=60)
    if not r.ok: sys.exit(f"Could not create the List ({r.status_code}): {r.text[:300]}")
    print(f"Created.\nBOARD_SITE_ID={sid}\nBOARD_LIST_ID={r.json()['id']}")


if __name__ == "__main__":
    main()

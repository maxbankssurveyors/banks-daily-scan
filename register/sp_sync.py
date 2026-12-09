"""Read/write the live register and evidence packs on SharePoint. Uses the same app sign-in as the scan.
Writing needs the app to have write access to the Banks site (Sites.Selected with a 'write' grant)."""
import time, requests
from urllib.parse import quote

G = "https://graph.microsoft.com/v1.0"
class SP:
    def __init__(self, token_fn, drive, log):
        self.token_fn, self.drive, self.log = token_fn, drive, log
    def _h(self, extra=None):
        h = {"Authorization": "Bearer " + self.token_fn()}
        h.update(extra or {}); return h
    def item(self, path):
        r = requests.get(f"{G}/drives/{self.drive}/root:/{quote(path)}", headers=self._h(), timeout=60)
        return r.json() if r.status_code == 200 else None
    def download(self, path, dest):
        """-> eTag of the version downloaded, or None if the file doesn't exist yet."""
        it = self.item(path)
        if not it: return None
        for a in range(5):
            r = requests.get(f"{G}/drives/{self.drive}/items/{it['id']}/content", headers=self._h(), timeout=300)
            if r.status_code == 200:
                open(dest, "wb").write(r.content); return it.get("eTag")
            time.sleep(2 ** a)
        raise RuntimeError(f"could not download {path}: {r.status_code}")
    def upload(self, path, src, if_match=None):
        """Upload with a version check. Returns 'ok', 'changed' if someone saved the file since if_match, or 'locked' if
        SharePoint refuses because the file is open in Excel somewhere (423), so the caller can wait and try again."""
        data = open(src, "rb").read()
        folder, name = path.rsplit("/", 1)
        hdr = {"If-Match": if_match} if if_match else {}
        if len(data) < 3_500_000:
            r = requests.put(f"{G}/drives/{self.drive}/root:/{quote(path)}:/content", headers=self._h(hdr), data=data, timeout=300)
        else:
            s = requests.post(f"{G}/drives/{self.drive}/root:/{quote(path)}:/createUploadSession", headers=self._h(dict(hdr, **{"Content-Type": "application/json"})),
                              json={"item": {"@microsoft.graph.conflictBehavior": "replace"}}, timeout=60)
            if s.status_code == 412: return "changed"
            if s.status_code == 423: return "locked"
            s.raise_for_status(); url = s.json()["uploadUrl"]; chunk = 5 * 1024 * 1024; r = None
            for i in range(0, len(data), chunk):
                part = data[i:i + chunk]
                r = requests.put(url, headers={"Content-Range": f"bytes {i}-{i + len(part) - 1}/{len(data)}"}, data=part, timeout=300)
                if r.status_code not in (200, 201, 202): break
        if r.status_code == 412: return "changed"
        if r.status_code == 423: return "locked"
        if r.status_code in (401, 403): raise PermissionError("the app can't write to SharePoint yet (needs Sites.Selected 'write' on the Banks site)")
        r.raise_for_status(); return "ok"
    def upload_small(self, path, data: bytes):
        r = requests.put(f"{G}/drives/{self.drive}/root:/{quote(path)}:/content", headers=self._h(), data=data, timeout=120)
        if r.status_code in (401, 403): raise PermissionError("no write access")
        r.raise_for_status()

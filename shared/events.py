"""
events.py - the agents' noticeboard. Agents never call each other: each posts an event when it finishes
something, and the next agent picks it up. One event = one thing that happened, e.g. "job.opened C16-4",
"pack.drafted C16-4", "invoice.paid C16-4".

Two boards with the same methods:
  LocalBoard          a JSON-lines file. For tests, dry-runs and running on one machine.
  SharePointListBoard the "Agent events" list in SharePoint (Microsoft Graph), so client details stay in
                      Microsoft 365 and staff can open the list. Created by setup/create_event_list.py.

Claiming is safe when two runs look at once: an event is claimed only if it has not changed since it was
read (its version tag), so it is worked on exactly once.
"""
import json, re, uuid, datetime as dt
from dataclasses import dataclass, field, asdict
from pathlib import Path

STATUSES = ("new", "claimed", "done", "failed", "skipped")
TYPE_RE = re.compile(r"^[a-z_]+\.[a-z_]+$")          # noun.verb, e.g. job.opened, master.change, agent.run

def now_iso():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

@dataclass
class Event:
    type: str                       # noun.verb
    agent: str                      # who posted it
    job_ref: str = ""
    data: dict = field(default_factory=dict)
    status: str = "new"
    link: str = ""                  # a SharePoint link to the draft, pack or file, if any
    note: str = ""                  # why it failed or was skipped
    claimed_by: str = ""
    id: str = ""
    created: str = ""
    etag: str = ""                  # version tag, for safe claiming

    def check(self):
        if not TYPE_RE.match(self.type or ""): raise ValueError(f"event type must look like noun.verb: {self.type!r}")
        if not self.agent: raise ValueError("an event needs the agent that posted it")
        if self.status not in STATUSES: raise ValueError(f"unknown status {self.status!r}")
        return self


class LocalBoard:
    """The noticeboard as a JSON-lines file (one event per line)."""
    def __init__(self, path):
        self.path = Path(path); self.path.parent.mkdir(parents=True, exist_ok=True)

    def _all(self):
        if not self.path.exists(): return []
        return [Event(**json.loads(l)) for l in self.path.read_text(encoding="utf-8").splitlines() if l.strip()]

    def _save(self, events):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text("".join(json.dumps(asdict(e), ensure_ascii=False) + "\n" for e in events), encoding="utf-8")
        tmp.replace(self.path)

    def post(self, ev: Event) -> Event:
        ev.check()
        ev.id = ev.id or uuid.uuid4().hex[:12]; ev.created = ev.created or now_iso(); ev.etag = "1"
        evs = self._all(); evs.append(ev); self._save(evs)
        return ev

    def find(self, type=None, status=None, job_ref=None, agent=None):
        """Events matching every filter given, oldest first."""
        # The file is in posting order, which is exact even for events posted in the same second
        return [e for e in self._all() if (type is None or e.type == type) and (status is None or e.status == status)
                and (job_ref is None or e.job_ref == job_ref) and (agent is None or e.agent == agent)]

    def _update(self, ev, etag, **changes):
        evs = self._all()
        for i, e in enumerate(evs):
            if e.id == ev.id:
                if etag is not None and e.etag != etag: return None
                for k, v in changes.items(): setattr(e, k, v)
                e.etag = str(int(e.etag or "0") + 1); evs[i] = e; self._save(evs)
                return e
        return None

    def claim(self, ev: Event, by: str) -> bool:
        """True if this run now owns the event; False if another run claimed or changed it first."""
        if ev.status != "new": return False
        got = self._update(ev, ev.etag, status="claimed", claimed_by=by)
        if got: ev.status, ev.claimed_by, ev.etag = got.status, got.claimed_by, got.etag
        return bool(got)

    def finish(self, ev: Event, status="done", note=""):
        if status not in ("done", "failed", "skipped"): raise ValueError(status)
        got = self._update(ev, None, status=status, note=note[:500])
        if got: ev.status, ev.note, ev.etag = got.status, got.note, got.etag
        return ev


class SharePointListBoard:
    """The noticeboard as a SharePoint list, through Microsoft Graph.
    List columns (see setup/create_event_list.py): Title = event type, Agent, JobRef, Status, Data (JSON),
    Link, Note, ClaimedBy. Created time and version tag come from SharePoint itself."""
    G = "https://graph.microsoft.com/v1.0"

    def __init__(self, token_fn, site_id, list_id, session=None):
        import requests
        self.token_fn, self.site, self.list = token_fn, site_id, list_id
        self.http = session or requests.Session()

    def _h(self, extra=None):
        h = {"Authorization": "Bearer " + self.token_fn(), "Content-Type": "application/json"}
        h.update(extra or {}); return h

    def _items(self):
        return f"{self.G}/sites/{self.site}/lists/{self.list}/items"

    @staticmethod
    def _from_item(it):
        f = it.get("fields", {})
        try: data = json.loads(f.get("Data") or "{}")
        except ValueError: data = {"raw": f.get("Data")}
        return Event(type=f.get("Title", ""), agent=f.get("Agent", ""), job_ref=f.get("JobRef") or "", data=data,
                     status=f.get("Status") or "new", link=f.get("Link") or "", note=f.get("Note") or "",
                     claimed_by=f.get("ClaimedBy") or "", id=str(it.get("id", "")),
                     created=it.get("createdDateTime", ""), etag=it.get("eTag", ""))

    def post(self, ev: Event) -> Event:
        ev.check()
        fields = {"Title": ev.type, "Agent": ev.agent, "JobRef": ev.job_ref, "Status": ev.status,
                  "Data": json.dumps(ev.data, ensure_ascii=False, default=str), "Link": ev.link, "Note": ev.note[:500]}
        r = self.http.post(self._items(), headers=self._h(), json={"fields": fields}, timeout=60)
        r.raise_for_status()
        return self._from_item({**r.json(), "fields": {**fields, **r.json().get("fields", {})}})

    def find(self, type=None, status=None, job_ref=None, agent=None):
        flt = [f"fields/{col} eq '{val.replace(chr(39), chr(39) * 2)}'" for col, val in
               (("Title", type), ("Status", status), ("JobRef", job_ref), ("Agent", agent)) if val is not None]
        params = {"expand": "fields", "$top": "200"}
        if flt: params["$filter"] = " and ".join(flt)
        url, out = self._items(), []
        # Status, Title and JobRef are indexed columns (setup script), so the filter is reliable on a big list
        hdr = self._h({"Prefer": "HonorNonIndexedQueriesWarningMayFailRandomly"})
        while url:
            r = self.http.get(url, headers=hdr, params=params, timeout=60); r.raise_for_status()
            body = r.json(); out += [self._from_item(i) for i in body.get("value", [])]
            url, params = body.get("@odata.nextLink"), None
        # SharePoint item ids count up, so they give the exact posting order
        return sorted(out, key=lambda e: (int(e.id) if e.id.isdigit() else 0, e.created))

    def _patch(self, ev, fields, if_match=None):
        hdr = self._h({"If-Match": if_match} if if_match else None)
        r = self.http.patch(f"{self._items()}/{ev.id}/fields", headers=hdr, json=fields, timeout=60)
        if r.status_code == 412: return False          # changed since we read it: someone else has it
        r.raise_for_status(); return True

    def claim(self, ev: Event, by: str) -> bool:
        if ev.status != "new": return False
        if not self._patch(ev, {"Status": "claimed", "ClaimedBy": by}, if_match=ev.etag or "*"): return False
        ev.status, ev.claimed_by = "claimed", by
        return True

    def finish(self, ev: Event, status="done", note=""):
        if status not in ("done", "failed", "skipped"): raise ValueError(status)
        self._patch(ev, {"Status": status, "Note": note[:500]})
        ev.status, ev.note = status, note[:500]
        return ev


def work_on(board, event_type, agent, fn, limit=None):
    """Claim each new event of a type, run fn(event) on it, and mark it done, or failed with the reason.
    fn returns an optional note. Returns (done, failed). One bad event never stops the rest."""
    done = failed = 0
    for ev in board.find(type=event_type, status="new")[: limit or None]:
        if not board.claim(ev, agent): continue
        try:
            note = fn(ev) or ""
            board.finish(ev, "done", note); done += 1
        except Exception as e:
            board.finish(ev, "failed", f"{e.__class__.__name__}: {e}"); failed += 1
    return done, failed

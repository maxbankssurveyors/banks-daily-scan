"""
Sending a chase through Microsoft Graph (app-only, the same Entra app as the scan; needs Mail.Send and Mail.ReadWrite,
scoped to the firm's chasing mailboxes - see chasing/README.md).

Each chase is a reply in the same thread, from the mailbox on the master's Timeline row for our last email:
  1. open that email by its Timeline message id and re-check its thread (a reply or a new email since the master was
     built -> no chase; the email moved or deleted -> no chase)
  2. createReply on it (keeps the thread and quotes it); To = the master spreadsheet's address only, no Cc;
     the chase text goes above the quote, in the sender's own font and signature, with the logo attached inline
  3. hold it in the Outbox until the send hour (deferred delivery), then send
Nothing else in the mailbox is changed. A draft left behind by a failure is deleted.

Unsigned terms (candidates.find_terms) have no Timeline email: the email replied to is the newest "Please sign: {title}"
(or its RE:) in the sender's Sent Items that went to the signer, found with a read-only search; then as above.
"""
import base64, time, datetime as dt
import requests
from wording import LOGO, LOGO_CID

G = "https://graph.microsoft.com/v1.0"
DEFERRED_SEND = "SystemTime 0x3FEF"   # PidTagDeferredSendTime


class SkipChase(Exception):
    pass


class Graph:
    def __init__(self, token_fn, own_domain="banks-surveyors.co.uk", read_only=False):
        """read_only: every call but a GET is refused here, before it reaches Microsoft, so a dry run can never
        create a draft, change a message or send anything in anyone's mailbox."""
        self.token = token_fn; self.own = own_domain.lower(); self.read_only = read_only

    def _call(self, method, url, headers=None, **kw):
        if self.read_only and method.upper() != "GET":
            raise PermissionError(f"read-only (dry run): refused {method} {url.split('?')[0]}")
        for a in range(5):
            r = requests.request(method, url if url.startswith("http") else G + url,
                                 headers={"Authorization": "Bearer " + self.token(), "Content-Type": "application/json", **(headers or {})},
                                 timeout=60, **kw)
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(int(r.headers.get("Retry-After", 2 ** a))); continue
            if r.status_code == 403:
                raise PermissionError("Graph refused (403): the app needs Mail.Send and Mail.ReadWrite for this mailbox - see chasing/README.md")
            r.raise_for_status()
            return r.json() if r.content else {}
        r.raise_for_status()

    def thread(self, mailbox, conversation_id):
        sel = "id,subject,from,toRecipients,ccRecipients,sentDateTime,receivedDateTime,isDraft,conversationId"
        d = self._call("GET", f"/users/{mailbox}/messages", params={"$filter": f"conversationId eq '{conversation_id}'", "$select": sel, "$top": "100"})
        return d.get("value", [])

    def signing_email(self, mailbox, d):
        """Unsigned terms: our newest email in the BanksSign signing thread to the signer -> its message id."""
        subj = (d.get("subject") or "").replace("'", "''")
        flt = f"subject eq '{subj}' or subject eq 'RE: {subj}' or subject eq 'Re: {subj}'"
        ms = self._call("GET", f"/users/{mailbox}/mailFolders/sentitems/messages",
                        params={"$filter": flt, "$select": "id,subject,toRecipients,sentDateTime", "$top": "50"}).get("value", [])
        to = (d.get("to") or "").lower()
        ms = [m for m in ms if any(((r.get("emailAddress") or {}).get("address") or "").lower() == to for r in m.get("toRecipients") or [])]
        if not ms: raise SkipChase("BanksSign signing email to the signer not found in Sent Items")
        return max(ms, key=lambda m: m.get("sentDateTime") or "")["id"]

    def check(self, mailbox, d):
        """The email on the master's Timeline that we reply to. Raises SkipChase if it can no longer be opened, or if
        anything is newer in its thread (a reply, an email of ours, a chase waiting in the Outbox) or a draft is open."""
        if d.get("kind") == "terms" and not d.get("chased_message_id"):
            d["chased_message_id"] = self.signing_email(mailbox, d)
        try:
            msg = self._call("GET", f"/users/{mailbox}/messages/{d['chased_message_id']}", headers={"Prefer": 'outlook.body-content-type="text"'},
                             params={"$select": "id,conversationId,sentDateTime,subject,uniqueBody,body"})
        except requests.HTTPError as e:
            if e.response is not None and e.response.status_code in (400, 404): raise SkipChase("email moved or deleted: no thread to reply into")
            raise
        # our own words (without the quoted history), so the chase can say what we asked for
        d["our_text"] = ((msg.get("uniqueBody") or {}).get("content") or (msg.get("body") or {}).get("content") or "")
        ms = self.thread(mailbox, msg["conversationId"]) if msg.get("conversationId") else []
        if any(m.get("isDraft") for m in ms): raise SkipChase("someone has a draft in this thread")
        sent_at = (msg.get("sentDateTime") or "")[:16]
        newer = [m for m in ms if m.get("id") != msg["id"] and ((m.get("sentDateTime") or m.get("receivedDateTime") or "")[:16] > sent_at)]
        if newer:
            frm = ((newer[-1].get("from") or {}).get("emailAddress") or {}).get("address", "")
            raise SkipChase(f"newer email in the thread (from {frm}) since the master was built")
        return msg

    def send(self, mailbox, d, html_text, send_at=None, checked=None):
        """-> id of the chase message. To is the master spreadsheet's address only; no Cc.
        send_at: aware UTC datetime to hold the email until, or None to send now. checked: check()'s result, if just run."""
        last = checked or self.check(mailbox, d)
        if not d.get("to") or "@" not in d["to"]: raise SkipChase("no address on the master spreadsheet")
        draft = self._call("POST", f"/users/{mailbox}/messages/{last['id']}/createReply", json={})
        try:
            body = (draft.get("body") or {}).get("content") or ""
            low = body.lower(); i = low.find("<body")
            i = low.find(">", i) + 1 if i >= 0 else 0
            patch = {"toRecipients": [{"emailAddress": {"address": d["to"]}}], "ccRecipients": [], "bccRecipients": [],
                     "body": {"contentType": "HTML", "content": body[:i] + html_text + body[i:]}}
            if send_at is not None:
                patch["singleValueExtendedProperties"] = [{"id": DEFERRED_SEND, "value": send_at.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}]
            self._call("PATCH", f"/users/{mailbox}/messages/{draft['id']}", json=patch)
            if LOGO.exists():   # the firm's logo, as in every signature: inline, shown by <img src="cid:banks-logo">
                self._call("POST", f"/users/{mailbox}/messages/{draft['id']}/attachments", json={
                    "@odata.type": "#microsoft.graph.fileAttachment", "name": "banks-logo.png", "contentType": "image/png",
                    "contentBytes": base64.b64encode(LOGO.read_bytes()).decode(), "isInline": True, "contentId": LOGO_CID})
            self._call("POST", f"/users/{mailbox}/messages/{draft['id']}/send")
            return draft["id"]
        except BaseException:
            try: self._call("DELETE", f"/users/{mailbox}/messages/{draft['id']}")
            except Exception: pass
            raise


def send_time(now_utc, hour):
    """Before the send hour (GMT = UTC, the firm's clock): hold until then. After it: send now."""
    at = now_utc.replace(hour=hour, minute=0, second=0, microsecond=0)
    return at if now_utc < at else None

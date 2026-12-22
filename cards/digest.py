"""
digest.py - one small evidence digest per job, built from the scan outputs and the register. No network.

A digest holds:
  facts   - hard facts copied from the register / scan (never rewritten by the AI)
  people  - who is involved, with role, email and phone
  events  - dated evidence with short IDs (F = file, E = email, D = unsent draft, M = monday, N = week-ahead note,
            I = invoice, P = planning tracker, X = deadline found in an email, A = text of a job email's attachment).
            The AI must cite these IDs.
  human   - what people typed on the Job cards tab (overrides, notes), the Jobs tab Notes and the notes added on
            each job's page on the job board
  hash    - fingerprint of the evidence only (events, people, human notes and the few facts the story needs), so a job
            whose evidence did not change is never sent to the AI again. Register figures that move every day (invoiced,
            day counts, register guesses) are left out: to_register refreshes those cells every run without the AI.
Noise is removed here (newsletters, receipts, weak email links that involve nobody on the job), so the AI sees
a few thousand characters per job instead of the raw evidence packs.
"""
import csv, json, re, hashlib, collections, datetime as dt
from common import OUT, JOBREF, rows, norm_ref, d, uk, mailbox_chip, CARD_FILE_RE

STRONG = ("1 job ref", "2 external ref")
NOISE = re.compile(r"no-?reply|noreply|donotreply|do-not-reply|notification|newsletter|mailer|marketing|receipt|orders?@|news@|"
                   r"accounts\.google|microsoft|linkedin|facebook|amazon|paypal|ebay|footasylum|rightmove|zoopla|onthemarket", re.I)
CUT = re.compile(r"^\s*(>|From:|Sent:|On .{5,80} wrote:|-{2,}\s*Original Message|_{5,}|Sent from my|Get Outlook for|"
                 r"Kind regards|Best regards|Many thanks,?$|Regards,?$|Thanks,?$|Thank you,?$|Luke Banks|Jessica Boulton)", re.I | re.M)
PHOTO = re.compile(r"\.(jpe?g|png|heic|gif|bmp|tiff?|mov|mp4)$", re.I)
LIVE_STAGES = {"Live", "Quote", "Waiting", "To invoice"}
# Part of every job's evidence hash: raising it makes every card count as changed, so all cards are rewritten in the
# new format (2 = newcomer layout, 3 Dec 2026; 3 = Context File: client story, next steps with context, a timeline of
# every point of contact, 9 Dec 2026) through the normal daily limit.
CARD_FORMAT = 3
ROUNDUP = re.compile(r"week ahead|planning monitor|debtors|weekly|round-?up", re.I)
# Evidence hash format: "v2-k" + 16 hex. The "k" (never a hex digit) marks the evidence-only hash (8 Dec 2026); a card
# whose hash is "v2-" + hex was hashed the old way (whole facts dict) - see run_cards.cards_step for the one-off switch.
HASH_PREFIX = f"v{CARD_FORMAT}-k"
REFUSED_HASH = f"v{CARD_FORMAT}-refused"   # a refused card: current format (its PDF still renders) but never a real digest hash, so it is re-asked next run
DAYCOUNT = re.compile(r"\d+\s*(?:day|week)s?(?:\(s\))?", re.I)   # "342 days late", "3 day(s)", "2 weeks": change daily
HASH_FACTS = ("service", "monday_stage", "deadline", "fee")         # the only register facts the card's story needs
DOC_PER_JOB, DOC_CHARS = 5, 800     # document-text events per job (newest first) and characters of each
MONDAY_CHARS, CLIENT_UPDATES = 1500, 6   # one clip for a Monday update; client-level updates added to each Active job
GRANT_SKIP = ("client_ref", "job_ref", "file", "modified")
ATT_PER_JOB, ATT_CHARS = 5, 1500   # daily cards only: attachments per job (newest first) and characters of each; report research reads all
CLIENT_CALLS = 6   # newest client-level phone calls (job not certain) added to each of that client's cards

def clip(s, n):
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"

def body_text(body, n):
    body = (body or "").replace("\r", "")
    m = CUT.search(body)
    if m and m.start() > 40: body = body[:m.start()]
    body = re.sub(r"\[https?://[^\]]+\]|https?://\S+", "", body)
    return clip(body, n)

JOB_DIR = re.compile(r"^(C\d{1,3}) ?- ?(\d{1,3})\b", re.I)   # a job's own folder: "C22-1 - Wind farm", "C22 - 1 Grant"
CARD_STATUSES = ("Active", "To invoice", "Awaiting payment", "Payment not confirmed")

def by_job(rs, key="job_ref"):
    g = collections.defaultdict(list)
    for r in rs:
        k = norm_ref(r.get(key) or "")
        if k: g[k].append(r)
    return g

class Sources:
    """Everything the digests need, loaded once per run."""
    full_attachments = False   # report research sets True: every attachment, full text. Daily cards keep the caps.
    def __init__(self, wb_new, wb_live=None):
        from common import read_sheet
        _, jobs = read_sheet(wb_new, "Jobs"); _, clients = read_sheet(wb_new, "Clients")
        self.jobs = collections.defaultdict(list)
        for r in jobs:
            k = norm_ref(str(r.get("Job ref") or ""))
            if k: self.jobs[k].append(r)
        self.clients = {str(r.get("Client ref") or "").strip(): r for r in clients}
        _, cards = read_sheet(wb_live, "Job cards") if wb_live is not None else ([], [])
        if not cards: _, cards = read_sheet(wb_new, "Job cards")
        self.cards = {norm_ref(str(r.get("Job ref") or "")): r for r in cards}
        self.progress = {r["job_ref"]: r for r in rows("jobs_progress.csv")}
        fi = rows("files_index.csv")
        self.files = by_job(fi)
        # each client's own folder (the first part of its files' paths, most used first): where a job's Context File
        # goes when the client keeps its files loose, with no folder for each job (66 live jobs, 10 Dec 2026)
        dirs = collections.defaultdict(collections.Counter)
        # every job that has its own folder ("C22 - Name/C22-1 - ...") in SharePoint gets a Context File, whatever its status
        self.folder_refs = set()
        for f in fi:
            parts = (f.get("path") or "").split("/")
            cr = (f.get("ref") or "").strip() or (norm_ref(f.get("job_ref") or "").split("-")[0] if f.get("job_ref") else "")
            if cr and len(parts) >= 2 and parts[0].upper().startswith(cr.upper()): dirs[cr][parts[0]] += 1
            if len(parts) >= 3:
                m = JOB_DIR.match(parts[1])
                if m: self.folder_refs.add(f"{m.group(1).upper()}-{int(m.group(2))}")
        self.client_dirs = {c: n.most_common(1)[0][0] for c, n in dirs.items()}
        self.msgs = by_job(rows("messages_index.csv"))
        try:   # notes staff added on each job's page on the job board (register/run_all.py saves them before the cards)
            self.board_notes = json.loads((OUT / "cards" / "board_notes.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.board_notes = {}
        # phone calls the scan tied to a client but not to one job (calls.py): shown on each of that client's cards
        # as client context, marked so, never as the job's own evidence
        self.client_calls = collections.defaultdict(list)
        for m in rows("messages_index.csv"):
            if m.get("mailbox") == "calls" and not norm_ref(m.get("job_ref") or "") and m.get("client_ref"):
                self.client_calls[m["client_ref"].strip()].append(dict(m, client_level="1"))
        self.drafts = by_job(rows("drafts.csv"))
        self.notes = by_job(rows("curated_notes.csv"))
        self.deadlines = by_job(rows("email_deadlines.csv"))
        self.refs = by_job(rows("job_references.csv"))
        self.contacts = by_job(rows("job_contacts.csv"))
        self.background = by_job(rows("job_background.csv"))
        self.invoices = by_job(rows("invoices.csv"))
        mu = rows("monday_updates.csv")
        self.mupdates = by_job(mu)
        self.mextra = by_job(rows("monday_extra.csv"))
        # Monday updates on a client's item or board with no job ref: shown on each Active job of that client, marked client-level
        self.mclient = collections.defaultdict(list)
        for r in mu:
            if not norm_ref(r.get("job_ref") or "") and (r.get("client_ref") or "").strip(): self.mclient[r["client_ref"].strip()].append(r)
        # what the scan read out of each job's documents (facts.csv, grant_docs.csv); a missing file means no DOC events
        self.docfacts, self.docgrant = by_job(rows("facts.csv")), by_job(rows("grant_docs.csv"))
        self.mtasks = collections.defaultdict(list)
        for r in rows("monday_tasks.csv"):
            k = norm_ref(r.get("ref") or "") or norm_ref(r.get("name") or "")
            if k: self.mtasks[k].append(r)
        self.minstr = {}
        mj = OUT / "monday.json"
        if mj.exists():
            for it in json.loads(mj.read_text(encoding="utf-8")).get("ins", []):
                k = norm_ref((it.get("column_values") or {}).get("text_mm41g3xb") or "")
                if k: self.minstr.setdefault(k, it)
        self.tracker = rows("planning_tracker.csv")
        self.dupes = {r["job_ref"]: r["folders"] for r in rows("duplicates.csv")}
        self.client_emails = collections.defaultdict(set)
        p = OUT.parent / "clients.csv"
        if p.exists():
            for r in csv.DictReader(open(p, encoding="utf-8")):
                for e in (r.get("emails") or "").split(";"):
                    if e: self.client_emails[r["ref"]].add(e.lower())
        self._bodies = {}
        self.attachments = by_job([r for r in rows("attachments.csv") if r.get("readable") == "yes"])
        self._att_text, self._att_tried = {}, set()

    def load_bodies(self, ids):
        """Read only the emails we need from messages.jsonl (one pass)."""
        need = set(ids) - set(self._bodies)
        if not need: return
        p = OUT / "messages.jsonl"
        if not p.exists(): return
        with open(p, encoding="utf-8") as f:
            for line in f:
                i = line.find('"id": "')
                if i < 0: continue
                mid = line[i + 7: line.find('"', i + 7)]
                if mid in need:
                    try: m = json.loads(line)
                    except ValueError: continue
                    self._bodies[mid] = m; need.discard(mid)
                    if not need: break

    def job_attachments(self, ref):
        """The readable attachments of the job's emails (one per file name), newest first: ATT_PER_JOB for the daily
        cards, all of them for report research (full_attachments)."""
        out, names = [], set()
        for r in sorted(self.attachments.get(ref, []), key=lambda r: (r.get("date") or "", r.get("key") or ""), reverse=True):
            nm = (r.get("name") or "").strip().lower()
            if not r.get("key") or nm in names: continue
            names.add(nm); out.append(r)
            if not self.full_attachments and len(out) >= ATT_PER_JOB: break
        return out

    def load_attachment_texts(self, keys):
        """Attachment text from read_cache.jsonl ([key, text] lines, ~111 MB): one streamed pass that only decodes the
        lines whose key is wanted. Later lines win, as in daily_scan."""
        need = set(keys) - self._att_tried
        if not need: return
        self._att_tried |= need
        p = OUT / "read_cache.jsonl"
        if not p.exists(): return
        dec = json.JSONDecoder()
        with open(p, encoding="utf-8") as f:
            for line in f:
                if not line.startswith('["att:'): continue
                try: key, _ = dec.raw_decode(line, 1)
                except ValueError: continue
                if key in need:
                    try: self._att_text[key] = json.loads(line)[1] or ""
                    except (ValueError, IndexError): pass

    def job_emails(self, ref):
        """Emails linked to the job, minus noise: high and medium links are kept, strong or weak; a weak link
        from a noise sender is dropped."""
        keep = []
        for m in self.msgs.get(ref, []):
            if m.get("is_draft") == "True": continue
            weak = False
            if m.get("link_confidence") not in ("high", "medium"):
                # a low link on a quiet job is kept, marked weak: nothing else on the job may be the email's real home
                lr = m.get("link_rule") or ""
                if m.get("link_confidence") != "low" or not ("(quiet job)" in lr or "(quiet)" in lr): continue
                weak = True
            if m.get("mailbox") == "calls": keep.append(m); continue   # a call has no email addresses to check; its link is enough
            rule = m.get("link_rule") or ""; strong = any(s in rule for s in STRONG)
            if not strong and NOISE.search(m.get("frm") or ""): continue   # high and medium links are kept; only noise drops
            keep.append(dict(m, weak_link=True) if weak else m)
        return keep + self.client_calls.get(ref.split("-")[0], [])[-CLIENT_CALLS:]

    def preload(self, refs):
        """Load the email bodies for many jobs in one pass over messages.jsonl."""
        ids = []
        for ref in refs:
            ids += [m["message_id"] for m in self.job_emails(ref)]
        self.load_bodies(ids)
        self.load_attachment_texts([a["key"] for ref in refs for a in self.job_attachments(ref)])

    def card_candidates(self):
        """Jobs that get a Context File: every job that is Active or still owed money on the master register's Jobs tab
        (the master is the source of truth for what is live, not monday's Stage: Maxwell, 3 Dec 2026), plus every job
        with its own folder in SharePoint, whatever its status (Maxwell, 10 Dec 2026). A file is only rewritten when the
        job's evidence changes, so a dormant job costs one AI call and then comes from the cache."""
        live = {ref for ref, rs in self.jobs.items() if ref and any(str(x.get("Job status") or "") in CARD_STATUSES for x in rs)}
        return sorted(live | self.folder_refs)

    def priority(self, ref):
        try: return float(self.jobs[ref][0].get("Priority score") or 0)
        except (ValueError, IndexError): return 0

PREVIOUS_TEXT = ("Job in short", "In plain English", "Client story", "Where it's at", "Steps", "Watch out")
KEEP_WORDING = ("Keep every sentence of this previous card word for word unless a new cited event changes what it says. "
                "Do not reword, reorder or paraphrase sentences that are still true.")

def evidence_hash(facts, people, events, human):
    """Fingerprint of the evidence only: card format, events, people (no last_seen), human notes and HASH_FACTS.
    Day and week counts are cut out of every string, as they change daily without anything happening."""
    stable = json.dumps({"format": CARD_FORMAT, "facts": {k: facts.get(k) for k in HASH_FACTS},
                         "people": sorted(({k: p.get(k, "") for k in ("name", "email", "phone", "organisation", "role")} for p in people),
                                          key=lambda p: (p["email"], p["name"])),
                         "events": events, "human": human}, sort_keys=True, ensure_ascii=False, default=str)
    return HASH_PREFIX + hashlib.sha1(DAYCOUNT.sub("", stable).encode("utf-8")).hexdigest()[:16]

def _job_row(src, ref):
    rs = src.jobs.get(ref) or [{}]
    best = max(rs, key=lambda r: sum(1 for v in r.values() if v not in (None, "")))
    return best, rs

def build(src, ref, today):
    job, all_rows = _job_row(src, ref)
    cref = ref.split("-")[0]
    cl = src.clients.get(cref, {})
    pr = src.progress.get(ref, {})
    mi = src.minstr.get(ref) or {}
    mcols = mi.get("column_values") or {}
    files = [f for f in src.files.get(ref, []) if not CARD_FILE_RE.match(f.get("name") or "")]
    folders = sorted({"/".join(f["path"].split("/")[:2]) for f in files if f["path"].count("/") >= 2})
    client_folder = src.client_dirs.get(cref) or str(cl.get("Folder name (SharePoint)") or "").strip()
    refs_seen = collections.OrderedDict()
    own_inv = {str(i.get("invoice_no") or "").upper().replace("INV-", "").lstrip("0") for i in src.invoices.get(ref, [])}
    for r in sorted(src.refs.get(ref, []), key=lambda r: r.get("date") or ""):
        if ROUNDUP.search(r.get("source") or ""): continue   # learned from a many-job round-up email: not this job's
        if (r.get("type") or "") == "invoice" and str(r.get("value") or "").upper().replace("INV-", "").lstrip("0") not in own_inv: continue
        refs_seen.setdefault((r.get("type") or "", r.get("value") or ""), r.get("date") or "")
    facts = {
        "job_ref": ref, "client_ref": cref,
        "client": str(job.get("Client (folder)") or cl.get("Folder name (SharePoint)") or ""),
        "job_name": str(job.get("Instruction name") or "") + (f" ({folders[0].split('/')[-1]})" if folders else ""),
        "service": str(job.get("Service (standard)") or ""), "job_type": str(job.get("Job type") or ""),
        "monday_stage": str(job.get("Stage (monday)") or ""), "monday_group": str(job.get("Group (monday)") or ""),
        "monday_description": str(mcols.get("text_mm8ahyxq") or ""),
        "fee": job.get("Fee / value £") or "", "deadline": str(d(job.get("Deadline")) or ""),
        "internal_deadline": str(job.get("Internal deadline") or ""), "status": str(job.get("Job status") or ""),
        "stage_auto": str(job.get("Stage (auto)") or ""), "stages_reached": str(job.get("Stages reached (timeline)") or ""),
        "register_waiting_on": str(job.get("Waiting on / whose court") or ""), "register_next_action": str(job.get("Next action") or ""),
        "last_file": str(job.get("Last file date (needs daily run)") or pr.get("last_file") or ""),
        "last_email_in": pr.get("last_email_in", ""), "last_email_out": pr.get("last_email_out", ""),
        "ball_in_court_thread": pr.get("ball_in_court", ""), "external_deadline": pr.get("external_deadline", ""),
        "script_flags": pr.get("script_flags", ""),
        "invoiced": job.get("Invoiced £ (inc VAT)") or "", "last_invoice": str(job.get("Last invoice") or ""),
        "owner": str(job.get("Owner") or ""), "created": str(job.get("Created") or ""), "monday_link": str(job.get("Monday link") or ""),
        "client_address": str(cl.get("Address") or ""), "client_phone": str(cl.get("Phone") or ""), "client_email": str(cl.get("Email") or ""),
        "client_contacts": str(cl.get("Contact people") or ""), "client_other_names": str(cl.get("Other names (business, property, trading name, nickname)") or ""),
        "client_type": str(cl.get("Client type (guess)") or ""), "client_enterprise": str(cl.get("Enterprise (from files)") or ""),
        "client_land": str(cl.get("Land area (from files)") or ""), "client_tenure": str(cl.get("Tenure (from files)") or ""),
        "client_total_invoiced": cl.get("Total invoiced £") or "", "client_last_invoice": str(cl.get("Last invoice") or ""),
        "job_folders": folders, "client_folder": client_folder, "duplicate_folders": src.dupes.get(ref, ""),
        "references": [f"{t}: {v}" for (t, v) in refs_seen][:12],
        "related_jobs": [f"{k} – {str((src.jobs[k][0]).get('Instruction name') or '')} – {str(src.jobs[k][0].get('Service (standard)') or '')} – "
                         f"{str(src.jobs[k][0].get('Job status') or '')} – started {str(d(src.jobs[k][0].get('Created')) or 'not known')}"
                         for k in sorted(src.jobs, key=lambda x: int(x.split('-')[1])) if k.split("-")[0] == cref and k != ref][:12],
        # when the client came to us: their earliest job (for the client story)
        "client_since": str(min([d(src.jobs[k][0].get("Created")) for k in src.jobs if k.split("-")[0] == cref and d(src.jobs[k][0].get("Created"))] or [""])),
        "jobs_tab_notes": str(job.get("Notes") or ""),
    }
    # ---- people ----
    people, seen = [], set()
    for c in sorted(src.contacts.get(ref, []), key=lambda c: c.get("last_seen") or "", reverse=True):
        e = (c.get("email") or "").lower()
        if e in seen or (c.get("role") == "other" and NOISE.search(e)): continue
        seen.add(e)
        people.append({k: c.get(k, "") for k in ("name", "email", "phone", "organisation", "role", "last_seen")})
    # ---- events ----
    ev = []
    def add(kind, date, src_chip, text, **extra):
        date = str(date or "").strip()
        m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", date)   # invoices use 25/03/2026
        if m: date = f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
        ev.append(dict(kind=kind, date=date[:10] if date else "undated", src=src_chip, text=text, **extra))
    by_date = collections.defaultdict(list)
    for f in files: by_date[f.get("modified") or ""].append(f)
    bg = {b.get("file", ""): b for b in src.background.get(ref, [])}
    for date, fs in by_date.items():
        photos = [f for f in fs if PHOTO.search(f["name"])]; docs = [f for f in fs if not PHOTO.search(f["name"])]
        names = "; ".join(f["name"] for f in docs[:8]) + (f" (+{len(docs) - 8} more)" if len(docs) > 8 else "")
        txt = ("Saved in job folder: " + names if docs else "") + (f"{'; ' if docs else ''}{len(photos)} photos" if photos else "")
        opening = next((b.get("opening") for f in docs for p, b in bg.items() if p and p.endswith(f["name"])), "")
        if opening: txt += f" | opening text: {clip(opening, 300)}"
        add("F", date, "FILE", txt, who=", ".join(sorted({f.get('modified_by') or '' for f in fs} - {''}))[:60])
    keep = src.job_emails(ref)
    src.load_bodies([m["message_id"] for m in keep])
    involved = set()
    for m in keep: involved |= {(m.get("frm") or "").lower()} | {a.strip().lower() for a in (m.get("to") or "").split(";")} | {a.strip().lower() for a in (m.get("cc") or "").split(";")}
    involved.discard("")   # a blank from/cc must not make a contact with no email look involved
    # the people list still hides other/client? roles unless they are on a kept email
    people = [p for p in people if p["email"] in involved or p.get("role") not in ("other", "client?", "")][:12]
    dedupe = set()
    for m in sorted(keep, key=lambda m: m.get("date") or ""):
        b = src._bodies.get(m["message_id"], {})
        k = (b.get("internet_id") or m["message_id"], m.get("direction"))
        k2 = ((m.get("subject") or "").lower()[:60], m.get("date"), m.get("direction"))
        if k in dedupe or k2 in dedupe: continue
        dedupe.update([k, k2])
        who = (b.get("frm_name") or m.get("frm")) if m.get("direction") == "in" else ("to " + (m.get("to") or "")[:80])
        lvl = "CLIENT CALL, job not certain: " if m.get("client_level") else ""
        weak = " (weak link, may be another job)" if m.get("weak_link") else ""
        add("E", m.get("date"), mailbox_chip(m.get("mailbox")), f"{lvl}{'IN' if m.get('direction') == 'in' else 'OUT'} {who} [{m.get('role') or ''}] – {clip(m.get('subject'), 120)}{weak}",
            body=b.get("body") or "", source=m["message_id"], internal=(m.get("role") == "internal"), from_to=m.get("from_to") or "")
    for r in src.drafts.get(ref, []):
        add("D", r.get("modified"), mailbox_chip(r.get("mailbox")), f"UNSENT DRAFT (tags: {r.get('tags') or '-'}) to {r.get('to') or '(no recipient)'} – {clip(r.get('subject'), 120)} – {clip(r.get('preview'), 300)}")
    # Week-ahead notes and internal round-up emails cover many jobs at once: keep only the lines about this job.
    marks = {v.split(": ", 1)[-1].lower() for v in facts["references"] if len(v.split(": ", 1)[-1]) >= 5}
    for nm in [facts["client"], facts["client_other_names"], facts["monday_description"]] + folders:
        for part in re.split(r"[;,()|/]| - | – ", str(nm)):
            part = re.sub(r"^C\d+(-\d+)?\s*-?\s*", "", part.strip()).lower()
            if len(part) >= 8 and not re.search(r"email|planning|valuation|application|job property", part): marks.add(part)
    def about_this_job(text):
        t = (text or "").lower()
        found = {f"C{int(a_)}-{int(b_)}" for a_, b_ in JOBREF.findall(text or "")}
        if found: return ref in found
        if re.search(r"\b" + cref.lower() + r"\b", t): return True
        return any(m_ in t for m_ in marks)
    seen_n = set()
    for r in src.notes.get(ref, []):
        line = clip(r.get("line"), 260)
        if line in seen_n or not about_this_job(line): continue
        seen_n.add(line); add("N", r.get("date"), "LUKE", f"{r.get('source')}: {line}")
    kept_ids = {m["message_id"] for m in keep}
    for r in src.deadlines.get(ref, []):
        if r.get("message_id") not in kept_ids or not about_this_job(r.get("sentence")): continue   # noise, or about another job
        if (r.get("deadline"), r.get("sentence")) in seen_n: continue
        seen_n.add((r.get("deadline"), r.get("sentence")))
        add("X", r.get("date"), "EMAIL", f"Deadline {r.get('deadline')} ({r.get('trigger')}): {clip(r.get('sentence'), 220)}")
    atts = src.job_attachments(ref)   # the text of the job emails' attachments (see job_attachments), read by daily_scan
    src.load_attachment_texts([a["key"] for a in atts])
    for a in atts:
        t = src._att_text.get(a["key"])
        if t and t.strip():
            add("A", a.get("date"), "EMAIL", f"Attachment '{a.get('name')}' on email '{clip(a.get('email_subject'), 100)}': {re.sub(r'\s+', ' ', t).strip() if src.full_attachments else clip(t, ATT_CHARS)}")
    for r in src.invoices.get(ref, []):
        add("I", r.get("date"), "FILE", f"Invoice {r.get('invoice_no')} £{r.get('total_gbp') or r.get('total') or ''} to {r.get('billed_to')}")
    for r in src.mupdates.get(ref, []):
        add("M", r.get("date"), "MONDAY", f"{r.get('author')}: {clip(r.get('text'), MONDAY_CHARS)}")
    if any(str(x.get("Job status") or "") == "Active" for x in all_rows):
        for r in sorted(getattr(src, "mclient", {}).get(cref, []), key=lambda r: r.get("date") or "")[-CLIENT_UPDATES:]:
            add("M", r.get("date"), "MONDAY", f"client-level update (not tied to one job) {r.get('author')}: {clip(r.get('text'), MONDAY_CHARS)}")
    docs = collections.OrderedDict()   # file -> (date, [what the scan read from it])
    job_doc = lambda r: not (r.get("file") or "").startswith(("email:", "attachment:"))   # only job-folder documents: emails and attachments are E/A events
    for r in filter(job_doc, getattr(src, "docfacts", {}).get(ref, [])):
        dd = docs.setdefault(r.get("file") or "", [r.get("modified") or "", []])
        dd[1].append(f"{r.get('kind')}: {r.get('value')}" + (f" ({clip(r.get('evidence'), 150)})" if r.get("evidence") else ""))
    for r in filter(job_doc, getattr(src, "docgrant", {}).get(ref, [])):
        dd = docs.setdefault(r.get("file") or "", [r.get("modified") or "", []])
        dd[1].append("; ".join(f"{k}: {v}" for k, v in r.items() if v and k not in GRANT_SKIP))
    for fn, (dte, bits) in sorted(docs.items(), key=lambda kv: kv[1][0], reverse=True)[:DOC_PER_JOB]:
        add("DOC", dte, "FILE", f"Document '{fn.split('/')[-1]}': {clip(' | '.join(bits), DOC_CHARS)}")
    for r in src.mextra.get(ref, []):
        cols = json.loads(r.get("columns") or "{}")
        label = {"todo_lb": "Luke's old To Do list", "todo_jb": "Jessica's old To Do list", "todo_ms": "MS old To Do list"}.get(r["board"], "Monday " + r["board"].replace("_", " "))
        detail = "; ".join(f"{k}: {v}" for k, v in cols.items() if v and k not in ("Step", "Length (days)"))
        add("M", r.get("updated_at"), "MONDAY", f"{label}: {r.get('name')} – {clip(detail, 300)}")
    for r in src.mtasks.get(ref, []):
        cols = json.loads(r.get("columns") or "{}")
        add("M", (cols.get("date4") or cols.get("date_mm8d30m5") or "")[:10], "MONDAY",
            f"Monday task ({r.get('group')}): {r.get('name')} – status {cols.get('status', '-')}, deadline {cols.get('date4', '-')}, chase on {cols.get('date_mm8d30m5', '-')}, latest: {clip(cols.get('text_mm5z7cwf'), 200)}")
    app_refs = {v.split(": ", 1)[-1].replace(" ", "").lower() for v in facts["references"]}
    for t in src.tracker:
        hit = norm_ref(t.get("Client ref")) == ref or (t.get("Application ref") or "").replace(" ", "").lower() in app_refs
        if hit:
            add("P", t.get("Last checked") or t.get("Received date") or "", "TRACKER",
                f"Planning Tracker: {t.get('LPA')} {t.get('Application ref')} ({t.get('Type')}) {t.get('Site')} – received {t.get('Received date') or '-'}, validated {t.get('Validated date') or '-'}, "
                f"decision due {t.get('Target/determination date') or '-'}, extension to {t.get('EoT agreed to') or '-'}, officer {t.get('Case officer') or '-'}, "
                f"status: {t.get('Last status') or '-'}; notes (latest): {clip((t.get('Notes') or '')[-500:], 500)}")
    # ---- evidence hash, taken before the trim: an old event leaving the 150-day window is not new evidence ----
    ev_key = sorted(json.dumps([e["kind"], "" if e["kind"] == "P" else e["date"], e["src"], e["text"], e.get("body") or ""],
                               ensure_ascii=False) for e in ev)   # P is dated by "Last checked": its text has the real dates
    # ---- trim: everything recent and anything important; summarise the rest ----
    ev.sort(key=lambda e: (e["date"], e["kind"]))
    if not facts["client_since"]:   # no start date on the master: the earliest dated evidence on this job, said as such
        first = next((e["date"] for e in ev if re.match(r"\d{4}-\d\d-\d\d", e["date"] or "")), "")
        facts["client_since"] = f"not on the master; earliest evidence on this job is {first}" if first else ""
    recent = (today - dt.timedelta(days=150)).isoformat()
    important = lambda e: e["kind"] in ("D", "X", "I", "P") or (e["date"] >= recent and not (e["kind"] == "DOC" and e["date"] == "undated"))   # "undated" sorts after every real date
    keep_ev = [e for e in ev if important(e)][-45:]
    older = [e for e in ev if e not in keep_ev]
    keep_ev = sorted(older[:4] + [e for e in older[4:] if e["kind"] in ("E", "N", "M")][-10:] + keep_ev, key=lambda e: (e["date"], e["kind"]))
    dropped = collections.Counter(e["kind"] for e in ev if e not in keep_ev)
    n_e = sum(1 for e in keep_ev if e["kind"] == "E")
    count = collections.Counter(); emails_cut = 0
    for i, e in enumerate(keep_ev):
        count[e["kind"]] += 1; e["id"] = f"{e['kind']}{count[e['kind']]}"
        if e["kind"] == "E":   # newest emails get more of their text
            rank = sum(1 for x in keep_ev[i + 1:] if x["kind"] == "E")
            raw = e.pop("body")
            if e.pop("internal", False):   # a round-up email to ourselves: only its lines about this job
                raw = " / ".join(l.strip() for l in raw.splitlines() if l.strip() and about_this_job(l))
            lim = 600 if rank < 8 else 180
            body = body_text(raw, lim)
            if len(body_text(raw, 10 ** 9)) > lim: emails_cut += 1
            if body: e["text"] += " | " + body
    events = [{k: e[k] for k in ("id", "date", "src", "text", "from_to") if e.get(k) or (k != "from_to" and k in e)} for e in keep_ev]
    c = src.cards.get(ref, {})
    human = {"override_waiting_on": str(c.get("Override: waiting on") or ""), "override_next_action": str(c.get("Override: next action") or ""),
             "human_note": str(c.get("Human note") or ""), "jobs_tab_notes": facts["jobs_tab_notes"]}
    bn = (getattr(src, "board_notes", None) or {}).get(ref) or []
    if bn:   # oldest first; each "8 Dec 2026, Luke: text"
        human["job_board_notes"] = [f"{uk(str(n.get('at') or '')[:10]) or 'undated'}, {n.get('by') or 'staff'}: {str(n.get('text'))[:2000]}"
                                    for n in bn[-30:]]
    previous = {k: str(c.get(k) or "") for k in ("Waiting on", "Waiting on (why)", "Next action", "Card updated")} if c else {}
    if previous and str(c.get("Evidence hash") or "").startswith(f"v{CARD_FORMAT}-"):   # an AI card in today's format:
        # its wording is passed too, so the AI keeps sentences the new evidence does not change (less paraphrase churn)
        previous.update({k: str(c.get(k) or "") for k in PREVIOUS_TEXT})
        previous["keep_wording"] = KEEP_WORDING
    dg = {"ref": ref, "facts": facts, "people": people, "events": events,
          "older_not_shown": {k: v for k, v in dropped.items()}, "human": human,
          "trimmed": {"events_dropped": sum(dropped.values()), "emails_cut": emails_cut}, "previous_card": previous}
    dg["hash"] = evidence_hash(facts, people, ev_key, human)
    dg["today"] = today.isoformat()
    return dg

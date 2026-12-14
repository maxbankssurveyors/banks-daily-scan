"""Rebuild jobs_progress + job_timeline locally using the real (modified) file dates.
Inputs: files_index.csv, jobs_progress.csv (emails/court from the PC run), job_timeline.csv (email + invoice events),
        invoices_clean.tsv, services.py, rules.py
Outputs: jobs_progress_fixed.csv, job_timeline_fixed.csv"""
import csv, re, os, sys, collections, datetime as dt
from pathlib import Path
exec(open('services.py').read()); exec(open('rules.py').read())
_root = os.environ.get('EMAILSYNC_ROOT') or ('__file__' in globals() and str(Path(__file__).resolve().parents[1]))
if _root: sys.path.insert(0, _root)   # run_all runs this in a work folder and says where the repo is
from shared import paid as PAID   # Complete needs every invoice fully paid in Xero (read only)
XERO = PAID.load(os.environ.get('XERO_COPY') or PAID.COPY)
TODAY = dt.date.today()
REF = re.compile(r"\bC\s?(\d{1,3})(?:\s?-\s?(\d{1,3}))?", re.I)

def pats(s):
    out = []
    for p in re.split(r',\s*', s or ''):
        p = re.sub(r'\(.*?\)', '', p).replace('*', '').strip().lower()
        if p == 'photos': out.append('__photo__')
        elif p == 'fee account': out.append('fee account')
        elif p and p not in ('quotes', 'signed terms / coe', 'first email / call / web form'): out.append(p)
    return out
RULES = {svc: [dict(order=i, stage=st, files=pats(fp), action=act, wait=at) for i, (st, fp, em, act, at) in enumerate(stages)]
         for svc, stages in rules}
SIGNALS = [(r"validat", "council", "validated"), (r"decision|approved|granted|refus", "council", "decision"),
           (r"agreement offer|offer.*agreement|accept.*by", "RPA", "offer"), (r"information request|query", "RPA", "query"),
           (r"claim (received|paid)|payment", "RPA", "claim"), (r"heads of terms|\bhots?\b", None, "heads of terms"),
           (r"licen[cs]e", None, "licence"), (r"memorandum of sale|sale agreed", None, "sale agreed"),
           (r"exchange|completion", "solicitor", "solicitors"), (r"start letter|appeal", "PINS", "appeal"),
           (r"terms|conditions of engagement|fee proposal|quote", None, "quote / fee agreed")]

prog = {p['job_ref']: p for p in csv.DictReader(open('jobs_progress.csv', encoding='utf-8'))}
GRANT_HUB_LIVE = False   # switch to True once the Grant Hub is in use
HUB_TAG = '' if GRANT_HUB_LIVE else ' - Grant Hub not live yet, check'
BOARD_CLIENT = collections.defaultdict(list)
BOARD_DL = {}
BOARD = {}   # Grant Hub status per job ref (more reliable than files for where a grant is)
for fn in ():   # Grant Hub is fake test data - not used
    if __import__('os').path.exists(fn):
        for l in open(fn, encoding='utf-8'):
            p_ = l.rstrip('\n').split('\t')
            if p_ and re.fullmatch(r'C\d+', p_[0].strip()): BOARD_CLIENT[p_[0].strip()].append((fn, p_))
            if p_ and re.fullmatch(r'C\d+-\d+', p_[0].strip()): BOARD[p_[0].strip()] = p_[2] if len(p_) > 2 else ''; BOARD_DL[p_[0].strip()] = ((p_[3] if len(p_) > 3 else ''), (p_[4] if len(p_) > 4 and not p_[4].strip().isdigit() else ''))
SLA = [r for r in csv.DictReader(open('sla.tsv', encoding='utf-8'), delimiter='\t')] if __import__('os').path.exists('sla.tsv') else []
# automatic chasing: a thread where every chase went unanswered becomes "URGENT: phone ..." (chasing/candidates.py)
CHASE_URGENT = {r['job_ref']: [x for x in r['chasing'].split(' | ') if x.startswith('URGENT')]
                for r in csv.DictReader(open('chase_status.csv', encoding='utf-8'))} if __import__('os').path.exists('chase_status.csv') else {}
tl_in = list(csv.DictReader(open('job_timeline.csv', encoding='utf-8')))
inv_svc = collections.defaultdict(list); inv_old = collections.defaultdict(list)   # inv_old: fee accounts from before Xero
for r in csv.DictReader(open('invoices_clean.tsv', encoding='utf-8'), delimiter='\t'):
    m = re.match(r'C(\d+)-(\d+)', r['job_ref'] or '')
    if m:
        inv_svc[f"C{m.group(1)}-{m.group(2)}"].append(r['service'])
        inv_old[f"C{m.group(1)}-{m.group(2)}"].append((r.get('invoice_no') or '', r.get('date') or ''))

# files -> jobs (same rule as the PC script)
jfiles = collections.defaultdict(list); jnames = collections.defaultdict(set); subfiles = set()
for row in csv.DictReader(open('files_index.csv', encoding='utf-8')):
    ref = row['ref']
    if not ref: continue
    jref = row['job_ref']
    for p in row['path'].split('/')[1:-1]:
        m = REF.match(p)
        if m and m.group(2): jref = f"C{int(m.group(1))}-{int(m.group(2))}"; jnames[jref].add(p); break
    if jref and jref.split('-')[0] == ref:
        jfiles[jref].append((row['modified'], row['name'], row['modified_by']))
        if is_submission_file(row['path'], row['name']): subfiles.add((jref, row['modified'], row['name']))

def stage_for_name(svc, name):
    nm = name.lower(); hit = None
    for st in RULES.get(svc or '', []):
        for p in st['files']:
            if (p == '__photo__' and re.search(r'\.(jpe?g|png|heic)$', nm)) or (p != '__photo__' and p in nm):
                if hit is None or st['order'] > hit['order']: hit = st
    return hit
def stage_for_email(svc, subj, party):
    hit = None
    for rx, pty, kw in SIGNALS:
        if (pty is None or (party or '').startswith(pty)) and re.search(rx, subj or '', re.I):
            for st in RULES.get(svc or '', []):
                if kw in st['stage'].lower() and (hit is None or st['order'] > hit['order']): hit = st
    return hit

out_rows, out_tl = [], []
alljobs = set(prog) | set(jfiles)
def key(j):
    a, b = j[1:].split('-'); return (int(a), int(b))
for jref in sorted(alljobs, key=key):
    p = prog.get(jref, {})
    svc = classify(' '.join(jnames[jref]) or p.get('folder_name', ''), ' '.join(inv_svc.get(jref, [])),
                   ' '.join(f[1] for f in jfiles[jref][:60])) or (p.get('service') or None)
    reached = {}; events = []
    other = collections.Counter()
    photos = collections.defaultdict(list)
    for d, name, by in sorted(jfiles[jref]):
        st = stage_for_name(svc, name)
        if st and (jref, d, name) in subfiles:   # a submission set's papers prove "submitted", nothing later (rules.py)
            cap = submitted_stage_index([x['stage'] for x in RULES.get(svc or '', [])])
            if st['order'] > cap: st = RULES[svc][cap]
        if re.search(r'\.(jpe?g|png|heic)$', name.lower()):
            photos[d].append(st)
            if st and (st['order'] not in reached or d < reached[st['order']][0]): reached[st['order']] = (d, st['stage'])
            continue
        if st and st['files'] != ['__photo__']:
            events.append([jref, d, 'file', st['stage'], name, '' if by == 'System Account' else by])
            if st['order'] not in reached or d < reached[st['order']][0]: reached[st['order']] = (d, st['stage'])
        else: other[d] += 1
    for d, c in other.items(): events.append([jref, d, 'files', '', f'{c} other file(s) added (plans, misc)', ''])
    for d, sts in photos.items():
        st = next((x for x in sts if x), None)
        events.append([jref, d, 'photos', st['stage'] if st else '', f'{len(sts)} photo(s)', ''])
    last_inv = ''
    for t in tl_in:
        pass
    events_e = [t for t in tl_by_job.get(jref, [])] if 'tl_by_job' in dir() else []
    out_rows.append((jref, p, svc, reached, events, sorted(jfiles[jref])))

# index the PC timeline once (emails + invoices only)
tl_by_job = collections.defaultdict(list)
for t in tl_in:
    if t['event'] in ('email in', 'email out', 'invoice'): tl_by_job[t['job_ref']].append(t)

final_rows = []
for jref, p, svc, reached, events, files in out_rows:
    inv_dates = []; seen = set(); real_in = []; real_out = []
    AUTO = re.compile(r'^(automatic reply|auto(matic)?[- ]?reply|out of (the )?office|undeliverable|delivery (status|has failed)|mail delivery|read:)', re.I)
    for t in tl_by_job.get(jref, []):
        k = (t['date'], t['event'], (t['detail'] or '').lower())
        if k in seen: continue
        seen.add(k)
        if t['event'] != 'invoice' and AUTO.search(t['detail'] or ''): continue
        if t['event'] == 'email in': real_in.append(t)
        if t['event'] == 'email out': real_out.append(t)
        if t['event'] == 'invoice':
            events.append([jref, t['date'], 'invoice', 'billed', t['detail'], '']); inv_dates.append(t['date'])
        else:
            st = stage_for_email(svc, t['detail'], t['who / party'])
            events.append([jref, t['date'], t['event'], st['stage'] if st else '', t['detail'], t['who / party']])
            if st and (st['order'] not in reached or t['date'] < reached[st['order']][0]): reached[st['order']] = (t['date'], st['stage'])
    rules_ = RULES.get(svc or '', [])
    if jref not in BOARD and jref.split('-')[0] in BOARD_CLIENT:
        want = 'Grants - SFI' if True else ''
        for fn_, p_ in BOARD_CLIENT[jref.split('-')[0]]:
            scheme_svc = 'Grants - SFI' if fn_ == 'sfi.tsv' else 'Grants - Countryside Stewardship Capital'
            same = [j for j in alljobs if j.split('-')[0] == jref.split('-')[0] and (classify(' '.join(jnames[j])) or '') == scheme_svc]
            if svc == scheme_svc and len(same) == 1 and same[0] == jref:
                BOARD[jref] = p_[2] if len(p_) > 2 else ''
                BOARD_DL[jref] = ((p_[3] if len(p_) > 3 else ''), (p_[4] if len(p_) > 4 and not p_[4].strip().isdigit() else ''))
    bs = BOARD.get(jref, '')
    if bs and rules_:
        names_ = [st['stage'] for st in rules_]
        tgt = None
        if re.search(r'submitted|awaiting offer', bs, re.I): tgt = next((n for n in names_ if n.startswith(('Luke reviews and submits', 'Luke submits'))), None)
        if re.search(r'offer received|to accept', bs, re.I): tgt = next((n for n in names_ if 'acceptance' in n or n.startswith('Send offer')), tgt)
        if re.search(r'\blive\b|agreement', bs, re.I): tgt = next((n for n in names_ if 'acceptance' in n or n.startswith('Send offer')), tgt)
        if tgt:
            o = names_.index(tgt)
            if not reached or max(reached) < o:
                last_seen = max([e[1] for e in events if e[1]] or [''])
                reached[o] = (last_seen or '', tgt + ' (per Grant Hub: ' + bs + HUB_TAG + ')')
    cur = rules_[max(reached)] if reached and rules_ else None
    ev = ''
    if cur:
        d = reached[cur['order']][0]; ev = f"{cur['stage']} first seen {d}"
    one_off = not (svc or '').startswith(('Grants', 'Utilities & compensation'))
    if inv_dates and rules_ and one_off and (cur is None or cur['order'] >= len(rules_) - 4):
        cur = rules_[-1]; ev = f"invoiced {max(inv_dates)}"
        reached.setdefault(cur['order'], (max(inv_dates), cur['stage']))
    hist = ' > '.join(f"{n} ({d})" for o, (d, n) in sorted(reached.items(), key=lambda kv: kv[1][0]))
    last_file = files[-1][0] if files else ''
    li = max((t['date'] for t in real_in), default=''); lo = max((t['date'] for t in real_out), default='')
    if li and li >= lo:
        lt = max(real_in, key=lambda t: t['date']); court = f"us (reply owed to {lt['who / party'].split(' (')[0]})"
    elif lo:
        lt = max(real_out, key=lambda t: t['date']); court = f"them ({lt['who / party'].split(' (')[0]})"
    else: court = ''
    last_act = max(last_file, li or '', lo or '', max(inv_dates) if inv_dates else '')
    days = (TODAY - dt.date.fromisoformat(last_act)).days if last_act else ''
    # Reaching the last stage only means Complete once the job has gone quiet: a file name such as a precedent
    # "Appeal Decision" in a submission can match the last stage while the job is still live (C125-8, Dec 2026).
    # Even then it is Complete only once every invoice is fully paid in Xero; until then it says what the money
    # waits on: To invoice, Awaiting payment or Payment not confirmed (shared/paid.py; Maxwell, 8 Dec 2026).
    pay_status, pay_action = (PAID.payment_state(jref, XERO, inv_old.get(jref, []))
                              if cur and cur is (rules_[-1] if rules_ else None) and (days == '' or days > 60) else ('', ''))
    status = (pay_status if pay_status else
              'Dormant (no activity 12 months+)' if days != '' and days > 365 else
              'Active' if days != '' and days <= 90 else 'Quiet (3-12 months)' if days != '' else 'Unknown')
    # internal deadlines (sla.tsv). A later task being done proves the earlier ones happened.
    due, due_status = '', ''
    if not pay_status and not status.startswith('Dormant'):
        order = {st['stage']: st['order'] for st in rules_}
        top = max(reached) if reached else -1
        def done(task): return task in order and top >= order[task]
        def when(task):   # date it was done, or the earliest date of any later task (implied)
            o = order.get(task)
            ds = [d for oo, (d, n) in reached.items() if o is not None and oo >= o]
            return min(ds) if ds else ''
        first_contact = min([e[1] for e in events if e[1]] or [''])
        results = []
        for rule in SLA:
            if rule['service'] != svc or done(rule['to_task']): continue
            kind = rule.get('type', 'hard')
            if kind in ('ourturn', 'chase'):
                if not done(rule['from_task']): continue
                st0 = when(rule['from_task'])
                after = [e[1] for e in events if e[1] and e[1] >= st0 and e[2] != 'invoice']
                lastmove = max(after) if after else st0
                gap = (TODAY - dt.date.fromisoformat(lastmove)).days
                if kind == 'ourturn':
                    ours = court.startswith('us') or not court
                    # Dates, not day counts, so the text only changes when the evidence does (no daily churn).
                    if ours and gap > int(rule['days']):
                        results.append((2, '', f"{rule['label_when_late']} - no movement since {lastmove}"))
                else:
                    if gap > int(rule['days']):
                        lab = rule['label_when_late'].rstrip()   # e.g. "Chase RPA (no reply for" -> "Chase RPA (no reply since"
                        lab = lab[:-4] + ' since' if lab.endswith(' for') else lab + ' since'
                        shut = ')' if lab.count('(') > lab.count(')') else ''
                        results.append((1, '', f"{lab} {lastmove}{shut} - external wait, not a backlog" + (HUB_TAG if BOARD.get(jref) else '')))
                continue
            if kind == 'stall':
                if not done(rule['from_task']): continue
                sub = when(rule['from_task'])
                after = [e[1] for e in events if e[1] and e[1] > sub and e[2] != 'invoice']
                lastmove = max(after) if after else sub
                gap = (TODAY - dt.date.fromisoformat(lastmove)).days
                if gap > int(rule['days']):
                    results.append((3, '', f"{rule['label_when_late']} since {lastmove} (submitted {sub}) - chase council"))
                else:
                    results.append((0, (dt.date.fromisoformat(lastmove) + dt.timedelta(days=int(rule['days']))).isoformat(),
                                    f"Submitted {sub}; backlog if no progress by {(dt.date.fromisoformat(lastmove) + dt.timedelta(days=int(rule['days']))).isoformat()}"))
                continue
            start = when(rule['from_task']) if not rule['from_task'].startswith('Log enquiry') else first_contact
            if rule['from_task'].startswith('Issue C-ref') and not start: start = first_contact
            if not start: continue
            if rule['from_task'].startswith('Log enquiry') and (TODAY - dt.date.fromisoformat(start)).days > 60 and top > 3:
                continue
            d_due = dt.date.fromisoformat(start) + dt.timedelta(days=int(rule['days']))
            late = (TODAY - d_due).days; hard = kind == 'hard'
            if late > 90:   # long past with no evidence of the stage: a check, not a live deadline (leaves the overdue list)
                results.append((0, '', f"check: {rule['to_task']} not evidenced (due {d_due})"))
            elif late > 0 and hard and days != '' and days > 45 and svc.startswith('Planning'):
                results.append((1, d_due.isoformat(), f"Submission not evidenced - check (no activity since {last_act}; deadline was {d_due})"))
            elif late > 0:
                results.append((2 if hard else 1, d_due.isoformat(), f"{rule['label_when_late']} late (deadline {d_due})" if hard
                                else f"{rule['label_when_late']} (target {d_due})"))
            else:
                results.append((0, d_due.isoformat(), f"{rule['to_task']} - {'deadline' if hard else 'target'} {d_due}"))
        dl, note = BOARD_DL.get(jref, ('', ''))
        if dl and re.fullmatch(r'\d{4}-\d{2}-\d{2}', dl):
            left = (dt.date.fromisoformat(dl) - TODAY).days
            if left <= 60:
                if GRANT_HUB_LIVE:
                    results.append((4 if left <= 14 else 1, dl, f"RPA DEADLINE {dl} ({left} days): {note or BOARD.get(jref, '')}"))
                else:
                    results.append((1, dl, f"RPA deadline per Grant Hub {dl} ({left} days) - unconfirmed, check: {note or BOARD.get(jref, '')}"))
        for u in CHASE_URGENT.get(jref, []): results.append((4, '', u))
        if results:
            sev, due, due_status = sorted(results, key=lambda x: (-x[0], 0 if x[2].startswith(('RPA DEADLINE','RPA deadline per Grant Hub','Submission not evidenced','OVERDUE','URGENT','PLANNING')) else 1, x[1] or '9'))[0]
    final_rows.append(dict(job_ref=jref, internal_due=due, due_status=due_status, client_ref=jref.split('-')[0], folder_name=' | '.join(sorted(jnames[jref])) or p.get('folder_name', ''),
        service=svc or '', found_in=p.get('found_in', 'files'), file_count=len(files), first_file=files[0][0] if files else '',
        last_file=last_file, last_email_in=li, last_email_out=lo, whose_court=court, days_since_activity=days,
        status=status, stage=cur['stage'] if cur else '', stage_evidence=ev, next_action=(pay_action if pay_status else (cur['action'] if cur else '')),
        action_type=cur['wait'] if cur else '', invoiced_gbp=p.get('invoiced_gbp', ''), invoice_count=p.get('invoice_count', ''),
        email_count=len(real_in)+len(real_out), confidence=p.get('confidence', ''), stages_reached=hist))
    out_tl.extend(events)

with open('jobs_progress_fixed.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(final_rows[0].keys())); w.writeheader(); w.writerows(final_rows)
with open('job_timeline_fixed.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f); w.writerow(['job_ref', 'date', 'event', 'stage_marked', 'detail', 'who / party'])
    w.writerows(sorted(out_tl, key=lambda t: (key(t[0]), t[1] or '')))
c = collections.Counter(r['status'] for r in final_rows)
print(len(final_rows), 'jobs;', len(out_tl), 'events;', dict(c))
print('no service:', sum(1 for r in final_rows if not r['service']), '| with stage:', sum(1 for r in final_rows if r['stage']))

import datetime as _dt
TODAY=_dt.date.today()
def _ref(s):
    m=re.match(r'\s*\[?C(\d+)(?:\s*-\s*(\d+))?',s or '',re.I); return (int(m.group(1)),int(m.group(2)) if m.group(2) else None) if m else (None,None)
grants=[]  # dicts: ref,cref,scheme,sbi,status,deadline,note,value,email,contact
# Grant Hub (monday Capital Grants / SFI boards) holds FAKE test data - never loaded. Files kept in quarantine_grant_hub/.
for l in []:
    p=(l.rstrip('\n').split('\t')+['']*7)[:7]; c,_=_ref(p[0])
    grants.append(dict(ref=p[0],cref=c,scheme='Capital Grant',sbi=p[1],status=p[2],deadline=p[3],note=p[4],value=float(p[5]) if p[5] else None,email=p[6]))
for l in []:
    p=(l.rstrip('\n').split('\t')+['']*6)[:6]; c,_=_ref(p[0])
    grants.append(dict(ref=p[0],cref=c,scheme='SFI',sbi=p[1],status=p[2],deadline=p[3],note=p[5],value=float(p[4]) if p[4] else None,email=''))
contacts=collections.defaultdict(set); hist=[]
for l in open('grants.tsv'):
    p=(l.rstrip('\n').split('\t')+['']*6)[:6]; r=int(p[0])
    if p[1]: contacts[r].add(p[1])
    hist.append(dict(ref=f'C{r}',cref=r,scheme=p[3]+' (SharePoint client list)',sbi='',status='On SharePoint grant list',deadline=p[5],note=p[2],value=None,email=''))
g_by=collections.defaultdict(list)
for g in grants+hist:
    if g['cref']: g_by[g['cref']].append(g)
sbi={}; extra_names=collections.defaultdict(set); extra_email={}
NAMEY=re.compile(r'(Ltd|Farm|Estates|Properties|Grinding|Services)',re.I)
for g in grants:
    if not g['cref']: continue
    if g['sbi']: sbi.setdefault(g['cref'],set()).add(g['sbi'])
    if g['email']: extra_email.setdefault(g['cref'],g['email'])
    for part in re.split(r'[;(),]',g['note'] or ''):
        part=part.strip()
        if part and NAMEY.search(part) and not re.search(r'\d{2}/\d{2}',part): extra_names[g['cref']].add(part)
        elif part and len(part.split())<=3 and not re.search(r'\d',part) and g['note']==part: contacts[g['cref']].add(part)
def next_deadline(cref):
    ds=[(g['deadline'],g['scheme'],g['note']) for g in g_by.get(cref,[]) if g['deadline'] and g['deadline']>=str(TODAY)]
    return min(ds) if ds else None
grant_by_ref={g['ref'].replace(' ',''):g for g in grants}
for l in open('extras.tsv'):
    p=l.rstrip('\n').split('\t'); extra_names[int(p[0])].add(p[1])
ovr_type={}
for l in open('overrides.tsv'):
    r,f,v=l.rstrip('\n').split('\t'); r=int(r)
    if f=='contact': contacts[r].add(v)
    elif f=='name': extra_names[r].add(v)
    elif f=='altemail': extra_names[r].add('alt email: '+v)
    elif f=='email': extra_email[r]=v
    elif f=='type': ovr_type[r]=v
# ---- email enrichment from the Graph script ----
import csv as _csv
BADDOM=re.compile(r'(gov\.uk|squareup|noreply|no-reply|mailchimp|hubspot|rightmove|zoopla|onthemarket|linkedin|facebook)',re.I)
FREEMAIL={'gmail.com','hotmail.com','hotmail.co.uk','outlook.com','yahoo.co.uk','yahoo.com','icloud.com','aol.com','btinternet.com','live.co.uk','msn.com','googlemail.com','sky.com','me.com','btconnect.com','outlook.co.uk','talktalk.net','live.com','yhaoo.co.uk','aol.co.uk','tiscali.co.uk','virginmedia.com','ntlworld.com'}
email_fill={}; phone_fill=collections.defaultdict(list); pc_fill={}; third=collections.defaultdict(set); review=[]
if os.path.exists('enrichment.csv'):
    for row in _csv.DictReader(open('enrichment.csv',encoding='utf-8')):
        m=re.match(r'C(\d+)$',row['ref']); 
        if not m: continue
        r=int(m.group(1)); f=row['field']; v=row['value'].strip(); conf=row['confidence']
        addr=re.search(r'<([^>]+)>',v); addr=addr.group(1) if addr else (v if '@' in v else '')
        if conf=='low' or BADDOM.search(addr or ''):
            review.append((row['ref'],f,v,row['evidence'],conf,'likely wrong' if BADDOM.search(addr or '') else 'check')); continue
        tag='' if conf=='high' else ' (check)'
        if f=='contact':
            name=re.sub(r'\s*<.*$','',v).strip()
            dom=addr.split('@')[-1].lower() if addr else ''
            kd={e.split('@')[-1].lower() for e in [(clients.get(r) or [{}])[0].get('email') or '',book.get(r,{}).get('email','')] if '@' in e}
            if 'third party' in v or (dom and dom not in FREEMAIL and dom not in kd and not row['evidence'].startswith('known email')): third[r].add(f"{name} <{addr}>")
            elif name and '@' not in name and len(name)>2: contacts[r].add(name+tag)
        elif f=='email':
            dom=addr.split('@')[-1].lower()
            if dom in FREEMAIL or 'C-ref' not in row['evidence']: email_fill.setdefault(r,addr); extra_names[r].add('email: '+addr+tag)
        elif f=='phone': phone_fill[r].append(v+tag)
        elif f=='postcode': pc_fill.setdefault(r,v+tag)
unmatched=[]
if os.path.exists('unmatched_senders.csv'):
    for u in _csv.DictReader(open('unmatched_senders.csv',encoding='utf-8')):
        if int(u['emails_to'] or 0)>0 and not BADDOM.search(u['address']):
            unmatched.append(u)
    unmatched.sort(key=lambda u:-(int(u['emails_from'])+int(u['emails_to'])))
os_known=set()
inv_addr={}
for l in open('invoice_addr.tsv'):
    p=l.rstrip('\n').split('\t'); inv_addr[int(p[0])]=(p[1],p[2])
# ---- folder scan: invoices + addresses ----
INV=[]; inv_by_ref=collections.defaultdict(list); inv_by_job=collections.defaultdict(list)
STOPW={'mr','mrs','ms','miss','and','son','sons','ltd','limited','farm','farms','the','of','fao','co','t/a','&'}
def toks(s): return {w.rstrip('s') for w in re.findall(r'[a-z]{3,}',(s or '').lower()) if w not in STOPW}
if os.path.exists('invoices_clean.tsv'):
    for row in _csv.DictReader(open('invoices_clean.tsv',encoding='utf-8'),delimiter='\t'):
        m=re.match(r'C(\d+)(?:-(\d+))?',row['job_ref'] or '')
        if not m: continue
        r=int(m.group(1)); row['r']=r; row['job']=f"C{r}-{m.group(2)}" if m.group(2) else f"C{r}"
        for k in ('fee','vat','total'): row[k]=float(row[k]) if row[k] else None
        INV.append(row); inv_by_ref[r].append(row); inv_by_job[row['job']].append(row)
def known_names(r):
    s=set(folders.get(r,[]))|{x['monday_name'] for x in clients.get(r,[])}|{(clients.get(r) or [{}])[0].get('company') or ''}
    s|={book.get(r,{}).get('biz','')}|extra_names.get(r,set())|contacts.get(r,set())
    return set().union(*[toks(x) for x in s]) if s else set()
bill_addr={}; payers=collections.defaultdict(set)
for r,rows_ in inv_by_ref.items():
    kn=known_names(r)
    for row in sorted(rows_,key=lambda x:x['date']):
        bt=toks(row['billed_to'])
        tp=re.search(r'(offshore|transmission|gas|grid|electric|energy|wind|bess|water|utilit|network|council|highways|national|telecom|openreach|cadent|enwl|dalcour|fisher german|bruton knowles|ardent|developments? ltd|homes ltd|plc)',row['billed_to'] or '',re.I)
        corp=re.search(r'\b(ltd|limited|plc|llp)\b',row['billed_to'] or '',re.I)
        row['is_client']=not tp and (bool(bt & kn) or not bt or not corp)
        if row['is_client'] and row['postcode']: bill_addr[r]=(row['billed_to'],row['address'],row['postcode'],row['date'])
        elif not row['is_client']: payers[r].add(row['billed_to'])
letter_addr={}
if os.path.exists('scan_addresses.csv'):
    for a in _csv.DictReader(open('scan_addresses.csv',encoding='utf-8')):
        r=int(a['ref'][1:])
        if a['confidence'].startswith('medium') and r not in bill_addr: letter_addr[r]=(a['name_on_document'],a['address'],a['postcode'],a['source_file'])
for r,ps in payers.items():
    for p in ps: third[r].add(f"paid by: {p}")
folder_found={}
if os.path.exists('folder_addr.tsv'):
    for l in open('folder_addr.tsv',encoding='utf-8'):
        p=l.rstrip('\n').split('\t')
        if len(p)>=4: folder_found[int(p[0])]=(p[1],p[2],p[3])
folder_notes=collections.defaultdict(list)
if os.path.exists('folder_notes.tsv'):
    for l in open('folder_notes.tsv',encoding='utf-8'):
        p=l.rstrip('\n').split('\t')
        if len(p)<3: continue
        r,f,v=int(p[0]),p[1],p[2]
        if f=='contact': contacts[r].add(v)
        elif f=='othername': extra_names[r].add(v)
        elif f=='third': third[r].add(v)
        elif f=='type': ovr_type.setdefault(r,v)
        elif f=='note': folder_notes[r].append(v)
# ---- job progress + timeline (from job_progress.py) ----
JP={}; TL=[]
if os.path.exists('jobs_progress_fixed.csv'):
    for row in _csv.DictReader(open('jobs_progress_fixed.csv',encoding='utf-8')): JP[row['job_ref']]=row
if os.path.exists('job_timeline_fixed.csv'):
    TL=list(_csv.DictReader(open('job_timeline_fixed.csv',encoding='utf-8')))
# ---- full-depth scan outputs ----
sbi_by_client=collections.defaultdict(collections.Counter); grant_by_job={}
if os.path.exists('grant_docs.csv'):
    for g in _csv.DictReader(open('grant_docs.csv',encoding='utf-8')):
        m=re.match(r'C(\d+)',g.get('client_ref') or ''); 
        if not m: continue
        r=int(m.group(1))
        if g.get('sbi'): sbi_by_client[r][g['sbi']]+=1
        if g.get('job_ref'):
            cur=grant_by_job.get(g['job_ref'])
            if not cur or (g.get('draft')!='yes' and cur.get('draft')=='yes') or (g.get('modified','')>cur.get('modified','') and (g.get('draft')!='yes' or cur.get('draft')=='yes')): grant_by_job[g['job_ref']]=g
for r,c in sbi_by_client.items(): sbi[r]={s for s,_ in c.most_common(3)}
if os.path.exists('scan_addresses2.csv'):
    for a in _csv.DictReader(open('scan_addresses2.csv',encoding='utf-8')):
        m=re.match(r'C(\d+)',a.get('client_ref') or a.get('ref') or '')
        if not m: continue
        r=int(m.group(1))
        if a.get('postcode') and a.get('address') and r not in bill_addr and r not in letter_addr and a.get('kind') in ('letter','attachment'):
            letter_addr[r]=(a.get('name_on_document',''),a['address'],a['postcode'],a.get('file',''))
if os.path.exists('email_contacts.csv'):
    for c in _csv.DictReader(open('email_contacts.csv',encoding='utf-8')):
        m=re.match(r'C(\d+)',c.get('client_ref') or '')
        if m and c.get('phones') and c.get('party')=='client': phone_fill[int(m.group(1))].extend(p for p in c['phones'].split(';') if p and p not in phone_fill[int(m.group(1))])
FACTS=collections.defaultdict(list)
if os.path.exists('facts.csv'):
    for f in _csv.DictReader(open('facts.csv',encoding='utf-8')):
        m=re.match(r'C(\d+)',f.get('client_ref') or '')
        if m: FACTS[int(m.group(1))].append(f)
def fact_summary(r):
    fs=FACTS.get(r,[]); out={}
    ent=collections.Counter(f['value'].lower() for f in fs if f['kind']=='enterprise'); out['enterprise']=', '.join(k for k,_ in ent.most_common(3))
    areas=[]
    for f in fs:
        if f['kind']=='area':
            m=re.match(r'([\d.]+)\s*(acres?|hectares?|ha)',f['value'],re.I)
            if m: areas.append(float(m.group(1))*(2.471 if m.group(2).lower().startswith('h') else 1))
    out['area']=f"up to {max(areas):.0f} acres" if areas else ''
    lv=collections.Counter(f['value'].lower() for f in fs if f['kind']=='livestock'); out['livestock']=', '.join(k for k,_ in lv.most_common(2))
    ten=collections.Counter(f['value'].lower() for f in fs if f['kind']=='tenure'); out['tenure']=', '.join(k for k,_ in ten.most_common(2))
    return out
DRAFTS=list(_csv.DictReader(open('drafts.csv',encoding='utf-8'))) if os.path.exists('drafts.csv') else []

import os
import json,re,collections,datetime
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill,Alignment
from openpyxl.utils import get_column_letter
d=json.load(open('monday.json')); cl=d['cl']; ins=d['ins']
folders={}
for l in open('sp_folders.txt'):
    m=re.match(r'^C(\d+)\s*-\s*(.+)$',l.strip())
    if m and int(m.group(1))>0: folders.setdefault(int(m.group(1)),[]).append(m.group(2).strip())
SPBASE='https://bankssurveyors.sharepoint.com/sites/BanksCharteredSurveyors/Shared Documents/Banks Chartered surveyors/Clients/'
PC=re.compile(r'\b([A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2})\b',re.I)
def postcode(a):
    if not a: return None
    m=PC.search(a); return m.group(1).upper() if m else None
clients={}; noref=[]
for it in cl:
    cv=it['column_values']; r=cv.get('numeric_mm7954hb')
    rec=dict(monday_id=it['id'],monday_name=it['name'],group=it['group']['title'],company=cv.get('text_mm41rtft'),address=cv.get('text_mm417s5q'),email=cv.get('contact_email'),phone=cv.get('contact_phone'),link=cv.get('link_mm8c9wrg'))
    if r: clients.setdefault(int(float(r)),[]).append(rec)
    else: noref.append(rec)
book={}
for l in open('clientbook.tsv'):
    p=(l.rstrip('\n').split('\t')+['']*5)[:5]
    book[int(p[0])]=dict(biz=p[1].strip(),addr=p[2].strip(),phone=p[3].strip(),email=p[4].strip())
allrefs=sorted(set(folders)|set(clients))
COMM=re.compile(r'\b(ltd|limited|solicitors|construction|utility|utilities|homes|care|trust|rufc|school|association|scouts|mart|environmental|haulage|contractors|padel|redsun|abbatoir|abattoir|equestrian|property|properties|plant|developments?|estates?|group|council|church|club)\b',re.I)
AGRI=re.compile(r'\b(farms?|agri\w*|cattle|dairy|dairies|thoroughbreds|holsteins|produce|commoners|livestock)\b|& sons?\b',re.I)
def ctype(names,addr,jtypes,cref=None):
    if cref in ovr_type: return ovr_type[cref]
    if cref and cref in g_by and not COMM.search(' '.join(n for n in names if n)): return 'Agricultural / rural'
    t=' '.join(n for n in names if n)
    if COMM.search(t) and not AGRI.search(t): return 'Commercial / organisation'
    if AGRI.search(t) or AGRI.search(addr or '') or any(j in ('SFI','Capital Grant','CS / Mid Tier','Other Grant') for j in jtypes): return 'Agricultural / rural'
    if any(j in ('Agency / Sale','Lettings & Licences','Valuation','Planning','Prior Approval / Class Q','Rates & Misc') for j in jtypes): return 'Residential / private'
    if re.match(r'^\s*\d',addr or '') or (re.search(r'\b(close|drive|avenue|street|crescent|grove|way|court|gardens|terrace|road)\b',addr or '',re.I) and not AGRI.search(addr or '')): return 'Residential / private'
    return 'Unknown'
jobs=[]; jobs_by_client=collections.defaultdict(list)
for it in ins:
    cv=it['column_values']; ref=(cv.get('text_mm41g3xb') or '').strip()
    m=re.fullmatch(r'[Cc](\d+)(?:-(\d+))?',ref)
    cref=int(m.group(1)) if m else None; jn=int(m.group(2)) if m and m.group(2) else None
    contacts=cv.get('deal_contact') or []
    owner=cv.get('deal_owner')
    if isinstance(owner,list): owner=', '.join(o.get('name','') for o in owner)
    j=dict(id=it['id'],name=it['name'],ref=ref or None,cref=cref,jn=jn,jtype=cv.get('color_mm8tcw51'),stage=cv.get('color_mm8t5yd2'),group=it['group']['title'],value=cv.get('deal_value'),deadline=cv.get('deal_expected_close_date'),owner=owner,contact=', '.join(c['name'] for c in contacts) if contacts else None,created=it['created_at'][:10],updated=it['updated_at'][:10],url=it['url'])
    jobs.append(j)
    if cref: jobs_by_client[cref].append(j)
_jro={}
if os.path.exists('job_ref_overrides.tsv'):
    for _l in open('job_ref_overrides.tsv',encoding='utf-8'):
        _p=_l.rstrip('\n').split('\t')
        if len(_p)>=2: _jro[_p[0]]=(_p[1],_p[2] if len(_p)>2 else '')
for j in jobs:
    if j['id'] in _jro and not j['ref']:
        j['ref']=_jro[j['id']][0]; j['ref_note']=_jro[j['id']][1]
        m=re.fullmatch(r'C(\d+)(?:-(\d+))?',j['ref']); j['cref']=int(m.group(1)); j['jn']=int(m.group(2)) if m.group(2) else None
        jobs_by_client[j['cref']].append(j)
exec(open('enrich.py').read())
exec(open('services.py').read())
exec(open('jobcalc.py').read())
exc=[]
exc_late=[]
for r in allrefs:
    f=folders.get(r,[]); c=clients.get(r,[])
    if len(f)>1: exc.append(('Duplicate folder ref',f'C{r}',' | '.join(f),'Two client folders share one ref; one needs a new number'))
    if len(c)>1: exc.append(('Duplicate monday ref',f'C{r}',' | '.join(x['monday_name'] for x in c),'Two monday contacts share one ref'))
    if f and not c: exc.append(('Folder, no monday ref',f'C{r}',f[0],'Add the ref to the monday contact, or create one'))
    if c and not f: exc.append(('Monday, no folder',f'C{r}',c[0]['monday_name'],'Create the client folder'))
for n in noref:
    if n['group']=='Client List:': exc.append(('Monday contact without ref','',n['monday_name'],'Assign a C-ref or move to Professional Contacts'))
byname=collections.defaultdict(list)
for r,fs in folders.items():
    for f in fs: byname[re.sub(r'[^a-z]','',f.lower())].append(r)
for n,rs in byname.items():
    if len(rs)>1: exc.append(('Same name, two refs',', '.join(f'C{x}' for x in sorted(rs)),folders[rs[0]][0],'Same person or duplicate? Decide with Luke'))
def norm(s): return re.sub(r'[^a-z]','',(s or '').lower())
for r in allrefs:
    if folders.get(r) and clients.get(r):
        fn=folders[r][0]; mn=clients[r][0]['monday_name']
        if norm(fn)!=norm(mn) and norm(fn) not in norm(mn) and norm(mn) not in norm(fn) and fn.split()[-1].lower()!=mn.split()[-1].lower():
            exc.append(('Name differs folder vs monday',f'C{r}',f'{fn}  /  {mn}','Both are probably right (person vs business); confirm and record both'))
for j in jobs:
    is_lead = (j['stage'] in ('Quote',None) or j['group']=='Quote / Enquiry') and j['stage'] not in ('Live','Waiting','To invoice','Done')
    j['is_lead']=is_lead
    if not j['ref'] and not is_lead: exc.append(('Instructed job without client ref',j['name'],f"{j['jtype'] or ''} / {j['stage'] or ''}",'Work has started - issue / add the C-ref'))
    if j['ref'] and j['jn'] is None: exc.append(('Job ref has no job number',j['ref'],j['name'],'Should be C#-# so it maps to a job folder'))
    elif j['ref'] and j['cref'] not in folders: exc.append(('Job ref points to unknown client',j['ref'],j['name'],'No client folder with this number'))
    if not j['jtype']: exc.append(('Job without type',j['ref'] or j['name'],j['name'],'Set Job Type in monday'))
    if not j['stage'] and j['ref']: exc.append(('Job without stage',j['ref'],j['name'],'Set Stage in monday'))
for g in grants:
    if not g['cref']: exc.append(('Grant item without client ref','',g['note'] or g['sbi'],'Add C-ref on the monday grant board'))
for g in grants:
    if g['cref'] and g['cref'] not in folders: exc.append(('Grant ref points to unknown client',g['ref'],g['note'],'Check the C-ref'))
jr=collections.Counter(j['ref'] for j in jobs if j['jn'])
for k,v in jr.items():
    if v>1: exc.append(('Duplicate job ref in monday',k,' | '.join(j['name'] for j in jobs if j['ref']==k),'Two instructions share one job ref'))
print('exceptions',len(exc),collections.Counter(e[0] for e in exc))

wb=Workbook()
HF=Font(name='Arial',bold=True,color='FFFFFF'); HFILL=PatternFill('solid',fgColor='1F3864')
GENF=PatternFill('solid',fgColor='EDEDED'); INF=PatternFill('solid',fgColor='FFF2CC'); F=Font(name='Arial',size=10)
import re as _re2
from openpyxl.cell.cell import Cell as _Cell
_orig_set=_Cell.value.fset
_ILLEGAL=_re2.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')
def _clean(v):
    if not isinstance(v,str): return v
    v=_ILLEGAL.sub('',v)[:32000]
    return ("'"+v) if v[:1] in ('=','+','@') or (v[:1]=='-' and not _re2.fullmatch(r'-?[\d.,]+',v)) else v
_Cell.value=property(_Cell.value.fget, lambda self,v: _orig_set(self,_clean(v) if not (isinstance(v,str) and v.startswith('=HYPERLINK')) else v))
def header(ws,cols,widths):
    for i,(c,w) in enumerate(zip(cols,widths),1):
        cell=ws.cell(row=1,column=i,value=c); cell.font=HF; cell.fill=HFILL; cell.alignment=Alignment(vertical='center',wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width=w
    ws.freeze_panes='A2'; ws.auto_filter.ref=f"A1:{get_column_letter(len(cols))}1"; ws.row_dimensions[1].height=30
def style_rows(ws,gen_cols=(),in_cols=()):
    for row in ws.iter_rows(min_row=2,max_row=ws.max_row):
        for c in row:
            c.font=F
            if c.column in gen_cols: c.fill=GENF
            if c.column in in_cols: c.fill=INF
ws=wb.active; ws.title='Read me'
lines=[('Banks Chartered Surveyors - Client Register (first pass)',True),(f'Built {datetime.date.today():%d %B %Y} from the monday Client List, the monday Instructions board, the SharePoint Clients folder and the old BANKS CLIENT LIST spreadsheet.',False),('',False),
('How to read the colours',True),('Yellow = you type it, rarely (other names, roles, fee, deadline, owner, notes). Grey = generated by the daily run; editing it is pointless because the next run overwrites it. White = brought across from monday/SharePoint on this first pass; will become generated once the run exists.',False),('',False),
('Tabs',True),('Facts - every hard fact pulled from documents and emails (areas, field parcels, SBI, CPH, titles, livestock, enterprise, tenure, references, money, deadlines) with the sentence it came from.',False),('Unsent drafts - emails sitting in Drafts folders, with any Needs Luke tag and the job they belong to.',False),('The monday Grant Hub (Capital Grants / SFI boards) contains test data only and is NOT used anywhere in this register. Grant jobs come from SharePoint folders, Fee Accounts and emails.',False),('Timeline - every dated event for every job (stage documents, emails in/out, invoices) in date order. Filter by Job ref to see the whole history of one job.',False),('Reference layout: C### is the client reference; C###-# is a job for that client. The Job ref column only ever holds C###-#; where only the client is known the job ref is left blank and flagged.',False),('Leads and quotes have no C-ref until work is instructed. That is normal and is not counted as missing data; their flag says so and, where the name matches, which existing client they probably belong to.',False),('Invoices - every Fee Account found in SharePoint, with who was billed. "No - third party pays" means a utility, developer or agent paid the fee, so that address is not the client.',False),('Email findings to check - low-confidence matches from the mailbox scan, held back from the Clients tab. Mark Y to accept.',False),('Unmatched correspondents - people you exchange emails with who could not be tied to a client: identify them in the last column.',False),('Calls to check - phone calls the system could not place for certain. Type the right job ref or client ref (or \'none\'); the number is then known for good.',False),('Grants - every grant job found in SharePoint folders / invoices / emails, with its stage and timeline, plus the SharePoint CS and FETF client lists.',False),('Clients - one row per C-ref, merged from SharePoint, monday and the old Banks Client List. Add property names, trading names and nicknames in "Other names"; that column is the lookup index. Client type is a best guess from names, address and job types: correct it where wrong.',False),('Jobs - one row per monday instruction. Grey columns are calculated: stage, who it waits on, days waiting, next action and priority score (from the Rules weights). Last file date fills once the daily run reads job folders.',False),('Exceptions - everything that does not line up. Each row is one decision for you and Luke; record it in the last column.',False),('Rules - stage chains per service, priority weights and chase cadences. First draft from the services list; Luke corrects in his own words.',False),('',False),('Headline numbers from the first pass',True)]
for i,(t,b) in enumerate(lines,1):
    c=ws.cell(row=i,column=1,value=t); c.font=Font(name='Arial',bold=b,size=11 if b else 10); c.alignment=Alignment(wrap_text=True)
ws.column_dimensions['A'].width=120
nums=[('Client folders in SharePoint',len(folders)),('Monday contacts with a ref',sum(len(v) for v in clients.values())),('Refs present in both',len(set(folders)&set(clients))),('Folder but no monday ref',len(set(folders)-set(clients))),('Monday ref but no folder',len(set(clients)-set(folders))),('Jobs in monday',len(jobs)),('Jobs with a proper C#-# ref',sum(1 for j in jobs if j['jn'])),('Jobs with no ref at all',sum(1 for j in jobs if not j['ref'])),('Exceptions to resolve',len(exc))]
for k,(a,b) in enumerate(nums,len(lines)+1): ws.cell(row=k,column=1,value=f'{a}: {b}').font=F
# "please use accounts@... for invoices": what each client told us by email (daily_scan.py -> contact_updates.csv).
# The newest email wins for each role; a later "please use" for an address undoes an earlier "no longer use" of it.
told=collections.defaultdict(dict)   # client number -> {role: (address, date, who)}
if os.path.exists('contact_updates.csv'):
    import csv as _csv
    for _u in sorted(_csv.DictReader(open('contact_updates.csv',encoding='utf-8')),key=lambda u:u['date']):
        _m=re.fullmatch(r'C(\d+)',_u['client_ref'] or '')
        if not _m: continue
        _t=told[int(_m.group(1))]
        for _k in [k for k,v in _t.items() if v[0]==_u['address']]: _t.pop(_k)   # an address has one role: the newest
        _t[_u['role']]=(_u['address'],_u['date'],_u['frm_name'] or _u['frm'])
ROLE_ORDER={'general':0,'accounts':1,'other':8,'stop using':9}
def told_text(r):
    t=told.get(r)
    if not t: return None
    last=max(v[1] for v in t.values()); who=next(v[2] for v in t.values() if v[1]==last)
    parts=[f"{k}: {v[0]}" for k,v in sorted(t.items(),key=lambda kv:(ROLE_ORDER.get(kv[0],5),kv[0]))]
    return '; '.join(parts)+f" ({who}, {datetime.date.fromisoformat(last):%d %b %Y})"
wc=wb.create_sheet('Clients')
cols=['Client ref','Folder name (SharePoint)','Monday name','Company','Client type (guess)','Other names (business, property, trading name, nickname)','Postcode','Address','Email','Phone','Billing address (latest invoice)','Total invoiced £','Last invoice','Contact people','Agents / third parties','SBI number(s)','Enterprise (from files)','Land area (from files)','Livestock (from files)','Tenure (from files)','Grant jobs: active/total','Next grant deadline','Role / contacts for this client','Monday group','Live jobs','Total jobs','Last job created','SharePoint folder','Monday contact','Flag','Notes','Emails by role (client told us)']
header(wc,cols,[10,30,26,22,20,36,10,40,30,16,40,12,11,26,30,20,22,18,18,20,12,34,30,16,9,9,13,40,30,24,30,60])
rn=2
for r in allrefs:
    f=folders.get(r,[]); c=clients.get(r,[]); c0=c[0] if c else {}
    js=jobs_by_client.get(r,[]); live=sum(1 for j in js if (j['stage'] or '') in ('Live','Waiting','To invoice','Quote'))
    flag=[]
    if len(f)>1: flag.append('dup folder')
    if len(c)>1: flag.append('dup monday')
    if not c: flag.append('no monday ref')
    if not f: flag.append('no folder')
    b=book.get(r,{})
    addr=c0.get('address') or b.get('addr') or (inv_addr[r][1] if r in inv_addr else None)
    addr_src=None
    if not addr and r in bill_addr: addr=bill_addr[r][1]; addr_src='latest invoice '+bill_addr[r][3]
    elif not addr and r in letter_addr: addr=letter_addr[r][1]+' (check)'; addr_src='letter: '+letter_addr[r][3]
    elif not addr and r in folder_found:
        kind,a,src=folder_found[r]
        addr=a if kind=='client' else 'PROPERTY (check): '+a; addr_src=('client folder: '+src)
    email=c0.get('email') or b.get('email') or None
    phone=c0.get('phone') or b.get('phone') or None
    known={norm(x) for x in f+[x['monday_name'] for x in c]+[c0.get('company') or '']}
    other=[]
    if b.get('biz') and norm(b['biz']) not in known: other.append(b['biz'])
    if b.get('email') and c0.get('email') and b['email'].lower()!=c0['email'].lower(): other.append('alt email: '+b['email'])
    if b.get('phone') and c0.get('phone') and norm(b['phone'])!=norm(c0['phone']): other.append('alt phone: '+b['phone'])
    m2=re.match(r'^([^,]*\b(?:Farm|Hall|Barn|Cottages?|Lodge|House)\b[^,]*)',addr or '',re.I)
    if m2 and norm(m2.group(1)) not in known: other.append(m2.group(1).strip())
    srcs=['folder' if f else '','monday' if c else '','client book' if b else '']
    ct=ctype(f+[x['monday_name'] for x in c]+[c0.get('company'),b.get('biz')],addr,[j['jtype'] for j in js],r)
    for n in sorted(extra_names.get(r,[])):
        if norm(n) not in known and n not in other: other.append(n)
    email=email or extra_email.get(r) or email_fill.get(r)
    if told.get(r):   # the client told us which address to use: the general one is the main email; one they stopped using is not
        _g=told[r].get('general'); _stop=told[r].get('stop using')
        if _g: email=_g[0]
        elif _stop and email and email.lower()==_stop[0]:
            email=next((v[0] for k,v in told[r].items() if k!='stop using'),None)
        srcs.append('client email '+max(v[1] for v in told[r].values()))
    if not phone and phone_fill.get(r): phone=' / '.join(phone_fill[r][:2])
    elif phone and phone_fill.get(r): other.extend('alt phone: '+p for p in phone_fill[r][:2] if norm(p) not in norm(phone))
    pcv=postcode(addr) or pc_fill.get(r)
    _gj=[p_ for jr_,p_ in JP.items() if p_['client_ref']==f'C{r}' and (p_['service'] or '').startswith('Grants')]
    gs=[p_ for p_ in _gj if p_['status'] in ('Active','Quiet (3-12 months)')]; nd=None
    if r in inv_addr and not (c0.get('address') or b.get('addr')): srcs.append('fee account invoice')
    if addr_src: srcs.append(addr_src)
    ivs=inv_by_ref.get(r,[]); tot_inv=round(sum(x['total'] or 0 for x in ivs),2) if ivs else None
    ba=bill_addr.get(r)
    if ba and addr and postcode(addr) and postcode(addr).replace(' ','')!=ba[2].replace(' ',''): exc_late.append(('Address differs from latest invoice',f'C{r}',f'register: {addr}  /  invoice {ba[3]}: {ba[1]}','Confirm which is current'))
    if r in inv_addr and norm(inv_addr[r][0]) not in known: other.append('billed as: '+inv_addr[r][0])
    if g_by.get(r): srcs.append('SharePoint grant list')
    if r in email_fill or r in phone_fill or r in pc_fill or contacts.get(r): srcs.append('email')
    vals=[f'C{r}',' | '.join(f) or None,' | '.join(x['monday_name'] for x in c) or None,c0.get('company') or b.get('biz') or None,ct,'; '.join(other) or None,pcv,addr,email,phone,(f'{ba[0]}, {ba[1]}' if ba else None),tot_inv,(max(x['date'] for x in ivs) if ivs else None),', '.join(sorted(x for x in contacts.get(r,[]) if not re.fullmatch(r'(?i)\s*(talktalk|hotmail|gmail|outlook|btinternet|yahoo|sky|aol|icloud|admin|info|office|accounts?|enquiries)\s*',x))) or None,'; '.join(sorted(third.get(r,[]))) or None,', '.join(sorted(sbi.get(r,[]))) or None,*((lambda fsum: [fsum['enterprise'] or None,fsum['area'] or None,fsum['livestock'] or None,fsum['tenure'] or None])(fact_summary(r))),(f"{len(gs)}/{len(_gj)}" if _gj else None),(f"{nd[0]} {nd[1]}: {nd[2]}".strip() if nd else None),None,c0.get('group'),live,len(js),max((j['created'] for j in js),default=None),(SPBASE+f[0]) if f else None,f"https://banks-surveyors-squad.monday.com/boards/5097940492/pulses/{c0['monday_id']}" if c0 else None,', '.join(flag) or None,('; '.join(folder_notes.get(r,[]))+' | ' if folder_notes.get(r) else '')+'Sources: '+', '.join(x for x in srcs if x),told_text(r)]
    for i,v in enumerate(vals,1): wc.cell(row=rn,column=i,value=v)
    rn+=1
style_rows(wc,gen_cols=(5,11,12,13,17,18,19,20,21,22,25,26,27,30,32),in_cols=(6,23,31))
for _r in range(2,wc.max_row+1): wc.cell(row=_r,column=12).number_format='£#,##0'
wj=wb.create_sheet('Jobs')
cols=['Job ref','Client ref','Client (folder)','Instruction name','Job type','Service (standard)','Stage (monday)','Group (monday)','Fee / value £','Deadline','Owner','Contact','Created','Last updated (monday)','Stage (auto)','Stages reached (timeline)','Job status','Internal deadline','Invoiced £ (inc VAT)','Last invoice','Last file date (needs daily run)','Waiting on / whose court','Days since activity','Next action','Priority score','Flag','Notes','Monday link']
header(wj,cols,[10,9,26,34,20,30,13,16,11,11,14,22,11,13,16,60,16,40,12,11,12,16,9,24,9,22,30,40])
rn=2
def _suggest(nm):
    toks=[t.lower() for t in re.findall(r'[A-Za-z]{3,}',nm or '') if t.lower() not in ('and','the','potential','probate','valuation','sons','son','ltd','farms','farm')]
    if not toks: return None
    hits=[]
    for r_ in allrefs:
        blob=' '.join(list(folders.get(r_,[]))+[x['monday_name'] for x in clients.get(r_,[])]+list(extra_names.get(r_,[]))+list(contacts.get(r_,[]))+[book.get(r_,{}).get('biz','')]).lower()
        if toks[-1] in blob and (len(toks)<2 or toks[0] in blob): hits.append(r_)
    return hits[0] if len(hits)==1 else None
for j in sorted(jobs,key=lambda j:(j['cref'] or 9999,j['jn'] or 9999,j['name'])):
    flag=[]
    if not j['ref'] and j.get('is_lead'):
        sg=_suggest(j['name']); j['_sugg']=sg
        flag.append('enquiry/quote - ref issued on instruction' + (f' (existing client C{sg}?)' if sg else ' (new contact)'))
    elif not j['ref']: flag.append('no ref')
    if j['ref'] and j['jn'] is None: flag.append('job number not set yet (client ref only)')
    if j.get('ref_note'): flag.append('ref '+j['ref_note'])
    elif j['jn'] is None: flag.append('client ref only')
    if not j['jtype']: flag.append('no type')
    if not j['stage'] and not JP.get(j['ref'] or '',{}).get('stage'): flag.append('no stage')
    stg,dl,wt,dys,act,sc=jobcalc(j)
    vals=[(j['ref'] if j['jn'] is not None else None),f"C{j['cref']}" if j['cref'] else None,folders.get(j['cref'],[None])[0] if j['cref'] else (f"(likely existing client) C{j['_sugg']} {folders.get(j['_sugg'],[''])[0]}" if j.get('_sugg') else None),j['name'],j['jtype'],classify(j['jtype'] if j['jtype'] not in ('Rates & Misc','Other Grant','Utilities & Compensation','Planning') else '', ' '.join(x['service'] for x in inv_by_job.get(j['ref'] or '',[])), j['name'], j['jtype']),j['stage'],j['group'],float(j['value']) if j['value'] else None,dl,j['owner'],j['contact'],j['created'],j['updated'],(stg if grant_by_ref.get((j['ref'] or '').replace(' ','')) else ((JP[j['ref']]['stage'] or stg) if j['ref'] in JP else stg)),(JP.get(j['ref'],{}).get('stages_reached') or None),(JP.get(j['ref'],{}).get('status') or None),(JP.get(j['ref'],{}).get('due_status') or None),(round(sum(x['total'] or 0 for x in inv_by_job.get(j['ref'] or '',[])),2) or None),(max((x['date'] for x in inv_by_job.get(j['ref'] or '',[])),default=None)),(JP.get(j['ref'],{}).get('last_file') or None),(JP[j['ref']].get('whose_court') or wt) if j['ref'] in JP else wt,(int(JP[j['ref']]['days_since_activity']) if j['ref'] in JP and JP[j['ref']].get('days_since_activity') else dys),((JP[j['ref']].get('next_action') or ('—' if JP[j['ref']].get('status')=='Complete' else act)) if j['ref'] in JP else act),sc,', '.join(flag) or None,None,j['url']]
    for i,v in enumerate(vals,1): wj.cell(row=rn,column=i,value=v)
    rn+=1
mon_refs={j['ref'] for j in jobs if j['ref']}
for jr,p in sorted(JP.items(),key=lambda kv:(int(kv[0][1:].split('-')[0]),int(kv[0].split('-')[1]))):
    if jr in mon_refs: continue
    # jobs found only in the folders: Invoiced £ and Last invoice come from the Invoices tab, as for monday jobs (they were left blank before)
    cr=int(p['client_ref'][1:])
    vals=[jr,p['client_ref'],folders.get(cr,[None])[0],p['folder_name'] or None,None,p['service'] or None,None,None,None,None,None,None,None,None,
          (f"{grant_by_ref[jr]['scheme']}: {grant_by_ref[jr]['status']}" if jr in grant_by_ref else (p['stage'] or None)),p['stages_reached'] or None,p['status'] or None,p.get('due_status') or None,(float(p['invoiced_gbp']) if p['invoiced_gbp'] else (round(sum(x['total'] or 0 for x in inv_by_job.get(jr,[])),2) or None)),(max((x['date'] for x in inv_by_job.get(jr,[])),default=None)),p['last_file'] or None,
          (p['whose_court'] or None),(int(p['days_since_activity']) if p['days_since_activity'] else None),(({'Sub':'Await RPA offer; chase if over cadence','Off':'Get client to accept offer by '+(grant_by_ref[jr]['deadline'] or 'deadline'),'Liv':'Diary claim / declaration'}.get(grant_by_ref[jr]['status'][:3],'Check grant status')) if jr in grant_by_ref else (p['next_action'] or None)),None,
          'not on monday Instructions board - found in '+p['found_in'],None,None]
    rn=wj.max_row+1
    for i,v in enumerate(vals,1): wj.cell(row=rn,column=i,value=v)
style_rows(wj,gen_cols=(6,15,16,17,18,19,20,21,22,23,24,25,26),in_cols=(9,10,11,27))
for _r in range(2,wj.max_row+1):
    wj.cell(row=_r,column=19).number_format='£#,##0'
    _v=str(wj.cell(row=_r,column=18).value or '')
    if 'RPA DEADLINE' in _v or 'URGENT' in _v or ('BACKLOG' in _v and 'not a backlog' not in _v) or 'OVERDUE' in _v or 'Our action overdue' in _v: wj.cell(row=_r,column=18).fill=PatternFill('solid',fgColor='F4CCCC'); wj.cell(row=_r,column=18).font=Font(name='Arial',bold=True,color='9C0006')
    elif 'target passed' in _v or 'Chase' in _v or 'not evidenced' in _v or 'unconfirmed' in _v: wj.cell(row=_r,column=18).fill=PatternFill('solid',fgColor='FFF2CC'); wj.cell(row=_r,column=9).number_format='£#,##0'
wg=wb.create_sheet('Grants')
header(wg,['Client ref','Job ref','Client','Scheme (standard service)','Job status','Current task','Internal deadline / chase','Whose court','Days since activity','Stages reached','Invoiced £','Source'],[9,10,26,34,16,40,46,24,10,60,11,30])
rn=2
_g=[p_ for p_ in JP.values() if (p_['service'] or '').startswith('Grants')]
for p_ in sorted(_g,key=lambda p_:(int(p_['client_ref'][1:]),int(p_['job_ref'].split('-')[1]))):
    cr=int(p_['client_ref'][1:])
    for i,v in enumerate([p_['client_ref'],p_['job_ref'],folders.get(cr,[None])[0],p_['service'],p_['status'] or None,p_['stage'] or None,p_.get('due_status') or None,p_['whose_court'] or None,int(p_['days_since_activity']) if p_['days_since_activity'] else None,p_['stages_reached'] or None,float(p_['invoiced_gbp']) if p_['invoiced_gbp'] else None,'folders / invoices / emails: '+p_['found_in']],1): wg.cell(row=rn,column=i,value=v)
    wg.cell(row=rn,column=11).number_format='£#,##0'; rn+=1
for g in sorted(hist,key=lambda g:g['cref']):
    for i,v in enumerate([f"C{g['cref']}",None,folders.get(g['cref'],[None])[0],g['scheme'],g['status'],None,(f"End date on list: {g['deadline']}" if g['deadline'] else None),None,None,(g['note'] or None),None,'SharePoint grant client list'],1): wg.cell(row=rn,column=i,value=v)
    rn+=1
style_rows(wg)
wv=wb.create_sheet('Email findings to check')
header(wv,['Ref','Client','Field','Value','Evidence','Confidence','Why held back','Accept? (Y/N)'],[8,26,10,50,50,10,14,12])
for rn,v in enumerate(sorted(review,key=lambda x:(x[5],int(x[0][1:]))),2):
    for i,x in enumerate([v[0],folders.get(int(v[0][1:]),[None])[0],v[1],v[2],v[3],v[4],v[5],None],1): wv.cell(row=rn,column=i,value=x)
style_rows(wv,in_cols=(8,))
wu=wb.create_sheet('Unmatched correspondents')
header(wu,['Address','Name','Emails from','Emails to','Last','C-refs in subjects','Sample subjects','Who is this? (client ref / role)'],[34,24,10,10,11,14,70,28])
for rn,u in enumerate(unmatched,2):
    for i,x in enumerate([u['address'],u['name'],int(u['emails_from']),int(u['emails_to']),u['last'],u['refs_in_subjects'] or None,u['sample_subjects'],None],1): wu.cell(row=rn,column=i,value=x)
style_rows(wu,in_cols=(8,))
exc.extend(exc_late)
# REGISTER_TIMELINE_LATER=1 (run_all.py, when the scan has a timeline): finalise_register.py replaces this tab with the
# scan's timeline, so only the header is written here, keeping the tab's place; the rows would be thrown away.
if TL and os.environ.get('REGISTER_TIMELINE_LATER')=='1':
    header(wb.create_sheet('Timeline'),['Job ref','Client ref','Client (folder)','Date','Event','Stage it marks','Detail','Who / party'],[10,9,26,11,11,30,70,24])
elif TL:
    wt_=wb.create_sheet('Timeline')
    header(wt_,['Job ref','Client ref','Client (folder)','Date','Event','Stage it marks','Detail','Who / party'],[10,9,26,11,11,30,70,24])
    for rn,t in enumerate(TL,2):
        cr=int(t['job_ref'][1:].split('-')[0])
        for i,v in enumerate([t['job_ref'],f'C{cr}',folders.get(cr,[None])[0],t['date'],t['event'],t['stage_marked'] or None,t['detail'],t['who / party'] or None],1): wt_.cell(row=rn,column=i,value=v)
    style_rows(wt_)
wi=wb.create_sheet('Invoices')
header(wi,['Invoice no','Job ref','Client ref','Client (folder)','Date','Billed to','Billed address','Service (as invoiced)','Service (standard)','Total £ (inc VAT)','Billed to client?','In monday?','File'],[10,10,9,26,11,30,44,40,30,12,10,10,50])
mon_jobs={j['ref'] for j in jobs if j['ref']}
for rn,v in enumerate(sorted(INV,key=lambda x:(x['r'],x['date'])),2):
    vals=[v['invoice_no'],v['job'],f"C{v['r']}",folders.get(v['r'],[None])[0],v['date'],v['billed_to'],v['address'],v['service'],classify(v['service'],v['billed_to']),v['total'],'Yes' if v.get('is_client') else 'No - third party pays','Yes' if v['job'] in mon_jobs else 'No',v['file'] or None]
    for i,x in enumerate(vals,1): wi.cell(row=rn,column=i,value=x)
    wi.cell(row=rn,column=10).number_format='£#,##0.00'
style_rows(wi)
wf=wb.create_sheet('Facts')
header(wf,['Client ref','Client','Job ref','Fact','Value','Evidence (sentence)','Source file','Date'],[9,26,10,14,22,80,50,11])
rn=2
for r_,fs in sorted(FACTS.items()):
    for f in fs:
        for i,v in enumerate([f"C{r_}",folders.get(r_,[None])[0],f.get('job_ref') or None,f['kind'],f['value'],f['evidence'],f['file'],f.get('modified') or None],1): wf.cell(row=rn,column=i,value=_clean(v))
        rn+=1
style_rows(wf)
wd=wb.create_sheet('Unsent drafts')
header(wd,['Mailbox','Last edited','Subject','To','Tags','Job / client','Preview'],[26,11,50,34,12,12,70])
for rn,d in enumerate(sorted(DRAFTS,key=lambda d:d['modified'],reverse=True),2):
    for i,v in enumerate([d['mailbox'],d['modified'],d['subject'],d['to'],d['tags'] or None,d['job_or_client'] or None,d['preview']],1): wd.cell(row=rn,column=i,value=_clean(v))
style_rows(wd)
we=wb.create_sheet('Exceptions')
header(we,['Type','Ref','Detail','What to do','Decision / done?'],[30,18,60,50,24])
order=['Duplicate folder ref','Duplicate monday ref','Same name, two refs','Folder, no monday ref','Monday, no folder','Monday contact without ref','Name differs folder vs monday','Duplicate job ref in monday','Job ref points to unknown client','Job without client ref','Job ref has no job number','Job without type','Job without stage']
exc.sort(key=lambda e:(order.index(e[0]) if e[0] in order else 99,str(e[1] or '')))
for rn,e in enumerate(exc,2):
    for i,v in enumerate(e,1): we.cell(row=rn,column=i,value=v)
style_rows(we,in_cols=(5,))
wr=wb.create_sheet('Rules')
header(wr,['Service (standard)','Task no.','Task (do this)','Done when: file name contains','Done when: email','Then next task','Who acts','Typical days','Notes'],[26,8,26,38,34,34,14,10,30])
exec(open('rules.py').read())
import csv as _c2
_SLA=list(_c2.DictReader(open('sla.tsv',encoding='utf-8'),delimiter='\t')) if os.path.exists('sla.tsv') else []
rn=2
for svc,stages in rules:
    for i,(st,fp,em,na,at) in enumerate(stages,1):
        _sl=sorted([r_ for r_ in _SLA if r_['service']==svc and r_['to_task']==st],key=lambda r_:{'hard':0,'stall':1,'ourturn':2,'chase':3,'target':4}.get(r_.get('type'),3))
        for ci,v in enumerate([svc,i,st,fp or None,em or None,na,{'build':'us','review':'Luke'}.get(at,at.replace('wait:','')),(int(_sl[0]['days']) if _sl else None),(f"{ {'hard':'HARD DEADLINE','target':'Target (soft)','stall':'BACKLOG if no progress','ourturn':'Our step - timed','chase':'External wait - chase only, never backlog'}.get(_sl[0].get('type'),'')}: within {_sl[0]['days']} days of '{_sl[0]['from_task']}' - set by {_sl[0]['set_by']}" if _sl else None)],1): wr.cell(row=rn,column=ci,value=v)
        rn+=1
    rn+=1
style_rows(wr,in_cols=(4,5,6,7,8,9))
rn+=1
B=Font(name='Arial',bold=True)
wr.cell(row=rn,column=1,value='PRIORITY - action base scores (edit the numbers)').font=B; rn+=1
for at,sc,note in [('build',100,'Reports, statements, forms, drawings, applications'),('respond',90,'A reply came in that needs an answer or decision'),('new instruction',85,'First 2 days only, then it is a build'),('review',70,'Luke review of a draft'),('chase',50,'A wait past its party cadence'),('admin',30,'Invoice, filing, close-out'),('wait (within cadence)',0,"Not on anyone's list")]:
    for ci,v in enumerate([at,sc,note],1): wr.cell(row=rn,column=ci,value=v).font=F
    rn+=1
rn+=1
wr.cell(row=rn,column=1,value='PRIORITY - modifiers (edit the numbers)').font=B; rn+=1
for k,v,note in [('Age: +% per 30 days since instruction',10,'Older job wins ties'),('Fee multiplier cap',1.5,'Fee relative to median job, dampened'),('Hard date bonus within 14 days',50,'From the Deadline column'),('Hard date bonus within 7 days',100,''),('Client waiting on us bonus',30,'Ball in our court'),('Days since client last contacted flag',21,'Shown beside the score, not added')]:
    for ci,x in enumerate([k,v,note],1): wr.cell(row=rn,column=ci,value=x).font=F
    rn+=1
rn+=1
wr.cell(row=rn,column=1,value='CHASE CADENCE - see the Chase cadence tab: the one table for chase days, used by the scan, the priority score and automatic chasing').font=B; rn+=1
import pickle;pickle.dump(dict(folders=folders,clients=clients,book=book,jobs=jobs,allrefs=allrefs,exc=exc),open('state.pkl','wb'))
wb.move_sheet('Read me',offset=len(wb.sheetnames)-1)
wb.active=wb.sheetnames.index('Clients')
for _ws in wb: _ws.sheet_view.tabSelected=(_ws.title=='Clients')
wb.save(os.environ.get('REGISTER_OUT','Banks Client Register - (MASTER SPREADSHEET).xlsx'))
print('saved')

if os.environ.get('BUILD_GRAPH')=='1':
    import subprocess, sys as _sys
    subprocess.run([_sys.executable,'graph_from_register.py'],check=True)

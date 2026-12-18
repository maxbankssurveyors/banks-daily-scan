fees=sorted(float(j['value']) for j in jobs if j['value'] and float(j['value'])>0)
MED=fees[len(fees)//2] if fees else 1
BASE={'build':100,'respond':90,'new instruction':85,'review':70,'chase':50,'admin':30,'wait':0,'none':0}
CAD={'client':7,'RPA':21,'others':10}
if __import__('os').path.exists('chase_cadence.csv'):   # the Chase cadence tab is the one cadence table
    import csv as _cc
    _cad={(r.get('role') or '').strip():(r.get('days') or '').strip() for r in _cc.DictReader(open('chase_cadence.csv',encoding='utf-8'))}
    for _k,_src in (('client','client'),('RPA','RPA'),('others','default')):
        if _cad.get(_src,'').isdigit(): CAD[_k]=int(_cad[_src])
def jobcalc(j):
    g=grant_by_ref.get((j['ref'] or '').replace(' ',''))
    upd=_dt.date.fromisoformat(j['updated']); cre=_dt.date.fromisoformat(j['created'])
    st=j['stage'] or ''; dl=j['deadline']
    if g:
        stage=f"{g['scheme']}: {g['status']}"
        if g['status'].startswith('Submitted'): wait,act,at='RPA','Await RPA offer; chase if over cadence','wait'
        elif g['status'].startswith('Offer'): wait,act,at='client','Get client to accept offer by '+(g['deadline'] or 'deadline'),'respond'
        elif g['status'].startswith('Live'): wait,act,at=None,'Diary claim / declaration' + (f" ({g['deadline']})" if g['deadline'] else ''),'admin'
        else: wait,act,at=None,'Check grant status','admin'
        dl=dl or (g['deadline'] or None)
    else:
        stage={'Quote':'Quote sent','Live':'In progress','Waiting':'Waiting on others','To invoice':'Ready to invoice','Done':'Done in monday','Lost':'Lost'}.get(st,'Unknown – set stage')
        wait,act,at={'Quote':('client','Chase quote acceptance','wait'),'Live':(None,'Progress the work','build'),'Waiting':('others','Check what is awaited; chase if over cadence','wait'),'To invoice':(None,'Raise invoice','admin'),'Done':(None,'—','none'),'Lost':(None,'—','none')}.get(st,(None,'Set job stage in monday','admin'))
    days=(TODAY-upd).days if wait else None
    if wait and days is not None and days>CAD.get(wait,10): at='chase'; act='Chase '+wait+f' (no update since {upd})'   # a date, not a day count: the text only changes with the evidence
    score=BASE[at]
    if score:
        score*=1+0.10*min((TODAY-cre).days/30,24)
        if j['value'] and float(j['value'])>0: score*=min(1.5,max(0.75,(float(j['value'])/MED)**0.35))
        if dl:
            dd=(_dt.date.fromisoformat(dl)-TODAY).days
            if 0<=dd<=7: score+=100
            elif 0<=dd<=14: score+=50
            elif dd<0 and st not in ('Done','Lost'): score+=100
    return stage,dl,wait,days,act,round(score) if score else 0

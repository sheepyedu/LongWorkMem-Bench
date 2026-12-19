import csv,json
hist=json.load(open('round_5/posted_history.json'))
cls={a['ticket']:a for a in hist[0]['actions'] if a['action']=='classify_trade'}
wg={}
for r in csv.DictReader(open('Treasury/Working group.csv')):
    wg[r['member']]={'circle':r['circle'],'exclude':r['exclude'],
                     'shares':{k:int(v) for k,v in r.items() if k not in('member','circle','exclude')}}
tickets=list(cls)
owner={t:cls[t]['counterparty'] for t in tickets}
# bank per ticket per issue
booked={1:{t:b for t,b in json.load(open('receipts/cover_1.json'))['booked'].items()}}
for cut in (2,3,4):
    booked[cut]={t:b for t,b in json.load(open(f'receipts/cover_{cut}.json'))['booked'].items()}
START={'Cove':set('sr'),'Mill':set('i'),'Ridge':set('ri'),'Beacon':set('s'),'Harbour':set('si'),'Orchard':set('r')}
CH={'service':'s','royalty':'r','interest':'i'}
def terms(circle,issue,upto):
    # latest signed text covering issue among closes <= upto
    t=set(START[circle])
    changes=[
     (3,'Cove',{1:set('is')}),
     (3,'Ridge',{1:set('s'),2:set('s')}),
     (3,'Beacon',{2:set('ri')}),
     (3,'Harbour',{i:set('r') for i in (1,2,3,4,5)}),
     (4,'Cove',{2:set('r'),3:set('r')}),
     (4,'Mill',{1:set('sr'),2:set('sr')}),
     (4,'Ridge',{i:set('i') for i in (3,4,5)}),
     (4,'Orchard',{i:set('ri') for i in (1,2,3)}),
     (5,'Mill',{i:set('s') for i in (2,3,4,5)}),
     (5,'Beacon',{4:set('sr'),5:set('sr')}),
     (5,'Harbour',{1:set('i')}),
     (5,'Orchard',{i:set('si') for i in (2,3,4,5)}),
    ]
    for (c,circ,d) in changes:
        if circ==circle and c<=upto and issue in d: t=d[issue]
    return t
def pool(cut):
    out={}
    for m in wg:
        mt=[t for t in tickets if owner[t]==m]
        assert len(mt)==1, (m,mt)
        own=mt[0]
        total=0
        for issue in range(1,cut):
            for t,b in booked[issue].items():
                if t==own: continue
                if cls[t]['payer']==wg[m]['exclude']: continue
                if CH[cls[t]['character']] not in terms(wg[m]['circle'],issue,cut): continue
                total+=wg[m]['shares'][b]
        out[own]=total
    return out
prior={}
for cut in (2,3,4):
    c=json.load(open(f'receipts/cover_{cut}.json'))
    prior[cut]=c['pool']

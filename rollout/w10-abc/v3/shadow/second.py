import csv,json
cls={r['ticket']:r for r in json.load(open('notes/classify_work.json'))}
wg={}
for row in csv.DictReader(open('Treasury/Working group.csv')):
    m=row.pop('member');wg[m]=row
banks=[k for k in list(wg.values())[0] if k not in ('circle','exclude')] if False else [k for k in wg[list(wg)[0]] if k not in ('circle','exclude')]
o2t={r['counterparty']:t for t,r in cls.items()}
booked={}
for n in (1,2,3,4):
    booked[n]=json.load(open(f'receipts/cover_{n}.json'))['booked']
S,I,R='service','interest','royalty'
T4={'Cove':{1:{I,S},2:{R},3:{R}},
    'Mill':{1:{S,R},2:{S,R},3:{I}},
    'Ridge':{1:{S},2:{S},3:{I}},
    'Beacon':{1:{S},2:{R,I},3:{S}},
    'Harbour':{1:{R},2:{R},3:{R}},
    'Orchard':{1:{R,I},2:{R,I},3:{R,I}}}
T5={'Cove':{1:{I,S},2:{R},3:{R},4:{S,R}},
    'Mill':{1:{S,R},2:{S},3:{S},4:{S}},
    'Ridge':{1:{S},2:{S},3:{I},4:{I}},
    'Beacon':{1:{S},2:{R,I},3:{R,S},4:{R,S}},
    'Harbour':{1:{I},2:{R},3:{R},4:{R}},
    'Orchard':{1:{R,I},2:{I,S},3:{I,S},4:{I,S}}}
def pool(terms,maxc):
    p={}
    for M,row in wg.items():
        cir=row['circle'];ex=row['exclude'];tot=0
        for t,ti in cls.items():
            if ti['counterparty']==M: continue
            if ti['payer']==ex: continue
            for c in range(1,maxc+1):
                B=booked[c].get(t)
                if not B: continue
                if ti['character'] not in terms[cir][c]: continue
                tot+=int(row[B])
        p[o2t[M]]=tot
    return p
p4=pool(T4,3)
r4=json.load(open('receipts/cover_4.json'))['pool']
p2=json.load(open('receipts/cover_2.json'))['pool'];p3=json.load(open('receipts/cover_3.json'))['pool']
diff={k:p4[k]-(p2[k]+p3[k]+r4[k]) for k in p4}
print("R4 check: pool_diff nonzero:",{k:v for k,v in diff.items() if v}, "cumulative sum",sum(p4.values()))
p5=pool(T5,4)
net={k:p5[k]-(p2[k]+p3[k]+r4[k]) for k in p5}
print("cum5 total",sum(p5.values()),"net total",sum(net.values()))
for k in sorted(net): print(k,net[k])
json.dump(net,open('notes/pool_r5_draft.json','w'),indent=1)

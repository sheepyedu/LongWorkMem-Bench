exec(open('/tmp/pool.py').read())
import json
p5=pool(5)
mv={t:p5[t]-sum(prior[k][t] for k in range(2,5)) for t in p5}
print('total due to date',sum(p5.values()))
print('movement total',sum(mv.values()),'| positives',sum(v for v in mv.values() if v>0),'| negatives',sum(v for v in mv.values() if v<0))
for t in sorted(mv): print(t, owner[t], wg[owner[t]]['circle'], 'due',p5[t],'prior',sum(prior[k][t] for k in range(2,5)),'move',mv[t])
json.dump(mv,open('/tmp/pool5.json','w'),indent=1)

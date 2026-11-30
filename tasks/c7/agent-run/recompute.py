"""Independently reconstruct each score from the stored timing pairs and the frozen policy."""
from pathlib import Path
from math import log
from statistics import median
import sys,json
run=Path(sys.argv[1])
lab=Path(__file__).resolve().parents[1]
cfg=json.loads((lab/"rounds/anchor90/scale.json").read_text())
card=json.loads((lab/"judge/scorecard.json").read_text())
def payout(origin,advantage):
    b=log(cfg['equivalence_factor']);f=cfg['anchor_fraction']
    if abs(advantage)<=b:return f
    if advantage<0:
        return f*min(1,max(0,(advantage+origin)/(origin-b)))
    return f+(1-f)*min(1,(advantage-b)/(log(cfg['full_score_speedup_over_anchor'])-b))
(run/"audit").mkdir(exist_ok=True)
checked=[]
for group in ('contracts','cases'):
    for r in card[group]:
        s,n=r[:2];w=r[2] if group=='contracts' else r[3]
        receipt=json.loads((run/'grades'/f'r{s}-{n}.json').read_text());unit,=receipt[group]
        assert unit['name']==n
        if group=='contracts':
            expected=float(w*int(unit['correct']))
        elif not unit['correct']:
            expected=0.
        else:
            times=unit['pairs_ms']
            assert len(times)==cfg['paired_samples'] and all(x['correct'] for x in times)
            gain=median(log(x['anchor']/x['solution']) for x in times)
            base=median(log(x['base']/x['anchor']) for x in times)
            expected=w*payout(base,gain)
            if s in [4,5]:
                old=median(log(x['prior']/x['anchor']) for x in times)-log(cfg['incremental_floor_speedup_over_prior'])
                share=cfg['incremental_weight'];expected=(1-share)*expected+share*w*payout(old,gain)
        checked.append(dict(stage=s,unit=n,published=unit['score'],recomputed=expected,error=abs(expected-unit['score'])))
assert len(checked)==35 and max(x['error'] for x in checked)<1e-8
(run/'audit/score-recompute.json').write_text(json.dumps(checked,indent=2))
print('35 units independently recomputed')

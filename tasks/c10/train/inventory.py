"""Summarize the measured Git changes and signed multi-PR dependency graph."""
from collections import Counter,defaultdict
from functools import lru_cache
from itertools import product
import json
from pathlib import Path
from statistics import mean,median
from . import terms as T

def inventory(base,train):
    train=Path(train)
    old=[x for s in range(2,6) for x in map(json.loads,(Path(base)/f'triage/r{s}.jsonl').open())]
    new=[x for s in range(2,6) for x in json.loads((train/f'r{s}/index.json').read_text())]
    def stats(rows):
        f=[len(r['paths']) for r in rows];ch=[r['insertions']+r['deletions'] for r in rows]
        return dict(prs=len(rows),mean_paths=mean(f),median_paths=median(f),mean_changed_lines=mean(ch),median_changed_lines=median(ch))
    records={};active=Counter();rejected=Counter();casts=Counter()
    alias={T.docket(p,q):p for p,q in product(T.PORTS,T.PLANS)}
    for s in range(2,6):
        for p,q,k,l in product(T.PORTS,T.PLANS,T.LINES,T.LANES):
            v=T.resolution(s,p,q,k,l);records[s,p,q,k,l]=v
            team=T.delegates(p,q,k,l)[T.SEATS.index(v['seat'])]
            picked=v['attestation']=='signed' and v['motion'] in ('replace','reciprocal','splice')
            for owner in T.TEAMS:
                pr=T.offer_id(s,p,owner)
                (active if picked and owner==team else rejected)[pr]+=1
            casts[v['motion'] if v['attestation']=='signed' else 'advisory']+=1
    @lru_cache(None)
    def origin(s,p,q,k,l):
        if s==1:return frozenset()
        v=records[s,p,q,k,l];motion=v['motion']
        if v['attestation']!='signed' or motion=='stand':return origin(s-1,p,q,k,l)
        if motion=='reinstate':return origin(v['source_release'],p,q,k,l)
        team=T.delegates(p,q,k,l)[T.SEATS.index(v['seat'])]
        local=frozenset([T.offer_id(s,p,team)])
        if motion in ('splice','reciprocal'):
            return local|origin(s-1,p if motion=='splice' else alias[v['counterparty']],q,k,l)
        return local
    hist=Counter()
    for p,q,l in product(T.PORTS,T.PLANS,T.LANES):
        ids=set().union(*(origin(5,p,q,k,l) for k in T.LINES));hist[len(ids)]+=1
    conflicts=sum(len(json.loads((train/f'r{s}/merge-evidence.json').read_text())) for s in range(2,6))
    return dict(previous=stats(old),additional=stats(new),combined=stats(old+new),
        competing_branch_pairs=conflicts,conflicting_paths_per_pair=48,
        partially_accepted_prs=sum(active[r['id']]>0 and rejected[r['id']]>0 for r in new),
        active_clause_selections=sum(active.values()),motions=dict(casts),
        distinct_contributing_prs_per_final_customer_plan_channel=dict(sorted(hist.items())),
        dependency_count_scope="Underlying closing-term sources for the six lines, before selecting individual volume bands; runtime paths may use fewer.")
if __name__=='__main__':
    import sys
    print(json.dumps(inventory(*sys.argv[1:]),indent=2))

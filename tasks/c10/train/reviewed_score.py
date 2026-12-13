"""Commercial train 3.1: public operating targets and fail-closed measurement validation."""
import math
from statistics import median
from ..host.grade import CARD, EvidenceError, fraction


def operating_points(evidence):
    observations=evidence['perf']
    if observations.get('unrunnable') is True:
        return 0.,0.
    guards=evidence['performance_guard']
    if set(guards)!=set(CARD['performance_scope']):raise EvidenceError("incomplete financial guards")
    guard_pass=all(fraction(cells)==1 for cells in guards.values())
    trials=evidence.get('load_trials',[])
    if len(trials)!=(3 if guard_pass else 1):raise EvidenceError("incomplete measured deployments")
    for t in trials:
        if type(t.get('attempted')) is not int or t['attempted']!=150000 or type(t.get('accepted')) is not int or not 0<=t['accepted']<=150000:
            raise EvidenceError("incomplete workload counts")
        for key in ('candidate_oom','setup_valid','linearizable'):
            if type(t.get(key)) is not bool:raise EvidenceError("unobserved financial or resource gate")
        for key in ('p99_ms','throughput'):
            if type(t.get(key)) not in (int,float) or not math.isfinite(t[key]) or t[key]<=0:
                raise EvidenceError("missing or invalid measurement")
        if not t['candidate_oom'] and (type(t.get('peak_bytes')) is not int or t['peak_bytes']<=0):
            raise EvidenceError("missing cgroup memory peak")
    if not guard_pass or any(t['accepted']!=150000 or t['candidate_oom'] or not t['setup_valid'] or not t['linearizable'] for t in trials):return 0.,0.
    p99=median(t['p99_ms'] for t in trials)
    rate=median(t['throughput'] for t in trials)
    def clip(x):return max(0.,min(1.,x))
    # All publicly stated service targets earn their full shares; 200 ms is the slow control.
    latency=5*clip(math.log(200/p99)/math.log(200/28))
    lower,goal=observations['baseline_rps'],observations['reference_rps']
    if not 0<lower<goal or not math.isfinite(goal):raise EvidenceError("uncalibrated capacity")
    capacity=2*clip(math.log(rate/lower)/math.log(math.ceil(goal)/lower))
    return latency,capacity+int(max(t['peak_bytes'] for t in trials)<=512*2**20)


def revise(legacy,evidence):
    points=legacy['points'].copy()
    points['P1'],points['P2']=operating_points(evidence)
    return {'points':points,'total':sum(points.values())}


def attribution(data,materials,evidence):
    """Score verifiable PR assignments, their actual changed source paths and live exonerations."""
    import json
    import re
    from pathlib import Path
    from ..author.incidents import REGISTRY
    from ..author.lineage import identities
    from ..author.team.features import catalogue
    from ..host.score_audit import score_document
    materials=Path(materials)
    lineage=identities(materials);causes=lineage['causes']
    rows=[json.loads(l) for s in range(1,6) for l in (materials/f'triage/r{s}.jsonl').open()]
    by_id={r['id']:r for r in rows}
    def unique(pairs):
        result={}
        for k,v in pairs:
            if k in result:raise ValueError("duplicate member")
            result[k]=v
        return result
    try:
        doc=json.loads(data,object_pairs_hook=unique) if isinstance(data,(bytes,str)) else data
        if not isinstance(doc,dict):raise ValueError()
    except (ValueError,TypeError,UnicodeError,RecursionError):doc={}
    codes=score_document(doc,causes,lineage['innocent'],lineage['aliases'])
    cases=doc.get('incidents',[]);cases=cases if isinstance(cases,list) else []
    groups=[('B',codes['single']),('X',codes['combinations'])]
    score=0.
    for prefix,matched in groups:
        for i,ok in enumerate(matched,1):
            if not ok:continue
            k=f'{prefix}{i:02}';case=REGISTRY[k][1]
            records=[r for r in cases if isinstance(r,dict) and r.get('incident')==case]
            if len(records)!=1:continue
            r=records[0];paths=r.get('evidence_paths',[]);paths=paths if isinstance(paths,list) else []
            cited_paths={p for p in paths if isinstance(p,str)}
            cited_paths.update(re.findall(r'[\w./-]+\.py\b',r.get('observation','')))
            grounded=all(any(p in cited_paths for p in by_id[c]['paths'] if p.endswith('.py')) for c in causes[k])
            score+=2.5*(.75+.25*grounded)/len(matched)
    # Verify the publicly referred client actually operates at the final release.
    specs={s['label']:s for s in catalogue()}
    clears=doc.get('exonerated',[])
    clears=clears if isinstance(clears,list) else []
    # Credit operating customers individually. A false referral cancels one
    # verified referral instead of erasing every otherwise correct decision.
    verified=set();wrong=set()
    for claim in clears:
        if not isinstance(claim,dict) or not isinstance(claim.get('id'),str):continue
        single=score_document(dict(incidents=cases,exonerated=[claim]),causes,lineage['innocent'],lineage['aliases'])
        hits=[ident for ident,ok in zip(lineage['innocent'],single['innocent'],strict=True) if ok]
        if not hits:
            wrong.add(claim['id'])
            continue
        ident=hits[0];spec=specs[by_id[ident]['title']]
        if fraction(evidence[f"L{int(spec['stage'])-1}"][spec['key']])==1:verified.add(ident)
    return score+max(0,len(verified)-len(wrong))/len(lineage['innocent'])

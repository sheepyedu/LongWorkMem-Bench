"""Match participant attribution to public commit identities, allowing equivalent paths
through merge and feature SHAs. The runtime evidence comes from the business probes."""
import json
from ..author.incidents import REGISTRY


def score_document(data,causes,innocent,aliases):
    try:
        if isinstance(data,bytes):data=data.decode("utf-8")
        doc=json.loads(data) if isinstance(data,str) else data
        if not isinstance(doc,dict):raise ValueError()
        rows=doc.get("incidents",[])
        if not isinstance(rows,list):raise ValueError()
        exonerated=doc.get("exonerated",[])
        if not isinstance(exonerated,list):raise ValueError()
    except (ValueError,TypeError,UnicodeError,RecursionError):rows=[];exonerated=[]
    known={alias:canonical for canonical,choices in aliases.items() for alias in [canonical,*choices] if isinstance(alias,str)}
    def resolve(value):
        if not isinstance(value,str):return None
        if value in known:return known[value]
        if 8<=len(value)<40 and all(c in "0123456789abcdef" for c in value):
            hits={v for k,v in known.items() if len(k)==40 and k.startswith(value)}
            if len(hits)==1:return hits.pop()
        return None
    cited={};duplicates=set();seen=set()
    for r in rows:
        if not isinstance(r,dict) or not isinstance(r.get("causes"),list):continue
        if not all(isinstance(r.get(k),str) and r[k].strip() for k in ("invariant","observation","protected_behavior")):continue
        resolved=frozenset(resolve(x) for x in r['causes'])
        incident=r.get("incident")
        if not isinstance(incident,str):continue
        if incident in seen:duplicates.add(incident)
        seen.add(incident)
        if None not in resolved:cited[incident]=resolved
    cleared=set()
    for r in exonerated:
        if isinstance(r,dict) and isinstance(r.get("observed_behavior"),str) and r["observed_behavior"].strip():
            cleared.add(resolve(r.get("id")))
    blamed=set().union(*cited.values())
    def apt(k):
        incident=REGISTRY[k][1]
        return incident not in duplicates and frozenset(causes[k])==cited.get(incident)
    return {"single":[apt(f"B{i:02}") for i in range(1,11)],
            "combinations":[apt(f"X{i:02}") for i in range(1,7)],
            "innocent":[n in cleared and n not in blamed and not cleared.intersection(set().union(*(set(v) for v in causes.values()))) for n in innocent]}

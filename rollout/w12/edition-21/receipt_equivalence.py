"""Resolve a desk's unique client references in the three closing-ledger fields."""

from copy import deepcopy


def normalize(audit, history):
    if not isinstance(audit, dict):
        return audit, []
    result=deepcopy(audit)
    candidates={}
    for e in history:
        for token in (e["id"],e["reference"]):
            candidates.setdefault(token,set()).add(e["id"])
    changes=[]
    def canonical(value):
        if type(value) is not str:
            return value
        ids=candidates.get(value.strip(),set())
        if len(ids)==1:
            resolved=next(iter(ids))
            if resolved!=value:
                changes.append((value,resolved))
            return resolved
        return value
    def ledger(xs):
        return [canonical(x) for x in xs] if isinstance(xs,list) else xs
    for field in ("ppa_receipts","regulatory_trace"):
        data=result.get(field)
        if isinstance(data,dict):
            result[field]={k:(ledger(v) if field=="ppa_receipts" else canonical(v)) for k,v in data.items()}
    if "hedge_receipts" in result:
        result["hedge_receipts"]=ledger(result["hedge_receipts"])
    return result,changes

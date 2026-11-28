from .codec import encode

def merge(graph,parents):
    values={k:v for branch in parents for k,v in branch.items()}
    live={k:v for k,v in values.items() if not any(k!=j and (k.startswith("@") or graph.precedes(k,j)) for j in values)}
    seen={}
    for k,v in sorted(live.items()):seen.setdefault(encode(v),(k,v))
    return dict(seen.values())

def resolved(front):
    first=next(iter(front.values()))
    return first if all(v==first for v in front.values()) else None

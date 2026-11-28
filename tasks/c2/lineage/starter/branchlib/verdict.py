from .project import Project
from .grants import permits

def decide(store,req):
    ident=req["ticket"]+"/"+str(req["rev"]);old=store.get("decision",ident)
    if old:return old["receipt"]
    grant=store.get("grant",req["grant"]);project=Project(store);edits=[];bad=[]
    used=sum(len(r["request"]["lines"]) for r in store.scan("decision") if r["request"]["grant"]==req["grant"])
    for i,x in enumerate(req["lines"]):
        front=project.field(req["parent"],x["series"],x["rid"],x["field"])
        if not permits(grant,req,x) or x["take"] not in front:bad.append(i);continue
        edits.append(dict(series=x["series"],lo=x["rid"],hi=x["rid"],set={x["field"]:front[x["take"]]}))
    if grant and len(req["lines"])+used>grant["quota"]:bad=list(range(len(req["lines"])))
    ok=not bad
    if ok:store.put("node",req["head"],dict(id=req["head"],parents=[req["parent"]],edits=edits))
    receipt=dict(ticket=req["ticket"],rev=req["rev"],decision="accepted" if ok else "rejected",invalid=bad,head=req["head"] if ok else None)
    store.put("decision",ident,dict(request=req,receipt=receipt));return receipt

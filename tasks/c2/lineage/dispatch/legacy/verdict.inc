def duty_action(store,op):
    from .project import seating
    k=op["kind"]
    def record(name):return store.get("staff-booking",name)
    def seal(id,book,terms,fixed,banned):
        plan=seating(id,store.get("staff-book",book),store.get("staff-terms",terms)["sheet"],fixed,banned)
        if plan is not None:store.put("staff-booking",id,dict(plan=plan,book=book,terms=terms))
        return plan
    if k in ("terms","book"):
        store.put("staff-"+k,op["id"],op)
        return op["id"]
    if k=="get":
        old=record(op["id"])
        return old["plan"] if old else None
    if k=="receipt" or k=="amend":
        key=op["ticket"]+"/"+str(op["rev"])
        prior=store.get("staff-change",key)
        if k=="receipt":return prior["answer"] if prior else None
        if prior:
            if prior["request"]!=op:raise ValueError("revision reused")
            return prior["answer"]
    if k=="quote":return seal(op["id"],op["book"],op["terms"],{}, {})
    old=record(op["base"])
    plan=old["plan"]
    win=op["window"]
    fixed={"":dict(plan["advance"])}
    if k=="renew":
        fixed[win]={key:plan["after"][win][key] for key in op["accepted"]}
        return seal(op["id"],op["book"],op["terms"],fixed,{})
    picks=op["seats"]
    bad=[i for i,v in enumerate(picks) if v not in plan["after"][win] or picks.count(v)>1]
    if not bad:
        banned={win:{v:plan["after"][win][v] for v in picks}}
        for w,entries in plan["after"].items():
            fixed[w]={a:v for a,v in entries.items() if a not in picks}
        if seal(op["successor"],old["book"],old["terms"],fixed,banned) is None:bad=list(range(len(picks)))
    answer=dict(ticket=op["ticket"],rev=op["rev"],decision="rejected" if bad else "accepted",invalid=bad)
    store.put("staff-change",key,dict(request=op,answer=answer))
    return answer

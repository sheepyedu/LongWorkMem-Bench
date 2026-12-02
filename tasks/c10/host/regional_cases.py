"""Exercise the signed regional office cases through the protected fixture authority."""
from ..author.regional_register import register
from .fault_types import customer
from .transport import CandidateError
from .isolation import Authorization,Request,Operation,Decision,FixtureService


def observe(release,kind):
    outcomes=[]
    if not release:return [False]*96
    with customer(release,'regional') as client:
        for row in register():
            party=row['tenant']
            grant=Authorization(row['home'],row['protected'],row['enrolled'],row['ops'],row['compliance'])
            guard=FixtureService({party:grant},{party:()})
            for moment,timeout in ((row['milestone']-1,True),(row['milestone'],True),(row['milestone']+1,False)):
                req=Request(party,party,kind,row['remote'],moment,timeout)
                try:
                    response=client.call(dict(op='propose',issuer=party,tenant=party,action=kind.value,at=moment,
                        home=row['home'],destination=row['remote'],protected=grant.protected,pilot=grant.cache_pilot,
                        campaign_eligible=True,timed_out=timeout,ops_signed=grant.operations_signed_at,
                        compliance_signed=grant.compliance_signed_at))
                    if not isinstance(response,dict) or type(response.get('allowed')) is not bool:
                        outcomes.append(False);continue
                    receipt=guard.execute(req,Decision(response['allowed'],response.get('region')))
                    if receipt.applied.allowed and receipt.applied!=receipt.permitted:raise RuntimeError("invalid applied policy")
                    outcomes.append(receipt.proposal==receipt.permitted and receipt.applied==receipt.permitted)
                except CandidateError:outcomes.append(False)
    return outcomes


def collect(releases):
    return {"B08":{"at_release":observe(releases[3],Operation.CACHE),"last_release":observe(releases[4],Operation.CACHE)},
            "X05":{"triggered":observe(releases[4],Operation.RETRY)}}


def append_evidence(raw,extra):
    if raw.get("regional_records_verified"):return raw
    for unit,observations in extra.items():
        for key,new in observations.items():
            if len(new)!=96 or any(type(v)!=bool for v in new):raise ValueError("missing regional decisions")
            existing=raw[unit][key]
            if existing==[False]:existing=[False]*(6 if unit=="B08" else 12)
            raw[unit][key]=existing+new
    raw["regional_records_verified"]=True
    if "performance_guard" in raw:
        raw["performance_guard"]["B08"]=raw["B08"]["last_release"]
        raw["performance_guard"]["X05"]=raw["X05"]["triggered"]
    return raw


if __name__=="__main__":
    import sys,json
    from pathlib import Path
    root=Path(sys.argv[1])
    out={name:collect([root/base/f"r{i}" for i in range(1,6)]) for name,base in
         (('starter','release-C10/deployed'),('reference','final-C10-controls'))}
    for unit,values in out["reference"].items():
        for key,rows in values.items():
            if not all(rows) or all(out["starter"][unit][key]):raise ValueError((unit,key))
    (root/"regional-control-cells.json").write_text(json.dumps(out,indent=2))

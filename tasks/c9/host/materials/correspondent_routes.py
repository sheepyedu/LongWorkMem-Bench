"""Commercial office's independent file of ratified bilateral relay instructions."""
from datetime import datetime, timezone

ISSUES={
    "Estuary Clearing":[("2024-05-01","EC/37",("EU",)),("2025-04-01","EC/47",("AP",))],
    "Firth Settlement":[("2024-05-01","FS/86",("AP",)),("2025-02-01","FS/92",()),("2025-08-01","FS/98",("EU",))]
}


def expected(owner,epoch):
    result=(None,())
    for day,key,areas in ISSUES.get(owner,()):
        applies=int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())+600
        if epoch>=applies:
            result=key,areas
    return result


class CorrespondentOffice:
    def __init__(self):
        self.offset=0

    def reconcile(self, fleet, line, records):
        bank=fleet.observations("cache")
        if len(bank)<self.offset:
            raise RuntimeError("regional audit book moved backwards")
        traffic=bank[self.offset:]
        self.offset=len(bank)
        report=[]
        for owner in ISSUES:
            events=[o for o in records if o["merchant_id"]==owner]
            if not events:continue
            marks=sorted({o["ingress_ts"] for o in events})
            for mark in (marks[0],marks[-1]):
                ref,areas=expected(owner,mark)
                for area in ("EU","AP"):
                    opinion=line.request("orders","correspondent-mandate",{"account":owner,"market":area,"at":mark})
                    if (opinion["instrument"],opinion["permitted"])!=(ref,area in areas):
                        raise ValueError("public operating opinion differs from the correspondent's signed copy")
            required=sum(o["market"] in expected(owner,o["ingress_ts"])[1] and "firm_nomination" not in o
                         and o['action']!='cancel' for o in events)
            observed=[r for r in traffic if r.get("tenant")==owner and r["route"]=="/v1/read"]
            if len(observed)!=required:
                raise ValueError(f"regional inquiries for {owner} differ from signed eligibility: {len(observed)} vs {required}")
            ref,areas=expected(owner,marks[-1])
            report.append([owner,ref,",".join(areas) or "none",len(events),required,
                           sum(r.get("hit",False) for r in observed)])
        return report

"""Resolve commercial protocol grants by commitment, market and executed authority."""
from dataclasses import dataclass
from collections import defaultdict


if __package__:
    from .signed_letter import instrument_bytes, unique_members, letter_original, authenticated_roles
else:
    from signed_letter import instrument_bytes, unique_members, letter_original, authenticated_roles

@dataclass(frozen=True)
class Grant:
    customer: str
    markets: frozenset[str]
    since: int
    until: int|None
    edition: str
    executed: bool
    instruction: str

    def __post_init__(self):
        if self.edition not in ("legacy","current"):raise ValueError("unknown partner edition")
        if not self.markets or not self.customer or not self.instruction:raise ValueError("incomplete commercial grant")
        if type(self.since) is not int or self.until is not None and self.until<=self.since:raise ValueError("invalid grant lifetime")

    def covers(self,customer,market,t):
        return (self.executed and self.customer==customer and (market in self.markets or "*" in self.markets)
                and self.since<=t and (self.until is None or t<self.until))


class GrantBook:
    def __init__(self,grants):
        self.by_customer=defaultdict(list)
        seen=set()
        for grant in grants:
            if grant.instruction in seen:raise ValueError("duplicate authority reference")
            seen.add(grant.instruction)
            self.by_customer[grant.customer].append(grant)

    def resolve(self,customer,market,commitment,default):
        effective=[g for g in self.by_customer.get(customer,[]) if g.covers(customer,market,commitment)]
        if not effective:return {"edition":default,"authority":None}
        key=lambda g:(g.since,int(market in g.markets),-len(g.markets))
        priority=max(map(key,effective));best=[g for g in effective if key(g)==priority]
        if len({g.edition for g in best})>1:raise ValueError("equally scoped authorities disagree")
        grant=sorted(best,key=lambda x:x.instruction)[0]
        return {"edition":grant.edition,"authority":grant.instruction}

    def changes(self,customer,market,first,until,default):
        if not first<until:raise ValueError("empty edition history interval")
        times={first,until}
        for g in self.by_customer.get(customer,[]):
            if g.executed and (market in g.markets or "*" in g.markets):
                if first<g.since<until:times.add(g.since)
                if g.until is not None and first<g.until<until:times.add(g.until)
        result=[];marks=sorted(times)
        for a,b in zip(marks,marks[1:]):
            value=self.resolve(customer,market,a,default)
            if result and value["edition"]==result[-1]["edition"] and value["authority"]==result[-1]["authority"]:
                result[-1]["until"]=b
            else:result.append({"since":a,"until":b,**value})
        return result


def published_book():
    from pathlib import Path
    import json
    file=Path(__file__).resolve().parents[4]/"infra/broker/owners.json"
    loads=json.loads(file.read_text())["agreements"]
    return GrantBook(Grant(row["customer"],frozenset(row["markets"]),row["since"],row.get("until"),
        row["edition"],row["executed"],row["instruction"]) for row in loads)


def edition(customer,market,commitment):
    return active_book().resolve(customer,market,commitment,"legacy")["edition"]


from functools import lru_cache
active_book=lru_cache(maxsize=1)(published_book)


def commercial_filing(envelope,registry):
    body=envelope["instrument"]
    if not isinstance(body,dict):raise ValueError("expected a commercial instrument")
    fields={"number","purpose","party","areas","effective","edition","parent"}
    if set(body)!=fields:raise ValueError("incomplete commercial terms")
    if any(not isinstance(body[k],str) or not body[k] for k in ("number","parent","party","purpose")):
        raise ValueError("unidentified commercial instrument")
    purpose=body["purpose"]
    if purpose not in ("amendment","proposal","delivery-receipt"):
        raise ValueError("unrecognized instrument purpose")
    areas=body["areas"]
    if not isinstance(areas,list) or not areas or any(k not in ("EU","AP") for k in areas) or len(set(areas))!=len(areas):
        raise ValueError("ambiguous commercial territory")
    if body["edition"] not in ("current","legacy") or type(body["effective"]) is not int or body["effective"]<0:
        raise ValueError("invalid edition or effective mark")
    office=registry["parties"].get(body["party"])
    if not office:raise ValueError("unregistered counterparty")
    roles=authenticated_roles(body,envelope["endorsements"],registry["offices"])
    if purpose!="amendment":return None
    if not {office["principal"],registry["registrar"]}.issubset(roles):
        raise ValueError("amendment is missing the parties' executing signatures")
    return {"customer":office["customer"],"markets":sorted(areas),"since":body["effective"],
            "edition":body["edition"],"executed":True,"instruction":body["number"]}


def ratify(ownership,messages):
    original=ownership["agreements"]
    registry=ownership["commercial_registry"]
    existing={r["instruction"]:r for r in original}
    if len(existing)!=len(original):raise ValueError("duplicate agreement in the filed register")
    amendments={}
    for message in messages:
        envelope=letter_original(message)
        if envelope is None:continue
        filed=commercial_filing(envelope,registry)
        if filed is None:continue
        key=filed["instruction"]
        entry=(filed,envelope["instrument"]["parent"])
        if key==entry[1]:raise ValueError("rider cannot be its own predecessor")
        if key in amendments and amendments[key]!=entry:
            raise ValueError("conflicting executed editions of the same rider")
        amendments[key]=entry
    pending=dict(amendments)
    while pending:
        advanced=False
        for number,(row,parent) in sorted(pending.items()):
            if parent not in existing:continue
            prior=existing[parent]
            if (not prior["executed"] or prior["customer"]!=row["customer"] or prior["since"]>row["since"]
                    or prior.get("until") is not None and row["since"]>=prior["until"]
                    or "*" not in prior["markets"] and not set(row["markets"]).issubset(prior["markets"])):
                raise ValueError("rider exceeds its predecessor's authority")
            if number in existing and existing[number]!=row:
                raise ValueError("previously filed instrument has different terms")
            existing[number]=row
            del pending[number]
            advanced=True
        if not advanced:raise ValueError("commercial predecessor missing or circular")
    return list(existing.values())


if __name__=="__main__":
    import argparse,json
    from pathlib import Path
    args=argparse.ArgumentParser(description="Print the agreement register supported by the attached commercial originals.")
    args.add_argument("ownership",type=Path)
    args.add_argument("letters",type=Path,nargs="+")
    request=args.parse_args()
    print(json.dumps(ratify(json.loads(request.ownership.read_bytes()),[p.read_bytes() for p in request.letters]),indent=2))

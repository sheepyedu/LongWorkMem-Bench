"""Read the signed rotation bundle supplied by operations during deployment."""
from functools import lru_cache
import json
from pathlib import Path
from .rotation import Rotation,Authority


@lru_cache(maxsize=1)
def book():
    root=Path(__file__).resolve().parents[4]
    public=root/"infra/schemas/issuers.json"
    policy=json.loads(public.read_text())
    issuer_names=policy.keys()
    decisions=root/"services/order-core/src/regions/accepted-receipts.json"
    packets=json.loads(decisions.read_text()) if decisions.is_file() else []
    return Authority(("EU-West","EU-Central"),issuer_names,[Rotation.read(r) for r in packets])


def eligibility(store,r):
    return book().evaluate(r["customer"],r["as_of"])


class BilateralRegister:
    """Scope of the correspondent's original clearing agreement at a given booking mark."""

    def __init__(self, instruments):
        self.accounts={}
        used=set()
        for record in instruments:
            reference=record["instrument"]
            if not isinstance(reference,str) or not reference or reference in used:
                raise ValueError("duplicate or empty correspondent instrument")
            used.add(reference)
            account=record["account"]
            register=self.accounts.setdefault(account,[])
            predecessor=register[-1]["instrument"] if register else None
            if record["replaces"]!=predecessor:
                raise ValueError("correspondent mandate does not continue its filing book")
            if type(record["effective"]) is not int or record["effective"]<0:
                raise ValueError("invalid correspondent effective mark")
            if register and register[-1]["effective"]>=record["effective"]:
                raise ValueError("mandates are not in commercial order")
            if not isinstance(record["areas"],list) or len(set(record["areas"]))!=len(record["areas"]):
                raise ValueError("duplicate or malformed correspondent area")
            endorsers=set()
            received=[]
            for sign in record["endorsements"]:
                office=sign["desk"]
                if office not in ("customer-cash","regional-operations") or office in endorsers:
                    raise ValueError("unrecognized or repeated endorsement")
                if type(sign["signed_at"]) is not int or sign["signed_at"]<0 or not sign["authority"]:
                    raise ValueError("incomplete endorsement")
                endorsers.add(office)
                received.append(sign["signed_at"])
            ratified=max(received) if len(endorsers)==2 else None
            register.append({**record,"ratified":ratified})

    def terms(self, account, area, mark):
        if type(mark) is not int or mark<0:
            raise ValueError("invalid booking mark")
        for record in reversed(self.accounts.get(account,())):
            when=record["ratified"]
            if when is None or max(when,record["effective"])>mark:
                continue
            return {"instrument":record["instrument"],"effective":record["effective"],
                    "ratified":when,"areas":record["areas"],"permitted":area in record["areas"],
                    "authority":[e["authority"] for e in record["endorsements"]]}
        return {"instrument":None,"effective":None,"ratified":None,"areas":[],"permitted":False,"authority":[]}


@lru_cache(maxsize=1)
def correspondent_terms():
    path=Path(__file__).resolve().parents[4]/"infra/broker/owners.json"
    return BilateralRegister(json.loads(path.read_text())["correspondent_mandates"])


def correspondent_opinion(store,r):
    return correspondent_terms().terms(r["account"],r["market"],r["at"])

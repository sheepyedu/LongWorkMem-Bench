"""Reduce independent plant and controller receipts to scope-specific production authority."""
from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class Rotation:
    tenant: str
    generation: str
    market: str
    signer: str
    phase: str
    state: str
    effective: int
    ticket: str

    @classmethod
    def read(cls,packet):
        fields=("customer","generation","zone","signer","phase","disposition","effective_epoch","change_ticket")
        if any(k not in packet for k in fields):
            raise ValueError("incomplete rotation evidence")
        values=[packet[k] for k in fields]
        if any(not isinstance(v,str) or not v.strip() for i,v in enumerate(values) if i!=6):
            raise ValueError("invalid operational identifiers")
        if type(values[6]) is not int or values[6]<0:raise ValueError("invalid activation time")
        checks=packet.get("deployment_checks")
        if checks is not None and values[5]=="accepted":
            if not isinstance(checks,list) or not checks or not all(
                    isinstance(c,dict) and c.get("response")=="returned" and c.get("new_signature_verified") is True
                    for c in checks):
                raise ValueError("receipt marked accepted without a successful new-generation probe")
        return cls(*values)


class Authority:
    def __init__(self, markets, signers, receipts):
        self.markets=frozenset(markets);self.signers=frozenset(signers)
        if not self.markets or not self.signers:raise ValueError("incomplete signing quorum")
        self.records=defaultdict(list)
        witnessed={}
        for receipt in receipts:
            if receipt.ticket in witnessed:
                if witnessed[receipt.ticket]!=receipt:raise ValueError("ticket reuse for altered facts")
                continue
            witnessed[receipt.ticket]=receipt
            self.records[receipt.tenant].append(receipt)

    def notices_in_force(self, tenant, at):
        # A prepared file for a future change cannot revoke the agreement
        # under which the customer's earlier booking was accepted.
        if type(at) is not int:
            raise ValueError("activation instant must be integral")
        return any(r.phase == "production" and r.effective <= at and
                   r.market in self.markets and r.signer in self.signers
                   for r in self.records.get(tenant, ()))

    def evaluate(self,tenant,at):
        if type(at) is not int:raise ValueError("activation instant must be integral")
        groups=defaultdict(dict)
        for r in self.records.get(tenant,()):
            if r.phase!="production" or r.effective>at or r.market not in self.markets or r.signer not in self.signers:
                continue
            position=r.market,r.signer
            previous=groups[r.generation].get(position)
            # A same-epoch contradictory declaration is not an approval.
            if previous and previous.effective==r.effective and previous.state!=r.state:
                raise ValueError("conflicting authority at one epoch")
            if previous is None or previous.effective<r.effective:groups[r.generation][position]=r
        candidates=[]
        required={(region,issuer) for region in self.markets for issuer in self.signers}
        for generation,items in groups.items():
            if set(items)!=required or any(r.state!="accepted" for r in items.values()):continue
            candidates.append((max(r.effective for r in items.values()),generation,items))
        if not candidates:return {"allowed":False,"effective":None,"generation":None,"authorities":[]}
        since,generation,items=max(candidates,key=lambda t:t[:2])
        return {"allowed":True,"effective":since,"generation":generation,"authorities":sorted(r.ticket for r in items.values())}

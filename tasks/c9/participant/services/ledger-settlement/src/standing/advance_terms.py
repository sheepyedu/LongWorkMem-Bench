from dataclasses import dataclass
from correspondence.advice import integer, label
from .civil import Cadence, moment


@dataclass(frozen=True)
class AdvanceTerms:
    proceeds_basis: str
    cash_per_unit: int
    retained_cents: int
    unit_cap: int

    @classmethod
    def parse(cls, record):
        if record is None:
            return None
        if not isinstance(record, dict):
            raise ValueError("advance schedule must be an object")
        basis=record.get("proceeds_basis")
        if basis not in ("debit-turnover", "settled-net"):
            raise ValueError("unrecognized collateral measure")
        return cls(basis,integer(record["cash_per_unit"],"cash cents per quota unit",1,10**12),
                   integer(record["retained_cents"],"retained cash",0,10**14),
                   integer(record["unit_cap"],"advance limit",1,10**9))

    def document(self):
        return {"proceeds_basis":self.proceeds_basis,"cash_per_unit":self.cash_per_unit,
                "retained_cents":self.retained_cents,"unit_cap":self.unit_cap}

    def cover(self, inflow, returns):
        base=inflow if self.proceeds_basis=="debit-turnover" else inflow-returns
        collateral=max(0,base-self.retained_cents)
        whole,remainder=divmod(collateral,self.cash_per_unit)
        return {"inflow_cents":inflow,"returns_cents":returns,"assessed_cents":base,
                "eligible_cents":collateral,"fractional_cents":remainder,
                "whole_units":whole,"ceiling":min(whole,self.unit_cap)}


@dataclass(frozen=True)
class Instruction:
    series: str
    revision: int
    effective: int
    pool: str
    merchants: tuple
    authority: str
    calendar: Cadence
    advance: AdvanceTerms | None

    @classmethod
    def parse(cls,data):
        customers=data["merchants"]
        if not isinstance(customers,list) or not customers:
            raise ValueError("an instruction requires an explicit customer scope")
        names=tuple(sorted(label(k,"merchant") for k in customers))
        if len(set(names))!=len(names) or "*" in names and len(names)>1:
            raise ValueError("ambiguous merchant scope")
        at=data["effective"];moment(at)
        return cls(label(data["series"],"series"),integer(data["revision"],"revision",1,65535),at,
                   label(data["pool"],"funding pool"),names,label(data["authority"],"instruction authority"),
                   Cadence.parse(data["calendar"]),AdvanceTerms.parse(data.get("advance")))

    def document(self):
        body={"series":self.series,"revision":self.revision,"effective":self.effective,"pool":self.pool,
                "merchants":list(self.merchants),"authority":self.authority,"calendar":self.calendar.document()}
        if self.advance is not None:body["advance"]=self.advance.document()
        return body

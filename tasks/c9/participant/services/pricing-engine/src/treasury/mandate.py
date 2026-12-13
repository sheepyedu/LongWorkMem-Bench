"""Interpret a signed merchant tariff rider without losing its original effective window."""
from dataclasses import dataclass
from .calendar import Interval
from .rational import Ratio
from .brackets import Bracket, Schedule


@dataclass(frozen=True)
class FeeTerm:
    line: str
    window: Interval
    markets: frozenset
    currencies: frozenset
    priority: int
    schedule: Schedule
    rounding_tick: int
    override_permitted: bool

    @classmethod
    def read(cls,record):
        revision=record["line"]
        if not isinstance(revision,str) or not revision:raise ValueError("term lineage missing")
        markets=frozenset(record["markets"]);currencies=frozenset(record["currencies"])
        if not markets or not currencies:raise ValueError("rider has empty scope")
        if type(record["override_permitted"]) is not bool:raise ValueError("election permission must be explicit")
        tick=record["tick"]
        if type(tick) is not int or tick<1:raise ValueError("invalid fee quantum")
        schedule=Schedule([Bracket(**b) for b in record["tiers"]],record.get("minimum",0),record.get("maximum"))
        return cls(revision,Interval(record["first"],record.get("until")),markets,currencies,record.get("priority",0),
                   schedule,tick,record["override_permitted"])

    def applies(self,market,currency,at):
        return (self.window.contains(at) and (market in self.markets or "*" in self.markets)
                and (currency in self.currencies or "*" in self.currencies))

    def specificity(self,market,currency):
        return self.priority,int(market in self.markets)+int(currency in self.currencies),self.window.first

    def fee(self,principal,volume,election):
        if election is not None and self.override_permitted:
            if type(election) is not int or not 0<=election<=10000:raise ValueError("invalid commission election")
            if election==0:return {"fee":0,"line":self.line,"election":True}
            before=self.schedule.cap((Ratio(principal*election,10000)).round())
        else:
            before=self.schedule.volume_charge(principal,volume)["fee"]
        amount=Ratio(before,self.rounding_tick).round()*self.rounding_tick
        return {"fee":min(max(0,amount),principal),"line":self.line,"election":election is not None and self.override_permitted}

"""Read two *issued* breakdowns. Later arrivals in the live inbox do not alter either baseline."""
from collections import defaultdict
from dataclasses import dataclass
import json
from closebook.measures import Measures
from platform_runtime.httpd import Conflict


@dataclass(frozen=True,order=True)
class Cell:
    market:str
    basis:str

    def wire(self):
        return {"market":self.market,"basis":self.basis or None}


@dataclass
class IssuedPeriod:
    receipt:dict
    groups:dict

    @classmethod
    def load(cls,db,statement,grain):
        row=db.execute("SELECT receipt FROM attributed_close WHERE statement=?",(statement,)).fetchone()
        if row is None:
            raise ValueError("no issued market breakdown for "+statement)
        receipt=json.loads(row[0])
        counts=0
        total=Measures()
        groups=defaultdict(Measures)
        buckets=db.execute("SELECT ordinal,body FROM attributed_bucket WHERE statement=? ORDER BY ordinal",(statement,))
        for sequence,raw in buckets:
            counts+=1
            if sequence!=counts:
                raise Conflict("issued breakdown is missing a filed page entry")
            item=json.loads(raw)
            cell=Cell(item["market"],item["basis"] if grain=="market-and-basis" else "")
            amount=Measures(item["gross"],item["fees"],item["count"])
            if amount.proceeds!=item["net"] or amount.count<=0:
                raise Conflict("invalid archived movement population")
            if not receipt["period"][0]<=item["day"]<receipt["period"][1]:
                raise Conflict("archived bucket is outside the signed statement interval")
            groups[cell]+=amount
            total+=amount
        if counts!=receipt["buckets"] or total.as_dict()!=receipt["totals"]:
            raise Conflict("filed pages disagree with signed closing totals")
        return cls(receipt,dict(groups))

    def can_compare(self,other):
        for key in ["account","markets"]:
            if self.receipt[key]!=other.receipt[key]:
                raise ValueError("market population and legal owner must match")
        if self.receipt["period"][1]>other.receipt["period"][0]:
            raise ValueError("comparison periods overlap or are reversed")

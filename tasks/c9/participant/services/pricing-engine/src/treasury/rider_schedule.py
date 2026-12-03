from collections import defaultdict
from functools import lru_cache
from pathlib import Path
import json
from .mandate import FeeTerm


class Portfolio:
    def __init__(self,packets):
        self.customers=defaultdict(list)
        identities=set()
        for packet in packets:
            if not packet.get("executed"):continue
            term=FeeTerm.read(packet)
            identity=(packet["merchant"],term.line)
            if identity in identities:raise ValueError("a commercial line has multiple executed definitions")
            identities.add(identity)
            self.customers[packet["merchant"]].append(term)

    def choice(self,merchant,market,currency,at):
        eligible=[r for r in self.customers.get(merchant,()) if r.applies(market,currency,at)]
        if not eligible:return None
        order=lambda r:r.specificity(market,currency)
        priority=max(map(order,eligible))
        final=[r for r in eligible if order(r)==priority]
        if len(final)!=1:raise ValueError("conflicting executed commercial scope")
        return final[0]

    def timeline(self,merchant,market,currency,beg,end):
        if beg>=end:raise ValueError("empty tariff history interval")
        cuts={beg,end}
        for term in self.customers.get(merchant,()):
            for b in (term.window.first,term.window.until):
                if b is not None and beg<b<end:cuts.add(b)
        marks=sorted(cuts)
        result=[]
        for left,right in zip(marks,marks[1:]):
            term=self.choice(merchant,market,currency,left)
            line=term.line if term else None
            if result and result[-1]["line"]==line:result[-1]["until"]=right
            else:result.append({"from":left,"until":right,"line":line})
        return result


@lru_cache(maxsize=1)
def active():
    config=Path(__file__).resolve().parents[4]/"infra/broker/owners.json"
    return Portfolio(json.loads(config.read_text()).get("pricing_riders",[]))

"""Choose the treasury fixing from independent dealer interests at the adopted cut."""
from dataclasses import dataclass,asdict
from fractions import Fraction

from platform_runtime.httpd import Conflict
from publication.terms import integral,stamp
from .feed import ccy,pair,Price,as_of


@dataclass(frozen=True)
class Cut:
    base:str
    counter:str
    observed_by:int
    known_by:int
    age_seconds:int
    max_spread_bps:int
    dealer_cap:int
    quorum:int
    price_scale:int

    @classmethod
    def read(cls,data):
        result=cls(ccy(data["base"]),ccy(data["counter"]),stamp(data["observed_by"]),stamp(data["known_by"]),
                   integral(data["age_seconds"],"quote lifetime",0,86400),
                   integral(data["max_spread_bps"],"spread budget",0,10000),
                   integral(data["dealer_cap"],"maximum single-dealer interest",1,10**10),
                   integral(data["quorum"],"dealer quorum",2,128),
                   integral(data["price_scale"],"publication scale",1,10**12))
        pair(result.base,result.counter)
        if result.known_by<result.observed_by:
            raise ValueError("the knowledge cutoff precedes the valuation instant")
        return result

    def wire(self):
        return asdict(self)

    def classify(self,row):
        if row["condition"]=="withdrawn":return {"status":"withdrawn"}
        if self.observed_by-row["observed_at"]>self.age_seconds:return {"status":"stale"}
        price=Price.read(row)
        bid,ask=price.expressed_in(self.base)
        midpoint=(bid+ask)/2
        width=10000*(ask-bid)/midpoint
        side={"midpoint":[midpoint.numerator,midpoint.denominator],"spread_bps":[width.numerator,width.denominator]}
        if width>self.max_spread_bps:
            return {"status":"wide",**side}
        return {"status":"included","weight":min(self.dealer_cap,price.size),**side}


def weighted_midpoint(points):
    if not points:raise ValueError("empty fixing auction")
    ordered=sorted(points)
    threshold=sum(weight for _,weight in ordered)
    consumed=0
    for index,(price,weight) in enumerate(ordered):
        consumed+=weight
        if 2*consumed==threshold:
            return (price+ordered[index+1][0])/2
        if 2*consumed>threshold:
            return price
    raise ArithmeticError("failed to locate weighted price")


def calculate(db,cut,last_filing):
    participants=[]
    points=[]
    for ordinal,digest,row in as_of(db,pair(cut.base,cut.counter),cut.observed_by,cut.known_by,last_filing):
        vote=cut.classify(row)
        participants.append({"filing":ordinal,"digest":digest,"dealer":row["dealer"],"sequence":row["sequence"],**vote})
        if vote["status"]=="included":
            points.append((Fraction(*vote["midpoint"]),vote["weight"]))
    if len(points)<cut.quorum:
        raise Conflict("insufficient independent tradable interests at the fixing")
    mark=weighted_midpoint(points)
    published=round(mark*cut.price_scale)
    if published<1:raise ValueError("applied fixing grid cannot express a positive exchange rate")
    return {"numerator":published,"denominator":cut.price_scale,
            "unrounded":[mark.numerator,mark.denominator],"eligible_dealers":len(points)},participants

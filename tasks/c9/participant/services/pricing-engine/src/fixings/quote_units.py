from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import re
from publication.terms import integral, pack, stamp, text


def ccy(value):
    if not isinstance(value,str) or not re.fullmatch("[A-Z]{3}",value):
        raise ValueError("currency must be a three-letter register code")
    return value


def pair(base,counter):
    if base==counter:
        raise ValueError("a market tape requires two distinct currencies")
    return "/".join(sorted((base,counter)))


def fingerprint(value):
    return sha256(pack(value).encode()).hexdigest()


@dataclass(frozen=True)
class Price:
    base:str
    counter:str
    bid:Fraction
    ask:Fraction
    size:int

    def expressed_in(self,base):
        if self.base==base:
            return self.bid,self.ask
        if self.counter==base:
            return 1/self.ask,1/self.bid
        raise ValueError("the quote does not contain the proposed base currency")

    @classmethod
    def read(cls,record):
        base=ccy(record["base"])
        counter=ccy(record["counter"])
        pair(base,counter)
        precision=integral(record["scale"],"dealer scale",1,10**12)
        bid=integral(record["bid"],"firm bid",1,10**14)
        ask=integral(record["ask"],"firm offer",bid,10**14)
        size=integral(record["size"],"firm clip",1,10**10)
        return cls(base,counter,Fraction(bid,precision),Fraction(ask,precision),size)


@dataclass(frozen=True)
class Print:
    dealer:str
    sequence:int
    instrument:str
    observed:int
    received:int
    record:dict

    @classmethod
    def parse(cls,data):
        dealer=text(data["dealer"],"dealer")
        sequence=integral(data["sequence"],"wire sequence",1,2**62)
        observed=stamp(data["observed_at"])
        received=stamp(data["received_at"])
        if observed>received:
            raise ValueError("a quote cannot arrive before its dealer timestamp")
        base=ccy(data["base"])
        counter=ccy(data["counter"])
        instrument=pair(base,counter)
        fields={"dealer":dealer,"sequence":sequence,"observed_at":observed,
                "base":base,"counter":counter,"condition":data["condition"]}
        if data["condition"]=="firm":
            Price.read(data)
            fields.update({k:data[k] for k in ("scale","bid","ask","size")})
        elif data["condition"]!="withdrawn":
            raise ValueError("unknown dealer bulletin condition")
        elif any(key in data for key in ("bid","ask","size","scale")):
            raise ValueError("withdrawals do not carry tradable prices")
        return cls(dealer,sequence,instrument,observed,received,fields)

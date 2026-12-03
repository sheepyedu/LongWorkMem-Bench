from dataclasses import dataclass
import json
import re


def text(value, field):
    if not isinstance(value,str) or not value.strip() or len(value)>160:
        raise ValueError("invalid " + field)
    return value


def integral(value, field, low, high):
    if type(value) is not int or not low<=value<=high:
        raise ValueError(field+" is outside its accepted range")
    return value


def stamp(value):
    return integral(value,"business epoch",0,2**62)


def pack(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False)


@dataclass(frozen=True)
class Term:
    band: str
    currency: str
    basis_points: int
    numerator: int
    denominator: int

    @classmethod
    def from_request(cls,row):
        band = text(row["band"],"customer band")
        ccy = text(row["currency"],"currency")
        if not re.fullmatch("[A-Z]{3}",ccy):
            raise ValueError("currency must use a three-letter register code")
        fee = integral(row["basis_points"],"commission",0,10000)
        top = integral(row["numerator"],"quoted numerator",1,10**12)
        bottom = integral(row["denominator"],"quoted denominator",1,10**12)
        return cls(band,ccy,fee,top,bottom)

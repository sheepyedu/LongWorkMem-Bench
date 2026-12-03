"""Posting denominations for the internal four-place ledger and external partner files."""
from dataclasses import dataclass
from decimal import Decimal,InvalidOperation


@dataclass(frozen=True)
class Denomination:
    symbol: str
    external_places: int
    journal_places: int

    def __post_init__(self):
        if len(self.symbol)!=3 or not self.symbol.isascii() or not self.symbol.isupper():
            raise ValueError("unrecognized currency symbol")
        if type(self.external_places) is not int or type(self.journal_places) is not int:
            raise ValueError("precision requires integral decimal places")
        if not 0<=self.external_places<=self.journal_places<=9:
            raise ValueError("incompatible cash and journal denominations")

    @property
    def quantum(self):
        return 10**(self.journal_places-self.external_places)

    def amount(self, raw, *, cash=False):
        if not isinstance(raw,str):raise ValueError("money must be supplied as decimal text")
        try:amount=Decimal(raw)
        except InvalidOperation as e:raise ValueError("invalid money amount") from e
        if not amount.is_finite():raise ValueError("money must be finite")
        places=self.external_places if cash else self.journal_places
        sign,digits,exponent=amount.as_tuple()
        if amount.is_zero():return 0
        offset=exponent+places
        if offset<0:
            # Extra written places may contain zeros, but a nonzero fraction
            # below the book's smallest unit cannot be removed from a receipt.
            if -offset>=len(digits) or any(digits[offset:]):
                raise ValueError("precision below accepted posting unit")
            digits=digits[:offset]
            offset=0
        if len(digits)+offset>19:raise ValueError("amount outside journal range")
        magnitude=0
        for digit in digits:magnitude=magnitude*10+digit
        magnitude*=10**offset
        val=-magnitude if sign else magnitude
        if not -2**63<=val<2**63:raise ValueError("amount outside journal range")
        return val

    def print(self, units, *, cash=False):
        if type(units) is not int:raise ValueError("integral posting required")
        places=self.external_places if cash else self.journal_places
        if not places:return str(units)
        digits=str(abs(units)).rjust(places+1,"0")
        return ("-" if units<0 else "")+digits[:-places]+"."+digits[-places:]


REGISTER={
    "EUR":Denomination("EUR",2,4),
    "USD":Denomination("USD",2,4),
    "GBP":Denomination("GBP",2,4),
    "JPY":Denomination("JPY",0,4),
    "KWD":Denomination("KWD",3,4)
}

"""Apportion a binding quotation without rounding each delivery at the prevailing tariff."""
from dataclasses import dataclass
from treasury.rational import Ratio


@dataclass(frozen=True)
class Position:
    units: int
    gross: int
    fee: int

    def __sub__(self, earlier):
        return Position(self.units - earlier.units, self.gross - earlier.gross, self.fee - earlier.fee)

    def amounts(self):
        return {"gross_atoms": self.gross, "fee_atoms": self.fee, "net_atoms": self.gross-self.fee}


@dataclass(frozen=True)
class Entitlement:
    face: int
    principal: int
    charge: int

    def __post_init__(self):
        if self.face <= 0 or not 0 <= self.charge <= self.principal:
            raise ValueError("inconsistent aggregate forward consideration")

    def position(self, units):
        if type(units) is not int or not 0 <= units <= self.face:
            raise ValueError("delivery exceeds the agreed quantity")
        gross = Ratio(self.principal * units, self.face).round()
        fee = Ratio(self.charge * gross, self.principal).round() if self.principal else 0
        return Position(units, gross, fee)

    def slice(self, before, width):
        if type(width) is not int or width < 1:
            raise ValueError("delivery requires positive units")
        return self.position(before + width) - self.position(before)

    @classmethod
    def from_offer(cls, document):
        return cls(document["terms"]["units"], document["basis"]["gross_atoms"], document["basis"]["fee_atoms"])

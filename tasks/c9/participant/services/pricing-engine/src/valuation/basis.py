"""Valuation conventions for indicative margin, firm offers and the cash journal."""
from dataclasses import dataclass
from enum import Enum


from .convention import integer, Cut, Election, Basis


# Margin estimates circulate before a dealer has signed a price. A blank or
# nil indication on that form means that the scheduled commission still applies.
MARGIN = Basis(Cut.RUN, Election.INDICATION)
# A firm offer fixes the table and merchant election at execution.
TICKET = Basis(Cut.FIXING, Election.INSTRUCTION)
# The sales desk registers a converted consideration for the cash journal.
CASH = Basis(Cut.RUN, Election.INDICATION)


@dataclass(frozen=True)
class Principal:
    units: int
    denomination: str
    band: str

    @classmethod
    def read(cls, data):
        amount = integer(data["base_units"], "base unit count")
        if amount < 0:
            raise ValueError("gross consideration cannot be negative")
        return cls(amount, data["unit_code"], data["rate_band"])

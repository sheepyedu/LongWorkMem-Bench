from dataclasses import dataclass
from .cost_components import Amounts, nearest


@dataclass(frozen=True)
class CashLeg:
    """An identified posting supplied to the dealing office with an issued schedule."""
    reference: str
    merchant: str
    booking: str
    market: str
    band: str
    currency: str
    date: int
    face: int
    amount: Amounts
    sheet: str
    election: int | None

    @classmethod
    def read(cls, fields):
        from publication.price_sheets import digest_field, scope
        from publication.terms import integral, stamp, text
        band, currency = scope(fields)
        gross = integral(fields["gross_atoms"], "attached principal", 0, 2**63-1)
        fee = integral(fields["fee_atoms"], "attached commission", 0, gross)
        election = fields.get("commission_bps")
        if election is not None:
            election = integral(election, "charge election", 0, 10000)
        return cls(text(fields["reference"], "movement key"), text(fields["merchant"], "customer"),
                   text(fields["booking"], "booking"), text(fields["market"], "market"), band, currency,
                   stamp(fields["committed_at"]), integral(fields["face"], "attachment face", 1, 10**14),
                   Amounts(gross, fee), digest_field(fields["sheet"]), election)

    def clause(self, db, cover):
        from publication.price_sheets import certified_book
        terms = certified_book(db, cover, (self.band,self.currency)).at(self.date)
        if terms is None:
            raise ValueError("no clause on the attached sheet at the booking mark")
        return terms

    def identifies_same_purchase(self, other):
        return (self.merchant, self.booking, self.market, self.currency) == (
            other.merchant, other.booking, other.market, other.currency)


def proportion(amount, previously_drawn, face, total_face):
    """Draw a difference of rounded cumulative shares, preserving the original whole."""
    def part(value):
        later = nearest(value*(previously_drawn+face), total_face)
        earlier = nearest(value*previously_drawn, total_face)
        return later-earlier
    return Amounts(part(amount.gross), part(amount.fee))

from dataclasses import dataclass


def nearest(numerator, denominator):
    if type(denominator) is not int or denominator <= 0:
        raise ValueError("invalid monetary denominator")
    quotient, rem = divmod(numerator, denominator)
    twice = rem * 2
    return quotient + (twice > denominator or (twice == denominator and quotient % 2 == 1))


@dataclass(frozen=True)
class Amounts:
    gross: int
    fee: int

    @classmethod
    def calculate(cls, principal, exchange, rate):
        gross = nearest(principal.units * 100 * exchange["fx_num"], exchange["fx_den"])
        return cls(gross, nearest(gross * rate, 10000))

    def __sub__(self, other):
        return Amounts(self.gross - other.gross, self.fee - other.fee)

    def __add__(self, other):
        return Amounts(self.gross + other.gross, self.fee + other.fee)

    def wire(self):
        return {"gross_atoms": self.gross, "fee_atoms": self.fee, "net_atoms": self.gross - self.fee}


def decompose(principal, old_table, new_table, before_bps, after_bps):
    # The two ways to reprioritize commission and currency may disagree by
    # an accounting atom. Preserve both paths, then report their exact mean.
    opening = Amounts.calculate(principal, old_table, before_bps)
    closing = Amounts.calculate(principal, new_table, after_bps)
    fx_first = Amounts.calculate(principal, new_table, before_bps)
    fee_first = Amounts.calculate(principal, old_table, after_bps)
    fx = (fx_first - opening) + (closing - fee_first)
    fee = (fee_first - opening) + (closing - fx_first)
    difference = closing - opening
    if fx + fee != difference + difference:
        raise ArithmeticError("rate effects cannot reproduce the two issued amounts")
    return {"before": opening.wire(), "after": closing.wire(), "change": difference.wire(),
            "fx_first": fx_first.wire(), "fee_first": fee_first.wire(),
            "contributions": {"denominator": 2, "currency": fx.wire(), "commission": fee.wire()}}

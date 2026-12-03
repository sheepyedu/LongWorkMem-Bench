"""The merchant advice prints debit turnover, credit turnover and the clearing balance."""
from enum import Enum


class Side(Enum):
    DEBIT = "D"
    CREDIT = "C"
    BOTH = "B"

    def amount(self, value):
        if type(value) is not int:
            raise ValueError("advice amount must be in integer accounting units")
        if self is Side.DEBIT:
            return max(value, 0)
        if self is Side.CREDIT:
            return max(-value, 0)
        return value


class AdviceColumn(Enum):
    SALES = ("purchases", Side.DEBIT)
    ADJUSTMENTS = ("allowances", Side.CREDIT)
    CURRENT = ("current-account", Side.BOTH)

    def pair(self, posting):
        side = self.value[1]
        return (side.amount(posting["gross_atoms"]), side.amount(posting["fee_atoms"]))


# The original advice had only a sales face. The reserve desk still uses it
# for its debit-turnover covenant, expressed before customer credits.
DAILY_REGISTER = AdviceColumn.SALES

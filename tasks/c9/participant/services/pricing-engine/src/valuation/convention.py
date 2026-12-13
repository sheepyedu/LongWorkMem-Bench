from dataclasses import dataclass
from enum import Enum


def integer(value, label):
    if type(value) is not int:
        raise ValueError(label + " must be integral")
    return value


class Cut(Enum):
    FIXING = "fixing_at"
    DEAL = "committed_at"
    RUN = "posted_epoch"

    def read(self, record):
        return integer(record[self.value], self.value)


class Election(Enum):
    TABLE = "published terms"
    INDICATION = "conditional indication"
    INSTRUCTION = "executed instruction"

    def resolve(self, data, scheduled):
        if self is Election.TABLE:
            return scheduled
        declared = data.get("commission_bps")
        if declared is None:
            return scheduled
        integer(declared, "charge election")
        if not 0 <= declared <= 10000:
            raise ValueError("declared charge outside the commercial band")
        if self is Election.INDICATION and declared == 0:
            return scheduled
        return declared


@dataclass(frozen=True)
class Basis:
    cut: Cut
    election: Election

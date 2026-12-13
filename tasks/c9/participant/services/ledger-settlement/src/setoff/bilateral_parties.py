from dataclasses import asdict, dataclass
from correspondence.advice import integer, label


@dataclass(frozen=True, order=True)
class Party:
    merchant: str
    market: str
    edition: str

    @classmethod
    def read(cls, row):
        party = cls(label(row["merchant"], "merchant"), label(row["market"], "origin market"),
                    label(row["edition"], "cash protocol"))
        if party.edition not in ("legacy", "current"):
            raise ValueError("unknown commercial cash protocol")
        return party


@dataclass(frozen=True, order=True)
class Route:
    borrower: Party
    creditor: Party
    limit: int
    priority: int
    instruction: str

    @classmethod
    def read(cls, row):
        route = cls(Party.read(row["borrower"]), Party.read(row["creditor"]),
                    integer(row["limit_minor"], "signed setoff limit", 1, 10**14),
                    integer(row["priority"], "commercial priority", 0, 10000),
                    label(row["instruction"], "bilateral instruction"))
        if route.borrower == route.creditor:
            raise ValueError("an owner's own cash book requires no bilateral instruction")
        return route

    def wire(self):
        return {"borrower": asdict(self.borrower), "creditor": asdict(self.creditor),
                "limit_minor": self.limit, "priority": self.priority, "instruction": self.instruction}

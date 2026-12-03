from dataclasses import dataclass
from attribution.scope import name
from closebook.boundaries import Period


@dataclass(frozen=True)
class AccountPeriod:
    account: str
    period: Period

    @classmethod
    def read(cls, data):
        scope = cls(name(data["account"]), Period.from_request(data))
        if scope.period.first < 0 or scope.period.until > 2**31:
            raise ValueError("commercial-day range outside supported calendar")
        if data.get("markets"):
            raise ValueError("merchant reserve limits cover all markets on the merchant account")
        return scope

    def identity(self):
        return [self.account, self.period.first, self.period.until]

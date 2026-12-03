from dataclasses import dataclass
from hashlib import sha256
import json
from attribution.scope import name


def integer(value, label, lower, upper):
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError(f"{label} must be between {lower} and {upper}")
    return value


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def digest(value):
    return sha256(encode(value).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Policy:
    account: str
    mandate: str
    authority: str
    effective_day: int
    basis_points: int
    retention_days: int
    ceiling_atoms: int | None

    @classmethod
    def read(cls, request):
        ceiling = request.get("ceiling_atoms")
        if ceiling is not None:
            ceiling = integer(ceiling, "ceiling", 0, 2**63-1)
        return cls(
            name(request["account"]), name(request["mandate"]), name(request["authority"]),
            integer(request["effective_day"], "first day", 0, 2**31-1),
            integer(request["basis_points"], "retention basis", 0, 10000),
            integer(request["retention_days"], "holding period", 1, 366),
            ceiling
        )

    def retain(self, cash_atoms, held):
        if cash_atoms < 0 or held < 0:
            raise ValueError("retention requires a positive merchant balance")
        amount = (cash_atoms * self.basis_points + 5000) // 10000
        if self.ceiling_atoms is not None:
            amount = min(amount, max(0, self.ceiling_atoms - held))
        return amount

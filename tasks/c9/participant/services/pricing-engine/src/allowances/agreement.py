"""Terms printed on a supplier's volume allowance. Money and turnover use cash cents."""
from dataclasses import dataclass
from hashlib import sha256
import json

from publication.original_circular import integral, text


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def seal(value):
    return sha256(encode(value).encode()).hexdigest()


@dataclass(frozen=True)
class Tranche:
    starts: int
    basis_points: int

    @classmethod
    def read(cls, row):
        return cls(integral(row["starts"], "turnover boundary", 0, 10**15),
                   integral(row["basis_points"], "allowance rate", 0, 10000))

    def export(self):
        return {"starts": self.starts, "basis_points": self.basis_points}


@dataclass(frozen=True)
class Agreement:
    programme: str
    edition: int
    denomination: str
    authority: str
    since: int
    credit_method: str
    tranches: tuple
    previous: str | None

    @classmethod
    def read(cls, data):
        tranches = data["tranches"]
        if not isinstance(tranches, list) or not 1 <= len(tranches) <= 48:
            raise ValueError("specify one to 48 allowance tranches")
        bands = tuple(Tranche.read(v) for v in tranches)
        starts = [r.starts for r in bands]
        if starts[0] or starts != sorted(set(starts)):
            raise ValueError("the allowance ladder must increase from zero")
        ccy = data["denomination"]
        if ccy not in ("EUR", "USD"):
            raise ValueError("unsupported allowance denomination")
        method = data["credit_method"]
        if method not in ("proportional", "last-tranche-first"):
            raise ValueError("unknown partial credit election")
        prior = data.get("previous")
        if prior is not None and (not isinstance(prior,str) or len(prior)!=64
                                  or any(c not in "0123456789abcdef" for c in prior)):
            raise ValueError("the prior edition must identify its signed terms")
        return cls(text(data["programme"], "allowance programme"),
                   integral(data["edition"], "edition", 1, 10**9), ccy,
                   text(data["authority"], "signed allowance authority"),
                   integral(data["since"], "commencement", 0, 2**62), method, bands, prior)

    def export(self):
        return {"programme": self.programme, "edition": self.edition,
                "denomination": self.denomination, "authority": self.authority,
                "since": self.since, "credit_method": self.credit_method,
                "tranches": [r.export() for r in self.tranches], "previous": self.previous}

    def earned_segments(self, opening, increase):
        end = opening + increase
        result = []
        for i, tranche in enumerate(self.tranches):
            following = self.tranches[i+1].starts if i+1<len(self.tranches) else end
            a, b = max(opening, tranche.starts), min(end, following)
            if a<b:
                result.append({"start":a,"end":b,"basis_points":tranche.basis_points,
                               "numerator":(b-a)*tranche.basis_points})
        if sum(r["end"]-r["start"] for r in result)!=increase:
            raise ValueError("allowance ladder does not cover the purchase")
        return result

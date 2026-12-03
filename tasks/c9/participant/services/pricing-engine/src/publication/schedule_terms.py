from bisect import bisect_right
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class Clause:
    effective: int
    basis_points: int
    numerator: int
    denominator: int
    authority: str

    def document(self):
        return {"effective":self.effective,"basis_points":self.basis_points,"numerator":self.numerator,
                "denominator":self.denominator,"authority":self.authority}

    def value(self,units,election):
        # This opinion covers the public schedule. A signed dealer forward or a
        # separately executed customer rider is a different authority.
        gross=round(Fraction(units*100*self.numerator,self.denominator))
        charge=self.basis_points if election is None else election
        fees=round(Fraction(gross*charge,10000))
        return {"gross":gross,"commission":fees,"proceeds":gross-fees}


class Schedule:
    def __init__(self,rows):
        self.clauses=[Clause(*row) for row in rows]
        self.marks=[r.effective for r in self.clauses]
        if self.marks!=sorted(set(self.marks)):
            raise ValueError("ambiguous commercial cut in a signed register")

    def at(self,when):
        i=bisect_right(self.marks,when)-1
        return self.clauses[i] if i>=0 else None

    def following(self,when):
        idx=bisect_right(self.marks,when)
        return self.marks[idx] if idx<len(self.marks) else None

    def inside(self,first,until):
        return self.marks[bisect_right(self.marks,first):bisect_right(self.marks,until-1)]


def schedule(db,pair,cut):
    rows=db.execute("""SELECT effective,basis_points,numerator,denominator,authority FROM sheet_term
        WHERE band=? AND currency=? AND serial<=? ORDER BY effective""",(*pair,cut))
    return Schedule(rows)

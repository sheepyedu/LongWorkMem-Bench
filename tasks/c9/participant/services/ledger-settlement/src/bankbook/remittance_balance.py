from dataclasses import dataclass


@dataclass(frozen=True)
class Balance:
    reference: str
    face: int
    paid: int

    @property
    def open(self):
        return self.face-self.paid

    def accepts(self, amount):
        return 0<amount<=self.open if self.open>0 else self.open<=amount<0


class Unmatched(Exception):
    def __init__(self, reason, references=()):
        self.reason=reason
        self.references=tuple(references)
        super().__init__(reason)


def open_balance(db, reference, route, currency):
    row=db.execute("SELECT route,currency,amount FROM bank_payment WHERE reference=?",(reference,)).fetchone()
    if not row:raise Unmatched("unknown-remittance",[reference])
    if row["route"]!=route or row["currency"]!=currency:
        raise Unmatched("outside-statement-account",[reference])
    allocated=db.execute("SELECT coalesce(sum(amount),0) FROM bank_allocation WHERE reference=?",(reference,)).fetchone()[0]
    return Balance(reference,row["amount"],allocated)

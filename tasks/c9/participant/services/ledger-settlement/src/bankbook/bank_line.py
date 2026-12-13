from dataclasses import dataclass
from correspondence.advice import integer, label
from .calendar import day


def cents(value):
    return integer(value, "bank amount", -(10**15), 10**15)


@dataclass(frozen=True)
class BankLine:
    entry: str
    booked: str
    value_date: str
    amount: int
    kind: str
    references: tuple
    reverses: str | None
    balance: int
    details: tuple = ()

    @classmethod
    def read(cls, data):
        kind = data["kind"]
        if kind not in ("payment","return","charge"):
            raise ValueError("unsupported bank entry class")
        references = data.get("references", [])
        if not isinstance(references, list):
            raise ValueError("remittance references must form a list")
        refs = tuple(label(k, "remittance reference") for k in references)
        if len(refs)!=len(set(refs)):
            raise ValueError("duplicate reference within a bank line")
        old = data.get("reverses")
        if kind=="return":
            old = label(old,"original bank entry")
            if refs and not data.get("transfer_amounts"):
                raise ValueError("a partial return needs the amounts of its named remittances")
        elif old is not None:
            raise ValueError("only a returned transfer may reverse a debit")
        if kind=="charge" and refs:
            raise ValueError("a bank charge has no client remittance reference")
        amount=cents(data["amount"])
        if amount==0 or kind=="charge" and amount<0:
            raise ValueError("invalid booked amount for bank line")
        details = cls.read_details(data.get("transfer_amounts"),refs,amount,kind)
        return cls(label(data["entry"],"bank entry"),day(data["booked"]).isoformat(),
                   day(data["value_date"]).isoformat(),amount,kind,refs,old,cents(data["balance"]),details)

    @staticmethod
    def read_details(source, references, total, kind):
        if source is None:
            return ()
        if kind not in ("payment","return") or not references or not isinstance(source,dict):
            raise ValueError("only referenced remittances may carry detailed paid amounts")
        if set(source)!=set(references):
            raise ValueError("each referenced transfer needs exactly one amount")
        amounts=[]
        for reference in references:
            value=cents(source[reference])
            if value==0 or (value>0)!=(total>0):
                raise ValueError("transfer direction differs from its aggregate bank entry")
            amounts.append((reference,value))
        if sum(value for _,value in amounts)!=total:
            raise ValueError("individual cash transfers do not sum to their bank entry")
        return tuple(amounts)

    def document(self):
        return {"entry":self.entry,"booked":self.booked,"value_date":self.value_date,
                "amount":self.amount,"kind":self.kind,"references":list(self.references),
                "reverses":self.reverses,"balance":self.balance,
                **({"transfer_amounts":dict(self.details)} if self.details else {})}

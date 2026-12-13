from dataclasses import dataclass


@dataclass(frozen=True)
class Account:
    number: str
    title: str
    side: str
    role: str

    def display(self, raw_balance):
        if type(raw_balance) is not int:raise ValueError("invalid ledger balance")
        return raw_balance if self.side=="debit" else -raw_balance


CHART={
    "1010":Account("1010","Cash clearing","debit","clearing"),
    "2110":Account("2110","Payable to parties","credit","merchant"),
    "4120":Account("4120","Recognized commission","credit","commission"),
    "2080":Account("2080","Tax withholding","credit","withheld"),
    "1085":Account("1085","Reserve receivable","debit","reserve"),
    "2190":Account("2190","Clearing suspense","credit","suspense")
}


BY_ROLE={v.role:v for v in CHART.values()}


def resolve(value):
    if value in CHART:return CHART[value]
    if value in BY_ROLE:return BY_ROLE[value]
    raise ValueError("unknown posting account")


def address(number,owner,currency):
    account=resolve(number)
    if not isinstance(owner,str) or not owner or any(c in owner for c in ("/","\0")):
        raise ValueError("invalid accounting owner")
    if not isinstance(currency,str) or len(currency)!=3:raise ValueError("invalid reporting currency")
    return f"{currency}/{owner}/{account.number}"

"""Reconcile a closed cash file to its internal decimal book by counterparty desk."""
from collections import Counter
from dataclasses import dataclass,field
from publish import cents
from .advice import label
from .register import header,read_pages


@dataclass
class Distribution:
    count: int = 0
    total: int = 0
    minimum: int | None = None
    maximum: int | None = None

    def include(self, amount):
        self.count += 1
        self.total += amount
        self.minimum = amount if self.minimum is None else min(self.minimum,amount)
        self.maximum = amount if self.maximum is None else max(self.maximum,amount)

    def result(self):
        return {"count":self.count,"sum_atoms":self.total,"minimum_atoms":self.minimum,"maximum_atoms":self.maximum}


@dataclass
class DeskBook:
    principal: Distribution = field(default_factory=Distribution)
    fees: Distribution = field(default_factory=Distribution)
    proceeds: Distribution = field(default_factory=Distribution)
    lines: int = 0
    debits: int = 0
    corrections: int = 0
    tails: Counter = field(default_factory=Counter)

    def record(self, posting, advice):
        gross,fee = posting["gross_atoms"],posting["fee_atoms"]
        net = gross-fee
        self.principal.include(gross-100*advice["principal"])
        self.fees.include(fee-100*advice["commission"])
        self.proceeds.include(net-100*advice["proceeds"])
        self.lines += 1
        self.debits += int(posting["kind"]=="confirm")
        self.corrections += int(posting["kind"]=="reverse")
        nearest = cents(net)
        self.tails[advice["proceeds"]-nearest] += 1
        return {"position":posting["position"],"booking":posting["booking_ref"],
                "original_net_atoms":net,"voucher_proceeds":advice["proceeds"],
                "voucher_principal":advice["principal"],"voucher_commission":advice["commission"],
                "residual_atoms":net-100*advice["proceeds"],
                "rounded_net_difference":advice["proceeds"]-nearest}

    def result(self):
        return {"principal":self.principal.result(),"fees":self.fees.result(),"proceeds":self.proceeds.result(),
                "debits":self.debits,"corrections":self.corrections,"lines":self.lines,
                "cash_differences":[[k,self.tails[k]] for k in sorted(self.tails)]}


def precision_review(store, request):
    name = label(request["document"],"statement number")
    db = store.connect()
    group = header(db,name)
    if group["result"] is None:
        raise ValueError("counterparty file must be closed before its precision review")
    external = {}
    duplicates = set()
    for _,advice in read_pages(db,name):
        key = advice["receipt_key"]
        if key in external:
            duplicates.add(key)
        else:
            external[key]=advice
    rows = db.execute("SELECT * FROM journal WHERE position BETWEEN ? AND ? ORDER BY position",
                      (group["first_pos"],group["last_pos"]))
    books = {}
    samples = {}
    skipped = Counter()
    for row in rows:
        key=row["journal_ref"]
        if key in duplicates:
            skipped["multiple-vouchers"]+=1
            continue
        if key not in external:
            skipped["no-voucher"]+=1
            continue
        advice=external[key]
        if advice["customer"]!=row["cohort"] or advice["origin"]!=row["region"]:
            skipped["ownership-difference"]+=1
            continue
        group_key=row["cohort"],row["region"]
        if group_key not in books:books[group_key]=DeskBook()
        sample=books[group_key].record(row,advice)
        # Preserve a reproducible witness for each direction, including a balanced cash line.
        category=(group_key,sample["rounded_net_difference"],row["kind"])
        previous=samples.get(category)
        if previous is None or abs(sample["residual_atoms"])>abs(previous["residual_atoms"]):
            samples[category]=sample
    return {"document":name,"skipped":dict(skipped),
            "desks":[{"customer":k[0],"market":k[1],**books[k].result()} for k in sorted(books)],
            "examples":[{"customer":k[0][0],"market":k[0][1],**samples[k]} for k in sorted(samples)]}

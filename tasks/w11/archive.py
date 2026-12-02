"""Generate consistent historical consignments for dispatch, cash and repair exhibits."""

from dataclasses import dataclass
from datetime import date, timedelta
from hashlib import sha256
from random import Random

from .graph import ACCOUNTS, CODES, CUSTOMERS, PRODUCTS, era_for, origin
from .world import ref


@dataclass(frozen=True)
class Consignment:
    invoice: str
    day: str
    buyer: str
    principal: str
    mark: str
    batch: str
    station: str
    currency: str
    units: int
    list_usd: int
    allowance: int
    freight: int
    examined: int
    rejected: int
    component: str
    account: str
    carrier: str
    destination: str
    technician: str

    @property
    def gross(self):
        return self.units * self.list_usd - self.allowance + self.freight

    def commercial_row(self):
        return (
            self.day,
            self.invoice,
            self.buyer,
            self.principal,
            self.mark,
            self.units,
            self.list_usd,
            self.allowance,
            self.freight,
            self.gross,
            self.account,
            f"{self.principal}/{self.mark} x{self.units} {self.destination} {self.batch}",
            self.carrier,
            self.technician,
        )


STATIONS = (
    "Sundby repair bench",
    "Keel receiving bay",
    "Harrow customs shed",
    "Valence test cell",
    "Norden terminal",
    "Avon intake depot",
    "Harju service works",
    "Fenn inspection quay",
)
CARRIERS = (
    "River Navigation",
    "Continental Road",
    "Transfjord Rail",
    "Capstan Logistics",
    "Estuary Cartage",
    "Air Services North",
    "Intermodal Express",
    "Channel Freight",
)
PORTS = (
    "Tallinn",
    "Bilbao",
    "Turku",
    "Hoboken",
    "Genoa",
    "Bremen",
    "Seattle",
    "Halifax",
)
STAFF = (
    "M. Carson",
    "R. Dias",
    "A. Moreno",
    "J. Singh",
    "L. Novak",
    "V. Meyer",
    "D. Lee",
    "P. Anton",
)
HEADERS = (
    "Value date",
    "Invoice",
    "Customer",
    "Supplier on docket",
    "Order mark",
    "Pieces",
    "List USD",
    "Allowance USD",
    "Freight USD",
    "Gross USD",
    "Account",
    "Remittance advice",
    "Carrier of record",
    "Examiner",
)


def stable_seed(text):
    return int.from_bytes(sha256(text.encode()).digest()[:8], "big")


def history(exhibit, signal):
    rng = Random(stable_seed(exhibit.label))
    era = era_for(exhibit.window)
    end = date.fromisoformat(
        (
            "2025-03-24",
            "2025-05-14",
            "2025-05-19",
            "2025-07-18",
            "2025-09-04",
            "2025-10-15",
            "2025-11-16",
        )[exhibit.window - 1]
    )
    products = [
        p
        for p in PRODUCTS
        if p.born <= era
        and (p.code in CODES[16:] if signal == "stable" else p.code in CODES[:12])
    ]
    i = 0
    while True:
        p = rng.choice(products)
        units = rng.randrange(3, 360)
        examined = rng.randint(2, units)
        day = end - timedelta(days=rng.randrange(0, 18))
        j = CODES.index(p.code)
        company = origin(p.code)
        yield Consignment(
            ref("F", stable_seed(exhibit.label) + i),
            day.isoformat(),
            rng.choice(CUSTOMERS),
            company,
            f"SKU-{p.code}",
            ref("P", rng.getrandbits(40)),
            rng.choice(STATIONS),
            "USD",
            units,
            p.price,
            rng.randrange(0, p.price),
            rng.randrange(50, 290),
            examined,
            rng.randrange(0, min(6, examined)),
            p.part,
            ACCOUNTS[(j % 4) if j < 12 else 4 + (j - 12) % 8],
            rng.choice(CARRIERS),
            rng.choice(PORTS),
            rng.choice(STAFF),
        )
        i += 1


def passages(r, genre):
    """Different documents expose different observations of a consignment."""
    if genre == "bank":
        return (
            f"{r.buyer} identified its transfer by the debit advice {r.invoice}. The beneficiary "
            f"line reads {r.principal}, and the remittance mentions {r.mark} against {r.units} pieces. "
            f"The correspondence account ending {r.account} received USD {r.gross:,} on {r.day}.",
            f"The dealing room reconciled a merchandise extension of USD {r.units * r.list_usd:,} to the "
            f"bank credit after deducting the contractual allowance of {r.allowance:,} and restoring "
            f"freight of {r.freight:,}. {r.carrier} collected that freight for the {r.destination} delivery.",
            f"{r.technician} confirmed receipt of advice {r.batch} at {r.station}. The advice is "
            "evidence of value received and cannot transfer a supply undertaking.",
        )
    if genre == "engineering":
        return (
            f"Inspection certificate {r.batch} concerns {r.units} assemblies ordered as {r.mark}. "
            f"At {r.station}, {r.technician} opened {r.examined} housings and recorded the "
            f"{r.component} against the incoming docket dated {r.day}.",
            f"The bench retained {r.rejected} specimens for examination. {r.examined - r.rejected} passed "
            f"the observation schedule. {r.units - r.examined} remained under the carrier seal for "
            f"{r.destination}. {r.buyer} supplied the field report under invoice {r.invoice}.",
            f"{r.carrier} certified the seal. The invoice lists {r.principal}; the stores clerk "
            f"recorded USD {r.list_usd:,} per assembly before the lot allowance.",
        )
    if genre == "legal":
        return (
            f"The file of {r.buyer} names {r.principal} as counterparty in the {r.destination} delivery. "
            f"The purchase docket is {r.invoice}, entered on {r.day} for {r.units} pieces of {r.mark}. "
            f"The signed acceptance rests with {r.technician} at {r.station}.",
            f"The schedule assigns USD {r.allowance:,} to the negotiated concession and USD {r.freight:,} "
            f"to carriage by {r.carrier}. Both amounts enter the receivable of USD {r.gross:,}. "
            "Neither heading disposes of a subsequent claim for service.",
            f"Retention certificate {r.batch} covers the {r.examined} examined pieces. Its {r.rejected} "
            f"exceptions remain attached to this agreement on transfer of the archive.",
        )
    if genre == "tax":
        return (
            f"The {r.day} sales entry from {r.principal} quotes {r.invoice} and a tax-exclusive "
            f"list extension of USD {r.units * r.list_usd:,}. {r.buyer} used the destination {r.destination} "
            f"for {r.units} pieces of {r.mark}.",
            f"Evidence of the USD {r.allowance:,} allowance follows certificate {r.batch}. Freight of "
            f"USD {r.freight:,} reconciles net consideration to USD {r.gross:,}; the clearing account "
            f"on the customer advice ends in {r.account}.",
            f"{r.carrier} delivered to {r.station}. Of {r.examined} units inspected by {r.technician}, "
            f"{r.rejected} were withheld for a separate remedy and had no credit note at the cutoff.",
        )
    return (
        f"{r.carrier} brought a consignment of {r.units} units to {r.station} for {r.buyer}. "
        f"The tally sheet dated {r.day} identifies it as {r.mark} from {r.principal} and carries "
        f"packing reference {r.batch}.",
        f"{r.technician} counted {r.examined} open packages. There were {r.rejected} quarantined units. "
        f"The balance of {r.units - r.rejected} is available against the {r.destination} release. "
        f"The observed component was a {r.component}.",
        f"The matching invoice {r.invoice} records freight of USD {r.freight:,} and a lot allowance "
        f"of USD {r.allowance:,}. {r.buyer} authorized USD {r.gross:,} for the released commercial docket.",
    )


def genre_for(e):
    subject = e.subject.lower()
    if any(x in subject for x in ("tax", "vat", "customs")):
        return "tax"
    if any(
        x in subject
        for x in ("bank", "settle", "wire", "cash", "remittance", "fund", "pay")
    ):
        return "bank"
    if any(
        x in subject
        for x in ("engineer", "repair", "service", "laboratory", "inspection")
    ):
        return "engineering"
    if any(
        x in subject
        for x in ("legal", "deed", "board", "framework", "covenant", "audit", "indemn")
    ):
        return "legal"
    return "dispatch"

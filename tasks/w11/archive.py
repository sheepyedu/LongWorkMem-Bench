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

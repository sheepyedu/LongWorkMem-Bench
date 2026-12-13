"""Dated product, counterparty and account records for the fictional Nexus group."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Company:
    name: str
    service: str
    treasury: str
    shell: str
    foreign_parts: str


SPLITS = (
    Company("Alpha", "Nova-East", "Helios-Core", "Alpha-HoldCo", "Helios-Core"),
    Company(
        "Boreal", "Cedar Services", "Strait Works", "Boreal Estates", "Cedar Export"
    ),
    Company("Cairn", "Delta Field", "Moor Supply", "Cairn Holdings", "Delta Marine"),
    Company("Dorian", "Vale Motion", "Loft Electric", "Dorian Trust", "Vale Offshore"),
    Company("Esker", "Larch Repair", "North Foundry", "Esker Residual", "Larch Repair"),
    Company("Firth", "Larch Repair", "Sound Power", "Firth Residual", "Larch Repair"),
)
COMPANIES = tuple(c.name for c in SPLITS) + (
    "Gannet",
    "Huron",
    "Indus",
    "Juniper",
    "Kestrel",
    "Loire",
    "Mistral",
    "Nacre",
    "Oriole",
    "Plover",
    "Quartz",
    "Rhone",
)
PROTECTED = COMPANIES[-8:]
ACCOUNTS = (
    "7721",
    "8841",
    "9326",
    "4682",
    "6590",
    "1846",
    "3916",
    "8402",
    "3526",
    "1490",
    "6804",
    "9416",
)
ACCOUNT_MOVES = {
    "7721": ("Alpha", "Helios-Core", "Helios-Core"),
    "8841": ("Boreal", "Strait Works", "Meridian-Tax-B"),
    "9326": ("Cairn", "Moor Supply", "Moor Supply"),
    "4682": ("Dorian", "Loft Electric", "Loft Electric"),
}
# The four agency participants keep their legal identity but exchange the
# signatory holding the accession file. Two bank mandates change signatory only.
AGENCY_REISSUES = dict(
    zip(
        COMPANIES[6:10], ("North desk", "Maritime desk", "Western desk", "Plateau desk")
    )
)
SIGNATORY_REISSUES = {"6590": "North desk", "1846": "Maritime desk"}
PACKAGING_REISSUES = (215, 235, 305, 365)
CODES = (
    400,
    710,
    330,
    640,
    580,
    270,
    860,
    910,
    425,
    655,
    745,
    895,
    215,
    235,
    305,
    365,
    455,
    515,
    565,
    615,
    675,
    755,
    815,
    955,
)
# Parts returned by repair workshops, in catalogue order.
COMPONENTS = (
    ("mechanical relay", "solid-state switch"),
    ("bronze dog clutch", "ceramic flexure"),
    ("wound resolver", "optical encoder"),
    ("fluted collet", "hydraulic sleeve"),
    ("cotton separator", "sintered membrane"),
    ("pin escapement", "stepper drive"),
    ("flat reed", "hall probe"),
    ("graphite seal", "labyrinth seal"),
    ("reed float", "capacitive level head"),
    ("rubber diaphragm", "steel bellows"),
    ("bevel gear", "harmonic drive"),
    ("riveted hinge", "moulded joint"),
)
CUSTOMERS = (
    "Alder Dock",
    "Kiel Pump House",
    "Verona Coil",
    "Lowell Castings",
    "Nantes Terminal",
    "Linz Compressors",
    "Delft Transit",
    "Erie Quarry",
    "Ghent Water",
    "Toledo Heat",
    "Malmo Yard",
    "Bilbao Lift",
)


@dataclass(frozen=True)
class Product:
    code: int
    born: int
    price: int
    tax_pct: int
    warranty: int
    part: str

    def mark(self, era, region):
        if self.born == 0 and self.code in CODES[:8] and era >= 1:
            return f"LEG-{self.code}"
        if self.born == 0 and self.code in CODES[8:12] and era >= 2:
            return f"LEG-{self.code}"
        if era == 2 and self.born == 2 and self.code in (400, 710):
            return str(self.code) + (
                ("E" if region == "EU" else "U")
                if self.code == 400
                else ("G" if region == "EU" else "D")
            )
        if era == 2 and self.born == 1 and self.code in (400, 710):
            return f"MP-{self.code}"
        return f"SKU-{self.code}"


def catalogue():
    rows = []
    for i, code in enumerate(CODES):
        part = COMPONENTS[i][0] if i < 12 else f"series {code} cartridge"
        rows.append(Product(code, 0, 1200 + 75 * i, 6, 24, part))
        if i < 12:
            born = 1 if i < 8 else 2
            rows.append(Product(code, born, 3800 + 90 * i, 17, 12, COMPONENTS[i][1]))
        if code in (400, 710):
            rows.append(
                Product(
                    code,
                    2,
                    4600 + 100 * i,
                    19,
                    18,
                    "isolated bridge" if code == 400 else "segmented spindle",
                )
            )
    return tuple(rows)


PRODUCTS = catalogue()


def era_for(round_no):
    return int(round_no >= 2) + int(round_no >= 5)


def origin(code):
    i = CODES.index(code)
    return COMPANIES[i % 6 if i < 12 else i - 6]


def account_owner(account, era):
    collection_owners = {"HC-210": "Helios-Core", "SW-246": "Strait Works"}
    if account in collection_owners:
        return collection_owners[account]
    if account in ACCOUNT_MOVES:
        return ACCOUNT_MOVES[account][era]
    return COMPANIES[6 + ACCOUNTS.index(account) - 4]


@dataclass(frozen=True)
class Order:
    code: int
    region: str
    framework: str
    delivery: str
    tariff: str
    purpose: str
    invoice: str
    tax_date: str


@dataclass(frozen=True)
class Route:
    sku: str
    fulfiller: str
    payee: str
    account: str
    tax_entity: str
    tax_pct: int
    warranty: int
    source: str


def route(order, product, era):
    """Apply each authority to its own jurisdiction and effective period."""
    i = CODES.index(order.code)
    company = origin(order.code)
    if company not in COMPANIES[:6] or era == 0:
        account = ACCOUNTS[i % 4] if i < 12 else ACCOUNTS[4 + (i - 12) % 8]
        return Route(
            product.mark(era, order.region),
            company,
            account_owner(account, era),
            account,
            company,
            product.tax_pct,
            product.warranty,
            "clearing",
        )
    split = SPLITS[COMPANIES.index(company)]
    service = split.service if product.born == 0 else split.treasury
    if (
        order.region == "EU"
        and order.framework < "2025-04-15"
        and order.delivery < "2025-06-16"
    ):
        service = split.service
    if order.tariff == "2024" and company == "Alpha":
        service = split.service
    if (
        era == 2
        and order.purpose == "spares"
        and order.region == "EU"
        and split in SPLITS[:4]
    ):
        service = split.foreign_parts
    if (
        era == 2
        and company == "Alpha"
        and order.region == "NA"
        and order.purpose == "spares"
        and order.framework < "2025-04-15"
    ):
        service = split.service
    bank = ACCOUNTS[COMPANIES.index(company) % 4]
    # The installed book and replacement production use separate collection rails.
    # A dealer's negotiated common price therefore cannot determine its payee.
    if product.born == 0 and order.purpose not in ("assessment", "tax", "arrears"):
        if not (company == "Alpha" and order.invoice.startswith("INV-A-")):
            bank = f"RC-{COMPANIES.index(company) + 301}"
    if era == 2 and bank == "7721" and order.purpose != "arrears":
        bank = "HC-210"
    if era == 2 and bank == "8841" and order.purpose != "tax":
        bank = "SW-246"
    if era == 2 and bank == "8841" and order.purpose == "tax" and product.born == 0:
        return Route(
            product.mark(era, order.region),
            service,
            split.shell,
            "BR-109",
            split.shell,
            product.tax_pct,
            product.warranty,
            "clearing",
        )
    payee = (
        account_owner(bank, era)
        if bank in ACCOUNTS or bank in ("SW-246", "HC-210")
        else (split.service if bank.startswith("RC-") else split.treasury)
    )
    source = "clearing"
    if (
        bank == "7721"
        and order.invoice.startswith("INV-A-")
        and order.delivery < "2025-05-20"
    ):
        source = "Alpha-HoldCo escrow"
    tax = split.shell if order.tax_date < "2025-05-01" else split.treasury
    if bank == "8841" and era == 2:
        tax = "Meridian-Tax-B"
    return Route(
        product.mark(era, order.region),
        service,
        payee,
        bank,
        tax,
        product.tax_pct,
        product.warranty,
        source,
    )

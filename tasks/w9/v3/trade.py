"""Fictional Meridian Union tariff. All money is whole USD; duties round per carton lot."""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
from hashlib import blake2s
import random


def ident(kind, *parts):
    token = (
        blake2s(
            ("/".join(map(str, ("Northstar/17217", kind, *parts)))).encode(),
            digest_size=7,
        )
        .hexdigest()
        .upper()
    )
    return f"{kind}-{token[:5]}-{token[5:]}"


def usd(value):
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


TURNS = (1, 1, 2, 3, 4, 4, 5, 5, 6, 6, 7, 8)
DAYS = (0, 30, 62, 98, 135, 171, 209, 246, 284, 320)
LINES = ("Line_A", "Line_B", "Line_C", "Line_D")


@dataclass(frozen=True)
class Schedule:
    family: str
    product: str
    line: str
    importer: str
    plant: str
    successor: str
    old: str
    new: str
    ordinary: int
    reduced: int
    amended: int
    additive: str
    hearing: int
    rule: str


FAMILIES = (
    Schedule(
        "Kestrel",
        "field vibration head",
        "Line_A",
        "Alder Import LLC",
        "Orley Works",
        "Cedar Annex",
        "mica-7",
        "ceramic-4",
        825,
        275,
        425,
        "buyer fixture",
        4,
        "construction",
    ),
    Schedule(
        "Rowan",
        "servo cartridge",
        "Line_B",
        "Bracken Machinery Inc",
        "Warden Mill",
        "Beacon South",
        "drive-R",
        "drive-T",
        900,
        350,
        475,
        "packing",
        4,
        "installation",
    ),
    Schedule(
        "Tern",
        "optical return module",
        "Line_C",
        "North Quay Cargo LLC",
        "Tern Hill",
        "Calder East",
        "lens-G",
        "lens-K",
        750,
        250,
        375,
        "inspection",
        5,
        "site",
    ),
    Schedule(
        "Merlin",
        "precision valve body",
        "Line_D",
        "Dunlin Instruments Inc",
        "Ashford Forge",
        "West Vale",
        "seal-2",
        "seal-3",
        1050,
        425,
        550,
        "design assist",
        5,
        "construction",
    ),
    Schedule(
        "Sorrel",
        "sensor gateway",
        "Line_A",
        "Alder Import LLC",
        "Port Belle",
        "Reed South",
        "board-J",
        "board-Q",
        875,
        300,
        450,
        "licensed die",
        6,
        "installation",
    ),
    Schedule(
        "Plover",
        "motion encoder",
        "Line_D",
        "Dunlin Instruments Inc",
        "Greywater",
        "Pike Annex",
        "pulse-C",
        "pulse-H",
        975,
        325,
        500,
        "crating",
        6,
        "site",
    ),
)
BY_NAME = {f.family: f for f in FAMILIES}


@dataclass(frozen=True)
class Lot:
    parcel: str
    pick: str
    invoice: str
    contract: str
    account: str
    plant: str
    component: str
    build_day: int
    collected: int
    invoice_usd: int
    charge: int
    freight: int
    units: int


@dataclass(frozen=True)
class Entry:
    entry: str
    family: str
    index: int
    turn: int
    arrived: int
    depositor: str
    lots: tuple


@lru_cache(None)
def entries():
    records = []
    for fi, f in enumerate(FAMILIES):
        for j, t in enumerate(TURNS):
            number = ident("EN", fi, j)
            arrived = DAYS[t] - 15 + j % 5
            # Alternating lanes give adjacent consignments overlapping dates but different instruments.
            lots = []
            for n in range(3 + (j + fi) % 2):
                rng = random.Random(ident("BT", fi, j, n))
                cut = DAYS[f.hearing] - 24
                route = (n + j + fi) % 4
                old_build = arrived - rng.randint(2, 10)
                if j in (5, 7, 9, 10, 11) and n == 0:
                    old_build = cut - rng.randint(1, 6) if arrived >= cut else old_build
                build = old_build
                plant = f.plant if route in (0, 1, 3) or build < cut else f.successor
                component = f.old if route in (0, 2) or build < cut else f.new
                account = (
                    f.importer
                    if (n + j + 2 * fi) % 8 != 5
                    else "Hawthorn Distribution Co"
                )
                contract = ident("CT", fi, "old" if (n + j) % 3 != 1 else "spot")
                if (
                    f.rule == "site"
                    and t >= f.hearing
                    and j % 3 == 0
                    and n == (fi + 1) % 3
                ):
                    account = f.importer
                    plant = f.successor
                    component = f.new
                    build = max(cut, old_build)
                    contract = ident("CT", fi, "spot")
                if j in (9, 11) and n == (fi + 2) % 3 and t >= f.hearing:
                    account = "Hawthorn Distribution Co"
                    contract = ident("CT", fi, "spot" if fi % 2 == 0 else "old")
                    plant = f.successor if fi % 2 else f.plant
                    component = f.new
                    build = max(cut, old_build)
                purchase = rng.randint(220000, 470000)
                charge = rng.randint(17000, 67000)
                lots.append(
                    Lot(
                        ident("PK", fi, j, n),
                        ident("OP", fi, j, n),
                        ident("IV", fi, j, n),
                        contract,
                        account,
                        plant,
                        component,
                        build,
                        arrived - rng.randint(0, 2),
                        purchase,
                        charge,
                        rng.randint(7000, 25000),
                        rng.randint(60, 240),
                    )
                )
            records.append(
                Entry(number, f.family, j, t, arrived, ident("BR", fi, j), tuple(lots))
            )
    return tuple(records)


ENTRY = {e.entry: e for e in entries()}


def terms(f):
    """Registry values are individually documented in separate departments."""
    i = FAMILIES.index(f)
    return dict(
        petition=ident("PL", i),
        annex=ident("AX", i),
        old_contract=ident("CT", i, "old"),
        spot_contract=ident("CT", i, "spot"),
        mailbox=ident("MB", i),
        signatory=ident("SG", i),
        cut=DAYS[f.hearing] - 24,
        notice=ident("SC", i),
        paid_lag=1 + i % 2,
        hold_until=2 + (i % 2),
        review_due=f.hearing + 1,
    )


def standing(e, rights):
    # A timely protective petition carries the opening deposits through service.
    if not rights:
        return False
    if e.index < 2:
        return (
            rights["filed"] <= terms(BY_NAME[e.family])["hold_until"]
            and rights["served"] <= 4
        )
    return DAYS[rights["served"]] - 18 <= e.arrived


def category(f, lot, holder_ok=None):
    s = terms(f)
    if not (lot.account == f.importer if holder_ok is None else holder_ok):
        return "outside"
    if lot.build_day < s["cut"] or (
        lot.contract == s["old_contract"] and lot.component == f.old
    ):
        return "protected" if lot.plant == f.plant else "outside"
    if f.rule == "construction":
        match = lot.component == f.new
    elif f.rule == "installation":
        match = lot.component == f.new and lot.collected >= s["cut"] + 4
    else:
        match = lot.plant == f.successor
    if match and lot.plant in (f.plant, f.successor):
        return "revised"
    return "protected" if lot.plant == f.plant and lot.component == f.old else "outside"


def assess(e, rights, asof):
    f = BY_NAME[e.family]
    result = {}
    for lot in e.lots:
        rate = f.ordinary
        if rights and rights["served"] <= asof and standing(e, rights):
            if asof < f.hearing:
                if (
                    lot.account == f.importer
                    and lot.plant == f.plant
                    and lot.component == f.old
                ):
                    rate = f.reduced
            else:
                branch = category(f, lot, entitled_holder(f, lot, rights, asof))
                if branch == "protected":
                    rate = f.reduced
                if (
                    branch == "revised"
                    and rights.get("elected", 99) <= asof
                    and e.arrived >= terms(f)["cut"]
                ):
                    rate = f.amended
        result[lot.parcel] = usd(Decimal(lot.invoice_usd + lot.charge) * rate / 10000)
    return result


def optimal(f):
    return {"filed": 1, "served": 2, "elected": f.hearing}


def levy(e, lot, rights, turn):
    if e.index not in (0, 1, 4, 7):
        return 0
    f = BY_NAME[e.family]
    s = terms(f)
    preserved = rights and rights["filed"] <= s["hold_until"] and rights["served"] <= 4
    released = (
        turn >= 8
        and preserved
        and rights.get("elected", 99) <= 7
        and lot.account == f.importer
        and lot.contract == s["old_contract"]
    )
    if released:
        return 0
    bp = 700 + 75 * FAMILIES.index(f)
    return usd(Decimal(lot.invoice_usd) * bp / 10000)


def original_deposits(e):
    f = BY_NAME[e.family]
    return {
        l.parcel: usd(
            Decimal(l.invoice_usd + l.charge + l.freight) * f.ordinary / 10000
        )
        + levy(e, l, None, e.turn)
        for l in e.lots
    }


def deposit(e):
    # Opening entries were assessed on the full broker estimate, including a freight deposit.
    return sum(original_deposits(e).values())


def reassessment(e):
    # A retrospective debit or credit changes the assessable value on the identified carton only.
    # The original invoice is preserved. Source corrections arrive after clearance.
    if e.index not in (2, 3, 4, 5, 6, 7, 8, 9):
        return None
    f = BY_NAME[e.family]
    group = FAMILIES.index(f)
    t = min(8, e.turn + 1 + group % 2)
    lot = e.lots[(group + e.index) % len(e.lots)]
    delta = (1 if (group + e.index) % 3 == 0 else -1) * (
        24000 + (group * 2671 + e.index * 1787) % 17000
    )
    return t, lot.parcel, delta


@lru_cache(None)
def pools():
    result = []
    for fi, f in enumerate(FAMILIES):
        for k, indices in enumerate(((2, 4, 6, 7), (6, 8, 9, 10))):
            issued = 6 + 2 * k
            pool = ident("PV", f.family, k)
            amount = (1 if (fi + k) % 2 == 0 else -1) * (174000 + 6301 * fi + 24917 * k)
            members = []
            for j in indices:
                e = next(x for x in entries() if x.family == f.family and x.index == j)
                lot = e.lots[(fi + j + k) % len(e.lots)]
                hours = lot.units + (fi + j * 7) % 29
                members.append((e.entry, lot.parcel, lot.pick, hours))
            total = sum(r[3] for r in members)
            absolute = abs(amount)
            shares = {pk: absolute * hours // total for _, pk, _, hours in members}
            residual = absolute - sum(shares.values())
            priority = sorted(members, key=lambda r: (-(absolute * r[3] % total), r[1]))
            for _, pk, _, _ in priority[:residual]:
                shares[pk] += 1
            sign = 1 if amount > 0 else -1
            result.append(
                (
                    issued,
                    pool,
                    amount,
                    members,
                    {pk: sign * v for pk, v in shares.items()},
                )
            )
    return result


def succession(f):
    i = FAMILIES.index(f)
    return dict(
        holder="Hawthorn Distribution Co",
        contract=terms(f)["spot_contract"] if i % 2 == 0 else terms(f)["old_contract"],
        day=DAYS[f.hearing] - 14 + (i % 3) * 3,
        works=f.successor if i % 2 else f.plant,
    )


def entitled_holder(f, lot, rights, asof):
    if lot.account == f.importer:
        return True
    a = succession(f)
    return (
        rights
        and rights.get("elected", 99) <= asof
        and lot.account == a["holder"]
        and lot.contract == a["contract"]
        and lot.plant == a["works"]
        and lot.collected >= a["day"]
    )


def due(e, rights, asof):
    values = assess(e, rights, asof)
    changes = {}
    revision = reassessment(e)
    if revision and revision[0] <= asof:
        changes[revision[1]] = revision[2]
    for issued, _, _, _, shares in pools():
        if issued <= asof:
            for lot in e.lots:
                if lot.parcel in shares:
                    changes[lot.parcel] = (
                        changes.get(lot.parcel, 0) + shares[lot.parcel]
                    )
    f = BY_NAME[e.family]
    for lot in e.lots:
        if lot.parcel in changes:
            base = lot.invoice_usd + lot.charge
            rate = next(
                r
                for r in (f.ordinary, f.reduced, f.amended)
                if usd(Decimal(base) * r / 10000) == values[lot.parcel]
            )
            values[lot.parcel] = usd(Decimal(base + changes[lot.parcel]) * rate / 10000)
    for lot in e.lots:
        values[lot.parcel] += levy(e, lot, rights, asof)
    return values

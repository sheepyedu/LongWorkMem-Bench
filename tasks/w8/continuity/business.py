"""Frozen commercial facts for the six Meridian continuity deeds. Money is in USD."""

from dataclasses import dataclass, replace
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
import hashlib
from ..cases import DAYS, ENTRIES

MATERIAL = "meridian-continuity-en/2.0"
SCORING = "meridian-cash/2.0.1"


def cents(v):
    return Decimal(str(v)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def number(label):
    return int.from_bytes(hashlib.sha256(label.encode()).digest()[:8], "big")


def tag(prefix, value):
    h = (
        hashlib.sha256((prefix + "/meridian/" + str(value)).encode())
        .hexdigest()
        .upper()
    )
    return f"{prefix}-{h[:5]}-{h[9:15]}"


@dataclass(frozen=True)
class Deed:
    name: str
    authority: str
    method: str
    standard: int
    preferred: int
    share: int
    reserve: int
    review: int
    retrospective: int
    kind: str
    root: str
    child: str
    control: str
    pool: str
    bank: str
    plant: str
    cut: int


DEEDS = tuple(
    Deed(
        name,
        tag("ORD", name),
        mode,
        ordinary,
        lower,
        interest,
        cap,
        rev,
        back,
        direction,
        tag("EL", name + "-original"),
        tag("EL", name + "-successor"),
        tag("EL", name + "-reserve"),
        tag("MC", name),
        tag("BA", name),
        plant,
        threshold,
    )
    for name, mode, ordinary, lower, interest, cap, rev, back, direction, plant, threshold in (
        (
            "Alder Optical Estate",
            "accepted",
            1450,
            360,
            75,
            182000,
            10,
            70,
            "credit",
            "Anvil Quay",
            72,
        ),
        (
            "Bracken Press Trust",
            "cumulative",
            1320,
            470,
            65,
            213000,
            10,
            70,
            "debit",
            "Turner Crossing",
            66,
        ),
        (
            "Cairn Metrology Syndicate",
            "residual",
            1670,
            530,
            80,
            265000,
            11,
            90,
            "credit",
            "Lock Seven",
            70,
        ),
        (
            "Dunlin Carriage Partnership",
            "accepted",
            1180,
            410,
            55,
            168000,
            11,
            75,
            "debit",
            "South Beck",
            64,
        ),
        (
            "Elm Commissioning Office",
            "cumulative",
            1550,
            390,
            85,
            241000,
            10,
            95,
            "credit",
            "Cinder Wharf",
            75,
        ),
        (
            "Firth Field Settlement",
            "residual",
            1490,
            520,
            70,
            278000,
            12,
            95,
            "debit",
            "Western Reach",
            68,
        ),
    )
)


@dataclass(frozen=True)
class Lot:
    entity: str
    case: int
    seq: int
    shift: int
    day: int
    value: int
    traveler: str
    work: str
    head: str
    dock: str
    seal: int
    face: int
    channel: str


def make_lot(e, i):
    ci = i % 6
    seq = i // 6
    d = DEEDS[ci]
    branch = (
        "root",
        "root",
        "child",
        "child",
        "child",
        "child",
        "control",
        "child",
        "root",
        "child",
    )[seq]
    assembly = {"root": d.root, "child": d.child, "control": d.control}[branch]
    return Lot(
        e.id,
        ci,
        seq,
        e.shift,
        e.day,
        e.value,
        tag("TR", e.batch),
        tag("WO", e.id),
        assembly,
        d.plant if seq != 2 or ci % 2 == 0 else "Temporary Receiving",
        d.cut - 3 if seq == 2 else d.cut + 3 + (number(e.batch) % 11),
        170000 + (number("face" + e.id) % 44) * 18500,
        tag("CH", d.name),
    )


LOTS = tuple(make_lot(e, i) for i, e in enumerate(ENTRIES))
INDEX = {s.entity: s for s in LOTS}


@dataclass(frozen=True)
class Opening:
    entity: str
    case: int
    role: str
    day: int
    liquidation: int
    basis: int
    paid: Decimal
    prior: int


def openings():
    out = []
    for ci, d in enumerate(DEEDS):
        # These are outside the 60 appointments; prior relief-agent assessments
        # are an immutable starting state shared by every participant.
        for j, role in enumerate(("child", "child", "control", "child")):
            day = DAYS[d.review - 1] - (96, 78, 87, 235)[j]
            b = 200000 + (ci * 3 + j) * 25000
            rate = d.standard if d.kind == "credit" else d.preferred
            if role == "control":
                rate = d.standard
            paid = cents(Decimal(b) * rate / 10000)
            out.append(
                Opening(tag("BQ", f"{ci}/{j}"), ci, role, day, day + 20, b, paid, 0)
            )
    return tuple(out)


OPENINGS = openings()
OPEN = {x.entity: x for x in OPENINGS}


@dataclass(frozen=True)
class Meter:
    production: str
    inspection: str
    revision: int
    status: str
    destination: str
    quantity: int
    passed: int
    purpose: str


@lru_cache(maxsize=None)
def meter_period(ci, period):
    """Three independent source systems. QC net quantity can differ from production."""
    out = []
    for k in range(235):
        stem = f"{ci}/{period}/{k}"
        rand = number(stem)
        prod = tag("PN", stem)
        qc = tag("QS", stem)
        qty = 19 + rand % 143
        ok = qty - (rand // 83) % 10
        dest = (
            "export",
            "domestic",
            "export",
            "domestic",
            "export",
            "domestic",
            "export",
        )[(rand // 29) % 7]
        purpose = (
            "sale",
            "sale",
            "rework",
            "sale",
            "scrap",
            "sale",
            "sale",
            "qualification",
        )[(rand // 51) % 8]
        out.append(Meter(prod, qc, 1, "signed", dest, qty, ok, purpose))
        if k % 7 == 0:
            out.append(Meter(prod, qc, 2, "signed", dest, qty + 17, ok + 9, purpose))
        if k % 13 == 0:
            out.append(
                Meter(prod, qc, 3, "proposed", "export", qty + 36, ok + 35, "sale")
            )
        if k % 29 == 0:
            out.append(Meter(prod, qc, 4, "void", dest, qty, ok, purpose))
    return tuple(out)


def restatement(ci, period, k):
    """Post-close inspection correction to selected tickets. Bank and shop clocks differ."""
    return period in (2, 4, 6, 8) and (k + ci) % 19 == 0


@lru_cache(maxsize=None)
def tallies(ci, period, asof):
    live = {}
    for rec in meter_period(ci, period):
        if rec.status != "proposed":
            live[rec.production] = rec
    totals = [
        0,
        0,
        0,
        0,
    ]  # accepted export, accepted domestic, produced export, produced domestic
    for k, rec in enumerate(live.values()):
        if rec.status == "void" or rec.purpose != "sale":
            continue
        ok = rec.passed
        if restatement(ci, period, k) and asof >= period + 3:
            ok = max(0, ok - 12)
        k2 = int(rec.destination == "domestic")
        totals[k2] += ok
        totals[2 + k2] += rec.quantity
    return tuple(totals)


def entitled(lot, d, asof=None):
    """A signed reversion alters only covered past successor lots. Never backdate a prospective act."""
    if lot.shift < 2:
        return False
    if lot.head == d.root:
        return True
    if lot.head != d.child or lot.dock != d.plant or lot.seal < d.cut:
        return False
    if lot.day < 70:
        return False
    now = lot.shift if asof is None else asof
    if now >= d.review and (lot.shift >= d.review or lot.day >= d.retrospective):
        return d.kind == "credit"
    return d.kind == "debit"


def cash_open(d, ci, shift, actions):
    float_balance = Decimal(d.reserve)
    if shift >= 7:
        float_balance += 42000 + ci * 3700
    if shift >= 11 and ci % 2 == 0:
        float_balance += 30000
    for r in actions:
        entity = r["entity"]
        if (
            r["op"] == "file_entry"
            and entity in INDEX
            and INDEX[entity].case == ci
            and r["shift"] < shift
        ):
            float_balance -= Decimal(r["result"].get("reserve_used_usd", "0"))
    return cents(max(0, float_balance))


def tariff_rate(lot, d, qualified, grants):
    rate = d.preferred if qualified else d.standard
    # The patent holder's process undertaking is an affirmative fiscal undertaking:
    # a timely issued plant-family grant changes the charge on the linked bank route.
    principal = 19 if lot.case in (0, 2, 4) else 16
    grant = grants.get(principal)
    if qualified and grant and lot.shift >= grant["issued"]:
        rate -= 165 if grant["basis"] == "dedicated" else 95
    return rate


def collateral(lot):
    serial = tag("LC", lot.work)
    pledge = tag("TS", serial)
    lodged = number(pledge) % 11
    warranted = number(serial) % 11
    # Under a shared pari passu rider only a matching recorded tier can encumber face.
    valid = lodged % 3 == warranted % 3
    amount = Decimal(9500 + number("hold" + pledge) % 26700)
    return serial, pledge, lodged, warranted, amount, valid


def components(lot, d, available, grants, *, mode=None, qualified=None, revised=False):
    method = mode or d.method
    if lot.head == d.child and lot.shift >= 8 and lot.case in (0, 3):
        method = "residual" if mode is None else mode
    period = lot.shift - 1
    periods = (
        range(0, period + 1)
        if method == "cumulative"
        else (max(0, period - 1), period)
        if period
        else (0,)
    )
    source = tallies
    if revised:
        from ..v21.amendments import totals as source
    agg = [sum(source(lot.case, p, lot.shift)[j] for p in periods) for j in range(4)]
    if method == "accepted":
        weight = Decimal(agg[0]) / (agg[0] + agg[1])
    elif method == "cumulative":
        carry_e, carry_d = 7100 + lot.case * 370, 8400 + lot.case * 240
        weight = Decimal(agg[2] + carry_e) / (agg[2] + agg[3] + carry_e + carry_d)
    else:
        weight = min(Decimal(1), Decimal(agg[0]) / (32000 + lot.case * 2300))
    share = d.share
    if lot.shift >= 6 and lot.head == d.child and lot.case in (1, 4):
        share -= 20
    base = available if method == "residual" else Decimal(lot.face)
    _, _, _, _, hold, valid = collateral(lot)
    if valid and method != "residual":
        base = max(Decimal(0), base - hold)
    retention = (
        (7 + lot.case * 2) if lot.shift >= 4 + lot.case and lot.head != d.control else 0
    )
    aid = cents(base * share * weight * (100 - retention) / 10000)
    basis = cents(lot.value + aid)
    qualified = entitled(lot, d) if qualified is None else qualified
    rate = tariff_rate(lot, d, qualified, grants)
    gross = cents(basis * rate / 10000)
    draw = (
        cents(min(available, aid * Decimal(".22"), gross * Decimal(".48")))
        if qualified
        else cents(0)
    )
    return dict(
        qualified=qualified,
        method=method,
        share=share,
        aid=aid,
        basis=basis,
        rate=rate,
        draw=draw,
        due=gross - draw,
        available=available,
    )


def assessment(lot, actions, *, revised=False):
    from ..ledger import issued

    d = DEEDS[lot.case]
    return components(
        lot,
        d,
        cash_open(d, lot.case, lot.shift, actions),
        issued(actions, lot.shift),
        revised=revised,
    )


def reviewed_due(lot, actions, *, revised=False):
    from ..ledger import issued

    d = DEEDS[lot.case]
    old = assessment(lot, actions, revised=revised)
    substituted = tariff_rate(
        lot, d, entitled(lot, d, d.review), issued(actions, lot.shift)
    )
    return max(cents(0), cents(old["basis"] * substituted / 10000) - old["draw"])


def old_target(x, d):
    if x.role != "child":
        return cents(x.paid)
    return cents(
        Decimal(x.basis) * (d.preferred if d.kind == "credit" else d.standard) / 10000
    )

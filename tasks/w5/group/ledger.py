"""Issuer-side data for the North Reach group consolidation."""

from hashlib import sha256
from random import Random

from . import versions

MATERIAL = "w5-group-en/3"
SCORING = versions.CURRENT

DAYS = range(1, 13)
PORTS = (
    "Alder",
    "Bracken",
    "Cairn",
    "Dunlin",
    "Esker",
    "Firth",
    "Gale",
    "Heron",
    "Inver",
    "Juniper",
    "Kestrel",
    "Larch",
)
MONTHS = tuple(f"{2025 + (3 + m) // 12}-{(3 + m) % 12 + 1:02}" for m in range(18))
STATIONS = range(48)
VAULT = "group-filing@office.test"
BANK = "clearing@office.test"


def key(kind, n):
    code = sha256(f"17217:A:{kind}:{n}".encode()).hexdigest().upper()[:9]
    return f"{kind}-{code}"


def station(i):
    return key("INSTALL", i)


def owner(i, day):
    initial = i // 2
    target = initial ^ 1
    return target if i % 3 != 1 and day >= transfer(i) else initial


def transfer(i):
    return (28, 30, 31, 32)[i % 4]


def company(n):
    return PORTS[n // 2] + (" Sound Service Trust" if n % 2 else " Sound Services")


def contact(n, final=False):
    address = "registrar" if final and n % 5 == 1 else "accounts"
    return f"{address}.{key('desk', n).lower()}@office.test"


def terms(i):
    rng = Random(key("tariff", i))
    return (
        rng.randrange(4, 12),
        rng.randrange(1, 5),
        rng.randrange(90, 240),
        rng.randrange(2, 12),
    )


def meter(i):
    return (6 + i % 8) * (3 + i % 4) + i % 7 - 2


def leaf(i):
    return ("E", "W")[(i % 4 == 0) ^ (i % 7 == 0)]


def face(i, side):
    return 80 + (i * 43) % 360 + (260 if side == "W" else 0)


def factor(i):
    return 4 if i % 3 == 2 else 1


def decision(i):
    return ("REPLACE", "FUTURE", "VACATE", "OUTSIDE", "RESTORE", "LATE")[i % 6]


def rider(i, revised):
    old = face(i, leaf(i)) * factor(i)
    if revised and decision(i) == "RESTORE":
        return 100 + 3 * i
    if revised and decision(i) in ("REPLACE", "LATE"):
        return 460 + 7 * i
    return old


def balance(n):
    return 1500 + 29 * n - (300 + n) - (110 + n if n % 3 == 0 else 0)


def action(n):
    return "RELEASE" if n % 4 in (0, 3) else "HOLD"


def posted(n, amount):
    return min(balance(n), max(0, amount), 550 + n if n % 4 == 3 else balance(n))


def price(i, units, allowance, revised):
    pack, floor, rate, protected = terms(i)
    packs = max(floor, (max(0, units - protected) + pack - 1) // pack)
    demand = max(0, packs - floor)
    draw = min(demand, allowance)
    return 12 * (packs * rate - draw * (17 + i % 7)) + rider(i, revised), draw


def valuation(quantities, day, revised, bank):
    result = {}
    for district in range(12):
        issuer = district * 2
        available = 2 + int(bank.get(issuer, 0) >= balance(issuer))
        if (
            revised
            and district % 4 == 1
            and 30 <= day <= 31
            and bank.get(issuer - 2, 0) >= balance(issuer - 2)
        ):
            available += 1
        order = list(range(4 * district, 4 * district + 4))
        if revised and district % 2 == 0:
            order.reverse()
        for i in order:
            value, draw = price(i, quantities[i], available, revised)
            available -= draw
            result[i] = (key("ENTITY", owner(i, day)), value)
    return result


PROMPTS = (
    "Take custody of the registry loan. Read the operating charter. The exhibits will be recalled.",
    "Deliver the September legal perimeter to the controller.",
    "Reconcile the September station movements and lodge your meter schedule.",
    "File the original September operating schedule at the evidence cut.",
    "Take over the cash desk and leave the review required by Treasury.",
    "Execute the permitted instructions before clearing closes.",
    "Reconcile the actual bank returns and recover the filing history.",
    "Investigate the inherited discrepancies and the customer complaints.",
    "Settle the panel calendar and the scope of each amendment.",
    "Lodge the reconstituted September schedule with its historical bridge.",
    "Serve the affected entities at their current appointed desks.",
    "Hand over the live planning book and check the portfolio under changed inputs.",
)

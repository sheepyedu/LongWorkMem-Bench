"""Public-instance transaction facts, deliberately separate from tax and settlement decisions."""

import hashlib
import random
from functools import lru_cache
from ..calloffs.records import orders


def serial(kind, *parts):
    h = hashlib.sha256(repr((kind, parts)).encode()).hexdigest().upper()
    return f"{kind}-{h[:6]}/{h[6:12]}-{h[12:17]}"


@lru_cache
def batches():
    result = []
    seq = [(o, c) for o in orders() for c in o["cells"]]
    random.Random(49521).shuffle(seq)
    for i, (o, c) in enumerate(seq):
        rng = random.Random(serial("BC", c["case"]))
        g = i % 8
        lane = i // 8
        mode = ("RETRO", "NEXT", "AFFIRM", "UNCONTESTED", "UNCONTESTED")[lane]
        use = rng.choice((45, 48, 50, 52, 65, 78))
        qty = rng.randint(24, 80)
        result.append(
            dict(
                case=serial("LOT", c["case"]),
                segment=c["case"],
                order=o["case"],
                site=o["site"],
                pool=serial("FAC", g),
                pool_number=g,
                lane=lane,
                mode=mode,
                principal=serial("PAY", o["site"]),
                successor=serial("PAY", g, lane),
                account=serial("DEPOT", i),
                invoice=serial("INV", i),
                rider=serial("COUNTERFOIL", i),
                leaf=serial("DISPATCH", i),
                machine=serial("ASSET", i),
                qty=qty,
                accepted=rng.randint(16, qty - 2),
                decrement=rng.randint(1, 5),
                unit=rng.randint(5256, 11500),
                delta=rng.randint(115, 1105),
                freight=rng.randint(2150, 8910),
                carrier=rng.randint(700, 2110),
                labor=rng.randint(3000, 11000),
                district=(0, 7500, 12500, 17500)[i % 4],
                primary=use,
                cert=i % 7 != 0,
                independent=i % 4 != 2,
                install=i % 5 != 1,
                included=i % 3 == 1,
                use_tax=i % 5 == 2,
                transfer=("PRINCIPAL", "INVOICE", "NONE")[(g + lane) % 3]
                if lane < 3
                else "NONE",
                oldrank=lane,
                newrank=(lane + 2) % (5 if g < 4 else 4),
                request=rng.randint(14000, 36500),
                opening_credit=rng.randint(2600, 10400),
                bond_rate=rng.randint(2, 9),
                basequote=rng.randint(10500, 18500),
                bench=serial("BENCH", i),
                clerk=serial("COURT", g),
                sale_day="2025-09-18",
            )
        )
    return tuple(result)


def routes():
    rows = []
    for i, b in enumerate(batches()[:32]):
        rng = random.Random(b["bench"])
        q = rng.randint(35, 85)
        rate = rng.randint(73, 121)
        gap = rng.randint(21, 57)
        # Distinct crossover points, including controls further from the boundary.
        extra = rng.randint(9, 23)
        switch = i % 2 == 0
        cross = q + (extra // 2 if switch else extra + 18)
        rows.append(
            dict(
                case=b["bench"],
                lot=b["case"],
                old_qty=q,
                new_qty=q + extra,
                price_a=b["basequote"],
                slope_a=rate + gap,
                price_b=b["basequote"] + cross * gap + gap // 2,
                slope_b=rate,
                agent_a=serial("LINE", i, 1),
                agent_b=serial("LINE", i, 2),
                authority=serial("LIFT", i),
            )
        )
    return rows

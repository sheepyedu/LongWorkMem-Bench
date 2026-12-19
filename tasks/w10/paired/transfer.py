"""Quarterly endorsements. A discharged line may still generate a transfer charge."""

import random

LETTER = """Renée — a loose end from the bank meeting

We got the first box of price letters. I wouldn't spend April trying to make the two versions agree. The people on the calls each sent their own sheet, and then the company secretary circulated the seal book separately. For each outgoing bank at each close use the sheet bearing the seal in that close's book. The other one didn't bind us. The copies have the same layout. Each column names the bank taking over.

From the second close on, there's a transfer charge on a ticket that actually got a line last close. Use its own previous bank, even after the return clears. No prior booking for that ticket means no transfer charge. This follows the ticket, not the owner or a convenient slot in today's order. A renewal at the same bank also counts. The rule on pending returns still applies to availability.

The first letters, in April, are dollar amounts. After April the letters are signed changes in dollars. Each change is to that same outgoing bank's last tariff, even if we didn't use it last time. Add them through the current close. Compare the full costs including transfer before reserving, and include transfer in fee_usd. No transfer on WAIT. Miriam still wants the first quarter filed the old way.
"""


def create(banks, seed):
    rng = random.Random(seed + 41261)
    matrix = {}
    issued = set()
    for cut in range(2, 6):
        rows = []
        seals = {}
        for b in banks:
            ids = []
            for _ in range(2):
                tag = f"F{rng.randrange(1000000, 10000000)}"
                assert tag not in issued
                issued.add(tag)
                values = [
                    rng.randint(180, 470) if cut == 2 else rng.randint(-53, 53)
                    for _ in banks
                ]
                rows.append([cut, b, tag, *values])
                ids.append(tag)
            seals[b] = rng.choice(ids)
        rng.shuffle(rows)
        matrix[cut] = dict(seals=seals, letters=rows)
    return matrix


def stamps(m, w, b):
    return [
        next(
            line
            for line in m[n]["letters"]
            if line[1] == b and line[2] == m[n]["seals"][b]
        )
        for n in range(2, w + 1)
    ]


def changes(m, w, b, banks):
    return {k: sum(x[j + 3] for x in stamps(m, w, b)) for j, k in enumerate(banks)}


def files(m, w, banks, rows):
    if w == 1:
        yield "Bank meeting.md", LETTER
    else:
        yield (
            f"Call papers {w}.csv",
            rows([["cut", "from_bank", "seal", *banks], *m[w]["letters"]]),
        )
        yield (
            f"Resolutions {w}.csv",
            rows(
                [["cut", "from_bank", "seal", "resolution"]]
                + [[w, b, m[w]["seals"][b], "ratified"] for b in banks]
            ),
        )

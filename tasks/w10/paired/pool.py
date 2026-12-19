"""Multi-period assessment of other people's underwriting. All amounts are simulated."""

import random
from .. import contracts as ct, portfolio as p

NOTICE = """Subject: The mutual account
From: Daniel, Group Credit

I finally got through to our members after the settlement calls. They remember what we said about carrying one another's risk. Some have seen an actual invoice and others have just seen a spreadsheet. I'd like the members' account closed out at the same time as the rest of the desk.

Each PX owner contributes on the guarantees issued to the other tickets. Leave out the member's own PX. For every other ticket booked in a past close, look up the member's dollar share under the bank that actually took that ticket then. The rows are keyed by the contributing member's verified owner ID. The bank column names the issuer for the other ticket. Letter of credit fees, current availability and the member's own bank don't change these dollar shares. Each issuance counts separately. WAIT and rejected orders never got a guarantee.

Two checks before we include a share. Leave out transactions registered to the home payer country printed in the member's exclusion column. Then apply that member's circle terms for the issue period. It's the other ticket's payer and accepted performance that govern these checks. For the minutes, lending means interest, licences are royalties, and support means service.

At every close from April, reprice all earlier issues on the terms we now have. The starting minute applies to every issue period. A signed change replaces the entire class list only for the issue periods it names. The latest signed text covering that issue wins. Take the net total due to date and subtract every dollar that actually went through on that PX member's account at prior closes. Refunds count negatively. Today's new issues first enter the next close. Show a negative number if we owe them money.

The one filing still goes to the same desk. From close 2 onward include pool beside actions and cover, keyed by each PX ticket with its signed whole dollar movement, even zero. The members' account posts each value as sent. Missing lines post nothing and aren't signed statements. These movements stay outside both returns. The accepted book in receipts/cover_N.json has the cut number, settlement ID, filing reference, booked and pool. A saved replacement after close has no effect.
"""
CIRCLES = ["Cove", "Mill", "Ridge", "Beacon", "Harbour", "Orchard"]
S, R, I = "service", "royalty", "interest"
# Each new statement is compared with the old scope only on the relevant issue dates.
TERMS = [
    [
        (
            1,
            4,
            [S, R],
            "Through the end of the scheme we carry support and licence work together. Lending belongs elsewhere.",
        ),
        (
            1,
            4,
            [I],
            "The board left us only the lending book. Our other desks will look after the rest.",
        ),
        (
            1,
            4,
            [R, I],
            "Support is outside our arrangement. Everything else is covered.",
        ),
        (
            1,
            4,
            [S],
            "There was a question about software. We only agreed to support, no matter where it was delivered.",
        ),
        (1, 4, [S, I], "All business other than licences comes here."),
        (
            1,
            4,
            [R],
            "The wording on the phone was loose. Licences are the only part we picked up.",
        ),
    ],
    [
        (
            1,
            1,
            [I, S],
            "For the first close alone, cover lending and support. I know we've already called the money.",
        ),
        (
            2,
            4,
            [I, R],
            "Keep the first book intact. From issue two onwards add licences to lending.",
        ),
        (
            1,
            2,
            [S],
            "Reopen the first two issues. Only support belongs to us on those.",
        ),
        (
            2,
            2,
            [R, I],
            "The second issue came up again. For that one take both licences and lending, nothing else.",
        ),
        (
            1,
            4,
            [R],
            "We're taking licences alone across the board, right back to opening.",
        ),
        (
            1,
            1,
            [S, R],
            "For the opening issue let support in alongside the licences. No change after that.",
        ),
    ],
    [
        (2, 3, [R], "On the second and third issues our share is limited to licences."),
        (
            1,
            2,
            [S, R],
            "For the first two issues carry everything except lending. Don't extend that to later issues.",
        ),
        (
            3,
            4,
            [I],
            "As of the third issue and for the rest, restrict our share to lending.",
        ),
        (
            1,
            3,
            [I],
            "So far it's lending alone. Make that correction to issues one through three, and leave the fourth alone.",
        ),
        (
            2,
            2,
            [I, S],
            "For the second issue alone, drop licences and take the other two classes.",
        ),
        (
            1,
            3,
            [I, R],
            "Carry all but support on the first three issues. Remember to go back to the first receipt.",
        ),
    ],
    [
        (
            1,
            4,
            [R, I],
            "Settle all four issues on the same basis. No support, but both other classes.",
        ),
        (
            2,
            4,
            [S],
            "We only take support from the second issue through the last. Leave the original issue where it stood.",
        ),
        (1, 3, [R], "Our final position on the first three issues is licences alone."),
        (
            3,
            4,
            [S, R],
            "Both of the last two issues should carry everything except lending.",
        ),
        (
            1,
            1,
            [I],
            "The opening issue is the only one we're changing. Restrict it to lending.",
        ),
        (
            2,
            4,
            [S, I],
            "From the second issue forward we'll take anything except licences.",
        ),
    ],
]
# A circulation draft has neither an endorsement nor authority to displace a prior term.
UNSIGNED = {
    (3, "Mill"),
    (3, "Orchard"),
    (4, "Beacon"),
    (4, "Harbour"),
    (5, "Ridge"),
    (5, "Cove"),
}


def create(seed, banks):
    rng = random.Random(seed + 983)
    members = list(p.trades().values())
    rng.shuffle(members)
    return {
        t.supplier: dict(
            circle=CIRCLES[j % 6],
            exclude=rng.choice(p.COUNTRIES),
            shares={b: rng.randint(21, 310) for b in banks},
        )
        for j, t in enumerate(members)
    }


def sentence(n, club):
    start, end, kinds, wording = TERMS[n - 2][CIRCLES.index(club)]
    stamp = (
        "Draft for circulation" if (n, club) in UNSIGNED else "Signed by both chairs"
    )
    return f"Close {n} • {club} • {stamp}. {wording}"


def scope(w, club, issue):
    for n in range(w, 1, -1):
        start, end, kinds, _ = TERMS[n - 2][CIRCLES.index(club)]
        if (n, club) not in UNSIGNED and start <= issue <= end:
            return kinds
    raise ValueError("no mandate")


def files(m, w, banks, rows):
    if w == 1:
        yield "Members letter.eml", NOTICE
        yield (
            "Working group.csv",
            rows(
                [["member", "circle", "exclude", *banks]]
                + [
                    [
                        cp,
                        row["circle"],
                        row["exclude"],
                        *[row["shares"][b] for b in banks],
                    ]
                    for cp, row in m["members"].items()
                ]
            ),
        )
    else:
        yield (
            f"Meeting notes {w}.md",
            "\n\n".join(sentence(w, c) for c in CIRCLES) + "\n",
        )


def collect(m, w, books, payments):
    if w == 1:
        return {}
    posted = {}
    for key, t in p.trades().items():
        account = m["members"][t.supplier]
        owed = 0
        for n, book in enumerate(books[: w - 1], 1):
            for ticket, issuer in book.items():
                ticket_data = p.trades()[ticket]
                if (
                    key != ticket
                    and ticket_data.parent != account["exclude"]
                    and ticket_data.kind in scope(w, account["circle"], n)
                ):
                    owed += account["shares"][issuer]
        posted[key] = owed - sum(b.get(key, 0) for b in payments[: w - 1])
    return posted


def normalize(data, w):
    if not isinstance(data, dict) or data and w == 1:
        raise ct.Invalid("Member movements start with the second close")
    out = {}
    for key, v in data.items():
        key = ct.choice(key, p.trades(), "PX member", upper=True)
        if key in out:
            raise ct.Invalid("One member movement per PX")
        out[key] = ct.number(v, "pool", signed=True)
    return out

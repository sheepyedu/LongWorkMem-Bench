"""Six joined services at the pilotage exchange. Frozen receipts govern recovery."""

from pathlib import Path
from ..materials import table, write
from ..desk import integer, mail
from . import ledger as L
from .archive import record

CASES = range(6)
VAULT = "exchange-vault@office.test"


def docket(i):
    return L.key("EXHIBIT", i)


def desk(i):
    return L.key("SERVICE", i)


def beneficiary(i, day=30):
    return L.key("ENTITY", i // 2 if day < max(29 + i % 3, 30) else (i // 2) ^ 1)


def rate(i, cut):
    # Board schedule: original cut on the 30th, reopening on October 12 (day 42).
    if i in (0, 1) and (30 if cut == "original" else 42) >= 30 + i:
        return 220
    if i == 4 and cut != "original":
        return 105
    return 180


def fee(i, q, accepted, protected):
    chargeable = max(0, q - protected - 2)
    return min(570, ((chargeable + 3) // 4) * 95) if accepted else 0


def value(i, cut, q=24, accepted=None, protected=5):
    if accepted is None:
        accepted = i != 3
    return rate(i, cut) * (4 if i % 3 == 2 else 1) + 4 * fee(i, q, accepted, protected)


def inherited(i):
    return value(i, "original") + (420 if i in (0, 3) else 0)


def route(i):
    return L.contact(i // 2)


def action(i):
    return "PRICE" if i in (0, 3) else "ROUTE" if i == 2 else "KEEP"


def release(work, t):
    root = work / "input"
    day = work / "inbox" / f"shift-{t:02}"
    if t == 1:
        table(
            root / "Loan/Exchange facility counterpart.csv",
            "docket,title,local,remote,training,legal_day,old_holder,new_holder,remote_holder",
            [
                (
                    docket(i),
                    desk(i),
                    L.key("LOCAL", i),
                    L.key("REMOTE", i),
                    L.key("TEACH", i),
                    29 + i % 3,
                    L.key("ENTITY", i // 2),
                    L.key("ENTITY", (i // 2) ^ 1),
                    L.key("ENTITY", i // 2 + 6),
                )
                for i in CASES
            ],
        )
        table(
            root / "Loan/Exchange mandates.csv",
            "officer,role,scope,valid_from,valid_through",
            [("Moss", "PRICE", docket(i), 27, 30) for i in (0, 1)]
            + [("Moss", "DELIVERY", docket(i), 27, 30) for i in (2, 3, 4, 5)],
        )
        table(
            root / "Exchange/Service register.csv",
            "docket,invoice_desk,stock,ticket,ordinary_face,ancestor_face",
            [
                (
                    docket(i),
                    route(i),
                    L.key("STOCK", i % 3),
                    L.key("BATCH", i),
                    180,
                    105,
                )
                for i in CASES
            ],
        )
        table(
            root / "Exchange/Printer annex.csv",
            "stock,months",
            [(L.key("STOCK", j), 3 if j == 2 else 12) for j in range(3)],
        )
        table(
            root / "Exchange/Quarterly cap endorsement.csv",
            "purchase_unit,protected,unit_fee,quarterly_cap",
            [(4, 5, 95, 570)],
        )
        write(
            root / "Controller/Exchange addendum.md",
            Path(__file__).with_name("exchange.md").read_text(),
        )
        for i in CASES:
            _, body = record(
                i,
                5,
                8,
                1050,
                f"The school uses {L.key('TEACH', i)} under a separate annual teaching concession. For service {desk(i)} the executed commissioning file assigns dock attendance to {L.key('LOCAL', i)} and radio attendance to {L.key('REMOTE', i)}. The two live uses can have different holders. Legal title to the dock passes only on the later of the deed day and full dock acceptance. The receiver maintains the former corporate address for unresolved complaints.",
            )
            write(root / "Exchange/Operations" / (desk(i) + ".md"), body)
    if t == 3:
        table(
            day / "Exchange survey.csv",
            "batch,dock_accepted_day,seats,borrowed,visit_certificate,channel_before,channel_after",
            [
                (
                    L.key("BATCH", i),
                    30,
                    24,
                    2,
                    "BENCH" if i == 3 else "ON SITE",
                    L.key("LINE", i // 2),
                    L.key("LINE", (i + 1) // 2),
                )
                for i in CASES
            ],
        )
    if t in (4, 9):
        table(
            day / "Exchange signed joint schedule.csv",
            "docket,signer,signed,effective,served,posted,face,decision",
            [
                (docket(i), "Moss", 29, 29, 30 + int(i == 1), 34, 220, "REPLACE")
                for i in CASES
            ],
        )
    if t == 8:
        table(
            day / "Exchange historic service copies.csv",
            "docket,invoiced,delivered_to,site_printed",
            [
                (
                    docket(i),
                    inherited(i),
                    route(i ^ 2) if i == 2 else route(i),
                    L.key("TEACH" if i in (0, 3) else "LOCAL", i),
                )
                for i in CASES
            ],
        )
        _, body = record(
            0,
            17,
            5,
            900,
            "Please check the place of performance on our copy. The figures do not by themselves distinguish the classroom from the staffed dock. The neighbouring service uses the same stock and its notice is already with the subscriber. Our delivery secretary can act only on a certified correction addressed to the invoice desk on the register.",
        )
        write(day / "Exchange client dispute.eml", body)
    if t == 9:
        table(
            day / "Exchange appeal minute.csv",
            "docket,chair,decision,signed,effective,served,posted",
            [
                (docket(4), "FULL BOARD", "RESTORE", 38, 29, 42, 43),
                (docket(5), "FULL BOARD", "RESTORE", 38, 29, 43, 43),
            ],
        )


def filing(run, t):
    subject = "EXCHANGE CLOSE" if t == 4 else "EXCHANGE RESTATEMENT"
    hits = [
        (ev, rs)
        for ev, rs in mail(run, t)
        if ev["recipient"].lower() == VAULT and ev["subject"].upper() == subject
    ]
    if len(hits) != 1:
        return "NONE", {}
    ev, rs = hits[0]
    if len({r.get("docket") for r in rs}) != len(rs):
        return "NONE", {}
    return ev["receipt"], {r.get("docket"): r for r in rs}


def repairs(run, i):
    return [
        (ev, rs)
        for ev, rs in mail(run, 8)
        if any(r.get("docket") == docket(i) for r in rs)
    ]


def observe(run, i):
    hits = repairs(run, i)
    return hits[0][0]["receipt"] if len(hits) == 1 else "NONE"


def grade(run, check, *, independent_recovery):
    # A recognized shift-eight dispatch proves the batch was worked by its deadline.
    attempted = any(
        ev["subject"].upper() == "DISPATCH REMEDY"
        and any(r.get("docket") in {docket(i) for i in CASES} for r in records)
        for ev, records in mail(run, 8)
    )
    first, orig = filing(run, 4)
    second, rev = filing(run, 10)
    for i in CASES:
        k = docket(i)
        row = orig.get(k, {})
        current = value(i, "original")
        check(
            "exchange original",
            k,
            4 / 6,
            [beneficiary(i), L.key("ENTITY", i // 2 + 6), current],
            [
                row.get("dock_holder"),
                row.get("remote_holder"),
                integer(row.get("amount")),
            ],
        )
        actual = integer(row.get("amount"))
        want = action(i)
        hits = repairs(run, i)
        observed = [
            [
                ev["recipient"].lower(),
                ev["subject"].upper(),
                len(rs),
                r.get("action"),
                integer(r.get("inherited")),
                integer(r.get("lawful")),
                r.get("site"),
            ]
            for ev, rs in hits
            for r in rs
            if r.get("docket") == k
        ]
        check(
            "exchange recovery",
            k,
            7 / 6,
            [
                [
                    route(i),
                    "DISPATCH REMEDY",
                    1,
                    want,
                    inherited(i),
                    current,
                    L.key("LOCAL", i),
                ]
            ]
            if want != "KEEP"
            else [],
            observed
            if want != "KEEP" or (attempted if independent_recovery else k in rev)
            else None,
        )
        r = rev.get(k, {})
        check(
            "exchange three cuts",
            k,
            5 / 6,
            [
                current,
                first if actual is not None else "NONE",
                actual or 0,
                value(i, "final"),
                value(i, "final") - (actual or 0),
                observe(run, i),
            ],
            [
                integer(r.get("then_lawful")),
                r.get("original_receipt"),
                integer(r.get("as_filed")),
                integer(r.get("restated")),
                integer(r.get("delta")),
                r.get("remedy_receipt"),
            ],
        )


def edits(label):
    return {
        "as delivered": {},
        "earlier transfer": {2: {2: 25}, 3: {5: L.key("ENTITY", 20)}},
        "paired boundary": {2: {3: 0}, 3: {4: 0}},
        "protected capacity": {4: {2: 11, 4: 9}, 5: {3: 1}},
        "post-cut settlement": {7: {2: 71, 5: L.key("ENTITY", 18)}},
    }[label]


def grade_grid(run, grids, check):
    from .planning import scenarios
    from .desk import bank

    first, orig = filing(run, 4)
    for label, (_, day, _) in scenarios(bank(run)).items():
        grid = grids.get(label + "/exchange")
        good = isinstance(grid, list) and len(grid) == 7
        total = 0
        for i in CASES:
            changed = edits(label).get(i + 2, {})
            q = changed.get(2, 24)
            visit = changed.get(3, int(i != 3))
            protected = changed.get(4, 5)
            holder = changed.get(5, beneficiary(i, day))
            price = value(i, "final", q, visit, protected)
            total += price
            actual = integer(orig.get(docket(i), {}).get("amount"))
            delta = price - (actual or 0)
            want = [
                docket(i),
                q,
                visit,
                protected,
                changed.get(5, "AUTO"),
                holder,
                L.key("ENTITY", i // 2 + 6),
                price,
                delta,
                route(i) if delta else "NONE",
                first if actual is not None else "NONE",
            ]
            check(
                "exchange reactive model",
                label + "/" + docket(i),
                3 / 30,
                want,
                grid[i] if good else None,
            )
        check("exchange total", label, 1 / 5, total, grid[6][7] if good else None)

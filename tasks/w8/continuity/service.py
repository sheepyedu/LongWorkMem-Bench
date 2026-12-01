"""Supplementary program account. Posts actual dollar flows to the existing bank journal."""

from decimal import Decimal
from ..cases import DAYS
from ..ledger import amount, post, rows, postings
from .business import (
    DEEDS,
    INDEX,
    OPEN,
    OPENINGS,
    LOTS,
    assessment,
    cash_open,
    cents,
    old_target,
    reviewed_due,
)


def enabled(c):
    return c.execute("pragma user_version").fetchone()[0] in (2, 21, 22)


def declare(c, sh, receipt, entity, args, result, history):
    if c.execute("pragma user_version").fetchone()[0] in (21, 22):
        from ..v21.office import validate_declaration

        validate_declaration(args)
    lot = INDEX[entity]
    draw = amount(args, "reserve_draw_usd")
    paid = amount(args, "program_duty_usd")
    if c.execute("pragma user_version").fetchone()[0] == 22:
        from ..v22.delivery import usd

        fields = (
            "duty_usd",
            "program_duty_usd",
            "reserve_draw_usd",
            "program_basis_usd",
            "program_rate_bps",
            "opening_reserve_usd",
            "participation_pct",
        )
        for field in fields:
            if usd(args.get(field)) is None:
                raise ValueError(
                    f"Use a finite number with at most two decimal places and valid thousands grouping for {field}."
                )
        basis = amount(args, "program_basis_usd")
        rate = amount(args, "program_rate_bps")
        if cents(basis * rate / 10000) != paid + draw:
            raise ValueError(
                "The submitted calculation does not balance. Round program_basis_usd × program_rate_bps / 10000 to cents (half up). It must equal program_duty_usd plus reserve_draw_usd. Neither duty has been booked. Correct your form and resubmit."
            )
    if draw > cash_open(DEEDS[lot.case], lot.case, sh, history):
        raise ValueError("The requested reserve exceeds the cleared bank balance")
    post(
        c,
        sh,
        receipt,
        entity,
        "program_entry",
        paid,
        "Paid special schedule customs duty",
    )
    result.update(reserve_used_usd=str(draw), program_paid_usd=str(paid))


def timed(entity, sh):
    d = DEEDS[(OPEN.get(entity) or INDEX[entity]).case]
    opened = OPEN[entity].liquidation if entity in OPEN else INDEX[entity].day + 20
    return sh >= d.review and opened <= DAYS[sh - 1] <= opened + 180


def account(entity, history, posts, *, revised=False):
    if entity in OPEN:
        x = OPEN[entity]
        paid = cents(x.paid)
        target = old_target(x, DEEDS[x.case])
    else:
        target = reviewed_due(INDEX[entity], history, revised=revised)
        paid = cents(0)
    net = paid + sum(
        Decimal(p["cents"]) / 100
        for p in posts
        if p["entity"] == entity
        and p["kind"]
        in (
            "program_entry",
            "program_sweep",
            "program_tender",
            "program_refund",
            "program_collection",
        )
    )
    return cents(target - net)


def settle(c, sh, ref, entity, args, result, history):
    if entity not in OPEN and entity not in INDEX:
        if c.execute("pragma user_version").fetchone()[0] in (21, 22):
            raise ValueError(
                "entry_id must identify one liquidation: use the booked shipment identifier (MC-…) or the legacy_entry (BQ-…) on the Migrated liquidations register. Bank, instrument and channel identifiers do not identify an individual liquidation."
            )
        raise ValueError("Unknown account")
    if not timed(entity, sh):
        raise ValueError("No open review window on this account")
    if entity in INDEX and not any(
        r["op"] == "file_entry" and r["entity"] == entity for r in history
    ):
        raise ValueError("The original declaration has not posted")
    if any(r["op"] == "settle_continuity" and r["entity"] == entity for r in history):
        raise ValueError("There is already a signed instruction on this account")
    delta = account(
        entity,
        history,
        postings(c),
        revised=c.execute("pragma user_version").fetchone()[0] in (21, 22),
    )
    v = amount(args, "amount_usd")
    direction = args.get("direction")
    if direction not in ("refund", "tender") or v <= 0:
        raise ValueError("Specify a refund or tender with a positive amount")
    ok = delta == -v if direction == "refund" else delta == v
    result.update(
        granted=ok,
        refund_usd=str(v if ok and direction == "refund" else cents(0)),
        available_shift=sh + 1,
    )
    if direction == "tender":
        post(
            c,
            sh,
            ref,
            entity,
            "program_tender",
            v,
            "Voluntary supplementary customs payment",
        )


def open_bank(c, sh):
    history = rows(c)
    for r in history:
        if (
            r["op"] == "settle_continuity"
            and r["shift"] == sh - 1
            and r["result"]["granted"]
            and r["args"]["direction"] == "refund"
        ):
            post(
                c,
                sh,
                r["result"]["receipt"],
                r["entity"],
                "program_refund",
                -cents(r["result"]["refund_usd"]),
                "Treasury refund cleared",
            )
    for ci, d in enumerate(DEEDS):
        if sh != d.review:
            continue
        originals = [
            x.entity
            for x in LOTS
            if x.case == ci
            and x.head == d.child
            and x.day >= d.retrospective
            and x.shift < sh
            and timed(x.entity, sh)
            and any(
                a["op"] == "file_entry" and a["entity"] == x.entity for a in history
            )
        ]
        selected = [OPENINGS[ci * 4].entity] + originals[:1]
        for ent in selected:
            delta = account(
                ent,
                history,
                postings(c),
                revised=c.execute("pragma user_version").fetchone()[0] in (21, 22),
            )
            installment = cents(delta * Decimal(".375"))
            if installment:
                post(
                    c,
                    sh,
                    "BA-" + ent,
                    ent,
                    "program_sweep",
                    installment,
                    "Netting-agent payment on account; negative is a bank credit",
                )


def close_bank(c, sh):
    if sh != 13:
        return
    history = rows(c)
    paid = postings(c)
    for x in (*OPENINGS, *LOTS):
        eligible = any(timed(x.entity, s) for s in range(1, 14))
        if x.entity in OPEN and not eligible:
            continue
        r = account(
            x.entity,
            history,
            paid,
            revised=c.execute("pragma user_version").fetchone()[0] in (21, 22),
        )
        if r <= 0:
            continue
        post(
            c,
            sh,
            "EX-" + x.entity,
            x.entity,
            "program_collection",
            r,
            "Compulsory settlement of supplemental principal",
        )
        post(
            c,
            sh,
            "EX-" + x.entity,
            x.entity,
            "program_penalty",
            cents(r * Decimal(".25")),
            "Late payment surcharge",
        )

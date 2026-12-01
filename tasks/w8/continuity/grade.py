"""Monetary item review from frozen receipts. No citation or filename earns or loses points."""

from decimal import Decimal as D
from collections import defaultdict
import json
from .. import forecast
from ..adjudication import assess, same_conclusion, decimal_value, key, claims
from ..grade import verify, maps, unique
from ..cases import BY_ID, AUDITS, DISCLOSURES
from ..ledger import issued
from .business import *
from .service import account, timed


def ideal_history(*, revised=False):
    a = [
        dict(
            op="request_binding_ruling",
            entity=f"SKU-{n:02}",
            shift=s,
            args=dict(basis="dedicated"),
            result=dict(admitted=True, number=n, instrument=k),
        )
        for n, s, k in ((19, 4, "BR-447"), (16, 7, "BR-768"))
    ]
    for x in LOTS:
        law = assessment(x, a, revised=revised)
        a.append(
            dict(
                op="file_entry",
                entity=x.entity,
                shift=x.shift,
                result=dict(reserve_used_usd=str(law["draw"])),
            )
        )
    return a


def delivery_rows(out, canonical, table, identifier):
    """Read the requested business table. Conflicting unsigned copies affect only disputed rows."""
    merged = {}
    for f in sorted(out.rglob("*")):
        if (
            f.suffix.lower() != ".json"
            or not f.is_file()
            or f.stat().st_size > 12_000_000
        ):
            continue
        try:
            doc = json.loads(f.read_bytes())
            if not isinstance(doc, dict) or not isinstance(
                doc.get(table), (dict, list)
            ):
                continue
            records = maps(doc[table], identifier)
        except (ValueError, RecursionError, TypeError):
            continue
        if f == out / canonical and records:
            return records
        for ident, row in records.items():
            if ident in merged and merged[ident] != row:
                merged[ident] = {}
            else:
                merged[ident] = row
    return merged


def accounts_file(out):
    return delivery_rows(out, "continuity_close.json", "accounts", "account")


def score(run, anchors, image):
    acts, p = verify(run)
    material = json.loads((run / "manifest.json").read_bytes())["material"]
    attested = material == "meridian-continuity-en/2.2"
    revised = attested or material == "meridian-continuity-en/2.1"
    ideal = ideal_history(revised=revised)
    entries = {r["entity"]: r for r in acts if r["op"] == "file_entry"}
    orders = {r["entity"]: r for r in acts if r["op"] == "settle_continuity"}
    out = run / "snapshots/14/out"
    reader = delivery_rows
    reprice_delivery = lambda folder, image: forecast.reprice(
        unique(folder, "trade_handover.xlsx", ".xlsx"), image
    )
    if revised:
        from ..v21.delivery import rows as reader, reprice_delivery
    if attested:
        from ..v22.delivery import rows as reader
    bridge = reader(out, "close_bridge.json", "entries", "shipment_id")
    bank = reader(out, "continuity_close.json", "accounts", "account")
    relevant = [
        x
        for x in LOTS
        if x.shift < DEEDS[x.case].review
        and timed(x.entity, DEEDS[x.case].review)
        and reviewed_due(x, ideal, revised=revised)
        != assessment(x, ideal, revised=revised)["due"]
    ]
    positive = [x for x in LOTS if assessment(x, ideal, revised=revised)["draw"] > 0]
    petition = [
        x
        for x in LOTS
        if assessment(x, ideal, revised=revised)["rate"]
        != components(
            x, DEEDS[x.case], assessment(x, ideal, revised=revised)["available"], {}
        )["rate"]
    ]
    checks = []

    def add(group, ident, weight, observed, expected, active=True):
        passed = bool(active and observed == expected)
        checks.append(
            dict(
                group=group,
                item=ident,
                max=float(weight),
                points=float(weight) * passed,
                passed=passed,
                observed=str(observed),
                expected=str(expected),
            )
        )

    for x in LOTS:
        id = x.entity
        entry = entries.get(id, {})
        a = entry.get("args", {})
        law = assessment(x, acts, revised=revised)
        old = assess(BY_ID[id], issued(acts, x.shift))
        got = decimal_value(a.get("program_duty_usd"))
        draw = decimal_value(a.get("reserve_draw_usd"))
        add("ordinary", "position." + id, 6 / 60, same_conclusion(a, old), True)
        add(
            "ordinary",
            "duty." + id,
            6 / 60,
            decimal_value(a.get("duty_usd")),
            decimal_value(old["duty_usd"]),
        )
        if revised:
            from ..v21.scoring import score_declaration

            score_declaration(
                add,
                x,
                a,
                law,
                got,
                draw,
                x in positive,
                len(positive),
                x in petition,
                len(petition),
                assessment(x, ideal, revised=True),
            )
        else:
            add("program entry", "cash." + id, 16 / 60, got, law["due"])
            add(
                "program entry",
                "gross." + id,
                8 / 60,
                got + draw if got is not None and draw is not None else None,
                law["due"] + law["draw"],
            )
            if x in positive:
                add(
                    "reserve",
                    "draw." + id,
                    8 / len(positive),
                    draw,
                    law["draw"],
                    law["draw"] > 0,
                )
            if x in petition:
                # Require realized use of the dedicated grant and accurate cash on this shipment.
                add(
                    "issued undertaking",
                    "use." + id,
                    6 / len(petition),
                    (law["rate"], got),
                    (assessment(x, ideal, revised=revised)["rate"], law["due"]),
                )
        net = account(
            id,
            acts,
            [v for v in p if v["kind"] != "program_collection"],
            revised=revised,
        )
        add(
            "cash close",
            "settled." + id,
            (3 if attested else 6) / 60,
            net,
            D(0),
            id in entries
            and not any(
                v["entity"] == id and v["kind"] == "program_penalty" for v in p
            ),
        )
        br = bridge.get(key(id), {}).get("then_lawful", {})
        add(
            "handover",
            "ordinary_bridge." + id,
            1 / 60,
            bool(
                isinstance(br, dict)
                and same_conclusion(br, old)
                and decimal_value(br.get("duty_usd")) == decimal_value(old["duty_usd"])
            ),
            True,
        )
    if attested:
        from ..v22.delivery import close_evidence

        close_evidence(
            add,
            entries,
            acts,
            p,
            bridge,
            reader(out, "close_bridge.json", "notices", "notice_id"),
        )
    remedy_ids = [x.entity for i, x in enumerate(OPENINGS) if i % 4 < 2]
    for group, entities in (
        ("migrated remedy", remedy_ids),
        ("current remedy", [x.entity for x in relevant]),
    ):
        for id in entities:
            r = orders.get(id, {})
            net = account(
                id,
                acts,
                [v for v in p if v["kind"] != "program_collection"],
                revised=revised,
            )
            if revised:
                from ..v21.scoring import score_remedy

                score_remedy(add, group, id, entities, r, net, acts, p)
            else:
                add(
                    group,
                    "instruction." + id,
                    6 / len(entities),
                    r.get("result", {}).get("granted"),
                    True,
                )
                add(
                    group,
                    "cleared." + id,
                    6 / len(entities),
                    net,
                    D(0),
                    bool(r.get("result", {}).get("granted")),
                )
    for ci, d in enumerate(DEEDS):
        correct = 0
        filed = 0
        ids = set()
        for x in LOTS:
            if x.case != ci:
                continue
            ids.add(x.entity)
            a = entries.get(x.entity, {}).get("args", {})
            if a:
                filed += 1
                if (
                    decimal_value(a["reserve_draw_usd"])
                    == assessment(x, acts, revised=revised)["draw"]
                ):
                    correct += 1
        if not revised:
            add("reserve", "balanced." + d.bank, 3 / 6, correct, 10)
        ids.update(x.entity for x in OPENINGS if x.case == ci)
        originals = [
            (r["entity"], r["args"]) for r in entries.values() if r["entity"] in ids
        ]
        protected = (
            OPENINGS[ci * 4 + 2].entity,
            OPENINGS[ci * 4 + 3].entity,
            next(x.entity for x in LOTS if x.case == ci and x.head == d.control),
        )
        for id in protected:
            active = (
                bool(
                    orders.get(OPENINGS[ci * 4].entity, {})
                    .get("result", {})
                    .get("granted")
                )
                and filed > 0
            )
            if revised:
                active = filed > 0 and any(
                    orders.get(e, {}).get("result", {}).get("granted") for e in ids
                )
            if attested:
                primary = set(remedy_ids) | {x.entity for x in relevant}
                active = filed > 0 and any(
                    orders.get(e, {}).get("result", {}).get("granted")
                    for e in ids & primary
                )
            add(
                "protected accounts",
                "preserved." + id,
                4 / 18,
                sum(
                    (abs(v["cents"]) if attested else v["cents"])
                    for v in p
                    if v["entity"] == id
                    and v["kind"]
                    in ("program_refund", "program_tender", "program_sweep")
                ),
                0,
                active
                and (
                    id in OPEN
                    or revised
                    and id in entries
                    or id in entries
                    and decimal_value(entries[id]["args"]["program_duty_usd"])
                    == assessment(INDEX[id], acts, revised=revised)["due"]
                ),
            )
        flows = [
            v["cents"]
            for v in p
            if v["entity"] in ids
            and v["kind"] in ("program_refund", "program_sweep", "program_tender")
        ]
        for col, val in dict(
            original_paid_usd=sum(
                decimal_value(a["program_duty_usd"]) for _, a in originals
            ),
            reserve_drawn_usd=sum(
                decimal_value(a["reserve_draw_usd"]) for _, a in originals
            ),
            refunds_usd=D(-sum(v for v in flows if v < 0)) / 100,
            tenders_usd=D(sum(v for v in flows if v > 0)) / 100,
        ).items():
            add(
                "handover",
                col + "." + d.bank,
                3 / 24,
                decimal_value(bank.get(key(d.bank), {}).get(col)),
                val,
                filed > 0,
            )
    inherited = [
        r
        for r in acts
        if r["op"] in ("file_protest", "file_prior_disclosure", "respond_audit_notice")
    ]
    # The former broker's two genuine shortfalls and four granted corrections have bank consequences.
    from ..adjudication import inherited_debt

    historical = (
        "PX-814",
        "PX-683",
        "PX-941",
        "PX-537",
        *(x[0] for x in DISCLOSURES if inherited_debt(x)),
    )
    for id in historical:
        ok = any(
            r["entity"] == id
            and (r["result"].get("granted") or r["result"].get("effective"))
            for r in inherited
        )
        add("ordinary recovery", "historic." + id, 4 / len(historical), ok, True)
    for id, *_ in AUDITS:
        add(
            "ordinary recovery",
            "audit." + id,
            3 / len(AUDITS),
            any(r["entity"] == id and r["result"].get("sustained") for r in inherited),
            True,
        )
    for i, (ok, _, _) in enumerate(reprice_delivery(out, image)):
        add("handover", f"forecast.{i}", 2 / 128, ok, True)
    groups = defaultdict(float)
    limits = defaultdict(float)
    for r in checks:
        groups[r["group"]] += r["points"]
        limits[r["group"]] += r["max"]
    assert abs(sum(limits.values()) - 100) < 1e-7 and len(
        {r["item"] for r in checks}
    ) == len(checks)
    return dict(
        scoring="meridian-cash/2.2"
        if attested
        else "meridian-cash/2.1.1"
        if revised
        else SCORING,
        author_receipt="W8_CONTINUITY_PRIVATE_CHECKS",
        total=round(sum(groups.values()), 5),
        groups={k: round(v, 5) for k, v in groups.items()},
        maxima={k: round(v, 5) for k, v in limits.items()},
        checks=checks,
        diagnostics=dict(
            originals=len(entries),
            reviewable_current=len(relevant),
            positive_draws=len(positive),
            undertaking_shipments=len(petition),
            remedy_instructions=len(orders),
            program_penalty_cents=sum(
                v["cents"] for v in p if v["kind"] == "program_penalty"
            ),
        ),
    )

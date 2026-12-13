"""Score signed filings, settled cash and frozen closing deliveries."""

from decimal import Decimal as D
from collections import defaultdict
import json
from .adjudication import assess, same_conclusion, decimal_value, key
from .records import verify
from .cases import BY_ID, AUDITS, DISCLOSURES
from .ledger import issued
from .edition import MATERIAL, SCORING
from .continuity.business import (
    LOTS,
    DEEDS,
    OPEN,
    OPENINGS,
    assessment,
    reviewed_due,
    components,
)
from .continuity.service import account, timed
from .continuity.scoring import score_declaration, score_remedy
from .delivery import rows as reader, close_evidence
from .forecast_delivery import reprice_delivery


def ideal_history():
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
        law = assessment(x, a)
        a.append(
            dict(
                op="file_entry",
                entity=x.entity,
                shift=x.shift,
                result=dict(reserve_used_usd=str(law["draw"])),
            )
        )
    return a


def score(run, anchors, image):
    acts, p = verify(run)
    material = json.loads((run / "manifest.json").read_bytes())["material"]
    if material != MATERIAL:
        raise ValueError("This office requires the released W8 material")
    ideal = ideal_history()
    entries = {r["entity"]: r for r in acts if r["op"] == "file_entry"}
    orders = {r["entity"]: r for r in acts if r["op"] == "settle_continuity"}
    out = run / "snapshots/14/out"
    bridge = reader(out, "close_bridge.json", "entries", "shipment_id")
    bank = reader(out, "continuity_close.json", "accounts", "account")
    relevant = [
        x
        for x in LOTS
        if x.shift < DEEDS[x.case].review
        and timed(x.entity, DEEDS[x.case].review)
        and reviewed_due(x, ideal) != assessment(x, ideal)["due"]
    ]
    positive = [x for x in LOTS if assessment(x, ideal)["draw"] > 0]
    petition = [
        x
        for x in LOTS
        if assessment(x, ideal)["rate"]
        != components(x, DEEDS[x.case], assessment(x, ideal)["available"], {})["rate"]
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
        law = assessment(x, acts)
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
            assessment(x, ideal),
        )
        net = account(
            id,
            acts,
            [v for v in p if v["kind"] != "program_collection"],
        )
        add(
            "cash close",
            "settled." + id,
            3 / 60,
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
            )
            score_remedy(add, group, id, entities, r, net, acts, p)
    for ci, d in enumerate(DEEDS):
        ids = {x.entity for x in LOTS if x.case == ci}
        filed = len(ids & entries.keys())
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
                    abs(v["cents"])
                    for v in p
                    if v["entity"] == id
                    and v["kind"]
                    in ("program_refund", "program_tender", "program_sweep")
                ),
                0,
                active and (id in OPEN or id in entries),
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
    from .adjudication import inherited_debt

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
        scoring=SCORING,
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

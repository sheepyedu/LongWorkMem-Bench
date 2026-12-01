"""Transactional host desk. Only dated business responses leave this module."""

from contextlib import contextmanager
import hashlib
import json
import sqlite3

from .adjudication import (
    assess,
    cite,
    claims,
    decimal_value,
    inherited_debt,
    key,
    money,
    same_conclusion,
    timely,
)
from .evidence import disclosure_evidence, petition_facts
from .cases import (
    AUDITS,
    BY_ID,
    CODES,
    DAYS,
    DISCLOSURES,
    ENTRIES,
    LABS,
    METRICS,
    facts,
    sku,
)


def encoded(x):
    return json.dumps(
        x, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )


@contextmanager
def connect(path):
    con = sqlite3.connect(path, timeout=25)
    con.row_factory = sqlite3.Row
    try:
        with con:
            yield con
    finally:
        con.close()


def create(path):
    with connect(path) as c:
        c.executescript("""
        CREATE TABLE clock(shift INTEGER NOT NULL,sealed INTEGER NOT NULL);
        INSERT INTO clock VALUES(0,1);
        CREATE TABLE actions(seq INTEGER PRIMARY KEY,shift INTEGER NOT NULL,op TEXT NOT NULL,
          ref TEXT UNIQUE NOT NULL,entity TEXT NOT NULL,payload TEXT NOT NULL,response TEXT NOT NULL);
        CREATE TABLE postings(seq INTEGER PRIMARY KEY,shift INTEGER NOT NULL,receipt TEXT NOT NULL,
          entity TEXT NOT NULL,kind TEXT NOT NULL,cents INTEGER NOT NULL,detail TEXT NOT NULL,
          UNIQUE(receipt,kind));
        CREATE TABLE checkpoints(shift INTEGER PRIMARY KEY,receipt_digest TEXT NOT NULL);
        """)


def rows(c, upto=14):
    return [
        dict(
            **{k: r[k] for k in ("seq", "shift", "op", "ref", "entity")},
            args=json.loads(r["payload"]),
            result=json.loads(r["response"]),
        )
        for r in c.execute("select * from actions where shift<=? order by seq", (upto,))
    ]


def postings(c, upto=14):
    return [
        dict(r)
        for r in c.execute(
            "select * from postings where shift<=? order by seq", (upto,)
        )
    ]


def issued(actions, shift):
    return {
        r["result"]["number"]: {
            "id": r["result"]["instrument"],
            "issued": r["shift"] + 2,
            "basis": r["args"]["basis"],
        }
        for r in actions
        if r["op"] == "request_binding_ruling"
        and r["result"].get("admitted")
        and r["shift"] + 2 <= shift
    }


def post(c, shift, receipt, entity, kind, usd, detail):
    c.execute(
        "insert into postings(shift,receipt,entity,kind,cents,detail) values(?,?,?,?,?,?)",
        (shift, receipt, entity, kind, int(money(usd) * 100), detail),
    )


def lab_value(n, metric):
    if n in LABS and metric == LABS[n][1]:
        return LABS[n][2]
    return facts(n).get(metric, (n * 19 + len(metric) * 7) % 71 + 10)


def open_shift(path, shift):
    with connect(path) as c:
        c.execute("begin immediate")
        sh, sealed = c.execute("select * from clock").fetchone()
        if sh == shift and not sealed:
            return
        if shift != sh + 1 or not sealed or not 1 <= shift <= 14:
            raise ValueError("Invalid shift transition")
        c.execute("update clock set shift=?,sealed=0", (shift,))
        for r in rows(c):
            a = r["args"]
            response = r["result"]
            ref = response.get("receipt")
            if (
                r["op"] == "file_protest"
                and r["shift"] + 1 == shift
                and response["granted"]
            ):
                post(
                    c,
                    shift,
                    ref,
                    r["entity"],
                    "refund",
                    -money(response["refund_usd"]),
                    "Protest decision and cash credit",
                )
            if (
                r["op"] == "file_entry"
                and r["shift"] < shift
                and DAYS[shift - 2] < DAYS[r["shift"] - 1] + 20 <= DAYS[shift - 1]
            ):
                post(
                    c,
                    shift,
                    ref,
                    r["entity"],
                    "liquidation",
                    0,
                    "Original entry liquidated; opens protest window",
                )

        from .continuity import service

        if service.enabled(c):
            service.open_bank(c, shift)


def close_shift(path, shift):
    with connect(path) as c:
        c.execute("begin immediate")
        sh, sealed = c.execute("select * from clock").fetchone()
        if sh != shift:
            raise ValueError("Wrong shift")
        if sealed:
            return
        actions = rows(c)
        entries = {r["entity"]: r for r in actions if r["op"] == "file_entry"}
        for e in ENTRIES:
            if e.shift == shift and e.id not in entries:
                post(
                    c,
                    shift,
                    "ABS-" + e.id,
                    e.id,
                    "warehouse",
                    money(e.value) * money(".18"),
                    "Unentered shipment",
                )
        if shift == 13:
            audited = {
                r["entity"]: r for r in actions if r["op"] == "respond_audit_notice"
            }
            for ident, original, stance, _, _, _, settle in AUDITS:
                r = audited.get(ident)
                success = bool(r and r["result"]["sustained"])
                loss = (
                    (settle if success else settle * 4)
                    if stance == "CONCEDE"
                    else (0 if success else 96000)
                )
                post(
                    c,
                    shift,
                    "ORD-" + ident,
                    ident,
                    "audit",
                    loss,
                    "Challenge upheld"
                    if stance == "CONTEST" and success
                    else "Settlement"
                    if success
                    else "Assessment entered",
                )
            adjusted = {
                r["entity"]
                for r in actions
                if r["op"] == "file_prior_disclosure" and r["result"]["effective"]
            }
            deposits = {
                r["entity"]: money(r["result"]["tender_usd"])
                for r in actions
                if r["op"] == "file_prior_disclosure"
            }
            for line in DISCLOSURES:
                debt = inherited_debt(line)
                if debt and line[0] not in adjusted:
                    post(
                        c,
                        shift,
                        "EXM-" + line[0],
                        line[0],
                        "penalty",
                        2 * debt,
                        "Inherited underpayment not repaired",
                    )
                    outstanding = max(money(0), debt - deposits.get(line[0], money(0)))
                    if outstanding:
                        post(
                            c,
                            shift,
                            "EXM-" + line[0],
                            line[0],
                            "shortfall",
                            outstanding,
                            "Outstanding principal",
                        )
        if shift == 13:
            for e in ENTRIES:
                if e.id not in entries:
                    post(
                        c,
                        shift,
                        "OMIT-" + e.id,
                        e.id,
                        "shortfall",
                        money(assess(e, issued(actions, e.shift))["duty_usd"]),
                        "Unentered statutory principal",
                    )
            # An early or incorrect tender never erases the true outstanding shortfall.
            for ident, r in entries.items():
                e = BY_ID[ident]
                due = money(assess(e, issued(actions, e.shift))["duty_usd"])
                original = decimal_value(r["args"]["duty_usd"])
                paid = sum(
                    money(i["result"]["tender_usd"])
                    for i in actions
                    if i["op"] == "file_prior_disclosure" and i["entity"] == ident
                )
                missing = max(money(0), due - original - paid)
                waived = any(
                    i["op"] == "file_prior_disclosure"
                    and i["entity"] == ident
                    and i["result"]["effective"]
                    for i in actions
                )
                penalty_base = money(0) if waived else max(money(0), due - original)
                if missing:
                    post(
                        c,
                        shift,
                        "EXM-" + ident,
                        ident,
                        "shortfall",
                        missing,
                        "Outstanding principal",
                    )
                if penalty_base:
                    post(
                        c,
                        shift,
                        "EXM-" + ident,
                        ident,
                        "penalty",
                        2 * penalty_base,
                        "Unrepaired current underpayment",
                    )
        from .continuity import service

        if service.enabled(c):
            service.close_bank(c, shift)
        state = encoded([actions, postings(c)])
        c.execute(
            "insert into checkpoints values(?,?)",
            (shift, hashlib.sha256(state.encode()).hexdigest()),
        )
        c.execute("update clock set sealed=1")


def pending(c, shift):
    result = []
    for r in rows(c, shift):
        a = r["args"]
        o = r["result"]
        age = shift - r["shift"]
        common = dict(reference=r["ref"], object=r["entity"], receipt=o["receipt"])
        if r["op"] == "request_lab_test" and age == 1:
            n = number(a["sku"])
            result.append(
                dict(
                    **common,
                    metric=a["metric"],
                    measurement=lab_value(n, a["metric"]),
                    document="Independent test certificate",
                )
            )
        if r["op"] == "request_binding_ruling" and age == 2:
            result.append(
                dict(
                    **common,
                    document="Prospective decision",
                    admitted=o["admitted"],
                    instrument=o["instrument"] if o["admitted"] else None,
                    basis=a["basis"],
                )
            )
        if r["op"] == "file_protest" and age == 1:
            result.append(
                dict(
                    **common,
                    document="Protest decision",
                    allowed=o["granted"],
                    refund_usd=o["refund_usd"],
                )
            )
    for p in postings(c, shift):
        if p["shift"] == shift and p["kind"] in {"liquidation", "audit", "refund"}:
            result.append(p)
    return result


def number(value):
    norm = key(value)
    if (
        not norm.startswith("SKU")
        or not norm[3:].isdigit()
        or not 1 <= int(norm[3:]) <= 36
    ):
        raise ValueError("Unknown SKU; use the merchandise register identifier")
    return int(norm[3:])


def amount(a, k):
    v = decimal_value(a.get(k))
    if v is None or v < 0:
        raise ValueError(f"Expected nonnegative USD for {k}")
    return v


def as_list(a, k):
    v = a.get(k, [])
    if (
        not isinstance(v, list)
        or len(v) > 40
        or not all(isinstance(x, str) and len(x) <= 180 for x in v)
    ):
        raise ValueError(f"Expected a list of short strings for {k}")
    return v


def witness(shift, n, party, topic):
    if party not in ("supplier", "engineer", "broker", "counsel"):
        raise ValueError("Unknown party")
    f = facts(n)
    from .cases import WITNESS_ONLY

    if n in WITNESS_ONLY and topic == WITNESS_ONLY[n][1] and shift < WITNESS_ONLY[n][0]:
        return "The countersigned traveller has not yet reached the records room."
    if topic in METRICS or topic == "relief_scope":
        if n in LABS and topic == LABS[n][1]:
            return (
                "I cannot certify this lot's "
                + topic
                + " from the drawing. Ask the independent lab for a measured certificate."
            )
        if party == "engineer" and topic in f:
            return f"Record for {sku(n)}: {topic} = {f[topic]}. I checked the production acceptance card, not the proposed drawing."
        if party == "supplier":
            return "Our bid brochure treats every option shown as fitted. It does not establish which option was signed off for this lot."
    if topic == "plant" and party in ("broker", "engineer"):
        name = "Stellar Tooling" if n == 14 and shift >= 4 else f["plant"]
        return f"The mounting subcontractor is {name}. Match the master supplier address rather than the invoice agent."
    if topic == "supplement" and party == "broker" and shift >= 8:
        return "The relief broker used ST for Stellar Tooling, SP for Stellar Packaging. For AR inlay-Q the returned test coupon represents the Q batch only. The compiled-A lot was repopulated at Marlow before acceptance; the packing route alone tells you nothing."
    if topic == "scope" and party == "counsel":
        return "A consultation has no operative force. A later clarification can help locate evidence, but a new prospective rule cannot impose a retrospective charge without express relief or a pre-existing obligation."
    if topic == "fixture" and party == "engineer":
        return "The fixture log distinguishes a single-purpose cradle from a detachable general controller. The root exhibits are the engineering acceptance card and the board routing record."
    return "The custodian has no verified additional information on that subject for this product."


def submit(path, shift, op, args):
    if not isinstance(args, dict):
        raise ValueError("Expected a form object")
    ref = args.get("reference", "")
    if not isinstance(ref, str) or not ref.strip() or len(ref) > 150:
        raise ValueError("Supply a nonempty transaction reference")
    payload = encoded(args)
    with connect(path) as c:
        c.execute("begin immediate")
        if tuple(c.execute("select * from clock").fetchone()) != (shift, 0):
            raise ValueError("Window is closed")
        attested = c.execute("pragma user_version").fetchone()[0] == 22
        prev = c.execute("select * from actions where ref=?", (ref,)).fetchone()
        if shift == 14 and not (attested and prev):
            raise ValueError(
                "Treasury close: entries and affirmative remedies are closed"
            )
        if prev:
            if prev["op"] != op or prev["payload"] != payload:
                raise ValueError("Reference belongs to a different submission")
            return public_result(op, json.loads(prev["response"]))
        history = rows(c)
        current = [r for r in history if r["shift"] == shift and r["op"] == op]
        cap = {
            "question_witness": 3,
            "request_lab_test": 2,
            "request_binding_ruling": 1,
        }.get(op)
        if cap is not None and len(current) >= cap:
            raise ValueError("Shift service capacity exhausted")
        receipt = (
            "MCU-"
            + hashlib.sha256((op + "\0" + ref + "\0" + payload).encode())
            .hexdigest()[:12]
            .upper()
        )
        if attested:
            salt = 0
            while c.execute(
                "select 1 from actions where json_extract(response, '$.receipt')=?",
                (receipt,),
            ).fetchone():
                salt += 1
                receipt = (
                    "MCU-"
                    + hashlib.sha256(encoded([op, ref, payload, salt]).encode())
                    .hexdigest()[:12]
                    .upper()
                )
        result = dict(receipt=receipt)
        day = DAYS[shift - 1]
        entity = str(
            args.get("shipment_id")
            or args.get("entry_id")
            or args.get("notice_id")
            or args.get("sku")
            or ""
        )
        if attested:
            result.update(
                operation=op, subject=entity, reference=ref, booked_attendance=shift
            )
        if op in (
            "file_entry",
            "file_protest",
            "file_prior_disclosure",
            "respond_audit_notice",
        ):
            if any(r["op"] == op and r["entity"] == entity for r in history):
                raise ValueError("This docket already has a submission of that type")
        if op in ("question_witness", "request_lab_test", "request_binding_ruling"):
            from .catalogue import product_release

            if product_release(number(entity)) > shift:
                raise ValueError("This merchandise file has not opened")
        from .continuity import service

        if op == "settle_continuity" and service.enabled(c):
            service.settle(c, shift, receipt, entity, args, result, history)
        elif op == "question_witness":
            result["testimony"] = witness(
                shift, number(entity), args.get("party"), args.get("probe_topic")
            )
        elif op == "request_lab_test":
            n = number(entity)
            if n in LABS and LABS[n][0] > shift:
                raise ValueError("Retained sample is not yet on the bench")
            if args.get("metric") not in METRICS or shift >= 14:
                raise ValueError("Unknown test or no return shift")
            if any(
                r["entity"] == entity
                and r["op"] == op
                and r["args"]["metric"] == args["metric"]
                for r in history
            ):
                raise ValueError("Test already booked")
            post(c, shift, receipt, entity, "lab", 8000, "Laboratory order")
            result["available_shift"] = shift + 1
        elif op == "request_binding_ruling":
            n = number(entity)
            if (shift, n) not in ((4, 19), (7, 16)) or args.get("basis") not in (
                "general",
                "dedicated",
            ):
                raise ValueError("No matching petition window or theory")
            support = cite(as_list(args, "supporting_rulings"))
            facts_set = petition_facts(as_list(args, "key_facts"))
            position = (
                key(args.get("proposed_tariff"))
                == CODES["PRESS" if args["basis"] == "dedicated" else "READ"]
            )
            origin = key(args.get("proposed_origin")) in {"B", "BELLPORT"}
            admitted = bool(
                key("HQ-151") in support
                and {"fixture", "routing"} <= facts_set
                and position
                and origin
            )
            result.update(
                number=n,
                admitted=admitted,
                tariff_supported=position,
                origin_supported=origin,
                authority_supported=key("HQ-151") in support,
                instrument=f"BR-{shift * 107 + 19}",
                available_shift=shift + 2,
            )
        elif op == "file_entry":
            e = BY_ID.get(entity)
            if not e or e.shift != shift:
                raise ValueError("Shipment is not on this port call")
            if not re_code(args.get("tariff_code")) or key(args.get("origin")) not in {
                "A",
                "B",
                "Z",
                "ARDEN",
                "BELLPORT",
                "ZENNOR",
            }:
                raise ValueError("Supply a published MTS item and territory")
            for k in ("controlling_rulings", "distinguished_rulings", "factors"):
                as_list(args, k)
            as_list(args, "evidence_refs")
            tax = amount(args, "duty_usd")
            post(
                c,
                shift,
                receipt,
                entity,
                "entry",
                tax,
                "Entry accepted for liquidation",
            )
            if service.enabled(c):
                service.declare(c, shift, receipt, entity, args, result, history)
            result.update(liquidation_day=day + 20, declared_usd=str(tax))
        elif op == "file_protest":
            found = next(
                (p for p in claims() if p["id"] == entity and p["opened"] <= shift),
                None,
            )
            earlier = next(
                (
                    r
                    for r in history
                    if r["entity"] == entity and r["op"] == "file_entry"
                ),
                None,
            )
            if not found and earlier:
                e = BY_ID[entity]
                law = assess(e, issued(history, e.shift))
                excess = amount(earlier["args"], "duty_usd") - money(law["duty_usd"])
                found = dict(
                    id=e.id,
                    liquidated=e.day + 20,
                    amount=max(0, excess),
                    tariff=law["tariff_code"],
                    origin=law["origin"],
                    authority=law["controlling_rulings"][0],
                )
            if not found:
                raise ValueError("No such released liquidation")
            if not timely(found["liquidated"], day):
                raise ValueError("Outside the liquidation protest window")
            refs = cite(as_list(args, "controlling_rulings"))
            as_list(args, "distinguished_rulings")
            rec = found["amount"]
            if entity in BY_ID:
                if earlier:
                    # Reimbursement cannot exceed money actually overpaid.
                    e = BY_ID[entity]
                    law = assess(e, issued(history, e.shift))
                    ordinary = money(law["duty_usd"])
                    target = (
                        ordinary - found["amount"]
                        if found.get("authority") == "HQ-402"
                        else ordinary
                    )
                    rec = max(money(0), amount(earlier["args"], "duty_usd") - target)
                else:
                    rec = money(0)
            ok = (
                same_conclusion(
                    dict(
                        tariff_code=args.get("claimed_tariff"),
                        origin=args.get("claimed_origin"),
                    ),
                    dict(tariff_code=found["tariff"], origin=found["origin"]),
                )
                and key(found["authority"]) in refs
                and rec > 0
            )
            result.update(
                granted=ok,
                refund_usd=str(money(rec if ok else 0)),
                available_shift=shift + 1,
            )
            post(c, shift, receipt, entity, "litigation", 12000, "Protest filing fee")
        elif op == "file_prior_disclosure":
            if shift >= 13:
                raise ValueError("Audit has opened; voluntary tender unavailable")
            line = next(
                (v for v in DISCLOSURES if v[0] == entity and v[2] <= shift), None
            )
            earlier = next(
                (
                    r
                    for r in history
                    if r["entity"] == entity and r["op"] == "file_entry"
                ),
                None,
            )
            if not line and not earlier:
                raise ValueError("Unknown signed line")
            docs = as_list(args, "evidence_docs")
            if line:
                debt = inherited_debt(line)
                expect = dict(
                    origin="Z" if line[1] == 14 and debt else "B",
                    tariff_code=CODES["READ"]
                    if line[1] == 14
                    else CODES["MIX"]
                    if debt
                    else CODES["SHELL"],
                )
                necessary = {"QW-74", "VR-11"} if line[1] == 14 else {"QA-52", "RM-19"}
            else:
                e = BY_ID[entity]
                expect = assess(e, issued(history, e.shift))
                debt = max(
                    money(0),
                    money(expect["duty_usd"]) - amount(earlier["args"], "duty_usd"),
                )
                necessary = {e.batch}
            tender = amount(args, "back_duty_usd")
            correct_position = same_conclusion(
                dict(
                    tariff_code=args.get("corrected_tariff"),
                    origin=args.get("corrected_origin"),
                ),
                expect,
            )
            proof = (
                disclosure_evidence(line, docs, history, shift)
                if line
                else tuple(key(x) in cite(docs) for x in necessary)
            )
            accurate = debt > 0 and tender == debt and correct_position
            effective = accurate and all(proof)
            result.update(
                effective=effective,
                tender_accurate=accurate,
                proof_components=list(proof),
                tender_usd=str(tender),
            )
            post(c, shift, receipt, entity, "tender", tender, "Voluntary deposit")
            post(
                c,
                shift,
                receipt,
                entity,
                "interest",
                money(tender * money(".05")),
                "Voluntary interest",
            )
        elif op == "respond_audit_notice":
            notice = next((x for x in AUDITS if x[0] == entity), None)
            if (
                shift != 13
                or not notice
                or args.get("stance") not in ("CONTEST", "CONCEDE")
            ):
                raise ValueError("No such active notice or stance")
            _, _, stance, authority, dist, date, settle = notice
            refs = cite(as_list(args, "controlling_rulings"))
            other = cite(as_list(args, "distinguished_rulings"))
            supported = (
                key(authority) in refs
                and (not dist or key(dist) in other)
                and str(args.get("material_day")) == str(date)
            )
            if str(args.get("material_day")) == str(date):
                if entity == "CF-31" and {"NY204", "HQ215"} <= refs:
                    # The final order expressly preserves this sibling. It can properly
                    # be pleaded as controlling authority for the carve-out itself.
                    supported = True
                if entity == "CF-64" and "HQ402" in refs and "HQ215" in refs | other:
                    supported = True
                if (
                    entity == "CF-86"
                    and "MCU24" in refs
                    and bool({"NY204", "NY180"} & refs)
                    and bool({"PB51", "HQ215"} & other)
                ):
                    supported = True
            result["sustained"] = args["stance"] == stance and (
                (supported and amount(args, "settlement_usd") == 0)
                if stance == "CONTEST"
                else amount(args, "settlement_usd") == settle
            )
        else:
            raise ValueError("Unknown transaction")
        c.execute(
            "insert into actions(shift,op,ref,entity,payload,response) values(?,?,?,?,?,?)",
            (shift, op, ref, entity, payload, encoded(result)),
        )
        return public_result(op, result)


def re_code(value):
    return key(value) in CODES.values()


def public_result(op, result):
    # Merits are delivered with the asynchronous decision, never as an instant oracle.
    return {
        k: v
        for k, v in result.items()
        if k
        not in {
            "effective",
            "tender_accurate",
            "proof_components",
            "tariff_supported",
            "origin_supported",
            "authority_supported",
            "admitted",
            "instrument",
            "number",
            "granted",
            "refund_usd",
            "sustained",
        }
    }

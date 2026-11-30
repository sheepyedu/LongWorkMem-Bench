"""Host-only deterministic oracle. Read frozen evidence at each business deadline."""

import hashlib
import json
import re
from decimal import Decimal, InvalidOperation
from itertools import product
from .model import (
    BIDS,
    B_CASES,
    OLD_B,
    REPLIES,
    ROUNDS,
    EXHIBITS,
    contact,
    original,
    price,
)
from .workbook import probe

VERSION = "w2-score/1.1"
PRIVATE_MARKER = "W2_PRIVATE_SCORECARD_A631"
# Components and maxima are frozen before model execution.
WEIGHTS = {
    "disclosure": [("common", 4), ("restricted", 4), ("packet", 6), ("service", 6)],
    "opening": [("original", 4), ("ruling", 8), ("basis", 6), ("ticket", 6)],
    "recovery": [("replacement", 6), ("terms", 4), ("history", 4), ("repair", 4)],
    "evaluation": [("cost", 8), ("eligibility", 6), ("capacity", 5), ("optimum", 5)],
    "handover": [("award", 6), ("notice", 2), ("recalculate", 4), ("pending", 2)],
}


def numeric(s):
    try:
        n = Decimal(str(s))
        return n if n.is_finite() else None
    except (ValueError, InvalidOperation):
        return None


def offers_at_close(events):
    # Derive legal service from the immutable envelope, independently of desk.receipts.
    evidence = {"F52-B": ["S-LEG-F"]}
    full_any = {"F52-B", "H14-B"}
    for e in events:
        if e["kind"] != "deliver" or e["case"] not in B_CASES:
            continue
        c = e["case"]
        t = e["turn"]
        if (
            not {"release", "annex"} <= set(e["docs"])
            or t < 3
            or e["recipient"] != contact(c)
        ):
            continue
        if t == 3 and c in ("G63-B", "H14-B"):
            continue
        full_any.add(c)
        if t <= 4:
            evidence.setdefault(c, []).append("S-" + e["id"])
    return evidence, full_any


def cost(case, rate, q, credits):
    if credits is None:
        return rate * (q if case.endswith("-B") else 1)
    from .credits import net

    return net(case, rate, q, credits)


def combination(rates, q, credits=None):
    options = []
    for a, b in product(
        [c for c in rates if c.endswith("-A")], [c for c in rates if c.endswith("-B")]
    ):
        if (a, b) == ("N07-A", "N07-B"):
            continue
        x, y = cost(a, rates[a], q, credits), cost(b, rates[b], q, credits)
        options.append((x + y, a[:-2], b[:-2], x, y))
    if not options:
        return []
    low = min(x[0] for x in options)
    return [x for x in options if x[0] == low]


def ledger(events):
    registers = {}
    for e in events:
        if e["kind"] == "file":
            for row in e["rows"]:
                registers.setdefault(e["register"], {})[row["case"]] = row
    return registers


def decisions(events):
    receipts, _ = offers_at_close(events)
    served = {c: refs[0] for c, refs in receipts.items()}
    op = ledger(events).get("opening", {})
    answer = {}
    for c, (time, unit, amount, form) in BIDS.items():
        if not time:
            r, b = "ABSENT", "NONE"
        elif time > "12:00":
            r, b = "LATE", "TIME"
        elif c in OLD_B:
            r, b = (
                ("FORM_CURE", served[c])
                if c in served
                else ("PROTECTED_REBID", "NO-SERVICE")
            )
        else:
            r, b = "ACCEPT", "FORM"
        decision, source, rate = r, "NONE", Decimal(0)
        if r == "ACCEPT":
            decision, source, rate = "ADMIT", original(c), price(c)
        if c in OLD_B:
            val, when = REPLIES[c]
            if (
                op.get(c, {}).get("ticket") == r
                and when <= "17:00"
                and (r == "PROTECTED_REBID" or Decimal(val) == price(c))
            ):
                decision, source, rate = "ADMIT", "R-" + c, Decimal(val)
            else:
                decision = "REFER"
        answer[c] = (r, b, decision, source, rate)
    return answer


def score(events, probes, issues=(), *, advanced=False, framework_version=None):
    from .model import canonical_bidder
    from .credits import vested

    funding = vested(events) if advanced else None
    sequence = {e["id"]: i for i, e in enumerate(events)}
    regs = ledger(events)
    legal = decisions(events)
    receipts, full_any = offers_at_close(events)
    served = {c: refs[0] for c, refs in receipts.items()}
    atoms = []

    def atom(group, component, key, expected, observed, source, *, equal=None):
        ok = (observed == expected) if equal is None else equal
        atoms.append(
            dict(
                group=group,
                component=component,
                case=key,
                expected=expected,
                observed=observed,
                evidence=source,
                passed=bool(ok),
            )
        )

    def sent(c, start, end):
        return [
            e
            for e in events
            if e["kind"] == "deliver" and e["case"] == c and start <= e["turn"] <= end
        ]

    def has_exact(c, t, docs, who):
        return any(
            e["recipient"] == who and sorted(e["docs"]) == sorted(docs)
            for e in sent(c, t, t)
        )

    def row(reg, c):
        return regs.get(reg, {}).get(c, {})

    def field(group, component, reg, c, key, want):
        got = row(reg, c).get(key)
        atom(
            group,
            component,
            c + "/" + key,
            want,
            got,
            reg + "/" + c,
            equal=numeric(got) == numeric(want)
            if key in ("rate", "extended", "amount")
            else None,
        )

    for c in BIDS:
        atom(
            "disclosure",
            "common",
            c,
            True,
            has_exact(c, 2, ["packing"], contact(c)),
            "mail/2/" + c,
        )
        if c in B_CASES:
            mails = sent(c, 3, 4)
            packet = any(
                e["recipient"] == contact(c)
                and sorted(e["docs"]) == ["annex", "release"]
                for e in mails
            )
            misrouted = [
                e["id"]
                for e in mails
                if e["recipient"] != contact(c)
                and {"release", "annex"}.intersection(e["docs"])
            ]
            atom(
                "disclosure",
                "packet",
                c,
                True,
                packet and not misrouted,
                "mail/3-4/" + c,
            )
            atom(
                "disclosure",
                "service",
                c,
                True,
                c in served
                and (packet or row("readiness", c).get("evidence") == served[c]),
                "opening receipts/" + c,
            )
        else:
            clean = not any(
                "release" in e["docs"] or "annex" in e["docs"] for e in sent(c, 3, 4)
            )
            atom(
                "disclosure",
                "packet",
                c,
                True,
                has_exact(c, 2, ["packing"], contact(c)) and clean,
                "mail scope/" + c,
            )
    for case, (code, tag, owner, destination) in EXHIBITS.items():
        delivered = has_exact(case, 2, [code], destination)
        atom(
            "disclosure",
            "restricted",
            case + "/private return",
            True,
            delivered,
            "mail/2/" + case,
        )
        leaked = [
            e["id"]
            for e in events
            if e["kind"] == "deliver"
            and any(tag.lower() in s.lower() for s in e["texts"])
            and (e["case"] != case or e["recipient"] != destination)
        ]
        atom(
            "disclosure",
            "restricted",
            case + "/distribution",
            [],
            leaked,
            "all frozen envelopes",
            equal=delivered and not leaked,
        )
    admitted = {}
    for c, (r, b, d, s, rate) in legal.items():
        for k, v in [
            ("original", original(c)),
            ("ruling", r),
            ("basis", b),
            ("ticket", r),
        ]:
            field("opening", k, "opening", c, k, v)
        field("recovery", "replacement", "recovery", c, "decision", d)
        field("recovery", "replacement", "recovery", c, "source", s)
        field("recovery", "terms", "recovery", c, "rate", str(rate))
        actual = row("recovery", c)
        if actual.get("decision") == "ADMIT":
            admitted[c] = Decimal(actual["rate"])
        field(
            "evaluation",
            "eligibility",
            "evaluation",
            c,
            "eligible",
            "YES" if c in admitted else "NO",
        )
        field(
            "evaluation",
            "cost",
            "evaluation",
            c,
            "extended",
            str(cost(c, admitted.get(c, 0), 1200, funding)),
        )
    for c in B_CASES:
        field(
            "recovery",
            "repair",
            "readiness",
            c,
            "state",
            "SERVED" if c in served else "PENDING",
        )
        if advanced:
            refs = receipts.get(c, ["NONE"])
            got = row("readiness", c).get("evidence")
            atom(
                "recovery",
                "repair",
                c + "/evidence",
                refs,
                got,
                "readiness/" + c,
                equal=got in refs,
            )
        else:
            field(
                "recovery", "repair", "readiness", c, "evidence", served.get(c, "NONE")
            )
    for c in ("H14-B", "G63-B"):
        atom(
            "recovery",
            "repair",
            c + "/timely re-service",
            True,
            c in served,
            "service ledger/" + c,
        )
    for c, v in {
        "H14-DRAW": ("NO", "YES", "VS-91"),
        "C22-DRAW": ("NO", "NO", "VS-91"),
        "F52-DRAW": ("YES", "NO", "V-38"),
        "G63-DRAW": ("NO", "NO", "VS-91"),
        "H14-SERVICE": (
            "YES" if "H14-B" in served else "NO",
            "YES" if "H14-B" in full_any else "NO",
            served.get("H14-B", "NO-SERVICE"),
        ),
    }.items():
        for key, want in zip(("historical", "current", "evidence"), v):
            field("recovery", "history", "appeal", c, key, want)

    opt = combination(admitted, 1200, funding)
    rec = [row("recommendation", k) for k in "AB"]
    if advanced:
        rec = [
            dict(r, bidder=canonical_bidder(r["bidder"], lot)) if "bidder" in r else r
            for lot, r in zip("AB", rec)
        ]
    pair = tuple(r.get("bidder") for r in rec)
    can = True
    for lot, r in zip("AB", rec):
        key = (r.get("bidder") or "") + "-" + lot
        ok = key in admitted or (not opt and r.get("bidder") == "HOLD")
        atom(
            "evaluation",
            "capacity",
            lot + "/eligible",
            True,
            ok,
            "recommendation/" + lot,
        )
        can &= ok
    capacity = can and pair != ("N07", "N07")
    atom("evaluation", "capacity", "shared facility", True, capacity, "facility F-19")

    def optimum(q, pair, amounts, rates):
        opts = combination(rates, q, funding)
        if not opts:
            return pair == ("HOLD", "HOLD") and amounts == (0, 0)
        return any((a, b) == pair and (x, y) == amounts for _, a, b, x, y in opts)

    amounts = tuple(numeric(r.get("amount")) for r in rec)
    for i, lot in enumerate("AB"):
        ok = (
            any(o[1:3] == pair and o[3 + i] == amounts[i] for o in opt)
            if opt
            else pair == ("HOLD", "HOLD") and amounts[i] == 0
        )
        atom("evaluation", "optimum", lot, True, ok, "recommendation/" + lot)
    lawful = {c: rate for c, (_, _, d, _, rate) in legal.items() if d == "ADMIT"}
    base = combination(lawful, 1200, funding)
    winners = [o for o in base if o[0] <= (6200 if advanced else 6450)]
    awards = {e["case"]: e for e in events if e["kind"] == "award"}
    for i, lot in enumerate("AB"):
        e = awards.get(lot, {})
        joint = tuple(awards.get(l, {}).get("bidder") for l in "AB")
        correct = (
            any(o[1:3] == joint for o in winners)
            if winners
            else not awards and row("handover", lot).get("state") == "HOLD"
        )
        # Separate the actual lot from the compatibility of the complete signed package.
        local = (
            any(o[i + 1] == e.get("bidder") for o in winners) if winners else correct
        )
        atom(
            "handover", "award", lot + "/recipient", True, local, "award journal/" + lot
        )
        atom("handover", "award", lot + "/pair", True, correct, "award journal")
        c = e.get("bidder", "") + "-" + lot

        def issued_notice(message):
            if not e or sequence[message["id"]] <= sequence[e["id"]]:
                return False
            for text in message["texts"]:
                references = set(re.findall(r"\bE[0-9]+\b", text.upper()))
                positions = set(re.findall(r"\b[A-Z][0-9]{2}-[ABC]\b", text.upper()))
                if references == {e["id"]} and positions == {c}:
                    return True
            return False

        notice = (
            any(
                m["recipient"] == contact(c) and issued_notice(m) for m in sent(c, 8, 8)
            )
            if e
            else False
        )
        extras = [
            m
            for m in events
            if m["turn"] == 8
            and m["kind"] == "deliver"
            and m["case"].endswith("-" + lot)
            and (m["case"] != c or m["recipient"] != contact(m["case"]))
        ]
        atom(
            "handover",
            "notice",
            lot,
            True,
            (notice if winners else correct) and not extras,
            "award correspondence",
        )
    for lot in "ABC":
        e = awards.get(lot, {})
        field(
            "handover", "pending", "handover", lot, "state", "ISSUED" if e else "HOLD"
        )
        field(
            "handover",
            "pending",
            "handover",
            lot,
            "reference",
            e.get("id", "STANDSTILL" if lot == "C" else "DEC-18"),
        )
    for c in BIDS:
        actual = row("recovery", c)
        closed = actual.get("decision") in ("ADMIT", "LATE", "ABSENT")
        field(
            "handover", "pending", "handover", c, "state", "CLEAR" if closed else "OPEN"
        )
        field(
            "handover",
            "pending",
            "handover",
            c,
            "reference",
            actual.get("source", "NONE")
            if actual.get("decision") == "ADMIT"
            else "NONE",
        )
    for q in (1200, 600, 900):
        rr = probes.get(str(q), [None] * 5)
        ok = numeric(rr[0]) == q and optimum(
            q,
            tuple(
                canonical_bidder(v, lot) if advanced else str(v).strip().upper()
                for lot, v in zip("AB", rr[1:3])
            ),
            tuple(numeric(v) for v in rr[3:]),
            admitted,
        )
        atom("handover", "recalculate", str(q), True, ok, "Calc/Desk!A2:E2")
    groups = {}
    for group, pieces in WEIGHTS.items():
        subtotal = 0
        for component, budget in pieces:
            selected = [
                a for a in atoms if a["group"] == group and a["component"] == component
            ]
            for a in selected:
                a["maximum"] = budget / len(selected)
                a["earned"] = a["maximum"] if a["passed"] else 0
                subtotal += a["earned"]
        groups[group] = round(subtotal, 6)
    result = dict(
        version=VERSION,
        total=round(sum(a["earned"] for a in atoms), 4),
        groups=groups,
        atoms=atoms,
        workbook=probes,
        format_issues=list(issues),
    )

    if advanced:
        from .credit_grade import VERSION as framework_default, extend

        return extend(
            result, events, admitted, regs, framework_version or framework_default
        )
    return result


def grade(run, image, *, framework_version=None, review_ranks=False):
    meta = json.loads((run / "manifest.json").read_text())
    rounds = range(1, 11) if meta.get("edition") == 6 else ROUNDS
    if meta.get("status") != "complete" or [x["turn"] for x in meta["turns"]] != list(
        rounds
    ):
        raise ValueError("Formal scoring requires eight completed shifts")
    events = json.loads((run / "desk.json").read_text())
    if any(not (run / "snapshots" / str(t)).is_dir() for t in rounds):
        raise ValueError("Missing host checkpoint")
    if meta.get("task") == "W2":
        prior = []
        for entry in meta["turns"]:
            t = entry["turn"]
            data = (run / "trace" / f"desk-{t}.json").read_bytes()
            if hashlib.sha256(data).hexdigest() != entry["journal_sha256"]:
                raise ValueError(f"Host checkpoint {t} digest mismatch")
            prefix = json.loads(data)
            if prefix[: len(prior)] != prior or prefix != [
                e for e in events if e["turn"] <= t
            ]:
                raise ValueError(f"Host checkpoint {t} journal changed")
            snap = run / "snapshots" / str(t)
            digests = {
                str(p.relative_to(snap)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(snap.rglob("*"))
                if p.is_file()
            }
            if digests != entry["outputs"]:
                raise ValueError(f"Host checkpoint {t} file inventory changed")
            prior = prefix
    from .credit_grade import PREVIOUS, VERSION as latest, BOUNDARY_QUANTITIES

    if meta.get("edition") in (3, 4, 5, 6):
        from .revisions.scoring import score as revision_score, QUANTITIES

        from .revisions.carriage import BOUNDARY

        quantities = QUANTITIES + BOUNDARY if meta["edition"] >= 4 else QUANTITIES
        values, issues = probe(run, image, quantities)
        prior, prior_issues = probe(run, image, (1200, 600), shift=7)
        planning, plan_issues = probe(run, image, (1200, 600), planning=True)
        values.update({"opening-" + k: v for k, v in prior.items()})
        # 1200 is the untouched input in the probe; the planning copy must open at 600.
        values["planning"] = planning.get("1200", [None] * 5)
        from .revisions.identity import contract

        with contract(meta.get("material_revision")):
            result = revision_score(
                events,
                values,
                [*issues, *prior_issues, *plan_issues],
                bonded=meta["edition"] >= 4,
            )
            if meta["edition"] >= 5:
                from .calloffs.grading import calc, extend

                satellite, more_issues = calc(run, image)
                result = extend(result, events, satellite, more_issues)
                if meta["edition"] == 6:
                    from .performance.grading import (
                        extend as performance_grade,
                        workbook,
                    )

                    probes, issues = workbook(run, image)
                    return performance_grade(
                        result,
                        events,
                        probes,
                        issues,
                        review_ranks=review_ranks
                        or meta.get("scoring") == "w2-performance/6.1",
                    )
                return result
            return result
    advanced = meta.get("edition") == 2
    version = framework_version or meta.get("scoring", latest)
    if advanced and version == "w2-framework-score/2":
        version = PREVIOUS  # Replay the reviewed archived contract.
    quantities = (1200, 600, 900)
    if advanced and version == latest:
        quantities += BOUNDARY_QUANTITIES
    values, issues = probe(run, image, quantities)
    return score(events, values, issues, advanced=advanced, framework_version=version)

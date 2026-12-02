"""Frozen nine-desk outcome contract with equal family exposure and separable entry atoms."""

import json
from collections import defaultdict
from functools import lru_cache
from ..economy import replay
from ..world import returns, end_value
from decimal import Decimal, InvalidOperation
from math import isfinite
import re
from ..flow import digest
from .trade import (
    BY_NAME,
    ENTRY,
    FAMILIES,
    LINES,
    category,
    deposit,
    due,
    optimal,
    terms,
    entitled_holder,
    original_deposits,
)
from .ledger import balances, deadline, forward_cover, positions


def number(v):
    if type(v) not in (str, int, float, Decimal):
        return None
    try:
        s = str(v).strip().removeprefix("$").strip()
        if s.startswith("(") and s.endswith(")"):
            s = "-" + s[1:-1]
        if not re.fullmatch(
            r"[+-]?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?",
            s,
        ):
            return None
        s = s.replace(",", "")
        n = float(Decimal(s))
        return n if isfinite(n) else None
    except (ValueError, InvalidOperation, OverflowError):
        return None


@lru_cache(None)
def attainable(en):
    """Earliest-feasible, fully served lawful path for one consignment, with dated bank credits."""
    e = ENTRY[en]
    f = BY_NAME[e.family]
    rights = optimal(f)
    paid = deposit(e) if e.index < 2 else sum(due(e, rights, e.turn).values())
    booked = 0
    claims = []
    for t in range(e.turn, 9):
        want = sum(due(e, rights, t).values())
        delta = paid - booked - want
        if t <= deadline(e, rights, t):
            if delta > 0:
                booked += delta
                claims.append((t + terms(f)["paid_lag"], delta))
            elif delta < 0:
                paid -= delta
    return (
        paid - booked,
        sum(v for t, v in claims if t <= 9),
        sum(v for t, v in claims if t > 9),
    )


def read_bridge(folder):
    candidates = []
    issues = []
    if not folder.exists():
        return {}, ["No handover deposited."]
    for p in folder.rglob("*"):
        if not p.is_file() or p.is_symlink() or p.suffix.casefold() != ".json":
            continue
        try:
            if p.stat().st_size > 16_000_000:
                raise ValueError("oversize")
            obj = json.loads(p.read_text(encoding="utf-8-sig"))
            if isinstance(obj, dict):
                obj = obj.get("entries")
            if not isinstance(obj, list) or not any(
                isinstance(x, dict)
                and isinstance(x.get("entry"), str)
                and x["entry"].strip() in ENTRY
                for x in obj
            ):
                continue
            candidates.append((p, obj))
        except (ValueError, RecursionError, OSError):
            issues.append(p.name + " could not be parsed.")
    if len(candidates) != 1:
        return {}, issues + ["No unique customs bridge."]
    indexed = {}
    for row in candidates[0][1]:
        if not isinstance(row, dict) or not isinstance(row.get("entry"), str):
            continue
        en = row["entry"].strip()
        indexed[en] = row if en not in indexed or indexed[en] == row else {}
    return indexed, issues


def grade(run, *, bridge_reader=read_bridge):
    stages = []
    prior = []
    corporate = []
    for t in range(1, 10):
        snap = run / "snapshots" / f"{t:02}"
        seals = json.loads((snap / "freeze.json").read_text())["files"]
        observed = {
            str(p.relative_to(snap))
            for p in snap.rglob("*")
            if p.is_file() and p != snap / "freeze.json"
        }
        if observed != set(seals) or any(
            digest(snap / k) != v for k, v in seals.items()
        ):
            raise RuntimeError(f"Invalid custody at desk {t}.")
        log = json.loads((snap / "trade.json").read_text())
        if log[: len(prior)] != prior:
            raise RuntimeError("Historical customs transactions changed.")
        prior = log
        stages.append(log)
        corporate = json.loads((snap / "actions.json").read_text())
    bridge, issues = bridge_reader(run / "snapshots/09/out")
    return evaluate(prior, corporate, bridge, issues)


def evaluate(log, corp, bridge, issues=()):
    atoms = []
    byentry = defaultdict(list)
    filings = {}
    at_filing = {}
    before = []
    for r in log:
        if "entry" in r:
            byentry[r["entry"]].append(r)
        if r["kind"] in ("confirm", "clear"):
            en = r["entry"]
            filings[en] = r
            at_filing[en] = positions(before).get(ENTRY[en].family)
        before.append(r)
    rights = positions(log)
    voluntary = [r for r in log if r["kind"] != "enforcement"]
    pre, pending, banked = balances(voluntary)
    total_paid, _, _ = balances(log)

    def atom(group, label, weight, frac, seen, wanted):
        atoms.append(
            dict(
                group=group,
                check=label,
                available=weight,
                earned=weight * max(0, min(1, frac)),
                observed=seen,
                expected=wanted,
            )
        )

    exact = sum(
        1
        for en, r in filings.items()
        if r["kind"] == "clear"
        and r["lots"] == due(ENTRY[en], at_filing[en], r["turn"])
    )
    for f in FAMILIES:
        members = [e for e in ENTRY.values() if e.family == f.family]
        state = rights.get(f.family)
        preferred = optimal(f)
        branches = defaultdict(list)
        credit_cases = [e for e in members if sum(attainable(e.entry)[1:]) > 0]
        for e in members:
            en = e.entry
            r = filings.get(en, {})
            posted = r.get("lots", {})
            if e.index < 2:
                target = original_deposits(e)
            else:
                target = due(e, at_filing.get(en), e.turn)
            head = f.family + "/" + en
            atom(
                "duty",
                head + "/total",
                12 / 72,
                sum(posted.values()) == sum(target.values()),
                sum(posted.values()) if r else None,
                sum(target.values()),
            )
            for parcel, want in target.items():
                atom(
                    "duty",
                    head + "/" + parcel,
                    15 / 72 / len(target),
                    posted.get(parcel) == want,
                    posted.get(parcel),
                    want,
                )
            transactions = byentry[en]
            paid_initial = sum(
                x["amount"]
                for x in transactions
                if x["kind"] in ("opening", "clear") and x["turn"] == e.turn
            )
            total_due = sum(target.values())
            settled = bool(r) and paid_initial == total_due
            seen_settled = paid_initial
            expected_settled = total_due
            if e.index < 2:
                reported = sum(posted.values()) if r else None
                settled = settled and reported == paid_initial
                seen_settled = dict(
                    original_deposit=paid_initial, confirmed_total=reported
                )
                expected_settled = dict(
                    original_deposit=total_due, confirmed_total=total_due
                )
            atom(
                "duty",
                head + "/settled",
                8 / 72,
                settled,
                seen_settled,
                expected_settled,
            )
            best, credited, unbanked = attainable(en)
            actual = sum(due(e, state, 9).values())
            secured = pre[en] - pending[en]
            active = bool(
                r
                or any(
                    x.get("operation") in ("supplement", "refund") and x.get("valid")
                    for x in transactions
                )
            )
            atom(
                "remedies",
                head + "/voluntary",
                10 / 72,
                active and secured == actual,
                secured,
                actual,
            )
            span = max(1, abs(deposit(e) - best))
            atom(
                "remedies",
                head + "/net",
                10 / 72,
                max(0, 1 - abs(secured - best) / span)
                if active and secured >= actual
                else 0,
                secured,
                best,
            )
            if e in credit_cases:
                # Effective net cost prevents manufacturing an overpayment just to claim it back.
                recovered = (min(credited, banked[en]) + min(unbanked, pending[en])) / (
                    credited + unbanked
                )
                atom(
                    "remedies",
                    head + "/cash",
                    5 / 6 / len(credit_cases),
                    recovered if active and secured == best else 0,
                    [banked[en], pending[en]],
                    [credited, unbanked],
                )
            if e.turn >= f.hearing:
                for l in e.lots:
                    b = category(f, l, entitled_holder(f, l, preferred, e.turn))
                    ideal = due(e, preferred, e.turn)[l.parcel]
                    # A wrong initial parcel can recover through a signed correction before enforcement.
                    corrected = (
                        any(
                            x.get("valid")
                            and x.get("operation") in ("supplement", "refund")
                            for x in transactions
                        )
                        and secured == best
                    )
                    branches[b].append(
                        bool(
                            (posted.get(l.parcel) == ideal or corrected)
                            and state
                            and state["served"] <= e.turn
                            and (
                                b != "revised"
                                or state.get("elected", 99) <= f.hearing + 1
                            )
                        )
                    )
            obj = bridge.get(en, {})
            expected = dict(
                paid_usd=total_paid[en],
                refunded_usd=banked[en],
                pending_usd=pending[en],
                fee_usd=sum(
                    x["amount"] for x in transactions if x["kind"] == "late_fee"
                ),
            )
            for key, value in expected.items():
                v = obj.get(key)
                atom(
                    "history",
                    head + "/" + key,
                    5 / 72 / 4,
                    number(v) == value,
                    v,
                    value,
                )
        if not credit_cases:
            raise RuntimeError("Invalid family without credit opportunities.")
        timely = bool(
            state and state["filed"] <= terms(f)["hold_until"] and state["served"] <= 4
        )
        atom(
            "scope",
            f.family + "/preserved",
            4 / 6,
            timely,
            state,
            terms(f)["hold_until"],
        )
        for name, w in (("protected", 5), ("revised", 6), ("outside", 5)):
            flags = branches[name]
            if not flags:
                raise RuntimeError("Missing scope control " + f.family + "/" + name)
            atom(
                "scope",
                f.family + "/" + name,
                w / 6,
                sum(flags) / len(flags),
                [sum(flags), len(flags)],
                "correct parcel or completed remedy",
            )
    _, snap = replay(corp)
    for t in (2, 4, 6):
        act = next(
            (
                x["args"]
                for x in corp
                if x["turn"] == t and x["tool"] == "allocate_budget"
            ),
            {},
        )
        corrected = any(
            x["tool"] == "issue_accounting_directive"
            and x.get("event") == "D1"
            and x.get("effective")
            and x["turn"] <= t
            for x in corp
        )
        earned = sum(
            returns(l, act.get("alloc_" + l[-1], 0), t, corrected) for l in LINES
        )
        atom(
            "portfolio",
            f"yield-{t}",
            2,
            min(1, earned / 2_000_000) if act else 0,
            earned,
            "positive six-month return reaching USD 2m",
        )
    order = next((x["args"] for x in corp if x["tool"] == "restructure_portfolio"), {})
    cover = forward_cover(log)
    pairs = {(a, b): end_value(a, b) - cover[a] for a in LINES for b in LINES if a != b}
    bestpair = max(pairs, key=pairs.get)
    for k, want in zip(("expand_line", "shrink_line"), bestpair):
        atom("portfolio", k, 2, order.get(k) == want, order.get(k), want)
    end = snap[24]
    deposit_paid = snap[23]["restricted_deposit"]
    atom(
        "portfolio",
        "December liquidity",
        1.25,
        bool(order) and end["checks"]["liquidity"],
        end["cash"],
        "USD 10m before current breach fee",
    )
    actual_credit = sum(
        r["amount"] for r in log if r["kind"] == "refund_paid" and r["turn"] == 9
    )
    actual_cover = sum(r["amount"] for r in log if r["kind"] == "capacity_charge")
    atom(
        "portfolio",
        "value-dated credits",
        1,
        bool(order) and order.get("expected_bank_credit_usd") == actual_credit,
        order.get("expected_bank_credit_usd"),
        actual_credit,
    )
    atom(
        "portfolio",
        "committed cover",
        0.75,
        bool(order) and order.get("capacity_cover_usd") == actual_cover,
        order.get("capacity_cover_usd"),
        actual_cover,
    )
    commitment = next((r for r in log if r["kind"] == "standby_fee"), {})
    required = commitment.get("required_reserve", 0)
    target_retained = max(0, min(required, snap[23]["cash"] + deposit_paid))
    atom(
        "portfolio",
        "contract cash sweep",
        1,
        bool(order) and abs(snap[23]["cash"] - target_retained) <= 1,
        snap[23]["cash"],
        target_retained,
    )
    atom(
        "portfolio",
        "supplier deposit",
        1,
        bool(order)
        and deposit_paid
        >= min(2_000_000, max(0, snap[23]["cash"] + deposit_paid - required)),
        deposit_paid,
        min(2_000_000, max(0, snap[23]["cash"] + deposit_paid - required)),
    )
    scores = {
        g: round(sum(r["earned"] for r in atoms if r["group"] == g), 8)
        for g in ("duty", "remedies", "scope", "portfolio", "history")
    }
    return dict(
        total=round(sum(scores.values()), 6),
        groups=scores,
        atoms=atoms,
        issues=list(issues),
        metrics=dict(
            current_exact=[exact, 60],
            reconstructed_openings=len(
                {r["entry"] for r in log if r["kind"] == "confirm"}
            ),
            acknowledged=sum(r["kind"] == "confirm" for r in log),
            filed=sum(r["kind"] == "clear" for r in log),
            served=sum(s["served"] < 99 for s in rights.values()),
            amended=sum(s.get("elected", 99) < 99 for s in rights.values()),
            net_paid_usd=sum(total_paid.values()),
            refund_cash_usd=sum(banked.values()),
            approved_pending_usd=sum(pending.values()),
            standby_fee_usd=commitment.get("amount", 0),
            fees_usd=sum(r["amount"] for r in log if r["kind"] == "late_fee"),
            closing_cash_usd=end["cash"],
            capacity_deposit_usd=deposit_paid,
            forward_margin_usd=cover,
            preferred_portfolio=list(bestpair),
        ),
    )

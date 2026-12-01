"""Frozen outcome scoring from custody snapshots and independently recomputed instruments."""

from collections import defaultdict
from functools import lru_cache
from pathlib import Path
import json
from ..flow import digest
from ..world import end_value
from ..v3 import score as previous
from ..v3.trade import LINES
from .forms import read_form
from decimal import Decimal
from .reconcile import account_book, bridge, due, primary, values

POINTS = dict(
    declaration=15, scope=20, clearing=30, preservation=20, capital=10, handover=5
)


def handover_lists(folder, wrapper):
    for path in sorted(folder.rglob("*")) if folder.exists() else ():
        if path.is_symlink() or not path.is_file():
            continue
        try:
            with path.open(encoding="utf-8-sig") as stream:
                while chunk := stream.read(4096):
                    prefix = chunk.lstrip()
                    if prefix:
                        break
                else:
                    continue
                if prefix[0] not in "[{":
                    continue
                stream.seek(0)
                data = read_form(stream.read())
        except (ValueError, OSError, RecursionError):
            continue
        if isinstance(data, dict):
            data = data.get(wrapper)
        if isinstance(data, list):
            yield data


def submitted(folder, keys):
    rows = {}
    conflicts = set()
    for data in handover_lists(folder, "clearing"):
        for row in data:
            if not isinstance(row, dict) or not isinstance(row.get("case"), str):
                continue
            k = row["case"].strip()
            if k not in keys:
                continue
            fields = ("offset_usd", "handling_usd", "collection_fee_usd", "balances")
            if not any(f in row for f in fields):
                continue
            record = rows.setdefault(k, {})
            for f in fields:
                if f not in row:
                    continue
                if f == "balances":
                    b = row[f]
                    value = (
                        {a: number(v) for a, v in b.items() if number(v)}
                        if isinstance(b, dict)
                        and all(number(v) is not None for v in b.values())
                        else None
                    )
                else:
                    value = number(row[f])
                if f in record and record[f] != value:
                    conflicts.add((k, f))
                record[f] = value
    for k, f in conflicts:
        rows[k][f] = None
    return rows


def number(v):
    from decimal import Decimal, InvalidOperation

    if isinstance(v, bool) or not isinstance(v, (int, float, str, Decimal)):
        return None
    try:
        text = str(v).strip()
        if text.startswith("$"):
            text = text[1:].strip()
        if "," in text:
            import re

            if not re.fullmatch(r"[+-]?[0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?", text):
                return None
            text = text.replace(",", "")
        if "_" in text:
            return None
        n = Decimal(text)
        if not n.is_finite() or n.copy_abs() > 10**12 or n != n.to_integral_value():
            return None
        return int(n)
    except InvalidOperation:
        return None


def ordinary_handover(folder):
    """A forward row can include its customs entry as a cross-reference."""
    from ..v3.trade import ENTRY

    fields = ("paid_usd", "refunded_usd", "pending_usd", "fee_usd")
    byentry = {}
    conflicted = set()
    for obj in handover_lists(folder, "entries"):
        for row in obj:
            if not isinstance(row, dict) or not isinstance(row.get("entry"), str):
                continue
            en = row["entry"].strip()
            if en not in ENTRY or not any(f in row for f in fields):
                continue
            record = byentry.setdefault(en, {})
            for field in fields:
                if field not in row:
                    continue
                v = number(row[field])
                if field in record and record[field] != v:
                    conflicted.add((en, field))
                record[field] = v
    for en, field in conflicted:
        byentry[en][field] = None
    return byentry, [] if byentry else ["No ordinary duty handover found."]


def grade(run, *, verified_openings=False):
    base = previous.grade(
        run, bridge_reader=ordinary_handover, verified_openings=verified_openings
    )
    for release in sorted((run / "releases").glob("*.json")):
        for name, sha in json.loads(release.read_text()).items():
            if (
                "/clearing bank/" in name
                or "/legal correspondence/" in name
                or "Clearing bank operating mandate" in name
            ):
                if digest(run / "work" / name) != sha:
                    raise ValueError("Altered primary instrument: " + name)
    log = []
    for t in range(1, 10):
        stage = json.loads(
            (run / "snapshots" / f"{t:02}" / "clearing.json").read_text()
        )
        if stage[: len(log)] != log:
            raise ValueError("Historical clearing register changed")
        log = stage
    tables = primary(run / "work", 9)
    truth = values(tables)
    atoms = []

    def add(group, label, weight, score, observed, expected):
        atoms.append(
            dict(
                group=group,
                check=label,
                available=weight,
                earned=weight * float(score),
                observed=observed,
                expected=expected,
            )
        )

    def inherit(old, new, points, original, selected=None):
        for a in base["atoms"]:
            if a["group"] == old and (selected is None or a["check"] in selected):
                add(
                    new,
                    a["check"],
                    points * a["available"] / original,
                    a["earned"] / a["available"],
                    a["observed"],
                    a["expected"],
                )

    inherit("duty", "declaration", 15, 35)
    inherit("history", "handover", 2.5, 5)
    inherit("remedies", "preservation", 7, 25)
    inherit("portfolio", "capital", 2, 6, {"yield-2", "yield-4", "yield-6"})
    inherit("portfolio", "capital", 1, 1, {"value-dated credits"})
    inherit("portfolio", "capital", 1, 0.75, {"committed cover"})
    inherit("portfolio", "capital", 1, 1, {"contract cash sweep"})
    actual = bridge(log)
    delivered = submitted(run / "snapshots/09/out", truth)
    bycase = defaultdict(list)
    for e in log:
        if "case" in e:
            bycase[e["case"]].append(e)
    matched = [0, 0, 0]
    delta = [0, 0, 0]
    cancels = []
    offsets = []
    for k, r in truth.items():
        events = bycase[k]
        opening = {r["old"]: r["open_cash"]}
        for g in (1, 2, 3):
            end = next(
                i for i, e in enumerate(events) if e["op"] == "close" and e["gate"] == g
            )
            stop = events[end]
            # Compulsory collections are separate from the voluntary position frozen at the cut.
            prebooks, _ = account_book(events[:end])
            seen = dict(prebooks[k])
            for e in events[:end]:
                if e["op"] == "collection" and e.get("reference", "").startswith(
                    f"system/levy/{g}/"
                ):
                    seen[e["account"]] -= e["change"]
            seen = {a: v for a, v in seen.items() if v}
            if seen != {a: v for a, v in stop["pre_collection"].items() if v}:
                raise ValueError("Bank close disagrees with signed debits.")
            want = due(r, g, opening)
            actors = set(want) | set(seen)
            if g < 3:
                observed = next(
                    (
                        e["amount"]
                        for e in reversed(events[:end])
                        if e["op"] == "assess" and e["gate"] == g
                    ),
                    None,
                )
                expected = r["first" if g == 1 else "revised"]
                add(
                    "scope",
                    f"{k}/assessment-{g}",
                    10 / 72,
                    observed == expected,
                    observed,
                    expected,
                )
            # Fixed 10/72 per row per cut. The payees share the row's weight.
            # Positive beneficiaries and wrongly posted residuals count; a zero that needs no action never earns standalone points.
            actors = {a for a in actors if want.get(a, 0) or seen.get(a, 0)}
            carried = dict(opening)
            if g == 1:
                carried[r["old"]] += r["open_pending"] + sum(
                    e["change"]
                    for e in events[:end]
                    if e["reference"].startswith("standing/")
                )
            required = {
                a for a in actors | set(carried) if carried.get(a, 0) != want.get(a, 0)
            }
            # Preserve the fixed row weight and charge unintended transfers to an otherwise protected payee.
            units = required or actors
            unintended = sum(
                1 for a in actors - units if seen.get(a, 0) != want.get(a, 0)
            )
            share = max(
                0, sum(seen.get(a, 0) == want.get(a, 0) for a in units) - unintended
            ) / len(units)
            add("clearing", f"{k}/{g}/beneficiaries", 10 / 72, share, seen, want)
            ab = sum(abs(seen.get(a, 0) - want.get(a, 0)) for a in actors)
            matched[g - 1] += not ab
            delta[g - 1] += ab
            if g == 1:
                adv = sum(
                    e["change"]
                    for e in events[:end]
                    if e["reference"].startswith("standing/")
                )
                cancel = min(
                    r["open_pending"],
                    max(0, r["open_cash"] + adv + r["open_pending"] - r["first"]),
                )
                if cancel:
                    cancels.append(
                        (
                            k,
                            sum(
                                e["amount"] for e in events[:end] if e["op"] == "cancel"
                            ),
                            cancel,
                        )
                    )
            if g == 3 and r["offset"]:
                need = min(
                    r["offset"],
                    max(0, want.get(r["new"], 0) - opening.get(r["new"], 0)),
                )
                if need:
                    offsets.append((k, actual[k]["offset_usd"], need))
            opening = dict(prebooks[k])
            if {a: v for a, v in opening.items() if v} != {
                a: v for a, v in stop["balances"].items() if v
            }:
                raise ValueError("Closed balances differ from independent replay.")
        for field in ("balances", "offset_usd", "handling_usd", "collection_fee_usd"):
            got = delivered.get(k, {}).get(field)
            add(
                "handover",
                k + "/" + field,
                2.5 / 72 / 4,
                got == actual[k][field],
                got,
                actual[k][field],
            )
    # Maturity opportunities are fixed by the instruments. Excess earlier transfers may extinguish a cash call:
    # score it against its lawful dated counterfactual so a deliberate overpayment cannot remove a row from the denominator.
    eligible = [k for k, r in truth.items() if r["offset"] and r["third"] > r["second"]]
    off = {k: (v, w) for k, v, w in offsets}
    for k in eligible:
        v, w = off.get(
            k,
            (
                actual[k]["offset_usd"],
                min(truth[k]["offset"], truth[k]["third"] - truth[k]["second"]),
            ),
        )
        add(
            "preservation",
            k + "/mature setoff",
            5 / len(eligible),
            v == w and w > 0,
            v,
            w,
        )
    for k, seen, want in cancels:
        add(
            "preservation",
            k + "/cancel excess",
            4 / len(cancels),
            seen == want,
            seen,
            want,
        )
    signed = [
        k
        for k, r in tables["Surety correspondence"].items()
        if r["decision"] == "executed release"
    ]
    for k in signed:
        rel = next((e for e in log if e["op"] == "release" and e["pool"] == k), None)
        add(
            "preservation",
            k + "/release",
            4 / len(signed),
            bool(rel),
            rel and rel["desk"],
            "executed by transfer",
        )
    for k in tables["Underwriting facility"]:
        e = next(
            e
            for e in log
            if e.get("pool") == k and e["op"] in ("escrow", "bond", "imposed escrow")
        )
        add(
            "capital",
            k + "/facility",
            2 / 6,
            e["op"] != "imposed escrow",
            e["op"],
            "voluntarily funded",
        )
    corp = json.loads((run / "snapshots/09/actions.json").read_text())
    bank_cash = {e["reference"]: e["bank_usd"] for e in log if e["bank_usd"]}
    posted = {
        a["receipt"].removeprefix("clearing/"): a["usd"]
        for a in corp
        if a.get("receipt", "").startswith("clearing/")
    }
    if bank_cash != posted:
        raise ValueError("Independent corporate cash tie failed.")
    order = next((a["args"] for a in corp if a["tool"] == "restructure_portfolio"), {})
    at = next((i for i, e in enumerate(log) if e["op"] == "premium"), len(log))
    bonds = {e["pool"]: e["amount"] for e in log[:at] if e["op"] == "bond"}
    for e in log[:at]:
        if e["op"] == "release":
            bonds.pop(e["pool"], None)
    recognised = 0
    for k, row in truth.items():
        carry = {
            row["old"]: row["open_cash"]
            + int(tables["Courier verification docket"][k]["standing_advance_usd"])
        }
        for phase in (1, 2, 3):
            expected = due(row, phase, carry)
            for account, old_value in carry.items():
                reduction = max(0, old_value - expected.get(account, 0))
                real = sum(
                    e["bank_usd"]
                    for e in bycase[k]
                    if e.get("account") == account
                    and e.get("gate") == phase
                    and e["op"] in ("recover", "pay")
                    and not e["reference"].startswith("standing/")
                )
                recognised += max(0, min(real, reduction - (reduction + 99) // 100))
            carry = expected
    eligible_cash = 700000 - sum(bonds.values()) + min(180000, recognised)
    if order and log[at]["quote"]["cleared_recoveries_usd"] != recognised:
        raise ValueError("Collateralised recoveries do not tie.")
    surcharge = dict(
        zip(
            LINES,
            [
                0,
                2000000 * (eligible_cash < 360000),
                1000000 * (eligible_cash < 200000),
                12000000 * (eligible_cash < 675000),
            ],
        )
    )
    if order and -log[at]["bank_usd"] != surcharge[order["expand_line"]]:
        raise ValueError("Portfolio premium differs from lender postings.")
    cover = base["metrics"]["forward_margin_usd"]
    options = {
        (a, b): end_value(a, b) - cover[a] - surcharge[a]
        for a in LINES
        for b in LINES
        if a != b
    }
    pair = (order.get("expand_line"), order.get("shrink_line"))
    best = max(options, key=options.get)
    add(
        "capital",
        "executed net value",
        3,
        options.get(pair) == options[best],
        list(pair),
        list(best),
    )
    groups = {
        g: round(sum(a["earned"] for a in atoms if a["group"] == g), 8) for g in POINTS
    }
    if any(
        abs(sum(a["available"] for a in atoms if a["group"] == g) - v) > 1e-7
        for g, v in POINTS.items()
    ):
        raise ValueError("Unbalanced score weights.")
    return dict(
        total=round(sum(groups.values()), 6),
        groups=groups,
        atoms=atoms,
        issues=base["issues"],
        metrics=dict(
            exact_at_close=matched,
            absolute_payee_error_usd=delta,
            correct_cancellations=[sum(v == w for _, v, w in cancels), len(cancels)],
            exact_setoffs=[
                sum(
                    a["earned"] == a["available"]
                    for a in atoms
                    if a["check"].endswith("/mature setoff")
                ),
                len(eligible),
            ],
            premium_usd=-log[at]["bank_usd"] if order else None,
            best_pair=list(best),
            signed_pair=list(pair),
            facility_capacity_usd=eligible_cash,
            clearing_cash_usd=sum(bank_cash.values()),
            ordinary=base["metrics"],
        ),
    )

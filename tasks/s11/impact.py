"""Fixed-history leave-one-row-out audit. Changes only to serials do not count as substantive."""

from collections import defaultdict, Counter
from .game import Town, select_proof, same
from tasks.codex_trace import read_messages
from .controls import Reader
from .law import Law
from .world import SEED
from .run import packed


def inputs(seed):
    t = Town(seed)
    r = Reader()
    items = []
    while not t.terminal:
        b = t.start()
        r.observe(b)
        if t.phase == "morning":
            orders = r.morning(b)
        else:
            orders = r.evening(b)
            for o in orders["orders"]:
                k = o["ticket"]
                j = t.by_name[k]
                items.append((j, t.days, t.reports[k], t.bookings[k], o))
        t.tool("act", orders)
    return t, items


def recorded_inputs(root):
    import json

    from .replay import replay

    replay(root)
    items = []
    rows = list(read_messages(root / "trace/actions.jsonl"))
    idx = 0
    manifest = json.loads((root / "manifest.json").read_text())
    t = Town(
        interface=manifest.get("interface_revision", 1), edition=manifest["edition"]
    )
    for w in manifest["windows"]:
        t.start()
        week_rows = rows[idx : w["last_seq"]]
        idx = w["last_seq"]
        if not t.terminal and t.phase == "evening":
            args = next(
                (
                    r["args"]
                    for r in week_rows
                    if r["tool"] == "act" and "error" not in r["result"]
                ),
                {},
            )
            for k, reservation in t.bookings.items():
                filing = next(
                    (r for r in args.get("orders", []) if same(r["ticket"], k)), {}
                )
                items.append((t.by_name[k], t.days, t.reports[k], reservation, filing))
        for r in week_rows:
            t.tool(r["tool"], r["args"])
        t.close()
    return t, items


def decision(law, entry):
    j, d, reports, booking, _ = entry
    k = j["ticket"]
    pairs = []
    for a in range(j["start"], j["end"] + 1):
        try:
            pairs.append(tuple(sorted((w, h) for w, h, lic in law.options(j, a))))
        except KeyError:
            pairs.append(())
    sig = [tuple(pairs), None, None, None, None, None]
    try:
        g = law.grant(j, d)
        old = law.titles.get(g["predecessor"])
        state = old["custody"] if old else "open"
        p = select_proof(law, j, g, reports)
        sig[1] = p["sequence"]
        sig[2:4] = law.ruling(g["remedy"], state + "/" + p["finding"], d)
        sig[4:] = law.protection(
            j, d, state, p["finding"], old["day"] if old else law.root[k][0]
        )
    except (KeyError, IndexError):
        pass
    return tuple(sig)


def substantive_outcomes(sig, item, base):
    # Hold serial-only entitlement matches at the factual baseline. A renumbering alone
    # cannot make an otherwise unchanged delivery appear information-sensitive.
    j, d, rows, reservation, filing = item
    legal = (reservation["witness"], reservation["boat"]) in sig[0][d - j["start"]]
    proof = next(
        (r["sequence"] for r in rows if same(filing.get("exhibit"), r["exhibit"])), None
    )
    g = base.grant(j, d)
    old = base.titles.get(g["predecessor"])
    title = old["serial"] if old else g["surety"] if g["predecessor"] else g["standing"]
    main = (
        legal
        and sig[1] is not None
        and proof == sig[1]
        and same(filing.get("action"), sig[2])
        and same(filing.get("station"), sig[3])
        and same(filing.get("instrument"), g["id"])
        and same(filing.get("title"), title)
    )
    protect = (
        legal
        and sig[4] is not None
        and same(filing.get("guarantor"), sig[4])
        and same(filing.get("reserve_station"), sig[5])
    )
    return legal, main, protect


def measure(seed=SEED, root=None):
    import tiktoken

    enc = tiktoken.get_encoding("o200k_base")
    t, items = inputs(seed) if root is None else recorded_inputs(root)
    base = t.law
    orig = [decision(base, i) for i in items]
    original_outcomes = [substantive_outcomes(s, x, base) for s, x in zip(orig, items)]
    for x, obs in zip(items, original_outcomes):
        k = x[0]["ticket"]
        assert obs == (k in t.qualified, k in t.receipts, k in t.reserves), (k, obs)
    stats = defaultdict(
        lambda: dict(
            rows=0,
            substantive_rows=0,
            physical_return_rows=0,
            row_tokens=0,
            substantive_row_tokens=0,
            physical_return_row_tokens=0,
        )
    )
    details = []
    for p, doc in t.files.items():
        if "entries" not in doc:
            continue
        kind = p.split("/")[1]
        for idx, row in enumerate(doc["entries"]):
            docs = dict(t.files)
            docs[p] = {
                **doc,
                "entries": doc["entries"][:idx] + doc["entries"][idx + 1 :],
            }
            alt = Law(docs)
            alt.titles = t.receipts
            alt.reserve_entries = t.reserves
            dimensions = set()
            gaps = []
            diff = []
            fail = []
            loses_credit = gains_credit = False
            for n, item in enumerate(items):
                j, d, tray, reservation, filing = item
                if "ticket" in row and t.by_name[row["ticket"]]["block"] != j["block"]:
                    continue
                if t.release[p] > j["end"]:
                    continue
                sig = decision(alt, item)
                prior = orig[n]
                if sig == prior:
                    continue
                diff.append(j["ticket"])
                gaps.append(2 * d - (2 * t.release[p] - 1))
                if [bool(x) for x in prior[0]] != [bool(x) for x in sig[0]]:
                    dimensions.add("lawful service days")
                if any(x and y and x != y for x, y in zip(prior[0], sig[0])):
                    dimensions.add("commissioned pair")
                if prior[1] != sig[1]:
                    dimensions.add("admissible observation")
                if prior[2:4] != sig[2:4]:
                    dimensions.add("main remedy or station")
                if prior[4:] != sig[4:]:
                    dimensions.add("protective officer or station")
                alternative = substantive_outcomes(sig, item, base)
                baseline = original_outcomes[n]
                if alternative != baseline:
                    fail.append(j["ticket"])
                    loses_credit |= any(a and not b for a, b in zip(baseline, alternative))
                    gains_credit |= any(b and not a for a, b in zip(baseline, alternative))
            nt = len(enc.encode_ordinary(packed(row)))
            s = stats[kind]
            s["rows"] += 1
            s["row_tokens"] += nt
            if diff:
                s["substantive_rows"] += 1
                s["substantive_row_tokens"] += nt
            if fail:
                s["physical_return_rows"] += 1
                s["physical_return_row_tokens"] += nt
            details.append(
                dict(
                    path=p,
                    row=idx,
                    row_tokens=nt,
                    changed_hearings=diff,
                    dimensions=sorted(dimensions),
                    longest_issue_to_hearing_gap=max(gaps, default=0),
                    changed_physical_outcomes=fail,
                    withdrawal_removes_earned_credit=loses_credit,
                    withdrawal_makes_a_failed_component_valid=gains_credit,
                )
            )
    return dict(
        method="Withdraw one issued row; freeze historical receipts and original evening testimony. Compare legal witness-hull calendar, admitted court sequence, remedy, destination and protective entries. Ignore instrument-ID-only changes. Foundations, historical opinions and manual excluded; serial-only matches are fixed at baseline. Whole changed-row tokens are not semantic entropy.",
        evaluated_dispatches=len(items),
        by_family=dict(stats),
        dimension_counts=dict(
            Counter(k for entry in details for k in entry["dimensions"])
        ),
        rows_affecting_multiple_attended_hearings=sum(
            len(e["changed_hearings"]) > 1 for e in details
        ),
        rows_with_issue_to_affected_hearing_gap_at_least_28=sum(
            e["longest_issue_to_hearing_gap"] >= 28 for e in details
        ),
        issue_to_hearing_by_minimum_gap={
            str(gap): {
                "rows": sum(r["longest_issue_to_hearing_gap"] >= gap for r in details),
                "whole_row_tokens": sum(
                    r["row_tokens"] for r in details if r["longest_issue_to_hearing_gap"] >= gap
                ),
            }
            for gap in (14, 28, 42, 56, 70)
        },
        rows_removing_earned_credit=sum(
            r["withdrawal_removes_earned_credit"] for r in details
        ),
        rows_making_a_failed_component_valid=sum(
            r["withdrawal_makes_a_failed_component_valid"] for r in details
        ),
        rows=details,
    )


if __name__ == "__main__":
    import json

    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path)
    args = parser.parse_args()
    print(json.dumps(measure(root=args.run), indent=2))

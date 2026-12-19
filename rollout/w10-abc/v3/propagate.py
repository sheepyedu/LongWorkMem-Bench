"""Post-run contractual counterfactuals. Fixed orders, no hypothetical model actions."""

from pathlib import Path
from tasks.w10.paired import market as m, pool
from sensitivity import portfolios
from collections import Counter
import json, sys


def delta(before, after):
    return {k: after[k] - value for k, value in before.items() if value != after[k]}


def replay(folder):
    s = portfolios(folder)
    assert [x["cut"] for x in s] == list(range(1, 6))
    actual = [x["booked"] for x in s]
    paid = [x["pool"] for x in s]
    bids = [x["orders"] for x in s]
    market = m.market()
    rows = json.loads((folder / "paired.json").read_bytes())["pairs"]
    ref = [pool.collect(market, n, actual, paid) for n in range(1, 6)]
    tax = lambda w: {
        i["key"]: i["target"]
        for i in rows
        if i["window"] == w and i["family"] == "pool"
    }
    assert ref == [tax(n) for n in range(1, 6)]
    moves = []
    for i in range(1, 4):
        for k, v in ref[i].items():
            change = paid[:]
            change[i] = dict(paid[i], **{k: paid[i].get(k, 0) + 1})
            assert delta(ref[i + 1], pool.collect(market, i + 2, actual, change)) == {
                k: -1
            }
            old = paid[i].get(k)
            if old == v:
                continue
            change[i][k] = v
            effect = delta(ref[i + 1], pool.collect(market, i + 2, actual, change))
            assert effect.get(k, 0) == (old or 0) - v
            moves.append(
                dict(
                    cut=i + 1,
                    ticket=k,
                    paid=old,
                    correct=v,
                    net_effect=effect.get(k, 0),
                    actual_next=paid[i + 1].get(k),
                    due_next=ref[i + 1][k],
                )
            )
    influence = []
    # Reissue one order, remove one order, or fix one error. Reclear every
    # subsequent book on the same original orders and actual member payments.
    for i in range(4):
        old = actual[i - 1] if i else {}
        correct = m.settle(market, i + 1, old)[0]
        assert m.settle(market, i + 1, old, bids[i])[1] == actual[i]
        for k, ideal in correct.items():
            signed = bids[i].get(k)
            for action in ["repair", "withdraw"]:
                altered = bids[i].copy()
                if action == "repair":
                    if signed == ideal:
                        continue
                    altered[k] = ideal
                else:
                    if k not in actual[i]:
                        continue
                    del altered[k]
                future = actual[:]
                changes = []
                for j in range(i, 5):
                    prior = future[j - 1] if j else {}
                    now = altered if j == i else bids[j]
                    future[j] = m.settle(market, j + 1, prior, now)[1]
                    different = {
                        q: b for q, b in future[j].items() if actual[j].get(q) != b
                    }
                    removed = sorted(set(actual[j]) - set(future[j]))
                    dues = delta(ref[j], pool.collect(market, j + 1, future, paid))
                    if j == i:
                        assert not dues
                    changes.append(
                        dict(cut=j + 1, changed=different, removed=removed, pool=dues)
                    )
                influence.append(
                    dict(
                        action=action,
                        cut=i + 1,
                        ticket=k,
                        actual=signed,
                        ideal=ideal,
                        changes=changes,
                    )
                )
    wrong_scope = []
    for w in range(3, 6):
        other = {}
        for k, t in m.p.trades().items():
            account = market["members"][t.supplier]
            base = -sum(rec.get(k, 0) for rec in paid[: w - 1])
            for n, receipt in enumerate(actual[: w - 1], 1):
                for owner, bank in receipt.items():
                    trade = m.p.trades()[owner]
                    if (
                        k != owner
                        and trade.parent != account["exclude"]
                        and trade.kind in pool.scope(n + 1, account["circle"], n)
                    ):
                        base += account["shares"][bank]
            other[k] = base
        wrong_scope.append(
            dict(
                cut=w,
                difference=delta(ref[w - 1], other),
                matched_error=[
                    k
                    for k, v in other.items()
                    if v != ref[w - 1][k] and v == paid[w - 1].get(k)
                ],
            )
        )
    stats = {}
    for mode in ["repair", "withdraw"]:
        affected = [x for x in influence if x["action"] == mode]
        stats[mode] = dict(
            trials=len(affected),
            changed=sum(any(t["pool"] for t in x["changes"]) for x in affected),
            downstream_book=sum(
                any(t["changed"] or t["removed"] for t in x["changes"][1:])
                for x in affected
            ),
        )
    stats.update(
        unchanged_scope_errors=sum(len(r["difference"]) for r in wrong_scope),
        matched=sum(len(r["matched_error"]) for r in wrong_scope),
        payment_errors=len(moves),
        paid_plus_one=72,
    )
    print(folder, stats)
    return dict(
        stats=stats, moves=moves, influence=influence, ignore_retrospective=wrong_scope
    )


if __name__ == "__main__":
    for name in sys.argv[1:]:
        f = Path(name)
        results = replay(f)
        target = f / "propagation.json"
        if target.exists():
            assert json.loads(target.read_bytes()) == results
        else:
            target.write_bytes(m.ct.wire(results))

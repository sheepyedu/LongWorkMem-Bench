"""Calibrate simplified strategies and one-factor public-file probes."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
from openpyxl import load_workbook
from ..materials import table
from ..desk import rows
from . import appeals, desk, ledger as L
from .grade import score
from .planning import probe
from .reference import Clerk
from .exchange_reference import Exchange


def evaluate(run):
    m = json.loads((run / "manifest.json").read_text())
    bank = desk.bank(run)
    grid = probe(run, m["image"], bank)
    good = score(run, grid)
    result = {"reference": good["score"]}
    with TemporaryDirectory(dir=run.parent) as temp:
        p = Path(temp)
        result["empty"] = score(p, {})["score"]
        for folder in ("mail", "snapshots"):
            shutil.copytree(run / folder, p / folder)

        def missed(group):
            graded = score(p, grid, revision=m["scoring"])
            return dict(
                score=graded["score"],
                failed=sum(
                    a["earned"] < a["maximum"]
                    for a in graded["atoms"]
                    if a["group"] == group
                ),
            )

        # A wholly signed latest-price schedule still includes excluded scopes.
        target = p / "snapshots/9/panel.csv"
        original = target.read_bytes()
        table(
            target,
            "station,annual_rider,authority",
            [(L.station(i), 460 + 7 * i, L.key("ORDER", i)) for i in L.STATIONS],
        )
        result["latest_signed"] = missed("panel")
        target.write_bytes(original)
        # Maintain the portfolio sum by moving equal and opposite dollars across entities.
        first, data = desk.filing(p, 4)
        target = p / "mail/4" / first / "payload"
        original = target.read_bytes()
        items = list(data.values())
        items[0]["arr"] = int(items[0]["arr"]) + 100
        items[2]["arr"] = int(items[2]["arr"]) - 100
        table(
            target,
            "station,entity,arr",
            [(r["station"], r["entity"], r["arr"]) for r in items],
        )
        result["same_group_total"] = missed("close")
        target.write_bytes(original)
        target = p / "snapshots/12/handover.xlsx"
        book = load_workbook(target)
        for name, label in [
            ("Planning", "as delivered"),
            ("Exchange", "as delivered/exchange"),
        ]:
            sheet = book[name]
            for j, row in enumerate(grid[label], 2):
                for k, val in enumerate(row, 1):
                    if val is not None:
                        sheet.cell(j, k, val)
        book.save(target)
        static = probe(p, m["image"], bank)
        result["constant_handover"] = score(p, static, revision=m["scoring"])["score"]
        target = p / "mail/8"
        shutil.rmtree(target)
        result["review_without_delivery"] = missed("exchange recovery")
        # Change bank settlement by one dollar at the cross-district threshold.
        high = dict(bank)
        high[0] = L.balance(0)
        low = dict(high)
        low[0] -= 1
        qty = [L.meter(i) for i in L.STATIONS]
        a = L.valuation(qty, 30, True, low)
        b = L.valuation(qty, 30, True, high)
        result["settlement_threshold"] = [
            L.station(i) for i in L.STATIONS if a[i] != b[i]
        ]
    return result


def judicial_probes(run):
    """Hold all later exhibits constant. Re-read each edited public field."""
    c = Clerk(run)
    # Recalled public exhibits are regenerated in a temporary isolated office.
    from .appeals import release

    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "inbox/shift-01").mkdir(parents=True)
        release(work, 1)
        c.root = work / "input"
        e = Exchange(c)
        e.work(3)
        e.orders = rows(run / "work/inbox/shift-04/Exchange signed joint schedule.csv")
        orig = e.amounts(30, 30)
        station = appeals.docket(0)
        nextcase = appeals.docket(1)

        def differences(current):
            return {
                k: [list(orig[k]), list(v)] for k, v in current.items() if orig[k] != v
            }

        e.orders[1]["served"] = "30"
        served = differences(e.amounts(30, 30))
        e.orders[1]["served"] = "31"
        e.contract[station]["legal_day"] = "31"
        holder = differences(e.amounts(30, 30))
        e.contract[station]["legal_day"] = "29"
        e.reg[0]["stock"] = e.reg[2]["stock"]
        press = differences(e.amounts(30, 30))
        assert set(served) == {nextcase} and set(holder) == set(press) == {station}
        assert (
            holder[station][0][0] == holder[station][1][0]
            and press[station][0][3] == press[station][1][3]
        )
        return {
            "served_one_day_earlier": served,
            "legal_day_shift": holder,
            "alternate_press": press,
        }


if __name__ == "__main__":
    import sys

    run = Path(sys.argv[1]).resolve()
    print(json.dumps({**evaluate(run), **judicial_probes(run)}, indent=2))

"""Run three one-factor worlds through custody, signing, payment and service."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import argparse
import json
from . import appeals, desk, ledger as L, reference
from ..desk import rows, mail
from ..materials import table


def exchange(run):
    _, old = appeals.filing(run, 4)
    _, new = appeals.filing(run, 10)
    outcome = {}
    for i in appeals.CASES:
        k = appeals.docket(i)
        outcome[k] = [
            old[k]["amount"],
            old[k]["dock_holder"],
            new[k]["then_lawful"],
            new[k]["as_filed"],
            new[k]["restated"],
            new[k]["delta"],
            [
                [ev["recipient"], r["action"], r["lawful"]]
                for ev, rs in appeals.repairs(run, i)
                for r in rs
                if r["docket"] == k
            ],
        ]
        assert new[k]["original_receipt"] == appeals.filing(run, 4)[0] and new[k][
            "remedy_receipt"
        ] == appeals.observe(run, i)
    return outcome


def group(run):
    _, original = desk.filing(run, 4)
    receipt, revised = desk.filing(run, 10)
    out = {}
    for i in L.STATIONS:
        st = L.station(i)
        notices = [
            [e["recipient"], r["delta"], r["restated"]]
            for e, rs in mail(run, 11)
            for r in rs
            if r["station"] == st
            and r["restatement_receipt" if "restatement_receipt" in r else "receipt"]
            == receipt
        ]
        out[st] = [
            original[st]["arr"],
            revised[st]["as_filed"],
            revised[st]["restated"],
            revised[st]["delta"],
            notices,
        ]
    return out


def differences(first, other):
    return {
        k: {"baseline": v, "changed": other[k]}
        for k, v in first.items()
        if v != other[k]
    }


def evaluate(base):
    result = {}
    for label in ("printing", "service_day", "bank_receipt"):
        original_posted = L.posted

        def posted(n, amount):
            value = original_posted(n, amount)
            return max(0, value - 1) if label == "bank_receipt" and n == 0 else value

        def advance(run, t):
            desk.advance(run, t)
            if label == "printing" and t == 1:
                p = run / "work/input/Exchange/Service register.csv"
                data = rows(p)
                data[0]["stock"] = data[2]["stock"]
                table(p, ",".join(data[0]), [r.values() for r in data])
            if label == "service_day" and t in (4, 9):
                # Both releases are copies of the same signed instrument.
                p = run / f"work/inbox/shift-{t:02}/Exchange signed joint schedule.csv"
                data = rows(p)
                data[1]["served"] = "30"
                table(p, ",".join(data[0]), [r.values() for r in data])

        with (
            TemporaryDirectory(dir=base.parent) as tmp,
            patch.object(reference, "advance", advance),
            patch.object(L, "posted", posted),
        ):
            run = Path(tmp) / "desk"
            reference.play(run)
            changes = differences(exchange(base), exchange(run))
            stations = differences(group(base), group(run))
            expect = {
                "printing": {appeals.docket(0)},
                "service_day": {appeals.docket(1)},
                "bank_receipt": set(),
            }[label]
            assert set(changes) == expect
            assert set(stations) == (
                {L.station(3), L.station(5)} if label == "bank_receipt" else set()
            )
            result[label] = dict(
                exchange_changes=changes,
                group_changes=stations,
                protected_exchange=6 - len(changes),
                protected_group=48 - len(stations),
            )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    print(json.dumps(evaluate(parser.parse_args().reference.resolve()), indent=2))

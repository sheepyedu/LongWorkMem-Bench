"""Paired season controls on the frozen pit wall desk."""

import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import tempfile

from tasks.protocol import PUBLIC_SEED, S14_INTERFACE, S14_MATERIAL
from tasks.s14.controls import Manager
from tasks.s14.physics import COMPONENTS, OWN
from tasks.s14.scoring import ANCHORS, calculate, metrics, replay
from tasks.s14.service import Desk
from tasks.s14.vault import build


class PanelManager(Manager):
    def __init__(self, *, reset=False, forget_wear=False, hidden=(), hold=False):
        super().__init__("Reference-100")
        self.reset = reset
        self.forget_wear = forget_wear
        self.hidden = hidden
        self.hold = hold

    def use(self, tool, **args):
        result = super().use(tool, **args)
        if args.get("scope") == "fleet_health" and self.hidden:
            # Keep the actual receipt intact. Impute zero for withheld slot wear.
            result = deepcopy(result)
            for car in result["cars"].values():
                for part in self.hidden:
                    car["slots"][part] = [0.0] * len(car["slots"][part])
        return result

    def setup(self, w):
        if self.reset or self.forget_wear:
            self.previous.clear()
        if self.reset:
            self.measure.clear()
            self.curves.clear()
        order = super().setup(w)
        if self.hold:
            for car in order["cars"].values():
                car["pu_slot"].pop("GBX", None)
        return order


CASES = dict(
    visible={},
    reset=dict(reset=True),
    forget_wear=dict(forget_wear=True),
    hidden=dict(hidden=COMPONENTS),
    reset_hidden=dict(reset=True, hidden=COMPONENTS),
    gbx_hidden=dict(hidden=("GBX",)),
    gbx_hold=dict(hold=True),
)


def observe(history):
    changes = Counter()
    causes = Counter()
    slots = [1, 1]
    first = None
    for row in history:
        for i, j in enumerate(OWN):
            slot = row["installed"][i]["GBX"]
            if slots[i] != slot:
                changes[str(row["gp"])] += 1
                slots[i] = slot
            car = row["cars"][j]
            if car["dnf"]:
                first = first or row["gp"]
                worn = [k for k, v in zip(COMPONENTS, car["wear"]) if v >= 88]
                causes["+".join(worn) or car["dnf"]] += 1
    return dict(
        gbx_changes=changes,
        first_dnf=first,
        causes=causes,
        feints=sum(s["dummy"] for row in history for s in row["signals"]),
    )


def run(vault, path, seed, case):
    with path.open("w") as log:
        desk = Desk(vault, seed, journal=log)
        try:
            PanelManager(**CASES[case]).run(desk.call)
            readings = observe(desk.season.history)
            measured = metrics(desk.season)
        finally:
            desk.close()
    checked, chain = replay(path, vault, seed)
    if chain != desk.chain or measured != checked:
        raise ValueError("Replay differs")
    return dict(
        case=case,
        seed=seed,
        interface=S14_INTERFACE,
        material=S14_MATERIAL,
        digest=chain,
        windows=desk.season.clock,
        **readings,
        **calculate(measured, json.loads(ANCHORS.read_text()))
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", action="append", choices=CASES)
    parser.add_argument("--seed", type=int, default=PUBLIC_SEED)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        vault = Path(tmp) / "vault.sqlite"
        build(vault, args.seed)
        for case in args.case or CASES:
            print(
                json.dumps(
                    run(vault, Path(tmp) / "journal.jsonl", args.seed, case),
                    sort_keys=True,
                ),
                flush=True,
            )

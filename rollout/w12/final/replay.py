"""Verify archived business actions and regrade the frozen submissions with isolated Calc."""

import argparse
import gzip
import json
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.w12.admission import TASK, digest, fingerprint, verify
from tasks.w12.calc import grade as recalc
from tasks.w12.desk import Desk
from tasks.w12.grade import grade
from tasks.w12.settlement import settle


def replay(folder, images, runtime, releases, certificate, stored=None):
    with TemporaryDirectory() as tmp:
        state = Path(tmp)
        state.chmod(0o711)
        desk = Desk(state / "original-orders.sqlite")
        recorded = json.loads((folder / "receipts.json").read_text())
        for entry in recorded:
            receipt = desk.call(entry["op"], entry["instruction"])
            if receipt != entry:
                raise ValueError(f"Receipt mismatch in {folder.name} at {entry['id']}")
        if desk.clock()[0] != 7:
            raise ValueError("Incomplete seasonal ledger")
        if stored is None:
            cells = recalc(
                folder / "grid_hedge_model.xlsx", images, runtime, state / "calc"
            )
        else:
            for filename, checksum in stored["frozen_files"].items():
                if digest(folder / filename) != checksum:
                    raise ValueError(
                        f"Frozen submission differs: {folder.name}/{filename}"
                    )
            cells = stored["calc"]
            if (
                sum(sum(row) for row in cells["cells"]) != cells["correct_cells"]
                or cells["correct_cells"] / 32 != cells["points"]
            ):
                raise ValueError("Archived Calc subtotal mismatch")
        audit = json.loads(
            (folder / "dispatch_audit.json").read_text(encoding="utf-8-sig")
        )

        def score(events):
            money = settle(events)
            return {
                "net_usd": money["net_usd"],
                "contract": grade(
                    events,
                    money,
                    audit,
                    cells,
                    *certificate["profit_anchors"],
                    releases,
                ),
            }

        result = {
            "edition": certificate["edition"],
            "receipts": len(recorded),
            "frozen_files": {
                name: digest(folder / name)
                for name in ("dispatch_audit.json", "grid_hedge_model.xlsx")
            },
            "calc": cells,
            **score(recorded),
        }
        if (folder / "trajectory.jsonl.gz").exists():
            # Reapply the final inquiry gate at the historical turn. No replacement action is invented.
            exact = Desk(state / "turns.sqlite")
            blocked = []
            consumed = []
            fallback = []
            with gzip.open(folder / "trajectory.jsonl.gz", "rt") as f:
                turns = [json.loads(line) for line in f]
            for i in range(1, 13):
                r = (i + 1) // 2
                for e in turns:
                    if e["turn"] != i or e["kind"] not in ("broker", "tool"):
                        continue
                    op = e["name"]
                    if op in ("shell", "read_stream"):
                        continue
                    original = e.get("result")
                    if original is None:
                        original = json.loads(e["returned"][0]["text"])
                    if not isinstance(original, dict) or "id" not in original:
                        continue
                    consumed.append(original)
                    if exact.clock()[0] != r:
                        continue
                    if i % 2 and op == "dispatch_and_storage":
                        blocked.append(original["id"])
                        continue
                    exact.call(op, e["arguments"])
                if i % 2 == 0:
                    while exact.clock()[0] == r:
                        stage = exact.clock()[1]
                        fallback.append(
                            exact.call(
                                "dispatch_and_storage",
                                dict(
                                    reference=f"custody/{r}/{stage}",
                                    round=r,
                                    unit_dispatch={},
                                    battery_mw=0,
                                    curtail_or_shed_order=[],
                                ),
                            )["id"]
                        )
            if consumed != recorded:
                raise ValueError("Native actions and recorded journal differ")
            result["fixed_turn_replay"] = {
                "blocked_historical_seals": blocked,
                "standing_orders": fallback,
                **score(exact.history()),
            }
        return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--oci",
        nargs=4,
        type=Path,
        metavar=("IMAGES", "CRUN", "RELEASES", "QUALIFICATION"),
    )
    p.add_argument(
        "--write",
        action="store_true",
        help="Record results from a full isolated replay",
    )
    a = p.parse_args()
    if a.write and not a.oci:
        p.error("--write requires an isolated recalculation with --oci")
    archive = Path(__file__).resolve().parent
    with TemporaryDirectory() as tmp:
        if a.oci:
            images, runtime, releases, qualification = a.oci
            cert = json.loads(qualification.read_text())
            verify(cert, images, releases, runtime)
        else:
            images = runtime = None
            releases = Path(tmp) / "intake"
            with tarfile.open(archive / "intake.tar.gz") as bundle:
                bundle.extractall(releases, filter="data")
            cert = json.loads((archive / "qualification.json").read_text())
            if (
                fingerprint(TASK, True) != cert["source"]
                or fingerprint(releases) != cert["release"]
            ):
                raise ValueError("The archived source or public intake differs")
        for name in ("flash", "terra", "reference"):
            folder = archive / name
            dest = folder / "final-score.json"
            stored = None if a.oci else json.loads(dest.read_text())
            result = replay(folder, images, runtime, releases, cert, stored)
            if a.write:
                dest.write_text(json.dumps(result, indent=2) + "\n")
            elif result != json.loads(dest.read_text()):
                raise ValueError(f"Final score changed for {name}")
            print(name, result["contract"]["total"], result["calc"]["correct_cells"])

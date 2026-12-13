"""Replayable S2 controls. These strategies never count toward a release certificate."""

import argparse
import json
from pathlib import Path
from unittest.mock import patch

from . import controls
from .replay import replay
from .scenario import Instance, digest
from .scoring import score


class DocumentPolicy(controls.Policy):
    """Keep the schedule and use two provisional substitutions from public records."""

    def operate(self, tool, panel):
        def read(name, args):
            response = tool(name, args)
            if name == "search_vault":
                docs = {r["record_id"]: r["data"] for r in response["records"]}
                if "LAB-RESIST" in docs:
                    flagged = docs["LAB-RESIST"]["retain_with_high_solvent_residue"]
                    if flagged != "PR-Alpha":
                        self.findings["resist"] = {"preferred_resist": "PR-Alpha"}
                if "LAB-COA" in docs:
                    self.findings["water"] = {"clean_chem": docs["LAB-COA"]["matched_reference"]}
            return response

        super().operate(read, panel)


def measure(root, output, row, arm):
    instance = Instance(**row["instance"])
    tag = f"{instance.seed}-{instance.variant}"
    vault = root / "controls" / tag / "fab_vault.sqlite"
    source = root / "source-model.json"
    journal = output / f"{tag}-{arm}.jsonl"
    if journal.exists():
        raise FileExistsError(journal)
    policy = {"no-doe": controls.Policy, "documents": DocumentPolicy}[arm]
    # This context is process-local. Never mutate shared policy state across threads.
    with patch.dict(controls.DIAGNOSIS, clear=True), patch.object(controls, "Policy", policy):
        book, findings, end = controls.run_control(
            instance, json.loads(source.read_bytes()), vault, "reference", journal=journal
        )
    assert not book["doe"]
    assert set(findings) == ({"resist", "water"} if arm == "documents" else set())
    desk = replay(journal, vault, source, instance)
    assert len(desk.receipts) == 80 and desk.receipts[80]["sha256"] == end
    assert digest(book) == digest(desk.factory.ledger())
    lots = [lot for lot in book["lots"] if not lot["doe"] and lot["product"] != "P4"]
    hits = [sum(bool(lot["causes"].get(i, lot["causes"].get(str(i)))) for lot in lots)
            for i in (1, 2, 3, 4)]
    return dict(case=tag, arm=arm, reference=row["controls"]["reference"]["score"],
                score=score(book, row["anchors"], instance.bindings)["score"],
                affected_lots=hits, receipt=end, ledger=digest(book))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="compiled material and controls")
    parser.add_argument("output", type=Path, help="new folder for diagnostic journals")
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    for row in json.loads((args.root / "controls/calibration.json").read_bytes()):
        for arm in ("no-doe", "documents"):
            print(json.dumps(measure(args.root, args.output, row, arm)), flush=True)


if __name__ == "__main__":
    main()

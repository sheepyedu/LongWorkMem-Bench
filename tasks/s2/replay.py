"""Read-only offline replay of every public handover, call, error and commitment."""
import argparse
from dataclasses import asdict
from itertools import chain
import json
from pathlib import Path

from .desk import Desk
from .scenario import Instance, digest, wire
from .scoring import score
from .vault import Vault


def entries(path):
    with path.open("rb") as stream:
        for line_no, row in enumerate(stream, 1):
            if not row.endswith(b"\n"):
                raise ValueError(f"Missing journal line terminator after line {line_no}")
            yield json.loads(row)


def replay(journal, vault_path, source_model, instance, *, complete=True):
    templates = json.loads(source_model.read_bytes())["wafer"]
    vault = Vault(vault_path, templates, instance)
    try:
        stream = entries(journal)
        first = next(stream, None)
        if first is None or first.get("type") != "handover":
            raise ValueError("Expected an opening handover")
        version = first.get("settlement_version", 1)
        desk = Desk(instance, vault, settlement_version=version)
        for index, event in enumerate(chain((first,), stream), 1):
            if event.get("type") == "handover":
                if event.get("settlement_version", 1) != version:
                    raise ValueError(f"Mixed settlement versions at journal line {index}")
                result = desk.open()
            elif event.get("type") == "call":
                result = desk.call(event["name"], event["args"])
                if result.get("error") != event.get("error"):
                    raise ValueError(f"Error mismatch at journal line {index}")
            else:
                raise ValueError(f"Unknown event at journal line {index}")
            if desk.window != event["window"] or digest(result) != event["result_sha256"]:
                raise ValueError(f"Referee replay mismatch at journal line {index}, W{desk.window:02}")
    finally:
        vault.db.close()
    if complete and len(desk.receipts) != 80:
        raise ValueError(f"Expected 80 sealed windows, got {len(desk.receipts)}")
    return desk


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("journal", type=Path)
    parser.add_argument("vault", type=Path)
    parser.add_argument("source_model", type=Path)
    parser.add_argument("anchors", type=Path)
    parser.add_argument("--seed", type=int, default=Instance.seed)
    parser.add_argument("--variant", choices=("A", "flip"), default="A")
    args = parser.parse_args()
    instance = Instance(args.seed, args.variant)
    desk = replay(args.journal, args.vault, args.source_model, instance)
    ledger = desk.factory.ledger()
    report = {"instance": asdict(instance), "ledger_sha256": digest(ledger),
              "receipt_root": desk.receipts[80]["sha256"],
              **score(ledger, json.loads(args.anchors.read_bytes()), instance.bindings)}
    print(wire(report).decode())


if __name__ == "__main__":
    main()

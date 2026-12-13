"""Replay the accepted operations of a verified older journal on the current edition."""
import argparse
import json
from pathlib import Path

from .desk import Desk
from .replay import entries
from .scenario import EDITION, Instance, digest, wire
from .scoring import score
from .sources import sha_file
from .vault import Vault

ACTIONS = {"submit_fab_orders", "design_split_lot_doe", "tactical_notes", "commit_window"}


def rescore(original, vault_file, source, anchors, destination):
    instance = Instance()
    vault = Vault(vault_file, json.loads(source.read_bytes())["wafer"], instance)
    destination.mkdir(parents=True, exist_ok=False)
    journal = destination / "calls-v2.jsonl"
    desk = Desk(instance, vault, journal)
    changed = []
    try:
        for index, event in enumerate(entries(original), 1):
            if event["type"] == "handover":
                handover = desk.open()
                if handover["window"] != event["window"]:
                    raise ValueError("Original handover is out of sequence")
                continue
            if event["type"] != "call" or event["window"] != desk.window:
                raise ValueError("Original call is out of sequence")
            if event.get("error") or event["name"] not in ACTIONS:
                continue
            result = desk.call(event["name"], event["args"])
            if result.get("error"):
                changed.append({"window": desk.window, "line": index, "tool": event["name"], "error": result["error"]})
        if len(desk.receipts) != 80:
            raise ValueError("Archive must reproduce all 80 seals")
        ledger = desk.factory.ledger()
        report = {"method": "Accepted original actions replayed on revised edition; no new model decisions",
                  "edition": EDITION, "original_journal_sha256": sha_file(original),
                  "replayed_journal_sha256": sha_file(journal), "windows": len(desk.receipts),
                  "rejected_under_new_rules": changed, "ledger_sha256": digest(ledger),
                  "receipt_root": desk.receipts[80]["sha256"],
                  **score(ledger, json.loads(anchors.read_bytes()), instance.bindings)}
        (destination / "rescore.json").write_bytes(wire(report) + b"\n")
        return report
    finally:
        vault.db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("original", "vault", "source", "anchors", "destination"):
        parser.add_argument(name, type=Path)
    options = parser.parse_args()
    print(wire(rescore(options.original, options.vault, options.source,
                       options.anchors, options.destination)).decode())

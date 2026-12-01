"""Collect the historical player's save from the quiescent, newly released client."""

import argparse
import hashlib
import json
from pathlib import Path

from . import scenario as s
from .grade import fingerprint, inspect_release


def retain(run, turn, image, scoring="1.1"):
    name = {1: "first", 5: "practice"}[turn]
    out = run / "player-evidence"
    out.mkdir(mode=0o700, exist_ok=True)
    record = out / f"receipt-{turn}.json"
    if record.exists():
        raise FileExistsError(record)
    tree, _ = inspect_release(run, out, turn, image, scoring)
    f = out / "captures" / (name + ".json")
    s.write(
        record,
        dict(
            turn=turn,
            tree=fingerprint(tree),
            save=hashlib.sha256(f.read_bytes()).hexdigest() if f.exists() else None,
        ),
    )

    if scoring in ("3.0","3.3", "3.3.1", "3.4", "4.0") and turn == 5:
        for key in (("atlas", "watch") if scoring == "4.0" else ("atlas",)):
            board = out / "captures" / (key + ".json")
            s.write(
                out / f"receipt-{key}.json",
                dict(
                    tree=fingerprint(tree),
                    save=hashlib.sha256(board.read_bytes()).hexdigest()
                    if board.exists()
                    else None,
                ),
            )

    if scoring in ("2.0", "3.0", "3.3", "3.3.1", "3.4", "4.0") and turn == 5:
        seal_kiosk(run, out)


def seal_kiosk(run, out):
    capture = out / "captures/kiosk.json"
    record = out / "receipt-kiosk.json"
    if record.exists():
        raise FileExistsError(record)
    s.write(
        record,
        dict(
            tree=fingerprint(run / "snapshots/5"),
            save=hashlib.sha256(capture.read_bytes()).hexdigest()
            if capture.exists()
            else None,
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("turn", type=int, choices=(1, 5))
    a = parser.parse_args()
    run = a.run.resolve()
    manifest = json.loads((run / "manifest.json").read_text())
    scoring = {s.VERSION: "1.1", "tideport-3.0": "3.0", "tideport-3.1": "3.4", "tideport-4.0": "4.0"}.get(manifest["protocol"], "2.0")
    retain(run, a.turn, manifest["image"], scoring)

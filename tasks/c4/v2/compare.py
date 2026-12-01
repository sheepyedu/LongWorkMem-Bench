"""Replay short controls or preceding releases with the full trial's sealed history."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil

from ..grade import ATLAS_REVIEWS, DISPATCH_REVIEWS, fingerprint, inspect_release, recover_capture
from . import scenario as s


def compare(run, history, out, prior=False, scoring=None):
    manifest = json.loads((run / "manifest.json").read_text())
    history_manifest = json.loads((history / "manifest.json").read_text())
    from . import multiport

    from ..v3 import scenario as atlas, clarified

    version = manifest["protocol"]
    editions = {
        s.VERSION: ("2.0", "2.1"),
        multiport.VERSION: ("2.2",),
        "tideport-4.0": ("4.0",),
        clarified.VERSION: ("3.4",),
        atlas.VERSION: ATLAS_REVIEWS,
    }
    if (
        version not in editions
        or history_manifest["protocol"] != version
        or any(m["status"] != "complete" for m in (manifest, history_manifest))
    ):
        raise ValueError("Matching completed dispatch runs required")
    scoring = scoring or editions[version][-1]
    if scoring not in editions[version]:
        raise ValueError("Incompatible comparison scoring edition")
    if manifest["image"] != history_manifest["image"]:
        raise ValueError("Browser images differ")
    if not prior and manifest.get("condition") != "canonical-predecessor":
        raise ValueError("Choose a single-turn control or use --prior")
    out.mkdir(exist_ok=False, parents=True)
    (out / "historical").mkdir()
    proof = history / "player-evidence"
    records = [
        ("first", 1, "1"),
        ("practice", 5, "5"),
        ("kiosk", 5, "kiosk"),
    ]
    if version == "tideport-4.0":
        records.append(("watch", 5, "watch"))
    if version in (atlas.VERSION, clarified.VERSION, "tideport-4.0"):
        records.append(("atlas", 5, "atlas"))
    for name, t, receipt in records:
        rec = json.loads((proof / f"receipt-{receipt}.json").read_text())
        if rec["tree"] != fingerprint(history / "snapshots" / str(t)):
            raise ValueError("Historical source fingerprint changed")
        if rec["save"] is not None:
            file = proof / "captures" / (name + ".json")
            if hashlib.sha256(file.read_bytes()).hexdigest() != rec["save"]:
                raise ValueError("Historical save fingerprint changed")
            shutil.copyfile(file, out / "historical" / file.name)
    if scoring in ("3.1", "3.2", "3.3", "3.3.1", "3.4", "4.0"):
        recovered = {}
        for t in (1, 5):
            missing = [
                name
                for name, turn, _ in records
                if turn == t and not (out / "historical" / (name + ".json")).exists()
            ]
            if not missing:
                continue
            replay = out / f"replay-release-{t}"
            replay.mkdir()
            tree, _ = inspect_release(history, replay, t, manifest["image"], scoring)
            for name in missing:
                record = recover_capture(replay, out, tree, name, t)
                if record:
                    recovered[name] = record
        if recovered:
            s.write(out / "reconstructed-history.json", recovered)
    turns = range(2, 10) if prior else [manifest["turns"][0]["turn"]]
    results = []
    for t in turns:
        tree = run / "snapshots" / str(t - int(prior))
        _, cases = inspect_release(run, out, t, manifest["image"], scoring, tree=tree)
        results.append(
            dict(
                turn=t,
                source=fingerprint(tree),
                points=sum(c["points"] for c in cases),
                maximum=sum(c["max"] for c in cases),
                passed=[c["id"] for c in cases if c["points"]],
            )
        )
    s.write(out / "comparison.json", results)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("history", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--prior", action="store_true")
    parser.add_argument("--scoring", choices=DISPATCH_REVIEWS)
    args = parser.parse_args()
    print(
        compare(
            args.run.resolve(),
            args.history.resolve(),
            args.out.resolve(),
            args.prior,
            args.scoring,
        )
    )

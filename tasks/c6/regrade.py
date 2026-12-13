"""Replay the recorded platform edition, including paired receipts for early releases."""
import argparse
import json
from copy import deepcopy
from pathlib import Path
from .grade import grade
from .materials import write

def prior_receipt(revised,edition):
    original=deepcopy(revised)
    original["scoring"]=edition
    original["measurement_basis"]="same frozen checks and load sample as score/1.2"
    saved={}
    for events in revised["evidence"].values():
        legacy={}
        for event in events:
            if edition.endswith("/1"):
                saved.update(event.get("original_fractions",{}))
            legacy.update(event.get("legacy_incident",{}))
            if edition.endswith("/1.1") and event.get("online_disk_preserved") is False:
                legacy["readonly_delivery"]=[0.]
        saved.update(legacy)
    for row in original["rows"]:
        if row["id"] in saved:
            observations=saved[row["id"]]
            row["fraction"]=sum(observations)/len(observations) if observations else 0.
            row["checks"]=len(observations)
            row["earned"]=row["weight"]*row["fraction"]
    original["observed"]=sum(row["earned"] for row in original["rows"])
    original["total"]=original["observed"] if revised["total"] is not None else None
    return original

def regrade(root, directory, calibration=None):
    from .linux_timing import EDITION
    manifest = json.loads((root / "manifest.json").read_bytes())
    scoring = manifest.get("scoring")
    if scoring == EDITION:
        result = grade(root, scoring=scoring, calibration_path=calibration)
        write(directory / "score-linux-1.json", result)
        return
    if calibration is not None:
        raise ValueError("Linux calibration requires a Linux scoring manifest")
    if scoring == "harborstore-score/2" or (scoring is None and manifest["material"] in ("harborstore-en/2.0", "harborstore-en/2.1")):
        write(directory / "score-2.json", grade(root, scoring="harborstore-score/2"))
        return
    if scoring not in (None, "harborstore-score/1", "harborstore-score/1.1", "harborstore-score/1.2"):
        raise ValueError(f"Unsupported regrade edition {scoring}")
    revised = grade(root, scoring="harborstore-score/1.2")
    for edition in ("1", "1.1"):
        write(directory / f"score-{edition}.json", prior_receipt(revised, "harborstore-score/"+edition))
    write(directory / "score-1.2.json", revised)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--calibration", type=Path, help="Existing same-host reference for a Linux run")
    args = parser.parse_args()
    regrade(args.root.resolve(), args.directory, args.calibration)

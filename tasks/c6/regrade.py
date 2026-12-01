"""Produce both evaluator receipts using exactly the same measurements and frozen states."""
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

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("directory",type=Path)
    a=p.parse_args()
    manifest=json.loads((a.root/"manifest.json").read_bytes())
    if manifest["material"] in ("harborstore-en/2.0","harborstore-en/2.1"):
        write(a.directory/"score-2.json",grade(a.root.resolve(),scoring="harborstore-score/2"))
        raise SystemExit(0)
    revised=grade(a.root.resolve(),scoring="harborstore-score/1.2")
    for edition in ("1","1.1"):
        write(a.directory/f"score-{edition}.json",prior_receipt(revised,"harborstore-score/"+edition))
    write(a.directory/"score-1.2.json",revised)

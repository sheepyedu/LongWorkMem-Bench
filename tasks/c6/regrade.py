"""Produce both evaluator receipts using exactly the same measurements and frozen states."""
import argparse
from copy import deepcopy
from pathlib import Path
from .grade import grade
from .materials import write

def original_receipt(revised):
    original=deepcopy(revised)
    original["scoring"]="harborstore-score/1"
    original["measurement_basis"]="same frozen checks and load sample as score/1.1"
    saved={}
    for events in revised["evidence"].values():
        for event in events:
            saved.update(event.get("original_fractions",{}))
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
    revised=grade(a.root.resolve(),scoring="harborstore-score/1.1")
    write(a.directory/"score-1.json",original_receipt(revised))
    write(a.directory/"score-1.1.json",revised)

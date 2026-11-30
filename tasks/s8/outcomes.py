"""Describe acceptance at physical, contracted and witnessed levels without reweighting raw points."""

import argparse
import json
from pathlib import Path

from .grade import replay


def outcomes(grade):
    customers = {
        r["object"]: r["points"] == r["max"] for r in grade["items"]["customer"]
    }
    complete = [
        r["object"]
        for r in grade["items"]["custody"]
        if customers[r["object"]] and r["points"] == r["max"]
    ]
    return {
        "physical_signatures": sum(
            (r["evidence"].get("booking") or {}).get("lab_signature") == "received"
            for r in grade["items"]["freight"]
        ),
        "contracted_signed_cases": sum(customers.values()),
        "all_original_cases": len(complete),
        "total_cases": len(customers),
        "end_to_end_pct": round(100 * len(complete) / len(customers), 4),
        "fully_accepted": complete,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    print(json.dumps(outcomes(replay(p.parse_args().run)), indent=2))

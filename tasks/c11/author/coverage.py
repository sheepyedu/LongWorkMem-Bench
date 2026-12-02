"""Freeze individual reachability denominators for fifty terminal planning shifts."""

import argparse, json
from pathlib import Path
from .certificates import opportunity_counts
from .wire_conversion import from_wire


def run(root):
    for group, n in (("E", 30), ("F", 20)):
        for i in range(n):
            p = root / "blind" / group / f"{i:03}"
            counts = opportunity_counts(from_wire(p / "physical.gz"))
            if min(counts["stereo"], counts["relay"]) <= 0:
                raise ValueError(p)
            tmp = p / "opportunities.priority"
            tmp.write_text(json.dumps(counts) + "\n")
            tmp.replace(p / "opportunities.json")
            print(group, i, counts["stereo"], counts["relay"], flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    run(**vars(p.parse_args()))

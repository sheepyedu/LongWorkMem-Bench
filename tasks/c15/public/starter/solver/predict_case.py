"""The maintained ThermalTwin command-line entrypoint."""

import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from solver.coupled_engine import predict


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    case = json.loads(args.case.read_bytes())
    evidence = os.environ.get("THERMALTWIN_WITNESS")
    result = predict(case, ROOT, work=Path(evidence) if evidence else None)
    args.out.write_text(json.dumps(result, allow_nan=False, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()

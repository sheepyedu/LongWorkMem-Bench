"""Only the trusted builder runs this entrypoint with the frozen plant configuration."""

import argparse
import json
import os
from pathlib import Path

from solver.coupled_engine import predict

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--case", type=Path, required=True)
parser.add_argument("--out", type=Path, required=True)
args = parser.parse_args()
case = json.loads(args.case.read_bytes())
work = os.environ.get("THERMALTWIN_WITNESS")
answer = predict(case, Path("/code"), work=Path(work) if work else None, full_order=True)
args.out.write_text(json.dumps(answer, allow_nan=False, sort_keys=True) + "\n")

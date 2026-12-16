"""Wait for the controller's signed lease before opening a native RankLab seat."""
import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import subprocess
import sys
import time

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("recovery", type=Path)
parser.add_argument("public_key", type=Path)
parser.add_argument("address", type=Path)
parser.add_argument("--trial", required=True)
parser.add_argument("--run-id", type=int, required=True)
parser.add_argument("--run-attempt", type=int, required=True)
parser.add_argument("--head", required=True)
parser.add_argument("--target", type=int, required=True)
parser.add_argument("--timeout", type=int, default=3600)
args = parser.parse_args()
if not 1 <= args.timeout <= 5400:
    parser.error("invalid enrollment wait")
sys.path.insert(0, str(args.recovery))
from signed_discovery import fetch  # noqa: E402

key = args.public_key.read_text()
deadline = time.monotonic() + args.timeout
token = os.environ.pop("RANKLAB_DISCOVERY_TOKEN", None)
while True:
    try:
        lease = fetch(key, trial=args.trial, run_id=args.run_id,
                      attempt=args.run_attempt, head=args.head, target=args.target,
                      last_generation=0, token=token)
        break
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        if time.monotonic() >= deadline:
            raise SystemExit("No authenticated RankLab rendezvous became available") from None
        time.sleep(12)
with args.address.open("x") as destination:
    destination.write(json.dumps(asdict(lease)) + "\n")
print("Signed RankLab rendezvous accepted", flush=True)

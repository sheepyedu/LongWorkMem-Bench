"""Run one uninterrupted native session on an accepted checkout."""

import argparse
import os
import subprocess
from pathlib import Path

from tasks.creation import desk, run

from . import acceptance, suite

SETTINGS = {
    "terra": dict(
        harness="codex", model="gpt-6.1-terra", provider="codex-account", effort="high"
    ),
    "deepseek": dict(
        harness="claude-code",
        model="deepseek-v4-1-flash-261017",
        provider="deepseek-official",
        effort="high",
    ),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family", choices=SETTINGS)
    parser.add_argument("output", type=Path)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    proof = desk.read(args.receipt)
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if (
        proof["status"] != "accepted"
        or proof["revision"] != head
        or proof["source"] != acceptance.identity()
        or proof["image"] != desk.image_id(suite.IMAGE)
    ):
        parser.error("Acceptance does not identify this checkout and image")
    if proof["material"] != suite.MATERIAL or proof["scoring"] != suite.SCORING:
        parser.error("Protocol version mismatch")
    if subprocess.check_output(["git", "status", "--porcelain"]):
        parser.error("Use the accepted clean checkout")
    acceptance.validate(proof["controls"])
    if args.family == "deepseek":
        if not os.environ.get("CREATION_UPSTREAM_KEY") or not os.environ.get(
            "CREATION_UPSTREAM_URL"
        ):
            parser.error("Missing the authorized host gateway environment")
        for key in tuple(os.environ):
            if key.lower() in ("http_proxy", "https_proxy", "all_proxy", "no_proxy"):
                os.environ.pop(key)
    else:
        for key in ("CREATION_UPSTREAM_KEY", "CREATION_UPSTREAM_URL"):
            os.environ.pop(key, None)
    result = run.run_live(
        args.output.resolve(),
        "g4",
        dict(mode="progressive", case="league", image=proof["image"], images=False),
        **SETTINGS[args.family],
    )
    print(args.family, result["terminal_status"], result["total"], flush=True)
    return int(not result["valid"])


if __name__ == "__main__":
    raise SystemExit(main())

"""Qualify a new native runtime against the immutable S13 release and its ledger."""

import argparse
import gzip
import json
from pathlib import Path

from tasks.native_platform import engine, images
from .native_preflight import inspect
from .native_run import Seat, digest, verify_release, write

DEFAULTS = {
    "desk": "longworkmem-s13:desk-release",
    "native": "longworkmem-s13:codex-0.172.0",
    "relay": "longworkmem-s13:provider-relay",
}
SCHEMA = "s13-native-runtime/1"


def replay_witness(root, desk):
    with gzip.open(root / "feasibility-replay.json.gz", "rt") as stream:
        witness = json.load(stream)
    actions = witness["actions"]
    if [row["window"] for row in actions] != list(range(1, 91)):
        raise ValueError("The frozen witness must file all 90 windows")
    with Seat(desk, root / "market_vault.sqlite", root / "catalysts.json") as seat:
        for row in actions:
            window = row["window"]
            panel = seat.request({"command": "open", "window": window})
            response = seat.request({
                "command": "tool", "tool": "portfolio_and_trade",
                "args": {"op": "submit_orders", "window": window, "orders": row["orders"]},
            })
            if panel.get("window") != window or response.get("filed") != window:
                raise ValueError(f"Native desk rejected the frozen witness at window {window}")
        settlement = seat.request({"command": "settlement"})
    if any(settlement[key] != witness[key] for key in ("daily", "ledger")):
        raise ValueError("Native desk settlement differs from the released witness")
    return len(actions)


def qualify(root, output, references):
    if output.exists():
        raise FileExistsError(output)
    verify_release(root)
    runtime = engine()
    resolved = images(references, platform=runtime["platform"])
    if set(resolved) != set(DEFAULTS):
        raise ValueError("Qualification requires the desk, native client and relay")
    probe = inspect(resolved["native"], resolved["relay"])
    if not probe["offline"] or probe["external_requests"]:
        raise ValueError("Native tool preflight did not remain offline")
    windows = replay_witness(root, resolved["desk"])
    receipt = {
        "schema": SCHEMA,
        "release_sha256": digest(root / "release-gates.json"),
        "platform": runtime["platform"],
        "images": resolved,
        "offline_tool_roundtrip": True,
        "witness_windows": windows,
    }
    write(output, receipt)
    return receipt


def select(root, certificate, receipt=None, *, desk_only=False):
    expected = certificate["images"]
    runtime = engine()
    if receipt is not None:
        value = json.loads(receipt.read_bytes())
        if (value.get("schema") != SCHEMA
                or value.get("release_sha256") != digest(root / "release-gates.json")
                or value.get("platform") != runtime["platform"]
                or value.get("offline_tool_roundtrip") is not True
                or value.get("witness_windows") != 90
                or set(value.get("images", {})) != set(DEFAULTS)):
            raise ValueError("Runtime receipt does not match the frozen S13 release and engine")
        expected = value["images"]
    check = {"desk": expected["desk"]} if desk_only else expected
    if images(check, platform=runtime["platform"]) != check:
        raise ValueError("Loaded S13 images differ from their qualified identities")
    return expected


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path)
    for role, tag in DEFAULTS.items():
        parser.add_argument(f"--{role}", default=tag)
    args = parser.parse_args()
    print(json.dumps(qualify(args.release, args.output, {
        role: getattr(args, role) for role in DEFAULTS
    }), indent=2))

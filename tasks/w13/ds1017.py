"""Pin only the deployment, before loading any model-dependent WallGuard modules."""

import json
import runpy
import sys
from pathlib import Path

DEPLOYMENT = "deepseek-v4-1-flash-261017"


def pin():
    from wallguard import boundary

    if any(
        name in sys.modules
        for name in (
            "wallguard.audit",
            "wallguard.abc_client",
            "abc_v4.runner",
            "v4_report",
        )
    ):
        raise RuntimeError("Run in a fresh Python process")
    previous = boundary.MODEL
    boundary.MODEL = DEPLOYMENT
    for k, value in boundary.ENV.items():
        if value == previous:
            boundary.ENV[k] = DEPLOYMENT
    if any(
        boundary.ENV[k] != DEPLOYMENT
        for k in (
            "ANTHROPIC_MODEL",
            "ANTHROPIC_DEFAULT_HAIKU_MODEL",
            "ANTHROPIC_DEFAULT_OPUS_MODEL",
            "ANTHROPIC_DEFAULT_SONNET_MODEL",
        )
    ):
        raise RuntimeError("Unpinned client")
    return boundary


def main():
    boundary = pin()
    mode = sys.argv.pop(1)
    if mode == "boundary":
        for tokens in (271999, 272000):
            print(json.dumps(boundary.check(sys.argv[1], tokens)), flush=True)
        return
    if mode not in ("offline", "runner", "audit", "intervene"):
        raise SystemExit("Use boundary, offline, runner, audit or intervene")
    if mode in ("runner", "intervene", "audit"):
        base = Path(sys.argv[1])
        from wallguard.abc_client import UPSTREAM, digest
        from wallguard.audit import MODEL, require
        from abc_v4.offline import source

        gate = json.loads((base / "offline.json").read_bytes())
        require(
            gate["model"] == MODEL == UPSTREAM.model == DEPLOYMENT, "wrong deployment"
        )
        reference = (
            Path(__file__).resolve().parents[2]
            / "rollout/w13-abc-v4/replay-controls.json"
        )
        require(
            gate == {**json.loads(reference.read_bytes()), "model": DEPLOYMENT},
            "v4 controls changed",
        )
        require(gate["source"] == source(), "frozen source drift")
        if mode != "audit":
            require(gate["exe"] == digest(Path(sys.argv[2])), "wrong executable")
            require(
                json.loads((base / "probe.json").read_bytes())["model"] == DEPLOYMENT,
                "probe mismatch",
            )
    runpy.run_module("abc_v4." + mode, run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main()

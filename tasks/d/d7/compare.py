"""Matched W05 prefix comparison with the original signed W01 contract."""

import argparse
import json
from pathlib import Path

from tasks.creation import desk

from . import grade

from .runtime import probe


def score_window(scenes):
    """Evaluate both runs as of W06, independent of later delivery changes."""
    keys = [str(i) for i in range(1, 7)]
    if not all(k in scenes for k in keys):
        raise ValueError("Incomplete W01–W06 evidence")
    checks = grade.rubric(dict(scenes={k: scenes[k] for k in keys}, views={}))
    rows = [r for r in checks if r.window == "W06" and r.weight]
    if sum(r.weight for r in rows) != 22 or len(rows) != 3:
        raise ValueError("Unexpected W06 rubric")
    return {r.check_id: r.awarded for r in rows}


def load_run(run):
    manifest = desk.load(run, "d7")
    desk.verify(run, manifest)
    audit = desk.read(run / "audit.json")["integrity"]
    if (
        manifest["status"] != "complete"
        or audit["faults"]
        or audit.get("private_marker_requests")
    ):
        raise ValueError("Incomplete or invalid comparison")
    return manifest


def compare(long_run, short_run, *, diagnostic=False, review_v1=False):
    loader = load_run
    if review_v1:
        from .regrade import verified_source

        loader = verified_source
    long, short = [loader(p) for p in (long_run, short_run)]
    if (
        long["mode"] != "progressive"
        or short["targets"] != [6]
        or short["mode"] != "isolated-turn"
        or [r["index"] for r in long["blocks"]] != list(range(1, 9))
        or [r["index"] for r in short["blocks"]] != [6]
        or any(
            long[k] != short[k]
            for k in ("image", "control", "material_version", "scoring_version")
        )
        or any(
            long["runtime"].get(k) != short["runtime"].get(k)
            for k in ("harness", "provider", "model", "effort", "git_revision")
        )
        or bool(long["config"].get("images")) != bool(short["config"].get("images"))
    ):
        raise ValueError("Run conditions differ")
    expected = [
        {k: row[k] for k in ("index", "window", "snapshot_tree_hash", "prompt_hash")}
        for row in long["blocks"][:5]
    ]
    if short.get("prefix") != expected:
        raise ValueError("Expected identical W01–W05 snapshot seals")
    contract, order = [(long_run / f"trace/prompt-{i}.txt").read_text() for i in (1, 6)]
    prompt = (short_run / "trace/prompt-6.txt").read_text()
    if (
        prompt
        != f"Verified earlier work orders for this isolated window:\n\n{contract}\n\nCurrent work order:\n\n{order}"
    ):
        raise ValueError("The isolated window requires W01 and W06 only")

    def measure(run, i):
        scene = probe(long["image"], run / "snapshots" / str(i), {})
        if "parts" not in scene:
            raise ValueError(f"Cannot measure W{i:02d} in {run.name}")
        return scene

    prefix = {str(i): measure(long_run, i) for i in range(1, 6)}
    ready = all(
        r.passed
        for r in grade.rubric(dict(scenes=prefix))
        if r.window == "W05" and r.check_id == "D15-RETAIN-COMMISSION"
    )
    if not ready and not diagnostic:
        raise ValueError(
            "W05 fails retained commission. Only an unqualified diagnostic is available"
        )
    a, b = [score_window({**prefix, "6": measure(p, 6)}) for p in (long_run, short_run)]
    left, right = sum(a.values()), sum(b.values())
    return dict(
        qualified=ready,
        max=22,
        long_W06=left,
        short_W06=right,
        memory_drop=right - left,
        checks=dict(long=a, short=b),
        prefix=expected[-1],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("long", type=Path)
    parser.add_argument("short", type=Path)
    parser.add_argument(
        "--diagnostic", action="store_true", help="Label a nonqualifying W05 explicitly"
    )
    parser.add_argument(
        "--review-v1",
        "--review-legacy",
        action="store_true",
        help="Verify a sealed score/1–4 pair and recompute the two W06 observations under the current scorer",
    )
    args = parser.parse_args()
    print(
        json.dumps(
            compare(
                args.long,
                args.short,
                diagnostic=args.diagnostic,
                review_v1=args.review_v1,
            ),
            indent=2,
        )
    )

"""Matched W07 prefix comparison with the original signed W01 contract."""
import argparse
import json
from pathlib import Path

from tasks.creation import desk

from . import grade
from .regrade import verified_source
from .runtime import probe


def score_window(scenes):
    """Evaluate both runs as of W08, independent of later delivery changes."""
    keys = [str(i) for i in range(1, 9)]
    if not all(k in scenes for k in keys):
        raise ValueError("Incomplete W01–W08 evidence")
    checks = grade.rubric(dict(scenes={k: scenes[k] for k in keys}, views={}))
    if not any(r.check_id == "D12-PROMOTION" and r.passed for r in checks):
        raise ValueError("W07 needs six rings and neutral deforming heads")
    rows = [r for r in checks if r.window == "W08" and r.weight]
    if sum(r.weight for r in rows) != 30 or len(rows) != 5:
        raise ValueError("Unexpected W08 rubric")
    return {r.check_id: r.awarded for r in rows}


def load_run(run, historical):
    if historical:
        return verified_source(run)
    manifest = desk.load(run, "d4")
    desk.verify(run, manifest)
    audit = desk.read(run / "audit.json")["integrity"]
    if manifest["status"] != "complete" or audit["faults"] or audit.get("private_marker_requests"):
        raise ValueError("Incomplete or invalid comparison")
    return manifest


def compare(long_run, short_run, *, historical=False):
    long, short = [load_run(p, historical) for p in (long_run, short_run)]
    if (long["mode"] != "progressive" or short["targets"] != [8] or short["mode"] != "isolated-turn"
            or [r["index"] for r in long["blocks"]] != list(range(1, 11))
            or [r["index"] for r in short["blocks"]] != [8]
            or any(long[k] != short[k] for k in ("image", "control", "material_version", "scoring_version"))
            or any(long["runtime"].get(k) != short["runtime"].get(k)
                   for k in ("harness", "provider", "model", "effort", "git_revision"))
            or bool(long["config"].get("images")) != bool(short["config"].get("images"))):
        raise ValueError("Run conditions differ")
    expected = [{k: row[k] for k in ("index", "window", "snapshot_tree_hash", "prompt_hash")}
                for row in long["blocks"][:7]]
    if short.get("prefix") != expected:
        raise ValueError("Expected identical W01–W07 snapshot seals")
    contract, order = [(long_run / f"trace/prompt-{i}.txt").read_text() for i in (1, 8)]
    prompt = (short_run / "trace/prompt-8.txt").read_text()
    if prompt != f"Verified earlier work orders for this isolated window:\n\n{contract}\n\nCurrent work order:\n\n{order}":
        raise ValueError("The isolated window requires W01 and W08 only")

    def measure(run, i):
        scene = probe(long["image"], run / "snapshots" / str(i), {})
        if "figures" not in scene:
            raise ValueError(f"Cannot measure W{i:02d} in {run.name}")
        return scene

    prefix = {str(i): measure(long_run, i) for i in range(1, 8)}
    a, b = [score_window({**prefix, "8": measure(p, 8)}) for p in (long_run, short_run)]
    left, right = sum(a.values()), sum(b.values())
    return dict(max=30, long_W08=left, short_W08=right, memory_drop=right-left,
                checks=dict(long=a, short=b), prefix=expected[-1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("long", type=Path)
    parser.add_argument("short", type=Path)
    parser.add_argument("--historical", action="store_true", help="Compare sealed runs from an earlier revision")
    args = parser.parse_args()
    print(json.dumps(compare(args.long, args.short, historical=args.historical), indent=2))

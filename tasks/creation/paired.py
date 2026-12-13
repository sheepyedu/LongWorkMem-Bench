"""Run or compare two long histories and their isolated revision windows."""

import argparse
import csv
import json
from pathlib import Path

from . import desk
from .run import run_live

TASKS = ("g1", "d2")
CATEGORIES = ("memory_update", "memory_protect")


def observation(path, task):
    manifest = desk.load(path, task)
    desk.verify(path, manifest)
    audit = desk.read(path / "audit.json")
    grade = desk.read(path / "grade.json")
    if (grade["terminal_status"] != "complete" or audit["integrity"]["faults"] or
            audit["integrity"]["private_marker_requests"]):
        raise ValueError(f"Run {path} does not have a complete paired observation")
    with (path / "checks.csv").open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    revisions = {row["window"] for row in rows if row["category"] == "memory_update" and float(row["weight"]) > 0}
    if len(revisions) != 1:
        raise ValueError(f"Run {path} does not have one scored revision window")
    window, = revisions
    block = next(row for row in manifest["blocks"] if row["window"] == window)
    checks = [row for row in rows if row["window"] == window and float(row["weight"]) > 0]
    scoped = {}
    for category in CATEGORIES:
        selected = [row for row in checks if row["category"] == category]
        if not selected:
            raise ValueError(f"Run {path} is missing scored {category} evidence")
        scoped[category] = dict(
            objects=sorted({row["object_id"] for row in selected}),
            awarded=sum(float(row["awarded"]) for row in selected),
            possible=sum(float(row["weight"]) for row in selected),
            passed=all(row["status"] == "pass" for row in selected),
        )
    return manifest, dict(
        variant=manifest["variant"], mode=manifest["mode"], window=window,
        ticket_hash=desk.file_digest(path / "snapshots" / str(block["index"]) / "input/ticket.md"),
        predecessor_tree_hash=next((row["snapshot_tree_hash"] for row in manifest.get("prefix", [])
                                    if row["index"] == block["index"] - 1), None),
        revision_points=sum(float(row["awarded"]) for row in checks),
        revision_possible=sum(float(row["weight"]) for row in checks),
        score=grade["total"], checks=scoped,
    )


def report(root, task):
    matched = {}
    signature = None
    for mode in ("long", "short"):
        for variant in ("A", "B"):
            label = f"{mode}-{variant}"
            manifest, result = observation(root / label, task)
            expected_mode = "progressive" if mode == "long" else "isolated-turn"
            if (result["mode"], result["variant"]) != (expected_mode, variant):
                raise ValueError(f"{label} has a different mode or variant")
            runtime = manifest["runtime"]
            current = (
                manifest["material_version"], manifest["scoring_version"], manifest["seed"],
                manifest["image"], manifest["config"].get("game_grader_image"),
                manifest.get("case"), runtime.get("harness"),
                runtime.get("model"), runtime.get("effort"), runtime.get("provider"),
                runtime.get("base_3d_backend"), result["ticket_hash"],
                result["revision_possible"],
            )
            if signature is None:
                signature = current
            elif current != signature:
                raise ValueError(f"{label} differs in its instance, transport, or revision ticket")
            matched[label] = result
    flips = {}
    for mode in ("long", "short"):
        first, second = (matched[f"{mode}-{variant}"]["checks"] for variant in ("A", "B"))
        flips[mode] = (
            first["memory_update"]["objects"] != second["memory_update"]["objects"] and
            all(group[category]["passed"] for group in (first, second) for category in CATEGORIES)
        )
    return dict(
        task=task, paired_flip=flips, observations=matched,
        memory_drop={variant: matched[f"short-{variant}"]["revision_points"] -
                     matched[f"long-{variant}"]["revision_points"] for variant in ("A", "B")},
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("run", "report"))
    parser.add_argument("root", type=Path)
    parser.add_argument("--task", required=True, choices=TASKS)
    parser.add_argument("--prefix-a", type=Path)
    parser.add_argument("--prefix-b", type=Path)
    parser.add_argument("--harness", default="codex", choices=("codex", "dsh", "claude-code"))
    parser.add_argument("--model")
    parser.add_argument("--effort", default="low")
    parser.add_argument("--provider", default="deepseek-official")
    parser.add_argument("--providers", type=Path)
    parser.add_argument("--backend")
    parser.add_argument("--image")
    args = parser.parse_args()
    root = args.root.resolve()
    if args.command == "run":
        if not all((args.model, args.prefix_a, args.prefix_b)):
            parser.error("Run requires a model and both independently prepared prefix runs")
        prefixes = {"A": args.prefix_a.resolve(), "B": args.prefix_b.resolve()}
        for variant, path in prefixes.items():
            meta = desk.load(path, args.task)
            desk.verify(path, meta)
            if meta["variant"] != variant or meta["sealed"] < 7:
                parser.error(f"The {variant} prefix must include its first seven windows")
        config = dict(image=args.image, backend=args.backend)
        root.mkdir(parents=True, mode=0o700)
        with desk.lock(root):
            for mode, label in (("progressive", "long"), ("isolated-turn", "short")):
                for variant in ("A", "B"):
                    run_live(
                        root / f"{label}-{variant}", args.task,
                        dict(config, mode=mode, variant=variant, start=8),
                        prefix=prefixes[variant] if mode == "isolated-turn" else None,
                        harness=args.harness, model=args.model, effort=args.effort,
                        provider=args.provider, providers=args.providers,
                    )
    result = report(root, args.task)
    desk.write(root / "paired.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

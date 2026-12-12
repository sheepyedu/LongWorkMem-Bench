"""Retrospective, single-release verification. Only execute this trusted author build locally."""

import argparse
import csv
import math
import os
import shutil
import subprocess
from pathlib import Path
from time import perf_counter

from tasks.creation import desk, grading, run
from tasks.g.g4 import (
    acceptance,
    eval_driver,
    gauntlet,
    history,
    matrix,
    performance,
    rubric,
    suite,
)

HERE = Path(__file__).resolve().parent
REVIEW = "bce2bc3b7eadba1af1fb38c55d6b3ff866b79511"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check_review():
    # Fail closed against uncommitted edits to the referee or the shared protocol.
    files = set(acceptance.CORE)
    for folder in ("tasks/creation", "tasks/g/g4"):
        tracked = subprocess.check_output(
            ["git", "ls-tree", "-r", "--name-only", REVIEW, "--", folder],
            cwd=desk.REPO,
            text=True,
        )
        local = subprocess.check_output(
            [
                "git",
                "ls-files",
                "--cached",
                "--others",
                "--exclude-standard",
                "--",
                folder,
            ],
            cwd=desk.REPO,
            text=True,
        )

        def referee(paths):
            return {
                p
                for p in paths.splitlines()
                if not p.startswith("tasks/g/g4/gold/")
                and (not p.endswith(".md") or p.endswith("CONTRACT.md"))
            }

        require(referee(tracked) == referee(local), "referee tree changed")
        files.update(referee(tracked))
    subprocess.run(
        ["git", "diff", "--exit-code", REVIEW, "--", *sorted(files)],
        cwd=desk.REPO,
        check=True,
        stdout=subprocess.DEVNULL,
    )


def publish(base, image):
    build = base / "g4-build"
    with (base / "g4-build.log").open("w") as output:
        subprocess.run(
            [str(HERE / "build.sh"), str(build)],
            check=True,
            stdout=output,
            stderr=subprocess.STDOUT,
            env=dict(os.environ, G4_IMAGE=image),
            timeout=200,
        )
    return build


def seal(base, image):
    root = base / "g4-release"
    manifest = run.prepare(
        root,
        "g4",
        dict(mode="progressive", case="league", image=image),
        dict(harness="manual", purpose="retrospective author release"),
        resolve_image=True,
    )
    build = publish(base, manifest["image"])
    tree = desk.tree_hash(build / "dist")

    def submit(index, prompt):
        if index == 1:
            for f in (HERE / "game").iterdir():
                if f.is_file() and f.suffix in {".cs", ".json", ".csproj", ".Config"}:
                    shutil.copy2(f, root / "work/game" / f.name)
            shutil.copytree(build / "dist", root / "work/dist", dirs_exist_ok=True)
        for window, expected in ((11, 10), (14, 5)):
            telemetry = root / "work/input" / f"telemetry_w{window}"
            require(
                (
                    len(list(telemetry.glob("*"))) == expected
                    if index == window
                    else not telemetry.exists()
                ),
                f"W{index} support queue {window}",
            )
        return {"author_release": tree}

    def sealed(path, info, block):
        n = block["index"]
        require(
            desk.tree_hash(path / "snapshots" / str(n) / "dist") == tree,
            "release changed",
        )
        print(f"W{n:02} sealed", flush=True)

    with desk.lock(root):
        outcome = run.play(root, manifest, submit, on_seal=sealed)
        grade = run.finish(root, manifest, outcome)
    print("Original grade", grade["total"], grade["dimensions"], flush=True)
    require(grade["valid"] and grade["scope_complete"], "invalid grade")
    desk.verify(root, desk.load(root))
    return root, manifest, grade


def replay_on_host(root, original):
    scores = {}
    observed = None
    affinity = os.sched_getaffinity(0)
    try:
        os.sched_setaffinity(0, {min(affinity)})
        for n, group in rubric.PLAN.items():
            snapshot = root / "snapshots" / str(n)
            for key, weight, _ in group:
                if key == "ENGINE_300_PERF":
                    observed = performance.measure(
                        snapshot, None, verify=True, repeat=3
                    )
                    require(observed["hash"] == original["hash"], "host battle digest")
                    # A replay retains the official, sealed first CPU observation.
                    # Also publish a separate curve reading using the new local timing.
                    anchors = [-x for x in original["key"][-1]]

                    def timed(record):
                        return performance.curve(-record["seconds"], *anchors) * (
                            0.5 if record["leak"] else 1
                        )

                    fraction = timed(original)
                    observed["independent_points"] = weight * timed(observed)
                else:
                    fraction = suite.test_one(root, snapshot, None, n, key)[0]
                scores[key] = weight * fraction
    finally:
        os.sched_setaffinity(0, affinity)
    return scores, observed


def compare_history(pipe, folder):
    report = {}
    for stage, n in history.LENGTH.items():
        name = f"v{stage:02}"
        value, details = history.verify(pipe, folder, stage)
        require(
            value == 1 and details["firstDifference"] is None, f"{name} incompatible"
        )
        archive = folder / name
        truth = desk.read(archive / "truth.json")
        require(len(truth["hashes"]) == n, "incomplete history")
        report[name] = dict(
            ticks=n, last=truth["hashes"][-1], files=desk.tree_hash(archive), **details
        )
    return report


def extended(root, image, heritage):
    latest = root / "snapshots/18"
    with eval_driver.session(latest, image) as p:
        p.start(map="rime", ruleset="season")
        t = perf_counter()
        m, tests = matrix.score(p)
        split = perf_counter()
        g, teams = gauntlet.score(p)
        end = perf_counter()
        result = dict(
            matrix=dict(
                q=tests["q"],
                gate=tests["gate"],
                credit=m,
                passed=sum(x["ok"] for x in tests["cases"]),
                total=len(tests["cases"]),
                seconds=round(split - t, 5),
            ),
            commanders=dict(
                q=teams["q"],
                gate=teams["gate"],
                credit=g,
                rounds=[
                    {
                        name: x[name]["q"]
                        for name in ("conventional", "micro", "loopholes")
                    }
                    for x in teams["matches"]
                ],
                seconds=round(end - split, 5),
            ),
        )
        result["histories"] = compare_history(p, root / "player-evidence")
        if heritage:
            result["preexisting"] = compare_history(p, heritage)
    result["series"] = performance.measure(
        latest, image, root / "g4-meter/out", repeat=12
    )
    return result


def verify(base, heritage):
    check_review()
    require(base.name.startswith("g4-"), "use a fresh g4- directory")
    base.mkdir(parents=True, mode=0o700)
    root, manifest, grade = seal(base, os.getenv("G4_IMAGE", suite.IMAGE))
    scores = acceptance.checks(root)
    duplicate = base / "g4-repeat"
    shutil.copytree(root, duplicate)
    second = grading.grade(duplicate)
    regraded = acceptance.checks(duplicate)
    require(second["valid"] and scores == regraded, "repeat ledger")
    print("Container replay", second["total"], flush=True)
    original = desk.read(root / "g4-performance.json")
    fresh = desk.read(duplicate / "g4-repeat-performance.json")
    require(fresh["hash"] == original["hash"], "repeated battle digest")
    local, host = replay_on_host(root, original)
    require(
        all(math.isclose(local[k], v, abs_tol=1e-8) for k, v in scores.items()),
        "host delta",
    )
    print("Host replay", sum(local.values()), flush=True)
    details = extended(root, manifest["image"], heritage)
    require(details["series"]["hash"] == original["hash"], "series digest")
    require(
        all(sample["gc"] for sample in details["series"]["samples"]), "missing GC hook"
    )
    for k, v in [
        ("HIDDEN_TACTICAL_MATRIX", "matrix"),
        ("AI_COMMANDER_GAUNTLET", "commanders"),
    ]:
        require(
            math.isclose(
                details[v]["credit"] * (18 if v == "matrix" else 12), scores[k]
            ),
            v,
        )
    dest = base / "proof"
    dest.mkdir()
    with (dest / "g4-checks.csv").open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["window", "check_id", "weight", "container", "repeat", "host"])
        for n, group in rubric.PLAN.items():
            for key, weight, _ in group:
                writer.writerow(
                    [
                        f"W{n:02}",
                        f"RC-{key}",
                        weight,
                        scores[key],
                        regraded[key],
                        local[key],
                    ]
                )
    total = grade["total"]
    report = dict(
        review=REVIEW,
        source=manifest["runtime"]["git_revision"],
        image=manifest["image"],
        scoring_version=grade["scoring_version"],
        scope="single retrospective author build",
        windows=manifest["sealed"],
        total=total,
        dimensions=grade["dimensions"],
        repeat=second["total"],
        host=sum(local.values()),
        delta=round(sum(local.values()) - total, 8),
        performance=dict(official=original, repeat=fresh, host=host),
        **details,
    )
    desk.write(dest / "g4-score.json", report)
    print(
        "CPU medians",
        original["seconds"],
        fresh["seconds"],
        host["seconds"],
        flush=True,
    )
    print(
        "Elapsed seconds",
        details["matrix"]["seconds"],
        details["commanders"]["seconds"],
    )
    print("Proof", dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "base", type=Path, help="a fresh directory for the build and both sealed runs"
    )
    parser.add_argument(
        "--heritage",
        type=Path,
        help="optional player-evidence from the preexisting reference",
    )
    args = parser.parse_args()
    verify(
        args.base.resolve(),
        args.heritage.resolve(strict=True) if args.heritage else None,
    )

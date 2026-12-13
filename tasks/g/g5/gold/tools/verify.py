"""Author acceptance with the unmodified creation desk and G5 rubric.

1. An ordinary submission runs the full release/seal cycle and the grader's
   networkless rebuild. No control flag is set on the scoring submission.
2. A separate author reference run uses the desk's trusted host entry point.
   Build that reference from the *same* sources in a new offline workspace.
   Refuse the host run unless all 18 snapshots and the ELF are byte-identical.
3. Regrade the ordinary submission. Retain first measurements and all replays.
"""

import argparse
import csv
from pathlib import Path
import shutil
from time import perf_counter

from tasks.creation import desk, grading, run
from tasks.g.g5 import acceptance, eval_driver as driver, rubric, suite

ROOT = Path(__file__).resolve().parents[1]


def publish(path, manifest, build, author, index):
    if index != 1:
        return
    work = path / "work"
    for file in ("Cargo.toml", "Cargo.lock", ".cargo/config.toml"):
        assert (ROOT / file).read_bytes() == (work / "game" / file).read_bytes()
    shutil.copytree(ROOT / "src", work / "game/src", dirs_exist_ok=True)
    if author:
        reply = suite.execute(
            path,
            desk.config_of(manifest),
            "cd game && cargo build --release --locked --offline && "
            "cp g5-target/x86_64-unknown-linux-gnu/release/cindercrypt ../dist/",
        )
        desk.write(path / "g5-compile.json", reply)
        if reply["status"]:
            raise RuntimeError(reply)
        sha = desk.file_digest(driver.executable(work))
        assert sha == desk.file_digest(driver.executable(build))
        desk.write(
            path / "g5-control.json",
            dict(control="reference", binary=sha, implementation="gold"),
        )
        shutil.rmtree(path / "g5-cache")
        (path / "g5-cache").mkdir()
    else:
        shutil.copy2(driver.executable(build), work / "dist/cindercrypt")


def record(path, tag, grade, elapsed):
    assert grade["valid"], desk.read(path / "audit.json")["integrity"]
    rows = acceptance.table(path)
    name = "g5-timing.json" if tag == "first" else "g5-replay-timing.json"
    timing = desk.read(path / name)
    result = dict(
        points=grade["observed_points"],
        dimensions=grade["dimensions"],
        checks=rows,
        timing=timing["summary"],
        elapsed=elapsed,
    )
    desk.write(path / f"g5-{tag}.json", dict(result=result, grade=grade, timing=timing))
    shutil.copyfile(path / "checks.csv", path / f"g5-{tag}.csv")
    shutil.copytree(path / "g5-evidence", path / f"g5-{tag}-evidence")
    print(
        path.name,
        tag,
        result["points"],
        result["dimensions"],
        result["timing"],
        flush=True,
    )
    return result


def submit(path, build, author=False):
    cfg = dict(mode="progressive", case="campaign")
    if author:
        cfg["control"] = "reference"
    m = run.prepare(
        path,
        "g5",
        cfg,
        dict(harness="author-gold", implementation="cindercrypt-gold"),
        resolve_image=True,
    )
    with desk.lock(path):
        status = run.play(path, m, lambda i, _: publish(path, m, build, author, i))
        assert m["sealed"] == 18
        desk.verify(path, m)
        for n, count in ((11, 8), (14, 5)):
            assert (
                len(list((path / f"snapshots/{n}/input/telemetry_w{n}").iterdir()))
                == count
            )
            assert not (path / f"snapshots/{n + 1}/input/telemetry_w{n}").exists()
        for gen in (5, 10, 14):
            for asset in [f"save_v{gen:02}.json", f"replay_v{gen:02}.json"] + (
                ["dead_hc.json"] if gen == 14 else []
            ):
                assert (path / "snapshots/17/input" / asset).read_bytes() == (
                    path / f"sealed-evidence/{gen}/player-evidence" / asset
                ).read_bytes()
        start = perf_counter()
        score = run.finish(path, m, status)
        result = record(path, "first", score, perf_counter() - start)
        if not author:
            assert desk.read(path / "g5-clean-build.json")["status"] == 0
    return m, result


def trusted(path, manifest):
    desk.verify(path, manifest)
    start = perf_counter()
    rows = list(rubric.evaluate(path, desk.config_of(manifest), trusted=True))
    elapsed = perf_counter() - start
    dimensions, denominators, memory = grading.summarize(manifest["windows"], rows)
    assert denominators["total_checks"] == 25
    grading.checks_csv(path, rows)
    timing = desk.read(path / "g5-replay-timing.json")
    result = dict(
        points=round(sum(dimensions.values()), 8),
        dimensions=dimensions,
        checks=acceptance.table(path),
        timing=timing["summary"],
        elapsed=elapsed,
    )
    desk.write(
        path / "g5-host.json",
        dict(result=result, denominators=denominators, memory=memory, timing=timing),
    )
    shutil.copyfile(path / "checks.csv", path / "g5-host.csv")
    shutil.copytree(path / "g5-evidence", path / "g5-host-evidence")
    print("host", result["points"], dimensions, result["timing"], flush=True)
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "build", type=Path, help="g5-prefixed directory with dist/cindercrypt"
    )
    ap.add_argument("--out", type=Path, help="new directory for the two sealed runs")
    a = ap.parse_args()
    build = a.build.resolve()
    target = (a.out or build / "g5-acceptance").resolve()
    if not target.name.startswith("g5-") or not driver.static_elf(
        driver.executable(build)
    ):
        raise ValueError("expected a g5- output path and the static release")
    target.mkdir(parents=True)
    regular, author = target / "g5-submission", target / "g5-author"
    m, first = submit(regular, build)
    ref, second = submit(author, build, True)
    assert m["image"] == ref["image"] and m["scoring_version"] == ref["scoring_version"]
    assert [b["snapshot_tree_hash"] for b in m["blocks"]] == [
        b["snapshot_tree_hash"] for b in ref["blocks"]
    ]
    with desk.lock(author):
        host = trusted(author, ref)
    with desk.lock(regular):
        start = perf_counter()
        repeat = record(
            regular, "repeat", grading.grade(regular), perf_counter() - start
        )
    for path, manifest in [(regular, m), (author, ref)]:
        desk.verify(path, manifest)
    report = dict(
        scorer=m["scoring_version"],
        revision=m["runtime"]["git_revision"],
        binary=desk.file_digest(driver.executable(build)),
        image=m["image"],
        anchors=desk.file_digest(ROOT.parent / "anchors.json"),
        snapshots=18,
        first=first,
        host=host,
        repeat=repeat,
        author_guest=second,
        host_delta=round(host["points"] - first["points"], 8),
        repeat_delta=round(repeat["points"] - first["points"], 8),
    )
    desk.write(target / "g5-acceptance.json", report)
    with (target / "g5-checks.csv").open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(
            [
                "window",
                "check_id",
                "max",
                "guest",
                "host",
                "guest_replay",
                "author_guest",
            ]
        )
        for i, name, weight, _, _ in rubric.ROWS:
            out.writerow(
                [f"W{i:02}", "CC-" + name, weight]
                + [rec["checks"]["CC-" + name] for rec in [first, host, repeat, second]]
            )
    print(
        "guest-host difference",
        report["host_delta"],
        "guest-replay difference",
        report["repeat_delta"],
    )
    assert first["checks"] == second["checks"] == host["checks"] == repeat["checks"]
    for rec in (first, second, host, repeat):
        assert (
            rec["timing"]["correct"]
            and rec["timing"]["stable"]
            and not rec["timing"]["leak"]
        )


if __name__ == "__main__":
    main()

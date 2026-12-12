"""Preflight uses no model traffic. Run from a clean, staged tree before freezing."""

import csv
from pathlib import Path
import subprocess
import sys
import uuid
from unittest.mock import patch
from tasks.creation import desk, run, grading
from . import controls, rubric, suite, performance
from .tests.test_engine import smoke


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def table(path):
    with (path / "checks.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 25 and sum(float(r["weight"]) for r in rows) == 100
    return {r["check_id"]: float(r["awarded"]) for r in rows}


def trusted(root, name):
    path = root / ("g5-" + name)
    g = run.run_control(path, "g5", dict(mode="progressive", control=name))
    assert g["valid"], desk.read(path / "audit.json")["integrity"]
    original = table(path)
    desk.write(path / "g5-first.json", dict(grade=g, checks=original))
    for n, count in [(11, 8), (14, 5)]:
        assert len(list((path / f"snapshots/{n}/input/telemetry_w{n}").iterdir())) == count
        assert not (path / f"snapshots/{n + 1}/input/telemetry_w{n}").exists()
    if name != "blank":
        for n in (5, 10, 14):
            for kind in ("save", "replay"):
                asset = f"{kind}_v{n:02}.json"
                assert (path / "snapshots/17/input" / asset).read_bytes() == (
                    path / f"sealed-evidence/{n}/player-evidence" / asset
                ).read_bytes()
        assert (path / "snapshots/17/input/dead_hc.json").is_file()
    # The host may launch only a binary just built from the author's own Rust sources.
    with patch.object(suite, "evaluate", lambda r, c: rubric.evaluate(r, c, trusted=True)):
        host = grading.grade(path)
        host_table = table(path)
        desk.write(path / "g5-host.json", dict(grade=host, checks=host_table))
        if (path / "g5-replay-timing.json").exists():
            desk.write(path / "g5-host-timing.json", desk.read(path / "g5-replay-timing.json"))
    again = grading.grade(path)
    assert host["valid"] and again["valid"]
    assert original == host_table == table(path), (name, "per-check replay mismatch")
    assert g["total"] == host["total"] == again["total"]
    return dict(
        checks=original,
        dimensions=g["dimensions"],
        total=g["total"],
        host=host["total"],
        docker=again["total"],
        delta=host["total"] - again["total"],
        details={
            k: desk.read(path / f"g5-evidence/{k}.json")
            for k in ("PLAYER_BOT_GAUNTLET", "ENGINE_25HZ_PERF")
        },
        cases=len(desk.read(path / "g5-evidence/HIDDEN_BUILD_MATRIX.json").get("records", [])),
    )


def validate(matrix):
    assert set(matrix) == set(controls.NAMES)
    ref = matrix["reference"]["checks"]
    assert matrix["blank"]["total"] == 0
    assert sum(ref["CC-" + k] for _, k, *_ in rubric.ROWS[:22]) == 60
    assert ref["CC-HIDDEN_BUILD_MATRIX"] == 18 and ref["CC-PLAYER_BOT_GAUNTLET"] == 12
    assert 6 < ref["CC-ENGINE_25HZ_PERF"] <= 10
    diffs = {
        "wrong_order": ["MEM_SUNDER"],
        "scaled_burst": ["MEM_CE_STATIC"],
        "unpatched": ["MEM_ANTI_BUGS"],
        "legacy_loss": ["MEM_RUNEWORDS", "REPLAY_V10"],
        "resurrection": ["MEM_ANTI_BUGS", "HC_PERMADEATH"],
    }
    for name, row in matrix.items():
        assert row["delta"] == 0 and len(row["checks"]) == 25
        if name == "blank":
            continue
        assert row["cases"] == 48
        score = row["checks"]
        expected = diffs.get(name, [])
        for _, key, *_ in rubric.ROWS[:22]:
            k = "CC-" + key
            assert (score[k] < ref[k]) == (key in expected), (name, k, score[k], ref[k])
        perf = row["details"]["ENGINE_25HZ_PERF"]
        assert perf["peak_kib"] > 0 and perf["seconds"] > 0
        if name == "drift":
            assert not perf["stable"] and score["CC-ENGINE_25HZ_PERF"] == 0
        else:
            assert perf["correct"] and perf["stable"]
    assert matrix["naive"]["checks"]["CC-ENGINE_25HZ_PERF"] < 3
    for k in ("unpatched", "resurrection"):
        assert matrix[k]["details"]["PLAYER_BOT_GAUNTLET"]["gate"] == 0.2
    assert matrix["resurrection"]["checks"]["CC-HIDDEN_BUILD_MATRIX"] <= 7.2
    for k in ("wrong_order", "scaled_burst"):
        assert matrix[k]["checks"]["CC-HIDDEN_BUILD_MATRIX"] < 18


def preflight(root):
    if not __debug__:
        raise RuntimeError("Enable Python checks")
    root.mkdir(parents=True)
    assert not git("diff", "--name-only") and not git("ls-files", "--others", "--exclude-standard")
    tree = git("write-tree")
    image = desk.image_id(suite.IMAGE)
    with (root / "g5-unit.log").open("w") as stream:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "unittest",
                "-v",
                "tests.test_creation",
                "tasks.g.g5.tests.test_engine",
                "tasks.g.g5.tests.test_review",
                "tasks.g.g5.tests.test_final",
            ],
            stdout=stream,
            stderr=-2,
            check=True,
        )
        cache = root / "g5-rust-tests"
        cache.mkdir()
        subprocess.run(
            [
                "docker",
                "run",
                "--pull=never",
                "--name",
                "g5-rust-unit-" + uuid.uuid4().hex[:12],
                "--rm",
                "--network=none",
                "--read-only",
                "--tmpfs",
                "/tmp:rw,nosuid,nodev,size=128m",
                "-v",
                f"{controls.SOURCE}:/workspace/game:ro",
                "-v",
                f"{cache}:/g5-cache:rw",
                "-e",
                "CARGO_TARGET_DIR=/g5-cache",
                "-w",
                "/workspace/game",
                image,
                "cargo",
                "test",
                "--release",
                "--locked",
                "--offline",
            ],
            stdout=stream,
            stderr=-2,
            check=True,
        )
    print("Unit tests passed", flush=True)
    output = smoke(root / "g5-offline")
    desk.write(root / "g5-smoke.json", output)
    assert output["status"] == 0 and "G5 ready" in output["output"]
    matrix = {}
    for name in controls.NAMES:
        print(name, flush=True)
        row = trusted(root, name)
        matrix[name] = row
        desk.write(root / "g5-matrix.json", matrix)
        print(name, row["total"], row["delta"], flush=True)
    validate(matrix)
    assert git("write-tree") == tree and not git("diff", "--name-only")
    desk.write(
        root / "g5-accepted.json",
        dict(
            status="accepted",
            tree=tree,
            image=image,
            material=suite.MATERIAL,
            scoring=suite.SCORING,
            controls=matrix,
            anchors=desk.read(performance.HERE / "anchors.json"),
        ),
    )


if __name__ == "__main__":
    preflight(Path(sys.argv[1]).resolve())

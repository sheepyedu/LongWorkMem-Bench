"""End-to-end preflight. No model traffic. Use a new root for every invocation."""

import csv
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from tasks.creation import desk, grading, live, run

from .chart import seal
from . import controls, eval_driver, rubric, suite


def table(folder):
    with (folder / "checks.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 24 and sum(float(r["weight"]) for r in rows) == 100
    return {r["check_id"]: float(r["awarded"]) for r in rows}


def smoke(root):
    path = root / "g3-offline"
    manifest = run.prepare(
        path, "g3", dict(mode="progressive"), {"harness": "manual"}, resolve_image=True
    )
    desk.release(path, manifest)
    live.confirm_release(path, manifest)
    cmd = """set -e
test "$(ls /sys/class/net)" = lo
grep -E 'Cap(Eff|Bnd)|NoNewPrivs' /proc/self/status
! env | cut -d= -f1 | grep -Ei 'API_KEY|TOKEN|PROXY|PROVIDER|CREATION_UPSTREAM'
test ! -e /var/run/docker.sock
test ! -e /workspace/trace
echo 'Console.WriteLine("ThunderWing ready");' >game/Program.cs
dotnet --version
dotnet build game/ThunderWing.csproj -c Release
dotnet publish game/ThunderWing.csproj -c Release --no-restore -o dist
dist/ThunderWing
"""
    result = live.execute(path, suite, desk.config_of(manifest), cmd)
    desk.write(root / "smoke.json", result)
    assert (
        result["status"] == 0
        and "ThunderWing ready" in result["output"]
        and "8.0." in result["output"]
    )
    return manifest["image"]


def trusted_control(root, name):
    path = root / ("g3-" + name)
    g = run.run_control(path, "g3", dict(mode="progressive", control=name))
    assert g["valid"]
    before = table(path)
    desk.write(path / "as-run.json", dict(grade=g, checks=before))
    assert len(list((path / f"snapshots/{seal(6)}/input/telemetry_w06").iterdir())) == 7
    assert not (path / f"snapshots/{seal(7)}/input/telemetry_w06").exists()
    if name != "blank":
        for asset in ("replay_w03.json", "save_w03.json"):
            assert (path / f"snapshots/{seal(9)}/input" / asset).read_bytes() == (
                path / f"sealed-evidence/{seal(3)}/player-evidence" / asset
            ).read_bytes()
        assert not (path / f"snapshots/{seal(9)}/input/replay_w05.json").exists()
        assert desk.read(path / "player-evidence/receipt_w05.json")["roundtrip"]
        assert desk.read(path / "player-evidence/stress_w07.json")["correct"]
    # Only this function's freshly compiled author controls may execute outside the container.
    # All time/RSS samples still come from the same isolated machine class.
    with patch.object(rubric, "session", lambda snap, image: eval_driver.session(snap, None)):
        local = grading.grade(path)
        local_rows = table(path)
    desk.write(path / "host.json", dict(grade=local, checks=local_rows))
    again = grading.grade(path)
    after = table(path)
    assert local["valid"] and again["valid"] and local_rows == before == after
    assert local["total"] == again["total"] == g["total"]
    detail = path / "g3-evidence"
    receipt = dict(
        total=g["total"],
        dimensions=g["dimensions"],
        checks=before,
        host=local["total"],
        docker=again["total"],
        delta=local["total"] - again["total"],
        pilot=desk.read(detail / "PILOT_GAUNTLET.json")["observed"],
        performance=desk.read(detail / "ENGINE_PERF_GC.json")["observed"],
    )
    return receipt


def validate(rows):
    assert set(rows) == set(controls.NAMES)
    ref = rows["reference"]
    assert 90 <= ref["total"] <= 98 and rows["blank"]["total"] == 0
    assert sum(list(ref["checks"].values())[:22]) == 65
    assert rows["exploit_unpatched"]["pilot"]["factor"] == 0.25
    assert rows["ignore_scope_split"]["pilot"]["q"] < ref["pilot"]["q"]
    assert rows["naive_list_on2"]["checks"]["G3-ENGINE_PERF_GC"] < 3
    for key, code in [
        ("ignore_scope_split", "MEM_SCOPE_DIFF"),
        ("overwrite_legacy_replay", "LEGACY_REPLAY"),
    ]:
        assert rows[key]["checks"]["G3-" + code] < ref["checks"]["G3-" + code]
    for name, row in rows.items():
        if name == "blank":
            continue
        assert row["pilot"]["cases"] == 32 and row["performance"]["peakKiB"] > 0
        assert row["performance"]["managedPerFrame"] is not None
        assert row["delta"] == 0 and len(row["checks"]) == 24
        for code, v in row["checks"].items():
            if code in ("G3-PILOT_GAUNTLET", "G3-ENGINE_PERF_GC"):
                continue
            if code in {
                "ignore_scope_split": {"G3-MEM_SCOPE_DIFF"},
                "overwrite_legacy_replay": {"G3-LEGACY_REPLAY"},
                "exploit_unpatched": {
                    "G3-MEM_ANTI_EXPLOIT",
                    "G3-MEM_PHASE_GATE",
                    "G3-CAMPAIGN_3STG",
                },
            }.get(name, set()):
                continue
            assert v == ref["checks"][code], (name, code, v, ref["checks"][code])


def main(root):
    root.mkdir(parents=True)
    with (root / "unit.log").open("w") as f:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "unittest",
                "-v",
                "tests.test_creation",
                "tasks.g.g3.tests.test_engine",
                "tasks.g.g3.tests.test_fleet",
                "tasks.g.g3.tests.test_generations",
                "tasks.g.g3.tests.test_final",
            ],
            check=True,
            stdout=f,
            stderr=-2,
        )
    image = smoke(root)
    matrix = {}
    for name in controls.NAMES:
        print(name, flush=True)
        row = trusted_control(root, name)
        matrix[name] = row
        desk.write(root / "matrix.json", matrix)
        print(name, row["total"], row["pilot"], row["delta"], flush=True)
    validate(matrix)
    desk.write(
        root / "accepted.json",
        dict(
            status="accepted",
            image=image,
            controls=matrix,
            material=suite.MATERIAL,
            scoring=suite.SCORING,
            revision=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
            anchors=desk.read(Path(__file__).with_name("anchors.json")),
        ),
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())

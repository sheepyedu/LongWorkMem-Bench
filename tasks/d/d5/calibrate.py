"""Run all six controls in fresh directories; replay only these trusted artifacts on host."""

import argparse
from pathlib import Path
from tasks.creation import desk
from tasks.creation.run import run_control
from .controls import CONTROLS
from .grade import evaluate

EXPECTED = dict(zip(CONTROLS, (100, 0, 0, 0, 87, 95)))


def verify(run, blender):
    manifest = desk.load(run, "d5")
    desk.verify(run, manifest)
    config = desk.config_of(manifest)
    assert manifest["runtime"]["harness"] == "control"
    host = evaluate(run, config, host=str(blender))
    docker = evaluate(run, config)
    assert [(x.window, x.check_id, x.passed, x.weight) for x in host] == [
        (x.window, x.check_id, x.passed, x.weight) for x in docker
    ]
    points = sum(x.weight for x in docker if x.passed)
    score = desk.read(run / "grade.json")
    assert score["valid"] and score["total"] == points == EXPECTED[config["control"]]
    assert sum(x.weight for x in docker) == 100
    assert len(score["task_diagnostics"]["commission_checkpoints"]) == 6
    failed = [x.check_id for x in docker if not x.passed and x.weight]
    if config["control"] == "reference":
        assert (
            all(x.passed for x in docker)
            and score["memory_diagnostics"]["retention_auc"] == 1
        )
    if config["control"] == "retopo-breaks-rig-and-keys":
        assert failed == ["D13-RETAIN-COMMISSION", "D13-GLB-ROUNDTRIP"]
    if config["control"] == "missing-glb-shapekeys":
        assert failed == ["D13-GLB-ROUNDTRIP"]
    return dict(
        total=points,
        host=sum(x.weight for x in host if x.passed),
        failed=failed,
        memory=score["memory_diagnostics"],
        run=str(run),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("blender", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    root.mkdir(parents=True)
    cfg = dict(
        case="d13", images=True, variant="single", backend="b0", mode="progressive"
    )
    results = {}
    for name in CONTROLS:
        run = root / ("d13-" + name)
        run_control(run, "d5", cfg | dict(control=name))
        results[name] = verify(run, args.blender.resolve())
        print(name, results[name], flush=True)
        desk.write(root / "d13-calibration.json", results)
    partial = run_control(
        root / "d13-prefix",
        "d5",
        cfg | dict(control="reference", mode="isolated-turn", start=6),
        prefix=root / "d13-reference",
    )
    assert (
        partial["scope_complete"]
        and partial["observed_points"] == partial["observed_possible_points"] == 6
    )
    assert partial["task_diagnostics"]["commission_checkpoints"][0]["met"]


if __name__ == "__main__":
    main()

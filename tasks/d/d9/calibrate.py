"""Fail closed on missing evidence, unexpected losses or container replay differences."""

import argparse
from pathlib import Path

from tasks.creation import desk
from .compare import compare
from .controls import CONTROLS
from .grade import rubric
from .offline_replay import compare as replay


def verify(folder):
    results = {}
    for name, expected in zip(CONTROLS, (100, 0, 94, 92, 69, 92), strict=True):
        run = folder / ("d17-" + name)
        grade = desk.read(run / "grade.json")
        checks = list(rubric(desk.read(run / "review/d17/evidence.json")))
        if not grade["valid"] or grade["total"] != expected or sum(c.awarded for c in checks) != expected:
            raise ValueError(f"Calibration failed for {name}")
        results[name] = dict(
            score=expected,
            checks=[(c.window, c.check_id, c.object_id, c.awarded) for c in checks],
            replay=replay(run.resolve()),
        )
        desk.write(folder / f"d17-{name}.json", results[name])
    results["ablation"] = [compare(folder / "d17-reference", folder / f"d17-iso{n}") for n in (4, 7)]
    if any(v["reminded"] != v["possible"] or v["memory_drop"] for v in results["ablation"]):
        raise ValueError("Prefix restoration failed")
    desk.write(folder / "d17-calibration.json", results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    verify(parser.parse_args().folder)

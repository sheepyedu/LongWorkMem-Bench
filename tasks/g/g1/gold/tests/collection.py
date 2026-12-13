"""Cross-check the player collection with the actual W03 evidence from verify.py."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import subprocess
from types import SimpleNamespace
import time
from unittest.mock import patch

from tasks.creation import desk
from tasks.g.g1 import scenario, suite
from tasks.g.g1.gold.build import publish
from tasks.g.g1.gold.verify import native


def check(job):
    root, output, variant = job
    project = output / f"g1-collection-{variant}"
    publish(project, variant=variant)
    prefix = root / f"g1-campaign-progressive-{variant}"
    config = desk.config_of(desk.load(prefix))
    saved = suite.legacy(prefix)
    if not saved:
        raise ValueError("Missing W03 capture")
    checks = [r.name for r in scenario.CAMPAIGN] + ["endless", "speed"]
    before = time.monotonic()
    docker = suite.inspect(project, config, checks, saved=saved)
    middle = time.monotonic()
    with patch.object(
        suite,
        "subprocess",
        SimpleNamespace(run=native, TimeoutExpired=subprocess.TimeoutExpired),
    ):
        host = suite.inspect(project, config, checks, saved=saved)
    end = time.monotonic()
    for mode, data in (("docker", docker), ("host", host)):
        desk.write(output / f"g1-{variant}-{mode}.json", data)
        failed = [key for key in checks if not data.get(key, {}).get("pass")]
        if failed:
            raise ValueError((variant, mode, failed))
    return dict(
        variant=variant,
        checks=checks,
        passed=len(checks),
        docker_seconds=round(middle - before, 2),
        host_seconds=round(end - middle, 2),
        campaign=docker["campaign"]["actual"],
        identical_responses=host == docker,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("seals", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    with ProcessPoolExecutor(2) as pool:
        desk.write(
            args.output / "collection.json",
            list(pool.map(check, [(args.seals, args.output, v) for v in "AB"])),
        )

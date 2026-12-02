"""Grade a published workstation or a documented routing control after a separate build."""
import argparse
import json
from pathlib import Path

from tasks.flagship.artifacts import rebuild
from .judging import Evaluator
from .portfolio import variants


def validate(kind, root, original, second, checker, out):
    station = root / "c11-complete-workshop"
    manifest = json.loads((station / "manifest.json").read_text())
    baseline = station / "releases/r1"
    if kind == "starter":
        releases = [station / f"releases/r{s}" for s in range(1, 6)]
        independent = []
        for record in manifest["turns"]:
            destination = second / f"r{record['stage']}"
            digest = rebuild(manifest["image"], station / "artifacts" /
                             (record["source"] + ".tar.gz"), destination, "c11")
            if digest != record["binary"]:
                raise RuntimeError("unchanged independent release mismatch")
            independent.append(destination)
        probes = [[] for _ in releases]
    else:
        releases = [original / f"portfolio/r{s}" for s in range(1, 6)]
        independent = [second / f"portfolio/r{s}" for s in range(1, 6)]
        probes = [[item] for item in releases]
    releases[-1], forced = variants(releases[-1])
    evaluator = Evaluator(root / "calibrated-suites", checker, out)
    return evaluator.grade(releases, independent, probes, baseline, forced)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=("starter", "reference"))
    for name in ("root", "original", "second", "checker", "out"):
        parser.add_argument(name, type=Path)
    print(validate(**vars(parser.parse_args())))

"""Freeze the reference deliveries and measure shift eight on the grading server."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from .grade import review
from .legacy import build
from .linux_timing import EDITION, hardware
from .materials import write
from .reference.handover import prepare
from .runtime import IMAGE
from .scenario import init, seal


def calibrate(root, image=IMAGE):
    machine = hardware(image)
    image = machine["image"]
    init(root)
    work = root / "work"
    build(work, image)
    (work / "target").mkdir()
    for shift in range(1, 9):
        prepare(work, shift, image)
        seal(root, shift)
    measure_reference(root, image)


def measure_reference(root, image):
    machine = hardware(image)
    image = machine["image"]
    with TemporaryDirectory(dir=root.parent) as tmp:
        _, events = review(root, 8, image, Path(tmp), mixed=True, linux=True)
    write(root / "reference-events.json", events)
    completed = [item for item in events if item.get("workload") == "complete"]
    if len(completed) != 1 or len(completed[0]["kernel_receipts"]) != 2:
        raise RuntimeError("Reference workload did not complete both engine lifetimes")
    write(root / "linux-reference.json", dict(edition=EDITION, hardware=machine, **completed[0]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    calibrate(parser.parse_args().root.resolve())

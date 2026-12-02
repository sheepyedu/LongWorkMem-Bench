"""Freeze the reference deliveries and measure shift eight on the grading server."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from .grade import review
from .probes import PROBE_EDITION, EDITIONS
from .private_cases import cases_for
from .legacy import build
from .linux_timing import EDITION, hardware
from .materials import write
from .reference.handover import prepare
from .runtime import IMAGE
from .scenario import init, seal


def calibrate(root, image=IMAGE, *, probe_edition=PROBE_EDITION):
    machine = hardware(image)
    image = machine["image"]
    init(root)
    work = root / "work"
    build(work, image)
    (work / "target").mkdir()
    for shift in range(1, 9):
        prepare(work, shift, image)
        seal(root, shift)
    measure_reference(root, image, probe_edition=probe_edition)


def measure_reference(root, image, *, probe_edition=PROBE_EDITION):
    machine = hardware(image)
    image = machine["image"]
    cases = cases_for(root) if probe_edition == PROBE_EDITION else None
    with TemporaryDirectory(dir=root.parent) as tmp:
        area = Path(tmp)/"work"
        area.mkdir()
        _, events = review(root, 8, image, area, mixed=True, linux=True, cases=cases, calibrating=True)
    write(root / "reference-events.json", events)
    completed = [item for item in events if item.get("workload") == "complete"]
    if len(completed) != 1 or len(completed[0]["kernel_receipts"]) != 2:
        raise RuntimeError("Reference workload did not complete both engine lifetimes")
    result = dict(edition=EDITION, hardware=machine, **completed[0])
    if cases:
        result["storage"] = "daemon-volume"
    write(root / "linux-reference.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--probes", choices=EDITIONS, default=PROBE_EDITION)
    args=parser.parse_args()
    calibrate(args.root.resolve(),probe_edition=args.probes)

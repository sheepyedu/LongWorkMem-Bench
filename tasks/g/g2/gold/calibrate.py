"""Run the original control suite with more space between physical events.

This diagnostic is separate from the scored product runs. It changes only how
long the operator waits between actions. No polling for a desired outcome, no
extra input, no change to requests, responses, validation or grading.
"""

import argparse
from pathlib import Path
from time import sleep

from tasks.g.g2 import acceptance, inspect_native
from tasks.g.g2.native.session import Session


class DeliberateInput(Session):
    def press(self, key, mode="tap", delay=0.018):
        super().press(key, mode, max(0.060, delay))

    def point(self, x, y, *, click=False):
        super().point(x, y, click=click)
        sleep(0.035)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args()
    inspect_native.Session = DeliberateInput
    report = acceptance.run_validation(args.folder.resolve(), args.jobs)
    print(report["status"], len(report["offline"]), len(report["single_defect"]))

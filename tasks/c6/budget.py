"""Shared elapsed-time limit for a participant's entire HarborStore run."""
from contextlib import ExitStack, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import os
import shutil
import signal
import subprocess
import tempfile
import time

from .materials import write
from .scenario import seal

EDITION = "harbor-wall/1"
LIMIT_SECONDS = 6 * 60 * 60


class WallTimeLimit(BaseException):
    """Interrupt even a blocked model or tool call at the participant deadline."""


def set_paused(desk, paused):
    current = subprocess.check_output(["docker", "inspect", "-f", "{{.State.Paused}}", desk], text=True)
    if (current.strip() == "true") != paused:
        action = "pause" if paused else "unpause"
        subprocess.run(["docker", action, desk], check=True, stdout=subprocess.DEVNULL)


class WallBudget:
    def __init__(self, started_at):
        started = datetime.fromisoformat(started_at)
        deadline = started + timedelta(seconds=LIMIT_SECONDS)
        self.ends = time.monotonic() + (deadline - datetime.now(timezone.utc)).total_seconds()
        self.record = dict(edition=EDITION, limit_seconds=LIMIT_SECONDS, deadline_at=deadline.isoformat())

    def check(self):
        if time.monotonic() >= self.ends:
            raise WallTimeLimit()

    @contextmanager
    def timer(self):
        self.check()

        def expired(signum, frame):
            raise WallTimeLimit()

        previous = signal.signal(signal.SIGALRM, expired)
        try:
            signal.setitimer(signal.ITIMER_REAL, max(0.000001, self.ends - time.monotonic()))
            yield
            self.check()
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, previous)

    @contextmanager
    def open(self, resource):
        # Bound blocking startup but allow teardown of a frozen desk to finish.
        with ExitStack() as stack:
            with self.timer():
                opened = stack.enter_context(resource)
            yield opened

    @contextmanager
    def turn(self, root, manifest, shift, desk):
        # A deadline between shifts cannot earn credit for another ticket.
        self.check()
        try:
            with self.timer():
                set_paused(desk, False)
                yield
                set_paused(desk, True)
        except WallTimeLimit:
            at = datetime.now(timezone.utc).isoformat()
            submitted = (root / "trace" / f"submitted-{shift}").exists()
            set_paused(desk, True)
            receipt = seal(root, shift, release_next=False, desk=desk)
            entry = dict(shift=shift, receipt=receipt, at=at, explicit_submit=submitted,
                         termination="wall_time_limit")
            if manifest["harness"] == "Claude Code":
                entry["calls"] = len(list((root / "trace").glob("api-*.json"))) - sum(
                    turn["calls"] for turn in manifest["turns"])
            else:
                entry["attempts"] = [shift] if (root / "trace" / f"turn-{shift}.jsonl").is_file() else []
            manifest["turns"].append(entry)
            manifest["budget"]["enforced_at"] = at
            raise


def grade_expired(root, manifest, calibration=None):
    from .grade import grade
    from .linux_timing import EDITION as linux_edition
    state = json.loads((root / "state.json").read_bytes())
    has_performance = manifest.get("diagnostic_shift", 1) <= 8 <= state["completed"]
    if manifest["scoring"] == linux_edition and has_performance:
        calibration = Path(calibration or os.environ.get("C6_CALIBRATION") or root / "linux-reference.json")
        if not calibration.exists() and calibration == root / "linux-reference.json":
            from .calibrate import calibrate
            with tempfile.TemporaryDirectory(dir=root.parent) as temp:
                reference = Path(temp) / "reference"
                calibrate(reference, manifest["image"], probe_edition=manifest.get("probes","harbor-probes/1"))
                shutil.copy2(reference / "linux-reference.json", calibration)
    write(root / "review.json", grade(root, calibration_path=calibration))

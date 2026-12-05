"""Wall-clock policy for benchmark batch runners.

Timeouts are operational run outcomes. The caller must retain artifacts and
exclude timed-out attempts from score aggregation.
"""

from dataclasses import dataclass
from math import isfinite
import os
import signal
import subprocess


@dataclass(frozen=True)
class DeadlinePolicy:
    maximum_seconds: int
    idle_seconds: int

    def __post_init__(self):
        if type(self.maximum_seconds) is not int or type(self.idle_seconds) is not int:
            raise ValueError("Timeouts must be integer seconds")
        if not 0 < self.idle_seconds < self.maximum_seconds:
            raise ValueError("Require 0 < idle timeout < maximum runtime")

    def expired(self, *, now, started, last_activity=None, interaction=True):
        """Return the first applicable deadline, or None.

        Timestamps must share a clock. Grading may suppress the idle deadline
        while retaining the wall-clock deadline.
        """
        if not isfinite(now) or not isfinite(started):
            raise ValueError("Invalid run timestamps")
        if now - started >= self.maximum_seconds:
            return "wall_clock"
        if not interaction:
            return None
        if last_activity is not None and not isfinite(last_activity):
            raise ValueError("Invalid activity timestamp")
        heartbeat = started if last_activity is None else max(started, last_activity)
        if now - heartbeat >= self.idle_seconds:
            return "idle"
        return None



def run_with_wall_timeout(args, *, maximum_seconds, **kwargs):
    """Run an isolated process group. Return (exit code, deadline reason)."""
    worker = subprocess.Popen(args, start_new_session=True, **kwargs)
    try:
        return worker.wait(timeout=maximum_seconds), None
    except subprocess.TimeoutExpired:
        try:
            os.killpg(worker.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            worker.wait(timeout=15)
        except subprocess.TimeoutExpired:
            pass
        # The leader may exit before tools that share its process group.
        try:
            os.killpg(worker.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            return worker.wait(timeout=5), "wall_clock"
        except subprocess.TimeoutExpired:
            # An uninterruptible kernel wait can outlive SIGKILL. Surface it
            # without blocking the dispatcher again on the same process.
            return 124, "wall_clock_cleanup_pending"

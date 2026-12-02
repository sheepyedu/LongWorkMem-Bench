"""One replay's host resource evidence. Run the observer in a fresh Linux process."""

from contextlib import suppress
from dataclasses import dataclass
import errno
import math
import os
from pathlib import Path
import resource
from uuid import uuid4

MIB = 1024**2
HARD_BYTES = 768 * MIB


def process_memory(pid):
    """Return simultaneous tree RSS, largest individual high water mark and count."""
    todo, visited, rss, hwm = [pid], set(), 0, 0
    while todo:
        current = todo.pop()
        if current in visited:
            continue
        visited.add(current)
        root = Path("/proc") / str(current)
        try:
            lines = (root / "status").read_text().splitlines()
            for line in lines:
                if line.startswith("VmRSS:"):
                    rss += int(line.split()[1])*1024
                elif line.startswith("VmHWM:"):
                    hwm = max(hwm, int(line.split()[1])*1024)
            for thread in (root / "task").iterdir():
                with suppress(FileNotFoundError, ProcessLookupError):
                    todo.extend(int(x) for x in (thread / "children").read_text().split())
        except (FileNotFoundError, ProcessLookupError):
            continue
    return rss, hwm, len(visited)


@dataclass
class Observer:
    group: Path | None
    peak_file: str | None
    sampled_peak: int = 0
    high_water: int = 0
    samples: int = 0
    processes: int = 0

    @classmethod
    def create(cls, parent=None):
        for root, peak, cap in (
            (Path(parent or "/sys/fs/cgroup"), "memory.peak", "memory.max"),
            (Path(parent or "/sys/fs/cgroup/memory"), "memory.max_usage_in_bytes", "memory.limit_in_bytes"),
        ):
            if not (root / cap).is_file():
                continue
            group = root / ("sectortwin-"+uuid4().hex)
            try:
                group.mkdir()
            except OSError as exc:
                if exc.errno in (errno.EACCES,errno.EPERM,errno.EROFS):
                    continue
                raise
            try:
                if (group / peak).is_file() and (group / cap).is_file():
                    (group / cap).write_text(str(HARD_BYTES))
                    fd=os.open(group/"cgroup.procs",os.O_WRONLY)
                    os.close(fd)
                    return cls(group, peak)
            except OSError as exc:
                group.rmdir()
                if exc.errno in (errno.EACCES,errno.EPERM,errno.EROFS):
                    continue
                raise
            group.rmdir()
        return cls(None, None)

    def prepare_child(self):
        """Use before exec of the isolated runtime, in a single-threaded worker."""
        allowed=sorted(os.sched_getaffinity(0))
        os.sched_setaffinity(0,{allowed[os.getpid()%len(allowed)]})
        if self.group is not None:
            (self.group / "cgroup.procs").write_text(str(os.getpid()))

    def sample(self, pid):
        rss, hwm, count = process_memory(pid)
        self.sampled_peak = max(self.sampled_peak, rss)
        self.high_water = max(self.high_water, hwm)
        self.processes = max(self.processes, count)
        self.samples += int(rss>0)
        return rss

    def finish(self, *, allocation_failure=False):
        child_peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss * 1024
        oom = allocation_failure
        if self.group:
            try:
                peak = int((self.group / self.peak_file).read_text())
                events = self.group / "memory.events"
                if events.is_file():
                    oom |= int(dict(line.split() for line in events.read_text().splitlines())["oom_kill"])>0
                mode = "cgroup_v2_peak" if self.peak_file == "memory.peak" else "cgroup_v1_max_usage"
            finally:
                self.group.rmdir()
        else:
            if not self.samples or not child_peak:
                raise RuntimeError("Fallback replay has no live RSS sample or reaped child evidence")
            mode = "proc_tree_hwm_rusage_rlimit"
            peak = max(self.sampled_peak, self.high_water, child_peak)
        return {"memory_meter_mode":mode, "peak_bytes":peak, "oom":bool(oom),
                "tree_rss_peak_bytes":self.sampled_peak,"vmhwm_bytes":self.high_water,
                "rusage_children_bytes":child_peak,"live_samples":self.samples,
                "max_tree_processes":self.processes,"address_space_limit_bytes":HARD_BYTES}


def decision_latency(nanoseconds):
    if not nanoseconds or any(type(t) is not int or t<=0 for t in nanoseconds):
        raise ValueError("Missing host decision timings")
    ordered = sorted(nanoseconds)
    return {"p99_ms":ordered[math.ceil(0.99*len(ordered))-1]/1e6,
            "maximum_ms":ordered[-1]/1e6, "steps":len(ordered)}

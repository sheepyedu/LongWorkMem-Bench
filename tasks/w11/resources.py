"""Observe role processes when the pod owns the cgroup and cannot delegate counters."""

import os
from pathlib import Path
import resource
import threading


def address_limit():
    ceiling = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    for path in (
        Path("/sys/fs/cgroup/memory.max"),
        Path("/sys/fs/cgroup/memory/memory.limit_in_bytes"),
    ):
        try:
            current = path.read_text().strip()
            if current != "max":
                ceiling = min(ceiling, int(current))
        except (OSError, ValueError):
            pass
    return ceiling


class Usage:
    def __init__(self):
        self.peaks = {}
        self.running = {}
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.thread = threading.Thread(target=self.poll, daemon=True)

    def add(self, role, pid):
        with self.lock:
            self.running[pid] = role

    def drop(self, pid):
        with self.lock:
            self.running.pop(pid, None)

    def sample(self):
        with self.lock:
            active = list(self.running.items())
        for pid, role in active:
            queue = [pid]
            seen = set()
            resident = watermark = 0
            while queue:
                parent = queue.pop()
                if parent in seen:
                    continue
                seen.add(parent)
                directory = Path("/proc") / str(parent)
                try:
                    for row in (directory / "status").read_text().splitlines():
                        if row.startswith("VmRSS:"):
                            resident += int(row.split()[1])
                        if row.startswith("VmHWM:"):
                            watermark = max(watermark, int(row.split()[1]))
                    queue.extend(
                        map(
                            int,
                            (directory / "task" / str(parent) / "children")
                            .read_text()
                            .split(),
                        )
                    )
                except (FileNotFoundError, ProcessLookupError, PermissionError):
                    continue
            old = self.peaks.setdefault(
                role, {"sampled_tree_rss_kib": 0, "largest_process_hwm_kib": 0}
            )
            old["sampled_tree_rss_kib"] = max(old["sampled_tree_rss_kib"], resident)
            old["largest_process_hwm_kib"] = max(
                old["largest_process_hwm_kib"], watermark
            )

    def poll(self):
        while not self.stop.wait(0.1):
            self.sample()

    def finish(self):
        self.stop.set()
        self.thread.join()
        return {
            "method": "host procfs process trees",
            "sample_interval_s": 0.1,
            "roles": self.peaks,
            "rlimit_as_bytes": address_limit(),
            "launcher_children_ru_maxrss_kib": resource.getrusage(
                resource.RUSAGE_CHILDREN
            ).ru_maxrss,
        }

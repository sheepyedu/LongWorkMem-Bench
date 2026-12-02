"""Same-host reference calibration and Linux kernel resource receipts."""
import json
import math
import subprocess
from pathlib import Path

from .runtime import execute

EDITION = "harborstore-score/linux-1"
METRICS = ("throughput", "p99", "write_amplification")


def hardware(image):
    fmt = "{{.ID}} {{.Architecture}} {{.NCPU}} {{.KernelVersion}} {{.CgroupVersion}}"
    daemon = subprocess.check_output(["docker", "info", "-f", fmt], text=True).strip()
    immutable = subprocess.check_output(["docker", "image", "inspect", "-f", "{{.Id}}", image], text=True).strip()
    return {"daemon": daemon, "image": immutable}


def memory(name):
    result = execute(name, ["sh", "-ec", """
if test -r /sys/fs/cgroup/memory.peak; then
    cat /sys/fs/cgroup/memory.peak /sys/fs/cgroup/memory.events
else
    cat /sys/fs/cgroup/memory/memory.max_usage_in_bytes /sys/fs/cgroup/memory/memory.oom_control
fi
"""])
    if result["status"]:
        raise RuntimeError("Cannot read appliance memory accounting: " + result["stderr"])
    peak, events = result["stdout"].strip().split("\n", 1)
    if int(peak) <= 0 or "oom_kill " not in events:
        raise RuntimeError("Incomplete appliance memory accounting")
    return int(peak), events


def reference(path, image, *, private_volume=False):
    data = json.loads(Path(path).read_bytes())
    if data["edition"] != EDITION or data["hardware"] != hardware(image):
        raise ValueError("Calibration requires this Docker daemon and immutable image")
    if (data.get("shape"),data.get("mib"),data.get("seed")) != ("regional-mixed",300,938471):
        raise ValueError("Reference workload differs")
    if data.get("storage") != ("daemon-volume" if private_volume else None):
        raise ValueError("Calibration storage differs from this probe edition")
    if not math.isfinite(data["seconds"]) or data["seconds"] <= 0:
        raise ValueError("Invalid reference duration")
    if any(not math.isfinite(data["raw"][k]) or data["raw"][k] <= 0 for k in METRICS):
        raise ValueError("Incomplete reference workload")
    return data


def anchors(metric, reference_value):
    # Half reference speed earns half the points, one quarter earns zero.
    rate = reference_value if metric == "throughput" else 1 / reference_value
    return rate / 4, rate

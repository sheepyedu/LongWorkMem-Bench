"""Linux in-container measurement of paired, single-process workload drivers."""
import os
from pathlib import Path
import selectors
import signal
import subprocess
import time

from .performance import paired_ratio


def resident_kib(pid):
    fields = {}
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        name, _, raw = line.partition(":")
        if name in ("VmHWM", "VmRSS"):
            value, unit = raw.split()
            if unit != "kB":
                raise ValueError("Unknown procfs memory unit")
            fields[name] = int(value)
    if len(fields) != 2 or min(fields.values()) <= 0:
        raise ValueError("Live process memory counters unavailable")
    return fields


def measure(command, *, cwd, env, address_limit, timeout):
    """Wait for Ready, time Go to Done, sample memory, then release the driver."""
    if address_limit <= 0 or timeout <= 0:
        raise ValueError("Positive resource limits required")
    proc = subprocess.Popen(["prlimit", f"--as={address_limit}", "--", *command],
                            cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            start_new_session=True, bufsize=0)
    deadline = time.monotonic() + timeout
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(proc.stdout, selectors.EVENT_READ)

            def expect(marker):
                if not selector.select(max(0, deadline - time.monotonic())):
                    raise TimeoutError("Workload driver timed out")
                if os.read(proc.stdout.fileno(), 1) != marker:
                    raise ValueError("Workload driver protocol error")

            expect(b"R")
            before = resident_kib(proc.pid)
            start = time.perf_counter_ns()
            proc.stdin.write(b"G")
            expect(b"D")
            elapsed = time.perf_counter_ns() - start
            after = resident_kib(proc.pid)
            proc.stdin.write(b"X")
            proc.stdin.close()
            while True:
                pid, status, usage = os.wait4(proc.pid, os.WNOHANG)
                if pid:
                    proc.returncode = os.waitstatus_to_exitcode(status)
                    break
                if time.monotonic() >= deadline:
                    raise TimeoutError("Workload driver did not exit")
                time.sleep(0.001)
            if proc.returncode:
                raise subprocess.CalledProcessError(proc.returncode, command)
            if not selector.select(max(0, deadline - time.monotonic())):
                raise TimeoutError("Workload output remained open after exit")
            if os.read(proc.stdout.fileno(), 1):
                raise ValueError("Unexpected data following workload completion")
        return {"elapsed_ns": elapsed, "VmHWM_kib": after["VmHWM"],
                "VmRSS_start_kib": before["VmRSS"], "VmRSS_end_kib": after["VmRSS"],
                "ru_maxrss_kib": usage.ru_maxrss}
    finally:
        if proc.returncode is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
        proc.stdin.close()
        proc.stdout.close()


def measure_pairs(python, native, *, field, **settings):
    if field not in ("elapsed_ns", "VmHWM_kib"):
        raise ValueError("Unknown paired metric")
    observations = []
    pairs = []
    for _ in range(3):
        baseline = measure(python, **settings)
        candidate = measure(native, **settings)
        observations.append({"python": baseline, "native": candidate})
        pairs.append((baseline[field], candidate[field]))
    return {"observations": observations, "pairs": pairs, "ratio": paired_ratio(pairs)}

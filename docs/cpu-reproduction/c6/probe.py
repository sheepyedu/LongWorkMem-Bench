"""Run inside the frozen Linux image, emitting only timings and digests."""
import base64
import ctypes
import hashlib
import json
import os
import platform
import random
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from engine import Storage, pack

CLOCK = time.monotonic_ns
TIMER = "/diag/timer"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def wire(obj):
    return json.dumps(obj, separators=(",", ":")).encode() + b"\n"


def batches():
    rng = random.Random(938471)
    return [[{"key": f"channel:{i * 64 + j:08}",
              "value": base64.b64encode(rng.randbytes(96)).decode()}
             for j in range(64)] for i in range(128)]


def timed(samples, fn, *args):
    start = CLOCK()
    value = fn(*args)
    samples.append(CLOCK() - start)
    return value


def check_db(root, writes, samples):
    requests = hashlib.sha256()
    replies = hashlib.sha256()

    def send(query, expected):
        start = CLOCK()
        raw = wire(query)
        proc.stdin.write(raw)
        proc.stdin.flush()
        answer = proc.stdout.readline()
        reply = json.loads(answer)
        elapsed = CLOCK() - start
        if wire(reply) != wire(expected):
            raise ValueError("unexpected engine response")
        requests.update(raw)
        replies.update(answer)
        return elapsed

    def get(pair):
        return send(dict(op="get", key=pair["key"]), dict(value=pair["value"]))

    receipts = {}
    for label in ("engine", "reopen"):
        start = CLOCK()
        with subprocess.Popen([TIMER, sys.executable, "/diag/engine.py", str(root / "db")],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as proc:
            if label == "engine":
                send(dict(op="get", key="missing"), dict(value=None))
                samples["startup"] = [CLOCK() - start]
                for i, payload in enumerate(writes, 1):
                    samples["commit"].append(send(dict(op="commit", writes=payload),
                                                   dict(committed=True, lsn=i)))
                    samples["get"].append(get(payload[-1]))
            else:
                get(writes[-1][-1])
                samples["restart"] = [CLOCK() - start]
            proc.stdin.close()
            if proc.wait(timeout=20) != 0 or proc.stdout.read():
                raise ValueError("engine exit or trailing output")
            receipts[label] = json.load(proc.stderr)
    return receipts, requests.hexdigest(), replies.hexdigest()


def trial(root):
    storage = Storage(root / "wal")
    storage.call("create", "data")
    writes = batches()
    samples = {stage: [] for stage in ("pack", "write", "fsync", "commit", "get")}
    frames = [timed(samples["pack"], pack, i, payload)
              for i, payload in enumerate(writes, 1)]
    offset = 0
    for block in frames:
        timed(samples["write"], storage.call, "write", "data", offset, block)
        timed(samples["fsync"], storage.call, "sync_file", "data")
        offset += len(block)
    wal = b"".join(frames)
    if (root / "wal/data").read_bytes() != wal:
        raise ValueError("isolated WAL mismatch")
    receipts, requests, replies = check_db(root, writes, samples)
    if (root / "db/wal.v1").read_bytes() != wal:
        raise ValueError("reopened WAL mismatch")
    return dict(ns=samples, wait4=receipts, wal_bytes=offset, wal_sha256=sha(wal),
                requests_sha256=requests, replies_sha256=replies)


def libc_work():
    # One measured thread. Compare equal, distinct 1 MiB buffers via libc.
    compare = ctypes.CDLL("libc.so.6").memcmp
    compare.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
    compare.restype = ctypes.c_int
    a, b = (ctypes.create_string_buffer(1 << 20) for _ in range(2))
    start = time.thread_time_ns()
    for _ in range(8192):
        if compare(a, b, len(a)) != 0:
            raise ValueError("memcmp")
    return (time.thread_time_ns() - start) // 1000


def work(mode):
    if mode == "child":
        return json.loads(subprocess.check_output([sys.executable, __file__, "main"]))["worker_cpu_us"]
    if mode == "thread":
        elapsed = []
        thread = threading.Thread(target=lambda: elapsed.append(libc_work()))
        thread.start()
        thread.join()
        return elapsed[0]
    return libc_work()


def boundary(mode):
    result = subprocess.run([TIMER, sys.executable, __file__, mode],
                            capture_output=True, check=True)
    return dict(**json.loads(result.stdout), wait4=json.loads(result.stderr))


def main():
    trials = []
    for _ in range(3):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            trials.append(trial(Path(tmp)))
    model = next((line.partition(":")[2].strip() for line in
                  Path("/proc/cpuinfo").read_text().splitlines()
                  if line.startswith("model name")), "unknown")
    return dict(python=platform.python_version(), libc=platform.libc_ver(),
                kernel=platform.release(), cpu=model, affinity=sorted(os.sched_getaffinity(0)),
                trials=trials, boundary={mode: boundary(mode)
                                         for mode in ("main", "thread", "child")})


if __name__ == "__main__":
    if len(sys.argv) > 1:
        worker = work(sys.argv[1])
        print(json.dumps(dict(worker_cpu_us=worker, main_cpu_us=time.thread_time_ns() // 1000,
                              process_cpu_us=time.process_time_ns() // 1000)))
    else:
        print(json.dumps(main()))

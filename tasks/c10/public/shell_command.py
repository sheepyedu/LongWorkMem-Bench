"""Run a workshop shell with bounded foreground waits and a complete output record."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time


def reap_abandoned_tests(group):
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            pid = int(proc.name)
            if os.getpgid(pid) != group:
                continue
            status = (proc / "status").read_text().splitlines()
            if "PPid:\t1" not in status:
                continue
            argv = (proc / "cmdline").read_bytes().rstrip(b"\0").split(b"\0")
            if len(argv) < 3 or argv[1] != b"--serve" or not argv[0].startswith(b"/tmp/") or not argv[0].endswith(b"/dispatch"):
                continue
            socket = Path(os.fsdecode(argv[2]))
            if socket.is_relative_to("/tmp") and not socket.parent.exists():
                os.kill(pid, signal.SIGTERM)
        except (OSError, ValueError):
            continue


def run(command, seconds):
    with tempfile.TemporaryFile() as output:
        child = subprocess.Popen(["sh", "-c", command], stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
        deadline = time.monotonic() + seconds
        expired = False
        while child.poll() is None:
            try:
                child.wait(timeout=max(0, min(2, deadline - time.monotonic())))
            except subprocess.TimeoutExpired:
                if time.monotonic() < deadline:
                    reap_abandoned_tests(child.pid)
                    continue
                expired = True
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                child.wait()
        # A deliberately detached job can keep its own output descriptor. Read
        # the foreground snapshot with pread, without moving the writer offset.
        end = os.fstat(output.fileno()).st_size
        offset = 0
        while offset < end:
            chunk = os.pread(output.fileno(), min(65536, end-offset), offset)
            if not chunk:
                break
            sys.stdout.buffer.write(chunk)
            offset += len(chunk)
        if expired:
            sys.stdout.buffer.write(b"\n[workshop: foreground command timed out; workspace retained]\n")
            return 124
        return child.returncode if child.returncode >= 0 else 128 - child.returncode


if __name__ == "__main__":
    sys.exit(run(sys.argv[2], float(sys.argv[1])))

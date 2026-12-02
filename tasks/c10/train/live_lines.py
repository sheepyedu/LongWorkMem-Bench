"""Observe two successive public-protocol replies while the caller keeps stdin open."""
import json
import os
import selectors
import subprocess
import tempfile
import time

from ..host.transport import CandidateError, decode


def exchange(process, requests, seconds=5):
    pending = bytearray()
    replies = []
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        for request in requests:
            try:
                process.stdin.write(json.dumps(request,separators=(",",":")).encode()+b"\n")
                process.stdin.flush()
            except BrokenPipeError:
                return replies, "closed input"
            deadline = time.monotonic() + seconds
            while b"\n" not in pending:
                if time.monotonic() >= deadline or not selector.select(deadline - time.monotonic()):
                    return replies, "no complete reply before deadline"
                chunk = os.read(process.stdout.fileno(), 65536)
                if not chunk:
                    return replies, "closed output"
                pending.extend(chunk)
                if len(pending) > 4*1024*1024:
                    return replies, "oversized reply"
            line, _, pending = pending.partition(b"\n")
            try:
                replies.append(decode(line,exact_integers=True))
            except CandidateError:
                replies.append(None)
        # Reject excess output independently of pipe chunk boundaries. Complete
        # both interactive exchanges before EOF, then check the final frame.
        process.stdin.close()
        if pending:
            return [], "extra output after final reply"
        deadline = time.monotonic()+seconds
        if not selector.select(max(0,deadline-time.monotonic())):
            return [], "line worker did not finish on EOF"
        if os.read(process.stdout.fileno(),65536):
            return [], "extra output after final reply"
    return replies, "received"


def observe(cli, args, requests):
    container = subprocess.check_output([*cli,"create",*args],text=True).strip()
    try:
        with tempfile.TemporaryFile() as errors, subprocess.Popen(
            [*cli,"start","--attach","--interactive",container],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
            stderr=errors,bufsize=0) as proc:
            try:
                startup_deadline = time.monotonic() + 30
                while True:
                    state=json.loads(subprocess.check_output([*cli,"inspect","--format","{{json .State}}",container]))
                    if state["Status"] in ("running","exited"):
                        break
                    if proc.poll() is not None or time.monotonic() >= startup_deadline:
                        raise RuntimeError("line observer failed to attach to a started worker")
                    time.sleep(.02)
                replies, status = exchange(proc, requests)
                state=json.loads(subprocess.check_output([*cli,"inspect","--format","{{json .State}}",container]))
                if state["Status"] not in ("running","exited") or state["Error"] or (
                    proc.poll() is not None and (state["Running"] or proc.returncode != state["ExitCode"])
                ):
                    raise RuntimeError("unable to confirm participant line worker")
                return replies+[None]*(len(requests)-len(replies)),status
            finally:
                # An unresponsive participant must not hold the observer open.
                subprocess.run([*cli,"rm","-f",container],check=True,capture_output=True)
                proc.stdin.close()
                proc.wait(timeout=15)
    finally:
        # Also cover a failure to start the attachment process.
        subprocess.run([*cli,"rm","-f",container],capture_output=True)

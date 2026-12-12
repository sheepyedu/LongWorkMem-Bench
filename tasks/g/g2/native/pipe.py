"""Bounded JSON lines over a local process' stdin and stdout."""

from collections import deque
import json
import os
import queue
import select
import subprocess
import threading
from time import monotonic


def reject_constant(value):
    raise ValueError(f"Invalid numeric literal {value}")


class ProtocolError(Exception):
    def __init__(self, message, fault="invalid_contract"):
        super().__init__(message)
        self.fault = fault


class Pipe:
    def __init__(self, command):
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, bufsize=65536)
        self.messages = queue.Queue(maxsize=8)
        self.errors = deque(maxlen=16)
        self.serial = 0
        self.closed = threading.Event()
        os.set_blocking(self.process.stdin.fileno(), False)
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._errors, daemon=True).start()

    def _read(self):
        while not self.closed.is_set():
            line = self.process.stdout.readline(4_000_001)
            try:
                self.messages.put(line, timeout=2)
            except queue.Full:
                break
            if not line or len(line) > 4_000_000:
                break

    def _errors(self):
        while line := self.process.stderr.readline(1000):
            self.errors.append(line.decode(errors="replace").strip())

    def call(self, op, value=None, *, timeout=6, expect=True):
        self.serial += 1
        packet = json.dumps({"id": self.serial, "op": op, "value": value}, allow_nan=False) + "\n"
        deadline = monotonic() + timeout
        try:
            # The stream is deliberately unbuffered. A write can be partial on a pipe.
            pending = memoryview(packet.encode())
            while pending:
                if not select.select([], [self.process.stdin], [], max(0, deadline - monotonic()))[1]:
                    raise queue.Empty
                try:
                    pending = pending[os.write(self.process.stdin.fileno(), pending):]
                except BlockingIOError:
                    continue
            line = self.messages.get(timeout=max(0, deadline - monotonic()))
        except OSError as exc:
            raise ProtocolError(self.diagnostics() or "Native process exited", "crash") from exc
        except queue.Empty as exc:
            if self.process.poll() is not None:
                raise ProtocolError(self.diagnostics() or "Native process exited", "crash") from exc
            raise ProtocolError(f"{op} exceeded its response deadline", "timeout") from exc
        if not line:
            raise ProtocolError(self.diagnostics() or "Native process exited", "crash")
        if len(line) > 4_000_000:
            raise ProtocolError("Native response exceeds the line limit")
        try:
            answer = json.loads(line, parse_constant=reject_constant)
            if not isinstance(answer, dict) or answer.get("id") != self.serial or type(answer.get("ok")) is not bool:
                raise ValueError("Unexpected response envelope")
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise ProtocolError(f"{op} returned invalid native JSON: {str(exc)[:160]}") from exc
        if not answer["ok"] and expect:
            raise ProtocolError(str(answer.get("error") or f"{op} rejected its value")[:450], "rejected")
        return answer.get("data") if expect else answer

    def diagnostics(self):
        return "\n".join(self.errors)[-2400:]

    def close(self):
        self.closed.set()
        self.process.stdin.close()
        try:
            self.process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()

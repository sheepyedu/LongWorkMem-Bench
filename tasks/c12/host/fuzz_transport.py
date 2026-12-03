"""Exchange one case at a time with an externally isolated verifier worker."""
from fractions import Fraction
import json
import os
from selectors import DefaultSelector, EVENT_READ
import subprocess
import time


class CandidateLoadError(ChildProcessError):
    """The initialized clean worker reached and rejected the candidate import."""


class Worker:
    def __init__(self, command, *, env, cwd, startup_timeout=30, stderr=None, cleanup=None, pass_fds=()):
        self.pass_fds = pass_fds
        self.cleanup = cleanup
        self.stderr = stderr
        self.command = command
        self.env = env
        self.cwd = cwd
        self.startup_timeout = startup_timeout
        self.process = None

    def __enter__(self):
        self.start()
        return self

    def start(self):
        command = self.command() if callable(self.command) else self.command
        self.process = subprocess.Popen(command, env=self.env, cwd=self.cwd, stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, bufsize=0, stderr=self.stderr, pass_fds=self.pass_fds)
        try:
            handshake = self.receive(self.startup_timeout)
            if (isinstance(handshake, dict) and handshake.get("ready") is False
                    and isinstance(handshake.get("candidate_load_error"), str)):
                raise CandidateLoadError(handshake["candidate_load_error"][:100])
            if handshake != {"ready": True}:
                raise ValueError("Invalid verifier handshake")
        except BaseException:
            self.close()
            raise

    def receive(self, timeout):
        deadline = time.monotonic() + timeout
        data = bytearray()
        with DefaultSelector() as selector:
            selector.register(self.process.stdout, EVENT_READ)
            while len(data) <= 16384:
                if not selector.select(max(0, deadline-time.monotonic())):
                    raise TimeoutError("Verifier response deadline exceeded")
                block = os.read(self.process.stdout.fileno(), 4096)
                if not block:
                    raise ChildProcessError("Verifier exited during workload")
                data.extend(block)
                if b"\n" in block:
                    return json.loads(data)
        raise ValueError("Oversized verifier response")

    def query(self, case, timeout):
        if self.process is None:
            self.start()
        try:
            self.process.stdin.write(json.dumps(case).encode() + b"\n")
            result = self.receive(timeout)
        except (BrokenPipeError, ChildProcessError, TimeoutError) as exc:
            self.close()
            raise ChildProcessError("Verifier failed during case") from exc
        except (ValueError, UnicodeError):
            self.close()
            return None
        if isinstance(result, dict) and type(result.get("exception")) is str:
            raise ValueError("Candidate raised an exception")
        return result

    def truth(self, case, timeout):
        result = self.query(case, timeout)
        if not isinstance(result, dict) or set(result) != {"value"}:
            raise ValueError("Invalid predicate response")
        value = result["value"]
        if value is not None and type(value) is not bool:
            raise ValueError("Invalid predicate result type")
        return value

    def evaluate(self, case, timeout):
        result = self.query(case, timeout)
        if not isinstance(result, dict) or type(result.get("value")) is not str:
            return None
        try:
            return Fraction(result["value"])
        except (ValueError, ZeroDivisionError):
            return None

    def close(self):
        if self.process is not None:
            self.process.stdin.close()
            try:
                self.process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.process.stdout.close()
            self.process = None
            if self.cleanup is not None:
                self.cleanup()

    def __exit__(self, *_):
        self.close()

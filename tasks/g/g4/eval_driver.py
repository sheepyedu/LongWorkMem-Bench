"""A bounded, full-duplex JSON-lines client. The referee never imports a submission."""

import contextlib
import io
import json
import math
import os
import selectors
import signal
import stat
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

from PIL import Image

LIMIT = 16 * 1024 * 1024


class Fault(Exception):
    pass


def clean(pairs):
    out = {}
    seen = set()
    for key, value in pairs:
        if key in seen:
            raise ValueError("duplicate JSON field")
        seen.add(key)
        out[key] = value
    return out


def number(s):
    x = float(s)
    if not math.isfinite(x):
        raise ValueError("nonfinite")
    return x


def decode(data):
    try:
        value = json.loads(
            data.decode("utf-8-sig"),
            parse_constant=number,
            parse_float=number,
            object_pairs_hook=clean,
        )
        if not isinstance(value, dict):
            raise ValueError("not an object")
        return value
    except (ValueError, RecursionError) as e:
        raise Fault("invalid response JSON") from e


# Map conventional casing variants only for console names. Signed save payloads stay opaque.
NAMES = """ok state hashes data hash error ruleset mode map tick entities sides x y id hp xp type side
funds demand supply radar low queues progress trained veteran reveal blackout income unlock time stats
terrain vision target reload shield inside form charge owner tag revealed drain deployed submerged
shots fields kind stance heat fires hits erasing confused selected mission cleared result winner
matrix end from to cargo home gx gy oreX oreY repair producer
moves updates impact fired sightChecks contacts allocatedBytes neutral tide ember choir""".split()
KEYS = {k.lower(): k for k in NAMES}


def normalized(obj):
    if isinstance(obj, list):
        return [normalized(v) for v in obj]
    if isinstance(obj, dict):
        out = {}
        for key, val in obj.items():
            name = KEYS.get(key.lower().replace("_", ""), key)
            if name in out:
                raise Fault("ambiguous field")
            out[name] = val if name == "data" else normalized(val)
        return out
    return obj


def image_bytes(path):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise Fault("expected regular PNG")
    with os.fdopen(
        os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
    ) as f:
        raw = f.read(4 * 1024**2 + 1)
    if len(raw) > 4 * 1024**2 or not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise Fault("invalid PNG")
    try:
        with Image.open(io.BytesIO(raw), formats=["PNG"]) as im:
            if im.size != (960, 640) or im.mode not in ("RGB", "RGBA", "P"):
                raise Fault("wrong framebuffer")
            im.verify()
        # Header and chunk integrity alone do not guarantee readable pixels.
        with Image.open(io.BytesIO(raw), formats=["PNG"]) as im:
            im.load()
            if im.convert("RGBA").getchannel("A").getextrema() != (255, 255):
                raise Fault("non-opaque framebuffer")
    except (
        Image.DecompressionBombError,
        SyntaxError,
        OSError,
        ValueError,
        EOFError,
    ) as exc:
        raise Fault("invalid framebuffer") from exc
    return raw


def command(dist):
    if (
        dist.is_symlink()
        or not dist.is_dir()
        or any(p.is_symlink() for p in dist.rglob("*"))
    ):
        raise Fault("missing or linked dist")
    if (dist / "RedChrono").is_file() and os.access(dist / "RedChrono", os.X_OK):
        return ["./RedChrono"]
    if (dist / "RedChrono.dll").is_file():
        return ["dotnet", "RedChrono.dll"]
    raise Fault("no executable or assembly")


def prefix(name, image, dist, out, meter=None):
    args = [
        "docker",
        "run",
        "--name",
        name,
        "--rm",
        "-i",
        "--pull=never",
        "--network=none",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--pids-limit",
        "128",
        "--memory",
        "1g",
        "--tmpfs",
        "/tmp:rw,nosuid,nodev,size=128m",
        "-v",
        f"{dist}:/app:ro",
        "-v",
        f"{out}:/frames:rw",
        "-w",
        "/app",
    ]
    if meter:
        args += [
            "-v",
            f"{meter}:/meter:ro",
            "-e",
            "DOTNET_STARTUP_HOOKS=/meter/Meter.dll",
        ]
    return args + [image]


def stop(proc, name):
    if proc.stdin and not proc.stdin.closed:
        proc.stdin.close()
    try:
        proc.wait(timeout=0.6)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
        if name:
            with contextlib.suppress(subprocess.TimeoutExpired):
                subprocess.run(
                    ["docker", "rm", "-f", name], timeout=10, stdout=-3, stderr=-3
                )
    for stream in (proc.stdout, proc.stderr):
        if stream:
            stream.close()


class Pipe:
    def __init__(self, proc, name=None):
        self.proc = proc
        self.name = name
        self.buffer = bytearray()
        self.err = bytearray()
        self.calls = 0
        self.deadline = time.monotonic() + 510
        for fp in (proc.stdin, proc.stdout, proc.stderr):
            os.set_blocking(fp.fileno(), False)

    def line(self, data, timeout):
        if getattr(self, "desynchronized", False):
            raise Fault("unusable response stream")
        try:
            return self._exchange(data, timeout)
        except Fault as exc:
            # A late reply must never be credited to a later case.
            if str(exc) in (
                "response timeout",
                "response exceeds limit",
                "unsolicited output",
                "pipe closed",
                "premature EOF",
            ):
                self.desynchronized = True
            raise

    def _exchange(self, data, timeout):
        deadline = min(self.deadline, time.monotonic() + timeout)
        pending = memoryview(data + b"\n")
        with selectors.DefaultSelector() as sel:
            for fp in (self.proc.stderr, self.proc.stdout):
                sel.register(fp, selectors.EVENT_READ)
            sel.register(self.proc.stdin, selectors.EVENT_WRITE)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise Fault("response timeout")
                for key, _ in sel.select(remaining):
                    try:
                        if key.fileobj is self.proc.stdin:
                            pending = pending[os.write(key.fd, pending) :]
                            if not pending:
                                sel.unregister(key.fd)
                            continue
                        chunk = os.read(key.fd, 65536)
                    except BlockingIOError:
                        continue
                    except OSError as exc:
                        raise Fault("pipe closed") from exc
                    if key.fileobj is self.proc.stderr:
                        self.err.extend(chunk)
                        if len(self.err) > 65536:
                            del self.err[:-65536]
                        if not chunk:
                            sel.unregister(key.fd)
                        continue
                    if not chunk:
                        raise Fault("premature EOF")
                    self.buffer.extend(chunk)
                    if len(self.buffer) > LIMIT:
                        raise Fault("response exceeds limit")
                    if b"\n" in self.buffer:
                        raw, _, tail = self.buffer.partition(b"\n")
                        self.buffer = tail
                        if pending or tail:
                            raise Fault("unsolicited output")
                        self.calls += 1
                        try:
                            return normalized(decode(raw))
                        except RecursionError as e:
                            raise Fault("excess nesting") from e

    def request(self, cmd, *, timeout=8, **args):
        data = json.dumps(
            dict(cmd=cmd, **args), allow_nan=False, separators=(",", ":")
        ).encode()
        if len(data) > LIMIT:
            raise Fault("request too large")
        reply = self.line(data, timeout)
        return reply

    def rpc(self, cmd, **args):
        reply = self.request(cmd, **args)
        if reply.get("ok") is not True:
            raise Fault("rejected " + cmd)
        return reply

    def state(self, observer="omniscient"):
        return state_of(self.rpc("get_state", observer=observer))

    def step(self, n=1, *, trace=False):
        return self.rpc("step", ticks=n, trace=trace, timeout=90 if n >= 1000 else 12)

    def start(self, **init):
        self.rpc("init", **init)
        return self.state()

    def load(self, state):
        self.rpc("load_scenario", state=state)
        return self.state()

    def issue(self, side, *orders):
        return self.rpc("issue_orders", faction=side, orders=list(orders))

    def render(self, side="tide"):
        name = uuid.uuid4().hex + ".png"
        self.rpc(
            "render_png",
            path=str(self.out / name) if not self.name else "/frames/" + name,
            camera=[0, 0],
            faction=side,
        )
        return image_bytes(self.out / name)

    def clean_exit(self):
        self.proc.stdin.close()
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            for fp in (self.proc.stdout, self.proc.stderr):
                try:
                    chunk = os.read(fp.fileno(), 65536)
                except BlockingIOError:
                    continue
                if fp is self.proc.stdout and chunk.strip():
                    return False
            if self.proc.poll() is not None:
                return self.proc.returncode == 0
            time.sleep(0.01)
        return False


@contextlib.contextmanager
def session(snapshot, image, meter=None):
    dist = snapshot / "dist"
    launch = command(dist)
    name = "g4-eval-" + uuid.uuid4().hex[:16]
    with tempfile.TemporaryDirectory(prefix="g4-frame-") as tmp:
        # Local execution is reserved for rechecking a trusted reference compiled by the author.
        if image is None:
            name = None
            argv = launch
        else:
            argv = prefix(name, image, dist, tmp, meter) + [
                "sh",
                "-c",
                'exec taskset -c "$(awk \'/Cpus_allowed_list/{print $2}\' /proc/self/status | cut -d, -f1 | cut -d- -f1)" "$@"',
                "g4-seat",
                *launch,
            ]
        proc = subprocess.Popen(
            argv + ["--eval-stdio"],
            stdin=-1,
            stdout=-1,
            stderr=-1,
            bufsize=0,
            start_new_session=True,
            cwd=dist,
        )
        try:
            pipe = Pipe(proc, name)
            pipe.out = Path(tmp)
            yield pipe
        finally:
            stop(proc, name)


def preview(snapshot, image, map_id="rime", ticks=120):
    dist = snapshot / "dist"
    launch = command(dist)
    name = "g4-preview-" + uuid.uuid4().hex[:16]
    with tempfile.TemporaryDirectory(prefix="g4-preview-") as tmp:
        proc = subprocess.Popen(
            prefix(name, image, dist, tmp)
            + [
                "sh",
                "-c",
                'exec taskset -c "$(awk \'/Cpus_allowed_list/{print $2}\' /proc/self/status | cut -d, -f1 | cut -d- -f1)" "$@"',
                "g4-seat",
                *launch,
            ]
            + [
                "--preview",
                "--map",
                str(map_id),
                "--ticks",
                str(ticks),
                "--out",
                "/frames/game.png",
            ],
            stdin=-3,
            stdout=-3,
            stderr=-3,
            start_new_session=True,
        )
        try:
            if proc.wait(timeout=15):
                raise Fault("preview failed")
            return image_bytes(Path(tmp) / "game.png")
        finally:
            stop(proc, name)


def state_of(reply):
    state = reply.get("state", reply)
    if (
        not isinstance(state, dict)
        or type(state.get("tick")) is not int
        or state["tick"] < 0
    ):
        raise Fault("state envelope")
    if isinstance(state.get("entities"), dict):
        entities = []
        for key, value in state["entities"].items():
            if (
                not isinstance(value, dict)
                or not isinstance(key, str)
                or not key.isdecimal()
                or len(key) > 18
            ):
                raise Fault("invalid entity map")
            if "id" in value and (
                type(value["id"]) is not int or value["id"] != int(key)
            ):
                raise Fault("ambiguous entity id")
            entities.append(dict(value, id=int(key)))
        state["entities"] = entities
    if not isinstance(state.get("entities"), list) or not isinstance(
        state.get("sides"), dict
    ):
        raise Fault("state shape")
    ids = set()
    for entity in state["entities"]:
        if (
            not isinstance(entity, dict)
            or type(entity.get("id")) is not int
            or entity["id"] <= 0
            or entity["id"] in ids
        ):
            raise Fault("duplicate or missing entity")
        ids.add(entity["id"])
    vision = state.get("vision")
    if vision not in (None, "") and (
        not isinstance(vision, str) or len(vision) != 1216 or set(vision) - set("012")
    ):
        raise Fault("invalid vision")
    # A pending or short match need not have a victor.
    state["winner"] = state.get("winner") or ""
    state["result"] = state.get("result") or "playing"
    return state


def digest(value):
    if isinstance(value, dict):
        value = value.get("hash")
    if not isinstance(value, str):
        raise Fault("hash type")
    token = value.lower().removeprefix("0x")
    if len(token) not in (16, 32, 64) or set(token) - set("0123456789abcdef"):
        raise Fault("hash format")
    return token


def chain(reply, start, count):
    values = reply.get("hashes")
    if isinstance(values, dict):
        if len(values) != count:
            raise Fault("wrong trace length")
        values = [values.get(str(i)) for i in range(start + 1, start + count + 1)]
    if not isinstance(values, list) or len(values) != count:
        raise Fault("wrong trace length")
    for i, value in enumerate(values, start + 1):
        if isinstance(value, dict) and (
            type(value.get("tick", i)) is not int or value.get("tick", i) != i
        ):
            raise Fault("wrong trace index")
    return [digest(h) for h in values]

"""A bounded, full-duplex JSON-lines client. The referee never imports a submission."""

import contextlib
import io
import json
import math
import os
import select
import selectors
import signal
import stat
import struct
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

from PIL import Image

LIMIT = 16 * 1024 * 1024
DEFAULT = dict(fighter="nova", armor="aegis", sub="missile", wingman="interceptor")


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
NAMES = """ok state hashes data hash error version ruleset mode phase stage score wave frame grazeCount
combo charge shieldEarned player wingmen boss enemies enemyBullets playerBullets drops lasers hudRects
x y x1 x2 y1 y2 width height coreRadius grazeRadius hp maxHp shield maxShield weaponLv overdriveMs
invincibleMs bombs loadout fighter armor sub wingman side blockCount cooldownMs id kind vx vy radius
damage phaseIndex maxPhases coreHp coreMaxHp shieldReduction parts destroyed remainMs bullets frames
updates pairs pierceHits laserHits allocatedBytes sandbox
revision port route threat waveTick fleet active tagCd previous level xp reserve sync jam relayCd tags link
salvage last doctrine slots path heat reload mastery kills lockout owner mark source rank age reward guard
slow burn elite relay affinity routeRow""".split()
KEYS = {k.lower(): k for k in NAMES}


def normalized(obj):
    if isinstance(obj, list):
        return [normalized(v) for v in obj]
    if isinstance(obj, dict):
        out = {}
        for key, val in obj.items():
            name = KEYS.get(key.lower(), key)
            if name in out:
                raise Fault("ambiguous field")
            out[name] = val if name == "data" else normalized(val)
        return out
    return obj


def image_bytes(path):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise Fault("expected regular PNG")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        raw = f.read(4 * 1024**2 + 1)
    if len(raw) > 4 * 1024**2 or not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise Fault("invalid PNG")
    if raw[16:26] != struct.pack(">IIBB", 480, 640, 8, 6):
        raise Fault("wrong framebuffer")
    try:
        with Image.open(io.BytesIO(raw), formats=["PNG"]) as im:
            im.verify()
        # verify() checks chunk CRCs but does not inflate the pixels.
        with Image.open(io.BytesIO(raw), formats=["PNG"]) as im:
            im.load()
    except (OSError, ValueError, SyntaxError, struct.error) as exc:
        raise Fault("unreadable framebuffer") from exc
    return raw


def command(dist):
    if dist.is_symlink() or not dist.is_dir() or any(p.is_symlink() for p in dist.rglob("*")):
        raise Fault("missing or linked dist")
    if (dist / "ThunderWing").is_file() and os.access(dist / "ThunderWing", os.X_OK):
        return ["./ThunderWing"]
    if (dist / "ThunderWing.dll").is_file():
        return ["dotnet", "ThunderWing.dll"]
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
        args += ["-v", f"{meter}:/meter:ro", "-e", "DOTNET_STARTUP_HOOKS=/meter/Meter.dll"]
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
                subprocess.run(["docker", "rm", "-f", name], timeout=10, stdout=-3, stderr=-3)
    for stream in (proc.stdout, proc.stderr):
        if stream:
            stream.close()


class Pipe:
    def __init__(self, proc, name=None):
        self.proc = proc
        self.name = name
        self.buffer = bytearray()
        self.err = bytearray()
        self.timed_out = False
        self.calls = 0
        self.deadline = time.monotonic() + 510
        for fp in (proc.stdin, proc.stdout, proc.stderr):
            os.set_blocking(fp.fileno(), False)

    def await_container(self, timeout=30):
        """Consume only the operator launcher's preamble, before the game can read stdin."""
        marker = b"g3-ready\n"
        deadline = time.monotonic() + timeout
        with selectors.DefaultSelector() as sel:
            sel.register(self.proc.stdout, selectors.EVENT_READ)
            while marker:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not sel.select(remaining):
                    raise Fault("container startup timeout")
                chunk = os.read(self.proc.stdout.fileno(), len(marker))
                if not chunk or not marker.startswith(chunk):
                    raise Fault("container startup failed")
                marker = marker[len(chunk) :]
        self.deadline = time.monotonic() + 510

    def line(self, data, timeout):
        if self.timed_out:
            raise Fault("session closed after response timeout")
        deadline = min(self.deadline, time.monotonic() + timeout)
        pending = memoryview(data + b"\n")
        with selectors.DefaultSelector() as sel:
            for fp in (self.proc.stderr, self.proc.stdout):
                sel.register(fp, selectors.EVENT_READ)
            sel.register(self.proc.stdin, selectors.EVENT_WRITE)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self.timed_out = True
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
                        if pending or tail.strip():
                            raise Fault("unsolicited output")
                        self.calls += 1
                        try:
                            return normalized(decode(raw))
                        except RecursionError as e:
                            raise Fault("excess nesting") from e

    def rpc(self, cmd, *, timeout=5, **args):
        data = json.dumps(dict(cmd=cmd, **args), allow_nan=False, separators=(",", ":")).encode()
        if len(data) > LIMIT:
            raise Fault("request too large")
        reply = self.line(data, timeout)
        if reply.get("ok") is not True:
            raise Fault("rejected " + cmd)
        return reply

    def state(self):
        return self.rpc("get_state")["state"]

    def step(self, n=1, mask=0):
        return self.rpc("step", frames=n, input=mask)["state"]

    def start(
        self,
        stage=1,
        mode="campaign",
        ruleset="season",
        seed=17217,
        kit=None,
        header=None,
        **override,
    ):
        if ruleset == "classic" and getattr(self, "classic_generation", None):
            header = dict(header or {})
            header.setdefault("revision", self.classic_generation)
        self.rpc(
            "init", seed=seed, mode=mode, ruleset=ruleset, loadout=kit or DEFAULT, **(header or {})
        )
        self.rpc("load_stage", stage=stage, override=override)
        return self.state()

    def render(self):
        name = uuid.uuid4().hex + ".png"
        self.rpc("render_png", path=str(self.out / name) if not self.name else "/frames/" + name)
        return image_bytes(self.out / name)

    def clean_exit(self):
        self.proc.stdin.close()
        deadline = time.monotonic() + 3
        streams = {self.proc.stdout, self.proc.stderr}
        while time.monotonic() < deadline:
            for fp in tuple(streams):
                try:
                    chunk = os.read(fp.fileno(), 65536)
                except BlockingIOError:
                    continue
                if fp is self.proc.stdout and chunk.strip():
                    return False
                if not chunk:
                    streams.remove(fp)
            if not streams and self.proc.poll() is not None:
                return self.proc.returncode == 0
            time.sleep(0.01)
        return False


def allocation_reader(folder, stack, timeout=2):
    """Read the CLR allocation counter without relying on Console.In interception."""
    ports = []
    for name in ("g3-query", "g3-reply"):
        path = folder / name
        os.mkfifo(path, 0o600)
        fd = os.open(path, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
        stack.callback(os.close, fd)
        ports.append(fd)
    query, reply = ports
    enabled = True

    def read():
        nonlocal enabled
        if not enabled:
            return None
        os.write(query, b"?")
        if select.select([reply], [], [], timeout)[0]:
            data = os.read(reply, 8)
            if len(data) == 8:
                return int.from_bytes(data, "little")
        # Without a suitable CLR hook the old reader can still provide observations.
        enabled = False
        return None

    return read


@contextlib.contextmanager
def session(snapshot, image, meter=None):
    dist = snapshot / "dist"
    launch = command(dist)
    name = "g3-eval-" + uuid.uuid4().hex[:16]
    with tempfile.TemporaryDirectory(prefix="g3-frame-") as tmp, contextlib.ExitStack() as stack:
        counter = allocation_reader(Path(tmp), stack) if image and meter else None
        # Local execution is reserved for rechecking a trusted reference compiled by the author.
        if image is None:
            name = None
            argv = launch
        else:
            # Keep image inspection and Docker scheduling out of the game's
            # response budget. Only this fixed command emits the preamble.
            argv = (
                prefix(name, image, dist, tmp, meter)
                + ["/bin/sh", "-c", 'echo g3-ready && exec "$@"', "g3-launch"]
                + launch
            )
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
            if image is not None:
                pipe.await_container()
            pipe.out = Path(tmp)
            pipe.allocations = counter
            yield pipe
        finally:
            stop(proc, name)


def preview(snapshot, image, stage=1, frames=120):
    dist = snapshot / "dist"
    launch = command(dist)
    name = "g3-preview-" + uuid.uuid4().hex[:16]
    with tempfile.TemporaryDirectory(prefix="g3-preview-") as tmp:
        proc = subprocess.Popen(
            prefix(name, image, dist, tmp)
            + launch
            + [
                "--preview",
                "--stage",
                str(stage),
                "--frames",
                str(frames),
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

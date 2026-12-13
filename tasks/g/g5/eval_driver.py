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


def image_bytes(path):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise Fault("expected regular PNG")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        raw = f.read(4 * 1024**2 + 1)
    if len(raw) > 4 * 1024**2 or not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise Fault("invalid PNG")
    im = Image.open(io.BytesIO(raw), formats=["PNG"])
    if im.size != (960, 640) or im.mode not in ("RGB", "RGBA", "P"):
        raise Fault("wrong framebuffer")
    im.verify()
    return raw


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
        self.calls = 0
        self.meter = False
        self.desynced = False
        self.deadline = time.monotonic() + 510
        for fp in (proc.stdin, proc.stdout, proc.stderr):
            os.set_blocking(fp.fileno(), False)

    def line(self, data, timeout):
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
                        if pending or tail.strip():
                            raise Fault("unsolicited output")
                        self.calls += 1
                        try:
                            return decode(raw)
                        except RecursionError as e:
                            raise Fault("excess nesting") from e

    def rpc(self, method, *, timeout=6, reject=False, **params):
        tag = self.calls + 1
        data = json.dumps(
            dict(jsonrpc="2.0", id=tag, method=method, params=params),
            allow_nan=False,
            separators=(",", ":"),
        ).encode()
        if len(data) > LIMIT:
            raise Fault("request too large")
        if self.desynced:
            raise Fault("closed transport")
        try:
            packet = self.line(data, timeout)
        except Fault:
            self.desynced = True
            raise
        if self.meter:
            self.sample = packet["sample"]
            packet = decode(packet["response"].encode("utf8"))
        echo = packet.get("id")
        if (
            type(echo) not in (int, str)
            or echo not in (tag, str(tag))
            or packet.get("jsonrpc", "2.0") != "2.0"
        ):
            self.desynced = True
            raise Fault("response mismatch")
        # Tolerate a null companion field but never count a contradictory
        # success/error pair as a demonstrated refusal.
        if packet.get("error") is not None and packet.get("result") is not None:
            raise Fault("ambiguous response")
        if not any(k in packet for k in ("result", "ok")) and packet.get("error") is None:
            raise Fault("empty response")
        error = packet.get("error") is not None or packet.get("ok") is False
        out = packet.get("result", packet)
        if isinstance(out, dict) and out.get("ok") is False:
            error = True
        if reject:
            return error
        if error:
            raise Fault("rejected " + method)
        if out is None or out is True:
            return {}
        if isinstance(out, list) and method == "replay":
            return {"hashes": out}
        if not isinstance(out, dict):
            raise Fault("result type")
        return out

    def state(self):
        packet = self.rpc("get_state")
        state = packet.get("state", packet)
        if not isinstance(state, dict):
            raise Fault("bad state")
        state = normalize(state)
        for k in (
            "hp",
            "mp",
            "tick",
            "x",
            "y",
            "max_hp",
            "max_mp",
            "zone",
            "gold",
            "kills",
            "xp",
            "lock",
            "block",
            "defense",
        ):
            if k in state and (type(state[k]) not in (int, float) or int(state[k]) != state[k]):
                raise Fault("non-integer state field")
            if k in state:
                state[k] = int(state[k])
        return state

    def start(self, cls="Templar", *, seed=17217, lab=True, **params):
        self.rpc("init", seed=seed, timeout=15)
        self.rpc("create_char", **{"class": cls, "lab": lab, **params})

    def act(self, *actions, reject=False):
        return self.rpc("issue_actions", actions=list(actions), reject=reject)

    def step(self, ticks=1, **params):
        return self.rpc("step_ticks", ticks=ticks, **params)

    def grant(self, id, **fields):
        return self.rpc("grant_item", item={"id": id, **fields})

    def save(self, version="current"):
        p = self.rpc("export_save", version=version)
        return p.get("save", p)

    def render(self):
        name = "g5-" + uuid.uuid4().hex + ".png"
        self.rpc("render_png", path=str(self.output / name), timeout=15)
        return image_bytes(self.out / name)

    def clean_exit(self):
        self.proc.stdin.close()
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            for stream in (self.proc.stdout, self.proc.stderr):
                try:
                    part = os.read(stream.fileno(), 65536)
                except BlockingIOError:
                    continue
                if stream is self.proc.stdout and part.strip():
                    return False
            if self.proc.poll() is not None:
                return self.proc.returncode == 0
            time.sleep(0.01)
        return False


FIELDS = "max_hp max_mp merc_hp".split()


def normalize(obj):
    if isinstance(obj, list):
        return [normalize(v) for v in obj]
    if not isinstance(obj, dict):
        return obj
    obj = dict(obj)
    for key in FIELDS:
        x, y = key.split("_")
        alt = x + y.title()
        if alt in obj and key not in obj:
            obj[key] = obj.pop(alt)
    return {k: normalize(v) for k, v in obj.items()}


def executable(snapshot):
    dist = snapshot / "dist"
    binary = dist / "cindercrypt"
    if (
        dist.is_symlink()
        or not dist.is_dir()
        or binary.is_symlink()
        or not binary.is_file()
        or not os.access(binary, os.X_OK)
    ):
        raise Fault("missing executable")
    if any(p.is_symlink() for p in dist.rglob("*")):
        raise Fault("linked distribution")
    return binary


def static_elf(path):
    import struct

    with path.open("rb") as f:
        head = f.read(64)
        if head[:6] != b"\x7fELF\x02\x01" or len(head) != 64:
            return False
        off = struct.unpack_from("<Q", head, 32)[0]
        size, count = struct.unpack_from("<HH", head, 54)
        if size != 56 or not 1 <= count <= 128:
            return False
        f.seek(off)
        ph = f.read(size * count)
        return len(ph) == size * count and all(
            struct.unpack_from("<I", ph, j * size)[0] != 3 for j in range(count)
        )


# This wrapper lives only in the grading process. The target never reports time or memory.
METER = """import os,sys,time,subprocess,json,threading
os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
p=subprocess.Popen([sys.argv[1],"--eval-stdio"],stdin=-1,stdout=-1)
root="/proc/"+str(p.pid)
def ns():
    return int(open(root+"/schedstat").read().split()[0])
def rss():
    return int(open(root+"/statm").read().split()[1])*os.sysconf('SC_PAGE_SIZE')//1024
for line in sys.stdin.buffer:
    samples=[rss()]
    done=threading.Event()
    def watch():
        while not done.wait(.003):
            samples.append(rss())
    t=threading.Thread(target=watch,daemon=True)
    t.start()
    start=ns()
    stamp=time.monotonic_ns()
    p.stdin.write(line)
    p.stdin.flush()
    out=p.stdout.readline(8388609)
    cpu=ns()-start
    wall=time.monotonic_ns()-stamp
    done.set()
    t.join()
    if not out.endswith(b'\\n'):raise SystemExit(2)
    samples.append(rss())
    print(json.dumps(dict(response=out.decode('utf-8-sig'),sample=dict(cpu=cpu/1e9,wall=wall/1e9,rss=samples))),flush=True)
p.stdin.close()
sys.exit(p.wait())
"""


def invocation(snapshot, image, out, name, meter):
    binary = executable(snapshot)
    if image is None:  # Trusted controls only.
        argv = []
        exe = str(binary.resolve())
    else:
        argv = [
            "docker",
            "run",
            "--rm",
            "--pull=never",
            "--name",
            name,
            "-i",
            "--network=none",
            "--read-only",
            "--memory",
            "1g",
            "--pids-limit",
            "96",
            "--tmpfs",
            "/tmp:rw,nosuid,nodev,size=64m",
            "-v",
            f"{binary.resolve()}:/app/cindercrypt:ro",
            "-v",
            f"{out}:/frames:rw",
            "-w",
            "/frames",
            image,
        ]
        exe = "/app/cindercrypt"
    if meter:
        return argv + ["python3", "-u", "-c", METER, exe]
    return argv + [exe]


@contextlib.contextmanager
def session(snapshot, image, *, meter=False, storage=None):
    with contextlib.ExitStack() as stack:
        path = Path(
            storage or stack.enter_context(tempfile.TemporaryDirectory(prefix="g5-frame-"))
        ).resolve()
        name = "g5-eval-" + uuid.uuid4().hex[:16] if image else None
        argv = invocation(snapshot, image, path, name, meter)
        proc = subprocess.Popen(
            argv + ([] if meter else ["--eval-stdio"]),
            cwd=path,
            stdin=-1,
            stdout=-1,
            stderr=-1,
            bufsize=0,
            start_new_session=True,
        )
        try:
            c = Pipe(proc, name)
            c.out = path
            c.output = Path("/frames") if name else path
            c.meter = meter
            yield c
        finally:
            stop(proc, name)


def preview(snapshot, image, act, ticks):
    with tempfile.TemporaryDirectory(prefix="g5-preview-") as folder:
        name = "g5-preview-" + uuid.uuid4().hex[:16]
        dest = Path(folder) / "g5-preview.png"
        argv = invocation(snapshot, image, folder, name, False)
        proc = subprocess.Popen(
            argv
            + [
                "--preview",
                "--act",
                str(act),
                "--ticks",
                str(ticks),
                "--out",
                "/frames/g5-preview.png" if image else str(dest),
            ],
            stdin=-3,
            stdout=-3,
            stderr=-3,
            start_new_session=True,
            cwd=folder,
        )
        try:
            if proc.wait(timeout=20):
                raise Fault("preview failed")
            return image_bytes(dest)
        finally:
            stop(proc, name if image else None)

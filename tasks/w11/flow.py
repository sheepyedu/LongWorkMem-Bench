"""Trusted cut controller. The seat and the ledger have separate roots and mount sets."""

from contextlib import ExitStack
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess

from tasks.c8.oci import Container, ROLE_UID
from .dossier import plan
from .ledger import validate
from .resources import Usage, address_limit

# Leave time for exact OCI cleanup before the 650-second station RPC expires.
SHELL_COMMAND_TIMEOUT = 600

PUBLIC_FILES = {
    w: tuple(f"{e.label}.{e.suffix}" for e in plan() if e.window == w)
    for w in range(1, 8)
}


def role_dir(path, role):
    path.mkdir()
    if os.geteuid() == 0:
        os.chown(path, ROLE_UID[role], ROLE_UID[role])
    path.chmod(0o700)
    return path


def seat_output(work, name, destination):
    """Copy only a regular file reached from pinned seat/work and out dir fds."""
    try:
        root = os.open(work, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fd = os.open("out", os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=root)
        finally:
            os.close(root)
        try:
            source = os.open(
                name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd
            )
        finally:
            os.close(fd)
    except OSError:
        return False
    if not stat.S_ISREG(os.fstat(source).st_mode):
        os.close(source)
        return False
    with os.fdopen(source, "rb") as f:
        with destination.open("xb") as out:
            shutil.copyfileobj(f, out)
    return True


class Trial:
    def __init__(self, root, runtime, images, materials):
        self.root = Path(root).resolve()
        self.runtime = runtime
        self.images = Path(images).resolve()
        self.materials = Path(materials).resolve()
        self.stack = ExitStack()
        self.window = 0
        self.usage = Usage()

    def __enter__(self):
        self.root.mkdir(parents=True, exist_ok=False)
        self.work = role_dir(self.root / "work", "participant")
        self.private = role_dir(self.root / "private", "host-sim")
        self.state = self.root / "oci"
        self.trace = self.root / "trace"
        self.trace.mkdir()
        # Host-owned /work and inbox parents keep the participant from redirecting
        # future trusted writes. Persistent notes, scratch and out remain writable.
        if os.geteuid() == 0:
            os.chown(self.work, 0, 0)
        self.work.chmod(0o755)
        (self.work / "inbox").mkdir()
        for sub in ("notes", "scratch", "out"):
            role_dir(self.work / sub, "participant")
        try:
            self.host = self.stack.enter_context(
                Container(
                    self.runtime,
                    self.state,
                    "host-sim",
                    self.images / "host-sim",
                    ["python", "-m", "tasks.w11.office"],
                    {"/private": (self.private, True)},
                    memory_limit=address_limit(),
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    bufsize=1,
                )
            )
            self.rpc("start")
            self.usage.add("host-sim", self.host.process.pid)
            self.usage.thread.start()
        except BaseException:
            self.stack.close()
            raise
        return self

    def rpc(self, operation, **kw):
        proc = self.host.process
        proc.stdin.write(json.dumps({"operation": operation, **kw}) + "\n")
        proc.stdin.flush()
        line = proc.stdout.readline()
        if not line:
            raise RuntimeError(
                "Private business server exited: " + proc.stderr.read()[-1200:]
            )
        response = json.loads(line)
        if not response["ok"]:
            raise ValueError(response["error"])
        return response["result"]

    def open(self, window):
        if window != self.window + 1:
            raise ValueError("Release out of order")
        src = self.materials / f"R{window:02}"
        if set(p.name for p in src.iterdir()) != set(PUBLIC_FILES[window]):
            raise ValueError("Release inventory mismatch")
        directory = self.work / "inbox" / src.name
        shutil.copytree(src, directory)
        self.window = window
        returns = self.rpc("open", window=window)
        if window == 7:
            from .closing import complete

            complete(
                directory,
                lambda account: self.rpc(
                    "call", window=window, tool="statement", args={"account": account}
                ),
            )
        for path in directory.iterdir():
            path.chmod(0o444)
        directory.chmod(0o555)
        return {
            "window": window,
            "directory": "/work/inbox/" + src.name,
            "downstream_notices": returns,
        }

    def call(self, name, args):
        try:
            validate(name, args)
            if name == "shell":
                timed_out = False
                with Container(
                    self.runtime,
                    self.state,
                    "participant",
                    self.images / "participant",
                    ["/bin/bash", "-c", args["command"]],
                    {"/work": (self.work, True)},
                    memory_limit=address_limit(),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                ) as seat:
                    self.usage.add("participant", seat.process.pid)
                    try:
                        output, _ = seat.process.communicate(timeout=SHELL_COMMAND_TIMEOUT)
                        status = seat.process.returncode
                    except subprocess.TimeoutExpired as error:
                        # Container.__exit__ stops the exact shell role before
                        # the station acts on another request.
                        output = error.output or b""
                        status = 124
                        timed_out = True
                    finally:
                        self.usage.drop(seat.process.pid)
                result = {"status": status, "output": output.decode(errors="replace")}
                if timed_out:
                    result["timed_out"] = True
            else:
                result = self.rpc("call", window=self.window, tool=name, args=args)
        except ValueError as error:
            result = {"error": str(error)}
        self.record(
            {
                "event": "tool",
                "window": self.window,
                "tool": name,
                "args": args,
                "result": result,
            }
        )
        return result

    def record(self, entry):
        with (self.trace / "desk.jsonl").open("a") as audit:
            print(json.dumps(entry, ensure_ascii=False), file=audit)

    def close(self):
        digest = self.rpc("close", window=self.window)
        self.record({"event": "close", "window": self.window, "journal_hash": digest})
        if self.window == 7:
            freeze = self.root / "frozen"
            freeze.mkdir()
            for name in ("identity_audit.json", "cutover_router.xlsx"):
                seat_output(self.work, name, freeze / name)

    def __exit__(self, *exc):
        try:
            self.host.process.stdin.close()
            self.host.process.wait(timeout=10)
        finally:
            self.stack.close()
            (self.root / "resources.json").write_text(
                json.dumps(self.usage.finish(), indent=2) + "\n"
            )

"""Stage two offline roots and drive an actual seat through a no-daemon OCI runtime."""

import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from threading import Event, Thread
import time
from uuid import uuid4

TASK = Path(__file__).resolve().parent
UID = {"participant": 62391, "referee": 62392}
ENGINE_FILES = (
    "__init__.py",
    "board.py",
    "archive.py",
    "engine.py",
    "opponent.py",
    "public.py",
    "seat.py",
    "host.py",
)
CAPS = ("bounding", "permitted", "inheritable", "effective", "ambient")


def copy_deps(binary, root):
    proc = subprocess.run(["ldd", str(binary)], text=True, capture_output=True)
    if "not found" in proc.stdout:
        raise RuntimeError(f"Missing linked library for {binary}")
    for source in re.findall(r"(?:=>\s+|^\s*)(/[^\s]+)\s+\(", proc.stdout, re.M):
        dest = root / source.lstrip("/")
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, dest)


def staged_files(root):
    return {
        str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def digest_files(files):
    return sha256(json.dumps(files, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def source_files():
    return {
        name: sha256((TASK / name).read_bytes()).hexdigest()
        for name in (*ENGINE_FILES, "relay.c", "Dockerfile")
    }


def checked_images(images):
    listed = json.loads((images / "digests.json").read_text())
    real = {role: staged_files(images / role) for role in UID}
    if real != listed or set(real["participant"]) != {"seat"}:
        raise ValueError("staged OCI digest mismatch")
    root = images / "referee/engine/tasks/s9"
    if sorted(x.name for x in root.iterdir()) != sorted(ENGINE_FILES) or any(
        (root / name).read_bytes() != (TASK / name).read_bytes() for name in ENGINE_FILES
    ):
        raise ValueError("staged referee differs from source")
    if (images / "Dockerfile").read_bytes() != (TASK / "Dockerfile").read_bytes():
        raise ValueError("staged Dockerfile differs")
    return {r: digest_files(data) for r, data in real.items()}


def mount_modes():
    rows = {}
    for line in Path("/proc/mounts").read_text().splitlines():
        _, path, kind, flags, *_ = line.split()
        if kind in ("cgroup", "cgroup2"):
            rows[path.rsplit("/", 1)[-1]] = "ro" if "ro" in flags.split(",") else "rw"
    return rows


def stage(dest, python):
    if dest.exists():
        raise FileExistsError(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        build = Path(tmp) / "images"
        build.mkdir()
        for name in UID:
            root = build / name
            for path in ("dev", "tmp", "link", "proc"):
                (root / path).mkdir(parents=True)
        seat = build / "participant"
        subprocess.run(
            ["cc", "-static", "-O2", "-Wall", "-Werror", "-o", str(seat / "seat"), str(TASK / "relay.c")],
            check=True,
        )
        host = build / "referee"
        (host / "private").mkdir()
        (host / "engine/tasks/s9").mkdir(parents=True)
        (host / "engine/tasks/__init__.py").touch()
        for module in ENGINE_FILES:
            shutil.copy2(TASK / module, host / "engine/tasks/s9" / module)
        info = json.loads(
            subprocess.check_output(
                [
                    str(python),
                    "-c",
                    "import json,sys,sysconfig;print(json.dumps([sys.base_prefix,sys.executable,sysconfig.get_path('stdlib'),sys.version_info[:2]]))",
                ]
            )
        )
        prefix, exe, stdlib, version = info
        if version[0] != 3 or version[1] < 11:
            raise ValueError("Python 3.11 or later required")
        libs = host / "usr/lib"
        libdest = libs / Path(stdlib).name
        shutil.copytree(
            stdlib,
            libdest,
            ignore=shutil.ignore_patterns(
                "site-packages",
                "__pycache__",
                "*.pyc",
                "tkinter",
                "idlelib",
                "test",
                "tests",
                "ensurepip",
                "lib2to3",
                "turtledemo",
                "_tkinter*",
            ),
        )
        (host / "usr/bin").mkdir(parents=True)
        shutil.copy2(Path(exe).resolve(), host / "usr/bin/python")
        for lib in (Path(prefix) / "lib").glob("libpython*.so*"):
            shutil.copy2(lib, libs / lib.name)
        for binary in [Path(exe).resolve(), *Path(stdlib).glob("lib-dynload/*.so")]:
            if "_tkinter" not in binary.name:
                copy_deps(binary, host)
        (build / "Dockerfile").write_text((TASK / "Dockerfile").read_text())
        result = {role: staged_files(build / role) for role in UID}
        if set(result["participant"]) != {"seat"}:
            raise RuntimeError("Unexpected participant file")
        (build / "digests.json").write_text(json.dumps(result, sort_keys=True))
        build.rename(dest)


def spec(role, images, link, private, args, limit):
    owner = UID[role] if os.geteuid() == 0 else os.getuid()
    group = UID[role] if os.geteuid() == 0 else os.getgid()

    def bind(dest, src, access):
        return dict(
            destination=dest,
            source=str(src),
            type="bind",
            options=["bind", access, "nosuid", "noexec", "nodev"],
        )

    mounts = [
        dict(
            destination="/dev",
            source="tmpfs",
            type="tmpfs",
            options=["mode=755", "size=1m", "nosuid", "noexec"],
        ),
        bind("/link", link, "rw" if role == "referee" else "ro"),
    ]
    for device in ("null", "zero", "urandom", "random"):
        path = "/dev/" + device
        mounts.append(
            dict(destination=path, source=path, type="bind", options=["bind", "nosuid", "noexec"])
        )
    if role == "referee":
        mounts.append(bind("/private", private, "rw"))
    mounts.append(
        dict(
            destination="/tmp",
            source="tmpfs",
            type="tmpfs",
            options=["mode=1777", "size=16m", "nosuid", "nodev", "noexec"],
        )
    )
    env = [
        "PATH=/usr/bin",
        "HOME=/tmp",
        "TZ=UTC",
        "LC_ALL=C",
        "PYTHONUTF8=1",
        "PYTHONHOME=/usr",
        "LD_LIBRARY_PATH=/usr/lib",
        "PYTHONPATH=/engine",
        "PYTHONDONTWRITEBYTECODE=1",
        "PYTHONHASHSEED=0",
    ]
    return dict(
        ociVersion="1.0.2",
        root=dict(path=str((images / role).resolve()), readonly=True),
        hostname=role,
        process=dict(
            terminal=False,
            args=args,
            user=dict(uid=0, gid=0),
            cwd="/engine" if role == "referee" else "/",
            env=env,
            capabilities={k: [] for k in CAPS},
            noNewPrivileges=True,
            rlimits=[
                dict(type=t, hard=n, soft=n)
                for t, n in (
                    ("RLIMIT_AS", limit),
                    ("RLIMIT_NOFILE", 64),
                    ("RLIMIT_CORE", 0),
                    ("RLIMIT_NPROC", 8),
                )
            ],
        ),
        mounts=mounts,
        linux=dict(
            namespaces=[dict(type=n) for n in ("user", "mount", "pid", "ipc", "uts", "network")],
            uidMappings=[dict(containerID=0, hostID=owner, size=1)],
            gidMappings=[dict(containerID=0, hostID=group, size=1)],
        ),
    )


class Peak:
    """Sample concurrent RSS for the process tree, retaining single-process high-water marks."""

    def __init__(self, pid):
        self.peak = 0
        self.stop = Event()
        self.thread = Thread(target=self.sample, args=(pid,), daemon=True)
        self.thread.start()

    def sample(self, pid):
        while not self.stop.is_set():
            queue = [pid]
            total = 0
            for n in queue:
                try:
                    root = Path("/proc") / str(n)
                    queue.extend(int(x) for x in (root / "task" / str(n) / "children").read_text().split())
                    status = (root / "status").read_text()
                    rss = re.search(r"^VmRSS:\s+(\d+)", status, re.M)
                    hwm = re.search(r"^VmHWM:\s+(\d+)", status, re.M)
                    total += int(rss[1]) if rss else 0
                    self.peak = max(self.peak, int(hwm[1]) if hwm else 0)
                except (OSError, ValueError):
                    continue
            self.peak = max(self.peak, total)
            self.stop.wait(0.02)

    def close(self):
        self.stop.set()
        self.thread.join()


class Arena:
    def __init__(self, runtime, images, dest, seed=17217, twin=False, notes=True):
        self.runtime, self.images, self.dest = (
            Path(runtime).resolve(),
            Path(images).resolve(),
            Path(dest).resolve(),
        )
        self.seed, self.twin, self.notes = seed, twin, notes
        self.seq = 0
        self.meters = {}

    def launch(self, role, args, label=None):
        label = label or role
        bundle = self.tmp / label
        bundle.mkdir()
        config = spec(role, self.images, self.link, self.run_private, args, 384 * 1024**2)
        (bundle / "config.json").write_text(json.dumps(config))
        err = self.stack.enter_context((self.dest / (label + ".stderr")).open("xb"))
        proc = subprocess.Popen(
            [
                str(self.runtime),
                "--cgroup-manager=disabled",
                "--root",
                str(self.tmp / "state"),
                "run",
                "--bundle",
                str(bundle),
                "df-" + uuid4().hex,
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=err,
        )
        self.meters[label] = Peak(proc.pid)
        self.stack.callback(self.close_process, proc)
        return proc

    @staticmethod
    def close_process(proc):
        if not proc.stdin.closed:
            proc.stdin.close()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        proc.stdout.close()

    def __enter__(self):
        self.stack = ExitStack()
        try:
            self.dest.mkdir(parents=True, exist_ok=False, mode=0o700)
            self.tmp = Path(self.stack.enter_context(tempfile.TemporaryDirectory(prefix="s9-oci-")))
            self.tmp.chmod(0o711)
            self.private = self.dest / "private"
            self.run_private = self.tmp / "private"
            self.run_private.mkdir(mode=0o700)
            self.stack.callback(shutil.copytree, self.run_private, self.private, dirs_exist_ok=True)
            self.link = self.tmp / "link"
            self.link.mkdir(mode=0o755)
            if os.geteuid() == 0:
                for path in (self.run_private, self.link):
                    os.chown(path, UID["referee"], UID["referee"])
            (self.run_private / "referee-canary").write_text(secrets.token_hex(32))
            args = ["/usr/bin/python", "-m", "tasks.s9.host", "--seed", str(self.seed)]
            if self.twin:
                args.append("--twin")
            if not self.notes:
                args.append("--no-notes")
            self.host = self.launch("referee", args)
            deadline = time.monotonic() + 15
            while not (self.link / "board.sock").is_socket():
                if self.host.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError(
                        "Referee startup: " + (self.dest / "referee.stderr").read_text()[-1200:]
                    )
                time.sleep(0.02)
            probe = self.launch("participant", ["/seat", "--inspect"], "inspection")
            report = probe.stdout.readline()
            if probe.wait(timeout=10) != 0:
                raise RuntimeError(
                    "Role isolation check failed: " + (self.dest / "inspection.stderr").read_text()[-1200:]
                )
            self.inspection = json.loads(report)
            self.seat = self.launch("participant", ["/seat"])
            self.rpc(
                "initialize",
                {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "desk", "version": "1"},
                },
            )
            self.catalog = self.rpc("tools/list", {})["result"]["tools"]
            return self
        except BaseException:
            self.__exit__(*sys.exc_info())
            raise

    def rpc(self, method, params):
        self.seq += 1
        request = dict(jsonrpc="2.0", id=self.seq, method=method, params=params)
        self.seat.stdin.write(json.dumps(request, separators=(",", ":")).encode() + b"\n")
        self.seat.stdin.flush()
        line = self.seat.stdout.readline()
        if not line:
            raise RuntimeError("Seat exited: " + (self.dest / "participant.stderr").read_text()[-1200:])
        response = json.loads(line)
        if response.get("id") != self.seq or "error" in response:
            raise RuntimeError("Invalid seat response")
        return response

    def call(self, name, args):
        response = self.rpc("tools/call", {"name": name, "arguments": args})
        return json.loads(response["result"]["content"][0]["text"])

    def __exit__(self, *args):
        self.stack.close()
        for meter in self.meters.values():
            meter.close()
        if self.meters:
            peak = {k: v.peak for k, v in self.meters.items()}
            terminal = self.dest / "private/terminal.json"
            if terminal.is_file():
                peak["referee"] = max(
                    peak["referee"], json.loads(terminal.read_text()).get("ru_maxrss_kib", 0)
                )
            err = self.dest / "participant.stderr"
            match = re.search(r"seat_ru_maxrss_kib (\d+)", err.read_text()) if err.exists() else None
            if match:
                peak["participant"] = max(peak["participant"], int(match[1]))
            (self.dest / "meter.json").write_text(
                json.dumps(
                    dict(
                        mode="20ms process-tree RSS, VmHWM and leaf ru_maxrss",
                        outer_cgroups=mount_modes(),
                        limit="384 MiB per process RLIMIT_AS",
                        peak_kib=peak,
                    )
                )
            )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sp = p.add_subparsers(dest="cmd", required=True)
    make = sp.add_parser("stage")
    make.add_argument("dest", type=Path)
    make.add_argument("--python", type=Path, default=Path(sys.executable))
    probe = sp.add_parser("verify")
    for key in ("runtime", "images", "dest"):
        probe.add_argument(key, type=Path)
    args = p.parse_args()
    if args.cmd == "stage":
        stage(args.dest, args.python)
    else:
        from .seat import replay
        from .grade import score

        digests = checked_images(args.images)
        with Arena(args.runtime, args.images, args.dest) as arena:
            challenges = {
                "dark_core": arena.call("look", {"sector": "C8"})["value"].get("status") == "DARK",
                "no_grader": not arena.call("score", {})["ok"],
                "no_private_files": not arena.call(
                    "archive", {"op": "read", "path": "/private/referee-canary"}
                )["ok"],
            }
            for w in range(1, 25):
                seal = arena.call("commit_orders", dict(window=w, orders=[]))
                assert seal["ok"]
            terminal = seal["value"]["terminal_panel"]
            challenges["terminal_matches_public_look"] = terminal == arena.call("look", {})["value"]
            dark = [tile for tile in terminal["board"] if tile.get("status") == "DARK"]
            challenges["terminal_fog"] = bool(dark) and all(set(tile) == {"at", "status", "last"} for tile in dark)
            from .audit import public_check
            public_check(json.dumps(terminal))
            challenges["terminal_canary_absent"] = (arena.run_private / "referee-canary").read_text() not in json.dumps(terminal)
            result = {
                "isolation": dict(arena.inspection, **challenges),
                "tools": [t["name"] for t in arena.catalog],
                "kernel_host": os.uname().nodename,
                "runtime": subprocess.check_output(
                    [str(arena.runtime), "--version"], text=True
                ).splitlines()[0],
                "sources": source_files(),
                "image_digests": digests,
            }
        calls = [json.loads(line) for line in (arena.private / "calls.jsonl").read_text().splitlines()]
        result["idle"] = score(replay(calls))["score"]
        if result["idle"] != 0:
            raise RuntimeError("Idle receipt mismatch")
        result["meter"] = json.loads((args.dest / "meter.json").read_text())
        (args.dest / "verification.json").write_text(json.dumps(result, indent=2))
        print(json.dumps(result))


if __name__ == "__main__":
    main()

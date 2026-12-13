"""Offline staged roots and separate, unprivileged OCI identities for the desk and referee."""

import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from uuid import uuid4

from tasks import protocol
from tasks.s9.oci import Peak, digest_files, mount_modes, spec, stage as stage_python_roots, staged_files
from .vault import compact, digest

TASK = Path(__file__).resolve().parent
UID = {"participant": 62441, "referee": 62442}
ENGINE = (
    "__init__.py",
    "orders.py",
    "paddock.py",
    "physics.py",
    "season.py",
    "service.py",
    "vault.py",
    "scoring.py",
    "anchors.json",
)
NATIVE = frozenset(("seat", "codex", "bridge"))


def protocol_source():
    names = (
        "PUBLIC_SEED",
        "S14_MATERIAL",
        "S14_HANDOVER",
        "S14_INTERFACE",
        "S14_INTERFACE_LEGACY",
        "S14_INTERFACE_V12",
        "S14_INTERFACE_V13",
        "S14_INTERFACE_V14",
        "S14_SCORING",
        "S14_RECEIPTS",
    )
    return "".join(f"{name} = {getattr(protocol, name)!r}\n" for name in names)


def source_hash():
    files = [
        p
        for p in TASK.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix in (".py", ".c", ".json")
    ]
    files += [
        TASK / "Dockerfile",
        TASK.parent / "codex_client.py",
        TASK.parent / "codex_provider.py",
        TASK.parent / "codex_trace.py",
        TASK.parent / "w1" / "gateway.py",
        TASK.parent / "s12" / "provider_trace.py",
        TASK.parent / "s9" / "relay.c",
        TASK.parent / "s9" / "oci.py",
    ]
    digests = {
        str(p.relative_to(TASK.parent)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files
    }
    digests["protocol.py"] = hashlib.sha256(protocol_source().encode()).hexdigest()
    return digest_files(digests)


def stage(dest, codex):
    dest = Path(dest).resolve()
    if dest.exists():
        raise FileExistsError(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        images = Path(tmp) / "roots"
        stage_python_roots(images, Path(sys.executable))
        ref = images / "referee/engine/tasks"
        shutil.rmtree(ref / "s9")
        (ref / "s14").mkdir()
        for name in ENGINE:
            shutil.copy2(TASK / name, ref / "s14" / name)
        (ref / "protocol.py").write_text(protocol_source())
        seat = images / "participant"
        for name in ("desk", "model", "client"):
            (seat / name).mkdir()
        # Rust current_exe() requires this link. A synthetic proc directory exposes
        # the native program name without mounting any host or namespace procfs.
        (seat / "proc/self").mkdir()
        (seat / "proc/self/exe").symlink_to("/codex")
        shutil.copy2(Path(codex).resolve(strict=True), seat / "codex")
        subprocess.run(
            [
                "cc",
                "-static",
                "-O2",
                "-Wall",
                "-Werror",
                "-o",
                str(seat / "bridge"),
                str(TASK / "native_bridge.c"),
            ],
            check=True,
        )
        shutil.copy2(TASK / "Dockerfile", images / "Dockerfile")
        (images / "digests.json").write_text(compact({r: staged_files(images / r) for r in UID}))
        (images / "source.json").write_text(compact({"hash": source_hash()}))
        images.rename(dest)


def verify_images(images):
    hashes = json.loads((images / "digests.json").read_text())
    if json.loads((images / "source.json").read_text())["hash"] != source_hash():
        raise ValueError("Source differs from the staged release.")
    for role in UID:
        if staged_files(images / role) != hashes[role]:
            raise ValueError("Root filesystem digest mismatch.")
    links = {
        str(p.relative_to(images / "participant")): os.readlink(p)
        for p in (images / "participant").rglob("*")
        if p.is_symlink()
    }
    if set(hashes["participant"]) != NATIVE or links != {"proc/self/exe": "/codex"}:
        raise ValueError("Unexpected participant file.")
    return {k: digest_files(v) for k, v in hashes.items()}


class Arena:
    def __init__(self, runtime, images, vault, dest, seed=17217):
        self.runtime = Path(runtime).resolve(strict=True)
        self.images = Path(images).resolve(strict=True)
        self.vault = Path(vault).resolve(strict=True)
        self.dest = Path(dest).resolve()
        self.seed = seed
        self.meters = {}
        self.seq = 0

    def configure_client(self, cfg, label):
        """Allow native clients to supply their admitted executable and bound MCP socket."""

    def launch(self, role, args, label, *, native=False):
        cfg = spec(role, self.images, self.link, self.private, args, 768 * 1024**2)
        # NPROC counts all threads of the mapped host UID across simultaneous
        # arenas, including a second independent referee during replay.
        for limit in cfg["process"]["rlimits"]:
            if limit["type"] == "RLIMIT_NPROC":
                limit.update(
                    soft=256 if role == "participant" else 64, hard=256 if role == "participant" else 64
                )
        for field in ("uidMappings", "gidMappings"):
            cfg["linux"][field][0]["hostID"] = UID[role]
        if native:
            for dest, src, mode in (("/model", self.model, "ro"), ("/client", self.client, "rw")):
                cfg["mounts"].append(
                    dict(
                        destination=dest,
                        type="bind",
                        source=str(src),
                        options=["bind", mode, "nosuid", "noexec", "nodev"],
                    )
                )
            cfg["process"].update(
                cwd="/desk",
                env=[
                    "PATH=/",
                    "HOME=/client",
                    "CODEX_HOME=/client",
                    "LANG=C.UTF-8",
                    "TZ=UTC",
                    "TMPDIR=/tmp",
                    "TOKIO_WORKER_THREADS=2",
                    "RAYON_NUM_THREADS=2",
                ],
            )
            for limit in cfg["process"]["rlimits"]:
                n = {"RLIMIT_AS": 16 * 1024**3, "RLIMIT_NPROC": 256, "RLIMIT_NOFILE": 1024}.get(
                    limit["type"]
                )
                if n:
                    limit.update(soft=n, hard=n)
        self.configure_client(cfg, label)
        bundle = self.tmp / label
        bundle.mkdir()
        bundle.chmod(0o711)
        (bundle / "config.json").write_text(compact(cfg))
        public_config = {k: cfg[k] for k in ("process", "linux")}
        public_config["mounts"] = [(v["destination"], v["options"]) for v in cfg["mounts"]]
        (self.dest / (label + ".oci.json")).write_text(compact(public_config))
        ident = "pw-" + uuid4().hex
        prefix = [str(self.runtime), "--cgroup-manager=disabled", "--root", str(self.tmp / "state")]
        err = self.stack.enter_context((self.dest / (label + ".stderr")).open("xb"))
        p = subprocess.Popen(
            [*prefix, "run", "--bundle", str(bundle), ident],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=err,
            env={"PATH": os.defpath, "LANG": "C", "TZ": "UTC"},
            umask=0o022,
        )
        self.meters[label] = Peak(p.pid)

        def stop():
            if p.poll() is None:
                subprocess.run([*prefix, "kill", ident, "KILL"], capture_output=True, timeout=10)
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                subprocess.run([*prefix, "delete", "--force", ident], capture_output=True, timeout=10)
                p.kill()
                p.wait()
            p.stdin.close()
            p.stdout.close()
            self.meters[label].close()

        self.stack.callback(stop)
        return p

    def __enter__(self):
        self.stack = ExitStack()
        try:
            if os.geteuid() != 0:
                raise RuntimeError("This launcher needs distinct host UID mappings for the two roles.")
            self.dest.mkdir(parents=True, mode=0o700, exist_ok=False)
            self.transport = self.stack.enter_context(
                (self.dest / "transport.jsonl").open("x", buffering=1)
            )
            self.tmp = Path(self.stack.enter_context(tempfile.TemporaryDirectory(prefix="pitwall-oci-")))
            self.tmp.chmod(0o711)
            self.private = self.tmp / "private"
            self.link = self.tmp / "link"
            self.model = self.tmp / "model"
            self.client = self.tmp / "client"
            for p, mode, owner in (
                (self.private, 0o700, UID["referee"]),
                (self.link, 0o755, UID["referee"]),
                (self.model, 0o755, 0),
                (self.client, 0o700, UID["participant"]),
            ):
                p.mkdir(mode=mode)
                p.chmod(mode)
                os.chown(p, owner, owner)
            os.link(
                self.vault, self.private / "pitwall_vault.sqlite"
            ) if self.vault.stat().st_dev == self.private.stat().st_dev else shutil.copy2(
                self.vault, self.private / "pitwall_vault.sqlite"
            )
            (self.private / "referee-canary").write_text(uuid4().hex)
            self.stack.callback(self.archive)
            self.host = self.launch(
                "referee",
                ["/usr/bin/python", "-m", "tasks.s14.service", "--seed", str(self.seed)],
                "referee",
            )
            until = time.monotonic() + 25
            while not (self.link / "board.sock").is_socket():
                if self.host.poll() is not None or time.monotonic() > until:
                    raise RuntimeError(
                        "Referee failed to start: " + (self.dest / "referee.stderr").read_text()[-800:]
                    )
                time.sleep(0.03)
            probe = self.launch("participant", ["/seat", "--inspect"], "inspection")
            raw = probe.stdout.readline()
            if probe.wait(timeout=10) or not raw:
                raise RuntimeError("Participant isolation probe failed.")
            self.inspection = json.loads(raw)
            (self.dest / "inspection.json").write_text(compact(self.inspection))
            return self
        except BaseException:
            self.stack.close()
            raise

    def archive(self):
        for p in self.private.glob("*"):
            if p.name not in ("pitwall_vault.sqlite", "referee-canary"):
                shutil.copy2(p, self.dest / p.name)
        if (self.client / "sessions").exists():
            shutil.copytree(self.client / "sessions", self.dest / "native-sessions")
        (self.dest / "meter.json").write_text(
            compact(
                {
                    "cgroup_mounts": mount_modes(),
                    "method": "20 ms process-tree RSS and VmHWM; leaf ru_maxrss in terminal; RLIMIT_AS",
                    "peak_kib": {k: v.peak for k, v in self.meters.items()},
                }
            )
        )

    def __exit__(self, *exc):
        self.stack.close()

    def open_seat(self):
        self.seat = self.launch("participant", ["/seat"], "seat")
        self.rpc(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "pit-crew", "version": "1"},
            },
        )
        return self.rpc("tools/list", {})["tools"]

    def rpc(self, method, params):
        self.seq += 1
        self.seat.stdin.write(
            (compact(dict(jsonrpc="2.0", id=self.seq, method=method, params=params)) + "\n").encode()
        )
        self.seat.stdin.flush()
        return json.loads(self.seat.stdout.readline())["result"]

    def call(self, tool, args, *, actor="control", expected_clock=None):
        fields = dict(name=tool, arguments=args)
        if expected_clock is not None:
            fields["_meta"] = {"pitwall/expectedClock": expected_clock}
        out = self.rpc("tools/call", fields)
        value = json.loads(out["content"][0]["text"])
        self.transport.write(
            compact(dict(actor=actor, rpc_id=self.seq, delivery=digest([tool, args, value]))) + "\n"
        )
        return value

    def grade(self):
        p = self.launch(
            "referee",
            [
                "/usr/bin/python",
                "-m",
                "tasks.s14.scoring",
                "/private/calls.jsonl",
                "/private/pitwall_vault.sqlite",
                "--seed",
                str(self.seed),
            ],
            "grader",
        )
        data = p.stdout.read()
        if p.wait(timeout=60):
            (self.dest / "unclassified.json").write_bytes(data)
            raise RuntimeError(
                "Isolated replay failed: "
                + (data.decode(errors="replace") + (self.dest / "grader.stderr").read_text())[-1000:]
            )
        grade = json.loads(data)
        (self.dest / "grade.json").write_text(compact(grade))
        return grade


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("images", type=Path)
    p.add_argument("--codex", type=Path, required=True)
    a = p.parse_args()
    stage(a.images, a.codex)
    print(compact(verify_images(a.images)))

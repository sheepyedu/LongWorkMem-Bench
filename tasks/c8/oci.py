"""Create private OCI bundles and launch a role without a container daemon."""

import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

ROLE_UID = {"participant": 62181, "host-sim": 62182}
SOCKET_DIR = "/run/sectortwin"


def config(role, image, args, mounts, *, memory_limit=None):
    if role not in ROLE_UID or not args:
        raise ValueError("Expected a role and an executable")
    # Every source here is selected by the trusted launcher. The public socket
    # interface has no operation that accepts host paths or mount specifications.
    allowed = {"/work", "/tmp", SOCKET_DIR} if role == "participant" else {"/private", SOCKET_DIR}
    options = [{"destination": "/dev", "source": "tmpfs", "type": "tmpfs",
                "options": ["nosuid", "noexec", "mode=755", "size=1m"]}]
    for target, (source, writable) in mounts.items():
        if target not in allowed or (target == SOCKET_DIR and role == "participant" and writable):
            raise ValueError(f"Invalid {role} mount: {target}")
        options.append({"destination": target, "source": str(Path(source).resolve(strict=True)),
                        "type": "bind", "options": ["bind", "rw" if writable else "ro",
                                                    "nosuid", "nodev", "noexec"]})
    if "/tmp" not in mounts:
        options.append({"destination": "/tmp", "type": "tmpfs", "source": "tmpfs",
                        "options": ["nosuid", "nodev", "noexec", "size=128m", "mode=1777"]})
    # These are individual character devices. A host /dev or /proc tree is never mounted.
    for name in ("null", "zero", "urandom", "random"):
        options.append({"destination": f"/dev/{name}", "source": f"/dev/{name}",
                        "type": "bind", "options": ["bind", "nosuid", "noexec"]})
    uid = ROLE_UID[role] if os.geteuid() == 0 else os.geteuid()
    gid = ROLE_UID[role] if os.geteuid() == 0 else os.getegid()
    limits = [{"type":"RLIMIT_NOFILE", "hard":256, "soft":256},
              {"type":"RLIMIT_CORE", "hard":0, "soft":0},
              {"type":"RLIMIT_NPROC", "hard":128, "soft":128}]
    if memory_limit is not None:
        limits.append({"type":"RLIMIT_AS", "hard": memory_limit, "soft":memory_limit})
    env = ["PATH=/usr/local/bin:/bin", "HOME=/tmp", "LC_ALL=C", "TZ=UTC",
           "PYTHONUTF8=1", "PYTHONDONTWRITEBYTECODE=1", "PYTHONHASHSEED=0",
           "OPENBLAS_NUM_THREADS=1", "OMP_NUM_THREADS=1", "NUMBA_NUM_THREADS=1",
           "NUMBA_CACHE_DIR=/tmp/numba", "MPLCONFIGDIR=/tmp/matplotlib"]
    return {
        "ociVersion": "1.0.2", "hostname": role,
        "root": {"path":str(Path(image).resolve(strict=True)), "readonly":True},
        "process": {"terminal":False, "args":list(args), "user":{"uid":0,"gid":0},
                    "cwd":"/work" if role == "participant" else "/opt/c8",
                    "env":env, "noNewPrivileges":True, "rlimits":limits,
                    "capabilities":{k:[] for k in ("bounding","permitted","inheritable","effective","ambient")}},
        "mounts":options,
        "linux":{"namespaces":[{"type":x} for x in ("user","network","pid","ipc","mount","uts")],
                 "uidMappings":[{"containerID":0,"hostID":uid,"size":1}],
                 "gidMappings":[{"containerID":0,"hostID":gid,"size":1}]},
    }


class Container:
    """One OCI process, with caller-owned pipes for trusted orchestration."""

    def __init__(self, runtime, state_dir, role, image, args, mounts, *,
                 memory_limit=None, **popen_options):
        base = Path(state_dir).resolve()
        base.mkdir(parents=True, exist_ok=True)
        self.bundle = TemporaryDirectory(prefix="bundle-", dir=base)
        Path(self.bundle.name).chmod(0o711)
        limit = config(role, image, args, mounts, memory_limit=memory_limit)
        (Path(self.bundle.name) / "config.json").write_text(json.dumps(limit))
        self.pidfile = Path(self.bundle.name) / "pid"
        self.name="c8-"+uuid4().hex
        self.runtime=[str(Path(runtime).resolve()),"--cgroup-manager=disabled","--root",str(base)]
        command = [*self.runtime,
                   "run", "--bundle", self.bundle.name, "--pid-file", str(self.pidfile),
                   self.name]
        try:
            self.process = subprocess.Popen(command, **popen_options)
        except BaseException:
            self.bundle.cleanup()
            raise

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        if self.process.poll() is None:
            # The crun supervisor and namespace PID 1 are distinct processes.
            # Address the registered OCI workload before reaping its supervisor.
            subprocess.run([*self.runtime,"kill",self.name,"KILL"],stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL,timeout=10)
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                subprocess.run([*self.runtime,"delete","--force",self.name],check=False,
                               stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
                self.process.kill()
                self.process.wait(timeout=5)
        self.bundle.cleanup()

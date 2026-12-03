"""Execute separate offline evaluator and participant roles."""

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import resource
import shutil
import signal
import subprocess
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

from .common import ROOT, WRITABLE, system_path

ROLES = ("participant", "evaluator")
ULIMITS = {"RLIMIT_AS": 1024 ** 3, "RLIMIT_CPU": 45, "RLIMIT_NOFILE": 128,
           "RLIMIT_FSIZE": 32 * 1024 ** 2}
PROCESS_ENV = ["PATH=/usr/local/bin:/usr/bin:/bin", "HOME=/desk/scratch", "LANG=C.UTF-8",
               "PYTHONDONTWRITEBYTECODE=1", "PYTHONHASHSEED=0"]
CLEAN_ENV = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8"}


def bind(source, destination, write=False, device=False):
    options = ["bind", "nosuid", "rw" if write else "ro"]
    if not device:
        options.append("nodev")
    return {"destination": destination, "source": str(source), "type": "bind", "options": options}


def oci(rootfs, argv, cwd, mounts):
    return {
        "ociVersion": "1.0.2",
        "hostname": "medtrace",
        "root": {"path": str(rootfs), "readonly": True},
        "process": {
            "args": argv, "cwd": cwd, "user": {"uid": 0, "gid": 0},
            "env": PROCESS_ENV, "noNewPrivileges": True,
            "capabilities": {name: [] for name in ("bounding", "effective", "inheritable", "permitted", "ambient")},
            "rlimits": [{"type": limit, "hard": amount, "soft": amount} for limit, amount in ULIMITS.items()],
        },
        "mounts": [
            {"destination": "/tmp", "type": "tmpfs", "source": "tmpfs",
             "options": ["nosuid", "nodev", "mode=1777", "size=24m"]},
            *[bind(Path("/dev") / unit, f"/dev/{unit}", write=True, device=True)
              for unit in ("null", "zero", "urandom")],
            *mounts,
        ],
        "linux": {
            "namespaces": [{"type": kind} for kind in ("mount", "pid", "ipc", "uts", "network", "user")],
            "uidMappings": [{"containerID": 0, "hostID": os.getuid(), "size": 1}],
            "gidMappings": [{"containerID": 0, "hostID": os.getgid(), "size": 1}],
        },
    }


def memory(pid_file):
    try:
        pid = int(pid_file.read_text())
        lines = Path(f"/proc/{pid}/status").read_text().splitlines()
    except (OSError, ValueError):
        return {}
    return {key: int(value.split()[0]) for key, _, value in (line.partition(":") for line in lines)
            if key in {"VmHWM", "VmRSS"}}


@dataclass(frozen=True)
class Result:
    stdout: bytes
    stderr: bytes
    returncode: int
    resources: dict


class Offline:
    def __init__(self, root=ROOT, runtime=None):
        self.root = system_path(root)
        self.runtime = system_path(runtime or self.root / "build" / "runtime")
        self.bundles = self.runtime / "bundles"
        self.bundles.mkdir(parents=True, exist_ok=True)
        docker = shutil.which("docker")
        read_only = os.statvfs("/sys/fs/cgroup").f_flag & os.ST_RDONLY
        self.mode = "crun"
        self.docker = docker
        if not read_only and docker:
            command = subprocess.run([docker, "info", "--format", "{{.ServerVersion}}"],
                                     capture_output=True, timeout=12, check=False)
            if not command.returncode:
                self.mode = "docker"
        self.crun = self.runtime / "crun"
        if self.mode == "crun" and not self.crun.is_file():
            found = shutil.which("crun")
            if found is None:
                raise RuntimeError("The selected crun role requires a local crun executable")
            self.crun = Path(found)

    def call(self, role, args, *, session=None, corpus=None, timeout=45, input_data=b""):
        if role not in ROLES:
            raise ValueError("Incorrect execution role")
        if role == "participant":
            if not session or corpus:
                raise ValueError("Participant role requires a projected desk")
            mounts = [bind(system_path(session.view), "/desk")]
            mounts.extend(bind(system_path(session.writable / name), f"/desk/{name}", write=True)
                          for name in WRITABLE)
            cwd = "/desk"
        else:
            if session:
                raise ValueError("Evaluator role receives a frozen corpus or replay packet")
            mounts = []
            for name in ("medtrace", "participant", "tests", "snapshots", "provenance_manifest.json"):
                mounts.append(bind(system_path(self.root / name), f"/opt/medtrace/{name}"))
            if corpus:
                mounts.append(bind(system_path(corpus), "/frozen"))
            cwd = "/opt/medtrace"
        if self.mode == "docker":
            command = [
                self.docker, "run", "--pull=never", "--rm", "-i", "--network=none", "--read-only",
                "--cap-drop=ALL", "--security-opt=no-new-privileges",
                "--pids-limit=128", "--memory=1g", "--tmpfs=/tmp:rw,nosuid,nodev,size=24m",
                "--ulimit=cpu=45:45", "--ulimit=nofile=128:128", f"--workdir={cwd}",
            ]
            for item in mounts:
                option = f"type=bind,src={item['source']},dst={item['destination']}"
                command.extend(("--mount", option + (",readonly" if "ro" in item["options"] else "")))
            returncode, output, errors, counters = self._exec(command + [f"w15-medtrace-{role}:local", *args],
                                                               None, input_data, timeout)
            return Result(output, errors, returncode, counters)
        rootfs = system_path(self.runtime / "rootfs" / role)
        if not (rootfs / "usr" / "bin" / "bash").is_file():
            raise RuntimeError(f"The local {role} root filesystem has not been prepared")
        with TemporaryDirectory(dir=self.bundles, prefix="oci-") as temporary:
            bundle = Path(temporary)
            pid = bundle / "pid"
            (bundle / "config.json").write_text(json.dumps(oci(rootfs, args, cwd, mounts)))
            command = [str(self.crun), "--rootless=true", "--cgroup-manager=disabled",
                       f"--root={bundle / 'state'}", "run", f"--bundle={bundle}",
                       f"--pid-file={pid}", uuid4().hex]
            returncode, output, errors, counters = self._exec(command, pid, input_data, timeout, bundle)
            return Result(output, errors, returncode, counters)

    def _exec(self, command, pid_file, data, timeout, folder=None):
        directory = folder or self.bundles
        env = dict(CLEAN_ENV, LD_LIBRARY_PATH=str(self.runtime / "lib"))
        with TemporaryDirectory(dir=directory, prefix="streams-") as streams:
            path = Path(streams)
            with (path / "stdout").open("w+b") as output, (path / "stderr").open("w+b") as error, (
                path / "stdin"
            ).open("w+b") as user_input:
                user_input.write(data)
                user_input.seek(0)
                child = subprocess.Popen(command, stdin=user_input, stdout=output, stderr=error,
                                         start_new_session=True, env=env)
                deadline = time.monotonic() + timeout
                peak = {"VmHWM": 0, "VmRSS": 0}
                while True:
                    if pid_file:
                        for key, value in memory(pid_file).items():
                            peak[key] = max(peak[key], value)
                    pid, status, usage = os.wait4(child.pid, os.WNOHANG)
                    if pid:
                        child.returncode = os.waitstatus_to_exitcode(status)
                        break
                    if time.monotonic() >= deadline:
                        os.killpg(child.pid, signal.SIGKILL)
                        _, status, _ = os.wait4(child.pid, 0)
                        child.returncode = os.waitstatus_to_exitcode(status)
                        raise subprocess.TimeoutExpired(command[0], timeout)
                    time.sleep(.005)
                output.seek(0)
                error.seek(0)
                stats = {"mode": self.mode, "init_peak_kib": peak,
                         "ru_maxrss_kib": usage.ru_maxrss or resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss}
                return child.returncode, output.read(), error.read(), stats


def prepare(runtime, base, crun, rg, libraries):
    runtime = system_path(runtime)
    base = system_path(base)
    for executable in (crun, rg):
        system_path(executable)
    runtime.mkdir(parents=True, exist_ok=True)
    for name, source in (("crun", crun), ("rg", rg)):
        dest = runtime / name
        shutil.copy2(source, dest)
        dest.chmod(0o755)
    if libraries:
        dest = runtime / "lib"
        dest.mkdir(exist_ok=True)
        for path in libraries:
            shutil.copy2(system_path(path), dest / path.name)
    for role in ROLES:
        rootfs = runtime / "rootfs" / role
        shutil.copytree(base, rootfs, symlinks=True, dirs_exist_ok=True)
        for directory in ("desk", "opt/medtrace", "tmp", "dev", "frozen"):
            (rootfs / directory).mkdir(parents=True, exist_ok=True)
        shutil.copy2(runtime / "rg", rootfs / "usr" / "local" / "bin" / "rg")
    print(f"Prepared two OCI roots under {runtime}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-rootfs", required=True, type=Path)
    parser.add_argument("--crun", required=True, type=Path)
    parser.add_argument("--rg", required=True, type=Path)
    parser.add_argument("--library", action="append", default=[], type=Path)
    parser.add_argument("--runtime", default=ROOT / "build" / "runtime", type=Path)
    args = parser.parse_args()
    prepare(args.runtime, args.base_rootfs, args.crun, args.rg, args.library)


if __name__ == "__main__":
    main()

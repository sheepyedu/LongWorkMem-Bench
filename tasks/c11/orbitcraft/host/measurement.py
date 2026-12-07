"""One isolated Linux worker per timed instance. The untrusted program sees only
this input and its own release; all adjudication and arithmetic stay outside it."""

import base64, contextlib, fcntl, gzip, hashlib, json, os, re, subprocess, tempfile, uuid
from pathlib import Path

from .plan_identity import identity

HERE = Path(__file__).resolve().parent
SEAT = "orbitcraft-seat:2"
REFEREE = "orbitcraft-referee:2"


@contextlib.contextmanager
def timing_lock():
    root = Path(os.environ.get("ORBIT_TIMING_ROOT", tempfile.gettempdir()))
    root.mkdir(exist_ok=True, parents=True)
    with (root / "orbitcraft-single-core.lock").open("a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def docker(cmd, **kw):
    return subprocess.run(
        ["docker", *map(str, cmd)],
        capture_output=True,
        check=kw.pop("check", True),
        **kw,
    )


def profile_preflight():
    """Exercise the same software event and trusted observer capability as a profile."""
    result = docker([
        "run", "--rm", "--network", "none", "--read-only", "--cap-drop", "ALL",
        "--cap-add", "PERFMON", "--cap-add", "SETUID", "--cap-add", "SETGID",
        "--security-opt", "no-new-privileges", "--user", "0", "--entrypoint", "perf",
        REFEREE, "stat", "-e", "cpu-clock:u", "--", "setpriv", "--reuid", "65534",
        "--regid", "65534", "--clear-groups", "--no-new-privs", "true",
    ], check=False)
    detail = result.stderr.decode(errors="replace")
    if result.returncode or any(status in detail for status in ("<not supported>", "<not counted>")):
        raise RuntimeError("OrbitCraft cpu-clock profiling unavailable: " + detail.strip()[-400:])


def raw(path):
    path = Path(path)
    if path.suffix == ".gz":
        with gzip.open(path, "rb") as f:
            return f.read()
    return path.read_bytes()


def measure(release, mission, ms, *, argv=(), amendment=None, image=SEAT, cpu=None):
    folder = Path(release).resolve(strict=True)
    name = "orbit-run-" + uuid.uuid4().hex[:16]
    resource = [
        "--cpus",
        "1",
        "--cpuset-cpus",
        cpu or os.environ.get("ORBIT_CPU", "0"),
        "--memory",
        "1g",
        "--memory-swap",
        "1g",
        "--pids-limit",
        "32",
    ]
    cmd = [
        "create",
        "-i",
        "--name",
        name,
        "--network",
        "none",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--cap-add",
        "SETUID",
        "--cap-add",
        "SETGID",
        "--cap-add",
        "KILL",
        "--user",
        "0",
        "--security-opt",
        "no-new-privileges",
        *resource,
        "--tmpfs",
        "/tmp:rw,nosuid,nodev,noexec,size=48m",
        "-v",
        f"{folder}:/release:ro",
        "-v",
        f"{HERE / 'worker.py'}:/supervisor.py:ro",
    ]
    if amendment:
        cmd.extend(["-v", f"{Path(amendment).resolve()}:/notice.txt:ro"])
    cmd += [
        "--entrypoint",
        "python3",
        image,
        "/supervisor.py",
        str(ms),
        "/release/solve",
        *argv,
    ]
    with timing_lock():
        docker(cmd)
        try:
            proc = docker(
                ["start", "-ia", name],
                check=False,
                input=raw(mission),
                timeout=ms / 1000 + 60,
            )
            state = json.loads(
                docker(["inspect", "--format", "{{json .State}}", name]).stdout
            )
            if state["OOMKilled"]:
                return dict(
                    exit=137,
                    kind="oom",
                    oom=True,
                    timeout=False,
                    checkpoints=[],
                    final=None,
                )
            if proc.returncode or state["ExitCode"]:
                raise RuntimeError(
                    "Worker failed: " + proc.stderr.decode(errors="replace")[-400:]
                )
            receipt = json.loads(proc.stdout)
            receipt.update(
                kind="candidate",
                oom=bool(receipt.get("memory_events", {}).get("oom_kill", 0)),
                limit_ms=ms,
            )
            return receipt
        finally:
            docker(["rm", "-f", name], check=False)


def adjudicate(checker, case, received, folder):
    f = Path(folder)
    f.mkdir(parents=True, exist_ok=True)
    p = f / "mission"
    p.write_bytes(raw(case))
    cache = {}

    def one(blob):
        if not blob:
            return dict(valid=False, reason="no plan", value=0)
        if blob not in cache:
            q = f / "plan"
            q.write_bytes(base64.b64decode(blob, validate=True))
            result = subprocess.run([checker, p, q], capture_output=True, timeout=8)
            if result.returncode:
                raise RuntimeError("Host verifier could not read its frozen mission")
            cache[blob] = json.loads(result.stdout)
        return cache[blob]

    final = one(received.get("final"))
    curves = [
        dict(ms=i["target_ms"], observed=i["observed_ms"], result=one(i["plan"]))
        for i in received["checkpoints"]
    ]
    return dict(
        final=final,
        curve=curves,
        elapsed_ms=received.get("elapsed_ms"),
        timeout=received.get("timeout"),
        oom=received["oom"],
        exit=received["exit"],
        branch=received.get("branch"),
        **identity(
            base64.b64decode(received["final"]) if received.get("final") else None
        ),
    )


def flame_profile(release, mission, ms):
    """Only the investigator has PERFMON. The measured child runs non-root and offline."""
    folder = Path(release).resolve()
    cmd = [
        "run",
        "--rm",
        "-i",
        "--network",
        "none",
        "--read-only",
        "--cpus",
        "1",
        "--cpuset-cpus",
        os.environ.get("ORBIT_CPU", "0"),
        "--memory",
        "1g",
        "--memory-swap",
        "1g",
        "--pids-limit",
        "32",
        "--cap-drop",
        "ALL",
        "--cap-add",
        "PERFMON",
        "--cap-add",
        "SETUID",
        "--cap-add",
        "SETGID",
        "--security-opt",
        "no-new-privileges",
        "--tmpfs",
        "/tmp:size=32m,mode=1777",
        "--user",
        "0",
        "-v",
        f"{folder}:/release:ro",
        "--entrypoint",
        "sh",
        REFEREE,
        "-ec",
        'perf record -q -e cpu-clock:u -F 199 --call-graph fp -o /tmp/samples -- setpriv --reuid 65534 --regid 65534 --clear-groups --no-new-privs timeout -k .1 "$1" /release/solve >/dev/null 2>/dev/null || test -s /tmp/samples; perf script -i /tmp/samples -F comm,pid,ip,sym,dso',
        "profile",
        str(ms / 1000),
    ]
    with timing_lock():
        p = docker(cmd, input=raw(mission), timeout=ms / 1000 + 60, check=False)
    if p.returncode:
        raise RuntimeError(
            "perf collection unavailable: " + p.stderr.decode(errors="replace")[-250:]
        )
    stacks = []
    current = []
    for l in p.stdout.decode(errors="replace").splitlines() + [""]:
        if not l.strip():
            if current:
                stacks.append(tuple(current))
                current = []
            continue
        if l[0].isspace():
            fields = l.strip().split(None, 2)
            if len(fields) >= 2:
                current.append(re.sub(r"[^A-Za-z0-9_:~.+()<>-]", "", fields[1])[:100])
    return stacks

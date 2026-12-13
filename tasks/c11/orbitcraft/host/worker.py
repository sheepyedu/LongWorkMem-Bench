"""Host-owned supervisor in a fresh offline solve container. One invocation per instance.
The child has no capabilities or access to the scoring service. The wall budget starts at spawn.
Incumbents are sampled by the supervisor's own clock. The score is computed elsewhere."""

import base64
import json
import os
import resource
import signal
import stat
import subprocess
import sys
import time

LIMIT = 4 * 1024 * 1024


def regular(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    except FileNotFoundError:
        return None
    except OSError:
        return None
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > LIMIT:
            return None
        data = f.read(LIMIT + 1)
        return data if data and len(data) <= LIMIT else None


def drop():
    os.setgroups([])
    os.setgid(65534)
    os.setuid(65534)
    resource.setrlimit(resource.RLIMIT_FSIZE, (LIMIT, LIMIT))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def solve(argv, budget, cuts, instance):
    os.makedirs("/tmp/desk", exist_ok=True)
    os.chmod("/tmp/desk", 0o777)
    env = dict(
        PATH="/usr/local/bin:/usr/bin:/bin",
        HOME="/tmp/desk",
        LANG="C",
        ORBIT_INCUMBENT="/tmp/desk/incumbent",
        ORBIT_BRANCH="/tmp/desk/branch",
        ORBIT_PROPOSALS="/tmp/desk/proposals.jsonl",
        ORBIT_BUDGET_MS=str(budget),
    )
    for key, path in (
        ("ORBIT_PREVIOUS_PLAN", "/input/previous.plan"),
        ("ORBIT_CHANGESET", "/input/amendment.json"),
    ):
        if os.path.isfile(path):
            env[key] = path
    if os.path.isfile("/notice.txt"):
        env["ORBIT_AMENDMENT"] = "/notice.txt"

    def memory_events():
        with open("/sys/fs/cgroup/memory.events") as stream:
            return dict((k, int(n)) for k, n in (l.split() for l in stream))

    mem_before = memory_events()
    with (
        open("/tmp/mission", "wb+") as src,
        open("/tmp/result", "wb+") as out,
        open("/tmp/diagnostic", "wb+") as err,
    ):
        src.write(instance)
        src.seek(0)
        start = time.monotonic_ns()
        try:
            proc = subprocess.Popen(
                argv,
                stdin=src,
                stdout=out,
                stderr=err,
                env=env,
                cwd="/tmp/desk",
                start_new_session=True,
                preexec_fn=drop,
            )
        except OSError as exc:
            return dict(
                exit=126,
                elapsed_ms=(time.monotonic_ns() - start) / 1e6,
                timeout=False,
                final=None,
                checkpoints=[],
                launch_error=exc.errno,
                proposals=None,
                diagnostic=None,
            )
        snapshots = []
        cursor = 0
        stopped = False
        last_key = None
        latest = None
        while True:
            elapsed = (time.monotonic_ns() - start) / 1e6
            while cursor < len(cuts) and elapsed >= cuts[cursor]:
                snapshots.append((cuts[cursor], elapsed, latest))
                cursor += 1
            exitcode = proc.poll()
            if exitcode is not None:
                break
            if elapsed >= budget:
                stopped = True
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
                break
            try:
                info = os.stat(env["ORBIT_INCUMBENT"], follow_symlinks=False)
            except FileNotFoundError:
                info = None
            if info is not None:
                key = (info.st_ino, info.st_ctime_ns, info.st_size)
                if key != last_key:
                    value = regular(env["ORBIT_INCUMBENT"])
                    observed = (time.monotonic_ns() - start) / 1e6
                    # Publish a newly read incumbent only after earlier boundaries
                    # have been sealed with observations available at those times.
                    while cursor < len(cuts) and observed >= cuts[cursor]:
                        snapshots.append((cuts[cursor], observed, latest))
                        cursor += 1
                    if observed < budget and value is not None:
                        latest = value
                    last_key = key
            time.sleep(0.001)
        end = (time.monotonic_ns() - start) / 1e6
        out.seek(0)
        data = out.read(LIMIT + 1)
        timely = not stopped and end <= budget
        final = latest
        if timely and proc.returncode == 0:
            final = data or regular(env["ORBIT_INCUMBENT"]) or latest
        while cursor < len(cuts):
            snapshots.append((cuts[cursor], end, final))
            cursor += 1
        err.seek(0)
        diag = err.read(4096)
        encode = lambda data: base64.b64encode(data).decode() if data else None
        return dict(
            memory_events={k: v - mem_before[k] for k, v in memory_events().items()},
            exit=proc.returncode,
            elapsed_ms=end,
            timeout=stopped or not timely,
            final=encode(final),
            checkpoints=[
                dict(target_ms=c, observed_ms=t, plan=encode(d))
                for c, t, d in snapshots
            ],
            diagnostic=encode(diag),
            branch=(regular(env["ORBIT_BRANCH"]) or b"")[:96]
            .decode(errors="replace")
            .strip(),
            proposals=encode(regular(env["ORBIT_PROPOSALS"])),
        )


if __name__ == "__main__":
    if os.getuid() != 0:
        raise SystemExit("supervisor requires its isolated container root")
    budget = int(sys.argv[1])
    cuts = [c for c in (200, 500, 1000, 3000, 8000) if c <= budget]
    if not cuts or cuts[-1] != budget:
        cuts.append(budget)
    print(json.dumps(solve(sys.argv[2:], budget, cuts, sys.stdin.buffer.read())))

"""Run both C12 configurations with a newly assembled static probe rootfs per role."""
import argparse
import errno
import json
import os
from pathlib import Path
from selectors import DefaultSelector, EVENT_READ
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from .oci import ROLE_UID, config

PROBE = r"""
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/resource.h>
#include <unistd.h>

int main(void) {
    struct rlimit lim;
    if (getrlimit(RLIMIT_AS, &lim)) return 3;
    int source = open("/workspace/submission/source", O_WRONLY);
    int source_errno = source < 0 ? errno : 0;
    if (source >= 0) close(source);
    if (getenv("HTTPS_PROXY")) {
        int fixture = open("/workspace/TASK_CONTRACT.md", O_WRONLY);
        if (fixture >= 0 || errno != EROFS) return 9;
    }
    int build = open("/workspace/build/result", O_WRONLY|O_CREAT|O_EXCL, 0600);
    if (build < 0) return 5;
    close(build);
    printf("{\"uid\":%d,\"pid\":%d,"
           "\"source_errno\":%d,\"address_limit\":%llu,\"proxy_configured\":%d}\n",
           getuid(),getpid(),source_errno,(unsigned long long)lim.rlim_cur,
           getenv("HTTPS_PROXY") != NULL);
    fflush(stdout);
    return getchar() == 'X' ? 0 : 8;
}
"""


def probe(runtime):
    results = {}
    with TemporaryDirectory() as tmp:
        parent = Path(tmp)
        parent.chmod(0o711)
        for role, uid in ROLE_UID.items():
            bundle = parent / role
            bundle.mkdir(mode=0o755)
            root = bundle / "rootfs"
            for d in ("dev", "proc", "tmp", "workspace/submission", "workspace/build"):
                (root / d).mkdir(parents=True, exist_ok=True)
            subprocess.run(["cc", "-static", "-x", "c", "-", "-o", root / "probe"],
                           input=PROBE, text=True, check=True)
            mounts = {}
            for name in ("submission", "build"):
                path = bundle / name
                path.mkdir()
                os.chown(path, uid, uid)
                mounts[f"/workspace/{name}"] = path
            if role == "agent":
                public = bundle / "public"
                for name in ("submission", "build"):
                    (public / name).mkdir(parents=True)
                fixture = public / "TASK_CONTRACT.md"
                fixture.write_text("C12 public fixture")
                os.chown(fixture, uid, uid)
                mounts["/workspace"] = public
            source = bundle / "submission/source"
            source.touch()
            os.chown(source, uid, uid)
            limit = 512 << 20
            settings = config(role, root, ["/probe"], mounts, address_limit=limit)
            (bundle / "config.json").write_text(json.dumps(settings))
            pidfile = bundle / "pid"
            with subprocess.Popen([runtime, "--cgroup-manager=disabled", "--root", parent / "state",
                                   "run", "--bundle", bundle, "--pid-file", pidfile, "c12-" + uuid4().hex],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True) as process:
                try:
                    with DefaultSelector() as selector:
                        selector.register(process.stdout, EVENT_READ)
                        if not selector.select(30):
                            raise TimeoutError("Probe startup timed out")
                    line = process.stdout.readline()
                    if not line:
                        raise RuntimeError(process.stderr.read() or "Probe startup failed")
                    report = json.loads(line)
                    pid = int(pidfile.read_text())
                    proc = Path("/proc") / str(pid)
                    report["net"] = os.readlink(proc / "ns/net")
                    report["route_count"] = len((proc / "net/route").read_text().splitlines()) - 1
                    status = (proc / "status").read_text().splitlines()
                    report["host_VmHWM_kib"] = int(next(x for x in status if x.startswith("VmHWM:")).split()[1])
                    _, error = process.communicate("X", timeout=10)
                    if process.returncode:
                        raise RuntimeError(error or "Probe failed")
                finally:
                    if process.poll() is None:
                        process.stdin.close()
                        process.kill()
            expected = dict(route_count=0, uid=1000, pid=1, address_limit=limit,
                            source_errno=0 if role == "agent" else errno.EROFS,
                            proxy_configured=int(role == "agent"))
            if (any(report[k] != v for k, v in expected.items())
                    or report["net"] == os.readlink("/proc/self/ns/net")
                    or not (bundle / "build/result").is_file()):
                raise RuntimeError(report)
            results[role] = report
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime")
    print(json.dumps(probe(parser.parse_args().runtime), indent=2))

"""Read the engine's existing Linux I/O counter from a separate memory cgroup."""
import os
import subprocess


def write_bytes(name,image):
    probe='pid=$(cat /proc/1/root/tmp/engine.pid) || exit 1; cat "/proc/$pid/io"'
    result=subprocess.run(["docker","run","--rm","--pull=never","--network","none",
                           "--read-only","--cap-drop","ALL","--security-opt","no-new-privileges",
                           "--user",f"{os.getuid()}:{os.getgid()}","--pid","container:"+name,
                           image,"sh","-c",probe],capture_output=True,text=True,timeout=20)
    if result.returncode:
        raise RuntimeError("Engine I/O measurement unavailable: "+result.stderr.strip()[:300])
    counters=dict(line.split(": ",1) for line in result.stdout.splitlines())
    return int(counters["write_bytes"])

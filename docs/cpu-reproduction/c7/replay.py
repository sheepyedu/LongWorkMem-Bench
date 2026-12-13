"""Collect frozen RankLab R1 small9 timings on a local, native Docker host."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import time

from verify import IMAGE, SAMPLE, digest, require

HERE = Path(__file__).resolve().parent


def docker(*args):
    return sp.check_output(["docker", *args], text=True).strip()


def check(directory, manifest):
    sp.run(["sha256sum", "--quiet", "-c", HERE / manifest], cwd=directory, check=True)


def unpack(packages, out):
    require(digest(HERE / "sample.py") == SAMPLE, "probe script changed")
    check(packages, "packages.sha256")
    if sp.run(["docker", "image", "inspect", IMAGE], stdout=sp.DEVNULL,
              stderr=sp.DEVNULL).returncode:
        docker("load", "-i", packages / "c7-runtime.tar.gz")
    if docker("image", "inspect", "-f", "{{.Os}}/{{.Architecture}} {{.Id}}", IMAGE) != "linux/amd64 " + IMAGE:
        raise ValueError("Wrong runtime")
    if docker("info", "-f", "{{.Architecture}}") not in ("x86_64", "amd64"):
        raise ValueError("Run on a native Linux x86-64 Docker host")
    out.mkdir(parents=True)
    sp.run(["tar", "-xzf", packages / "c7-fixture.tar.gz"], cwd=out, check=True)
    check(out, "fixture.sha256")
    kit = out / "kit"
    # Docker bind mounts must be readable by the worker even with umask 077.
    for p in [kit, *kit.rglob("*")]:
        p.chmod(p.stat().st_mode | (0o555 if p.is_dir() or p.stat().st_mode & 0o100 else 0o444))
    for p in [HERE / "sample.py", kit / "ranklab/judge/evaluate.py",
              kit / "ranklab/judge/scorecard.json"]:
        shutil.copyfile(p, kit / "diag" / p.name).chmod(0o444)
    return kit


def profile(kit, worker, judge):
    sys.path.insert(0, str(kit / "ranklab"))
    from native_cpu import files
    info = json.loads(docker("run", "--rm", "--network", "none", "--entrypoint",
                             "python", IMAGE, "-c", """
import json, os, platform
cpu = next(s.split(':',1)[1].strip() for s in open('/proc/cpuinfo') if s.startswith('model name'))
print(json.dumps([platform.machine(), cpu, sorted(os.sched_getaffinity(0))]))
"""))
    arch, cpu, cores = info
    if arch != "x86_64" or worker == judge or not {worker, judge}.issubset(cores):
        raise ValueError(f"Select two distinct native CPUs in {cores}")
    controls = kit / "controls"
    data = dict(architecture=arch, cpu=cpu, cores=[worker, judge],
                images={"runtime": IMAGE}, dockerHost=docker("info", "-f", "{{.Name}}"),
                hashes={k: files(controls / k) for k in ("anchor", "calibration")})
    (controls / "profile.json").write_text(json.dumps(data))
    return dict(cpu=cpu, arch=arch, cores=[worker, judge], image=IMAGE,
                server=docker("info", "-f", "{{.ServerVersion}}"),
                kernel=docker("info", "-f", "{{.KernelVersion}}"),
                sample_sha256=digest(kit / "diag/sample.py"),
                fixture_manifest=digest(HERE / "fixture.sha256"),
                packages_manifest=digest(HERE / "packages.sha256"))


def official(kit, case, rep):
    controls = kit / "controls"
    build = kit / "stock" if case == "baseline" else controls / "anchor"
    grade = kit.parent / f"grade-{case}-{rep}"
    sp.run([sys.executable, kit / "ranklab/run_workers.py", build, grade, "--bundle",
            "--stages", "1", "--replay", "31", "--unit", "small9", "--native-profile",
            controls, "--calibration", controls / "calibration", "--anchor", controls / "anchor"],
           check=True, env={**os.environ, "RANK_IMAGE": IMAGE,
                            "RANK_DOCKER_SCRATCH": str(kit.parent / "scratch"),
                            "PYTHONDONTWRITEBYTECODE": "1"})
    row = json.loads((grade / "r1-small9.json").read_text())
    return {k: row[k] for k in ("version", "stream", "cases")}


def collect(kit, cpu):
    flags = ["docker", "run", "--rm", "--network", "none", "--read-only",
             "--cpuset-cpus", str(cpu), "--cpus", "1", "--memory", "1500m",
             "--pids-limit", "32", "--user", "65534:65534", "--cap-drop", "ALL",
             "--security-opt", "no-new-privileges", "-e", "OPENBLAS_NUM_THREADS=1",
             "-e", "OMP_NUM_THREADS=1", "-e", "PYTHONHASHSEED=1", "-e",
             "PYTHONDONTWRITEBYTECODE=1", "-e", "OPENBLAS_CORETYPE=Nehalem", "-e",
             "NPY_DISABLE_CPU_FEATURES=AVX,AVX2,FMA3,AVX512F,AVX512_SKX",
             "-v", f"{kit}/diag:/diag:ro", "--entrypoint", "/bin/sh", IMAGE,
             "-c", 'exec "$@"', "fixture"]
    qemu = ["/diag/lib/ld-linux-x86-64.so.2", "--library-path", "/diag/lib",
            "/diag/qemu-x86_64", "-plugin", "/diag/guestcount.so", "-cpu", "Nehalem"]
    raw = kit.parent / "raw"
    raw.mkdir()
    (kit.parent / "scratch").mkdir()
    records = {}
    for rep in (1, 2, 3):
        for mode in ("native", "count", "official"):
            for case in ("baseline", "anchor"):
                key = f"{case}-{mode}-{rep}"
                print(key, flush=True)
                if mode == "official":
                    records[key] = official(kit, case, rep)
                    continue
                cmd = flags + (qemu if mode == "count" else [])
                hist = raw / (key + ".hist")
                with hist.open("wb") as f:
                    start = time.monotonic_ns()
                    proc = sp.run([*cmd, "/usr/local/bin/python", "/diag/sample.py", case],
                                  stdout=f, stderr=sp.PIPE, text=True)
                    elapsed = time.monotonic_ns() - start
                if proc.returncode:
                    raise RuntimeError(proc.stderr)
                result = json.loads(proc.stderr.strip().splitlines()[-1])
                result["container_ns"] = elapsed
                if mode == "count":
                    result["hist_sha256"] = digest(hist)
                records[key] = result
    return records


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("packages", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--worker", type=int, default=0)
    ap.add_argument("--judge", type=int, default=1)
    args = ap.parse_args()
    sys.dont_write_bytecode = True
    kit = unpack(args.packages.resolve(), args.out.resolve())
    host = profile(kit, args.worker, args.judge)
    records = collect(kit, args.worker)
    receipt = dict(format="c7-small9/1", host=host, runs=records)
    (kit.parent / "receipts.json").write_text(json.dumps(receipt, indent=2) + "\n")
    sp.run([sys.executable, HERE / "verify.py", kit.parent, "--raw"], check=True)


if __name__ == "__main__":
    main()

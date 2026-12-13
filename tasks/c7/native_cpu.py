"""Prepare and authenticate same-platform RankLab controls outside the participant."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

LAB = Path(__file__).resolve().parent
TARGETS = {"amd64": "x86_64", "arm64": "aarch64"}


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def files(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def image_id(tag):
    return docker("image", "inspect", "-f", "{{.Id}}", tag)


def prepare(directory):
    directory.mkdir(parents=True, exist_ok=False)
    images = {role: image_id(os.getenv(var, default)) for role, var, default in (
        ("builder", "RANK_BUILDER", "ranklab:builder"),
        ("runtime", "RANK_IMAGE", "ranklab:runtime"),
        ("participant", "RANK_PARTICIPANT_IMAGE", "ranklab-participant:2"))}
    arch = docker("info", "-f", "{{.Architecture}}")
    arch = TARGETS.get(arch, arch)
    for image in images.values():
        platform = docker("image", "inspect", "-f", "{{.Architecture}}", image)
        if TARGETS.get(platform, platform) != arch:
            raise ValueError(f"Native Docker CPU {arch} differs from image {platform}")
    cpu_probe = ("import os, platform, json; from pathlib import Path; "
                 "print(json.dumps([platform.machine(),sorted(os.sched_getaffinity(0)),"
                 "next((s.split(':',1)[1].strip() for s in Path('/proc/cpuinfo').read_text().splitlines() "
                 "if s.startswith(('model name','Hardware'))),platform.machine())]))")
    machine, cores, cpu = json.loads(docker("run", "--rm", "--network", "none",
        "--entrypoint", "python", images["runtime"], "-c", cpu_probe))
    if arch not in TARGETS.values() or machine != arch or len(cores) < 2:
        raise ValueError("Native paired timing requires two available logical CPUs")
    chosen = os.getenv("RANK_TIMING_CORES")
    pair = [int(value) for value in chosen.split(",")] if chosen else cores[:2]
    if len(pair)!=2 or len(set(pair))!=2 or not set(pair).issubset(cores):
        raise ValueError("RANK_TIMING_CORES must select two distinct allowed CPUs")
    hashes = {}
    for name, extra in (("calibration", []), ("anchor", ["--optimized90"])):
        target = directory / name
        subprocess.run([sys.executable, str(LAB/"build_references.py"), str(target), *extra],
                       check=True, env={**os.environ, "RANK_BUILDER": images["builder"]})
        # Each stage is mounted read-only by itself for the unprivileged worker.
        for stage in target.iterdir():
            if stage.is_dir():
                stage.chmod(0o755)
                for artifact in stage.iterdir():
                    if artifact.is_file():
                        artifact.chmod(0o644)
        hashes[name] = files(target)
    profile = dict(architecture=arch, cpu=cpu, cores=pair, images=images, hashes=hashes,
                   dockerScratch=os.getenv("RANK_DOCKER_SCRATCH"), dockerHost=docker("info", "-f", "{{.Name}}"))
    (directory/"profile.json").write_text(json.dumps(profile, indent=2))


def ready(directory):
    """Require the full anchor result for this exact CPU and image profile."""
    if not directory:
        return False
    root = Path(directory)
    try:
        summary = json.loads((root / "validated.json").read_bytes())
        profile_hash = hashlib.sha256((root / "profile.json").read_bytes()).hexdigest()
        stages = summary["stages"]
        return (summary["profile_sha256"] == profile_hash
                and summary["units"] == 35 and summary["replay"] == 31
                and [s["stage"] for s in stages] == [1, 2, 3, 4, 5]
                and sum(s["capability_pass"] for s in stages) == 20
                and sum(s["performance_correct"] for s in stages) == 15)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def verified(directory):
    profile = json.loads((directory/"profile.json").read_bytes())
    for name in ("anchor", "calibration"):
        if files(directory/name) != profile["hashes"][name]:
            raise ValueError(f"Changed native {name}")
    if image_id(os.getenv("RANK_IMAGE","ranklab:runtime")) != profile["images"]["runtime"]:
        raise ValueError("Native calibration runtime image mismatch")
    if docker("info", "-f", "{{.Name}}") != profile["dockerHost"]:
        raise ValueError("Native timing host differs from calibration host")
    return profile


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    prepare(parser.parse_args().directory.resolve())

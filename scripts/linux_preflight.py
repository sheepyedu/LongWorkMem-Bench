"""Check formal Linux x86-64 prerequisites without starting a model session."""

import argparse
import json
import math
import os
from pathlib import Path
import subprocess

from tasks.native_platform import elf_platform, formal_engine, images

ROOT = Path(__file__).resolve().parents[1]


def check_pins(pins, roles, docker=("docker",)):
    if set(pins) != set(roles):
        raise ValueError("Release must bind exactly these image roles: " + ", ".join(roles))
    if images(pins, docker, platform="linux/amd64") != pins:
        raise ValueError("Expected the exact certified image IDs")
    return pins


def check_c10(path, observer):
    from tasks.c10.train.pilot import verify

    config = json.loads(path.read_bytes())
    driver = Path(config["driver"])
    if str(driver.resolve()) not in config["frozen_files"]:
        raise ValueError("C10 load generator is missing from the freeze")
    if elf_platform(driver) != "linux/amd64":
        raise ValueError("C10 requires an x86-64 load generator")
    workshop = config["images"]["c10"]
    pins = config["image_ids"]
    verify(config)
    check_pins(pins, (workshop, "postgres:15-alpine"))
    check_pins({workshop: pins[workshop]}, (workshop,), observer)
    return pins


def check_c11(root):
    from tasks.c11.orbitcraft.host.admission import verify_admission
    from tasks.c11.orbitcraft.host.measurement import REFEREE, SEAT

    checker = root / "verify"
    if elf_platform(checker) != "linux/amd64":
        raise ValueError("C11 requires an x86-64 checker")
    result = verify_admission(root / "acceptance/admission.json", root / "deck-locked",
                              root / "vault", checker)
    pins = check_pins(result["frozen"]["images"], (SEAT, REFEREE))
    probe = subprocess.run([
        "docker", "run", "--rm", "--pull=never", "--network", "none", "--read-only",
        "--cap-drop", "ALL", "--cap-add", "PERFMON", "--cap-add", "SETUID",
        "--cap-add", "SETGID", "--security-opt", "no-new-privileges", "--user", "0",
        "--entrypoint", "perf", pins[REFEREE], "stat", "-x", ";", "-e", "cpu-clock:u",
        "--", "setpriv", "--reuid", "65534", "--regid", "65534", "--clear-groups",
        "--no-new-privs", "true",
    ], capture_output=True, text=True, timeout=60)
    require_profile(probe)
    return pins


def require_profile(probe):
    for line in probe.stderr.splitlines():
        fields = line.split(";")
        if probe.returncode == 0 and len(fields) >= 3 and fields[2] == "cpu-clock:u":
            try:
                value = float(fields[0].replace(",", "."))
                if math.isfinite(value) and value > 0:
                    return
            except ValueError:
                pass
    raise ValueError("C11 perf did not measure cpu-clock:u on the referee")


def check(task=None, release=None):
    docker = ["docker"]
    if task == "C9" and os.getenv("ARCHCOURT_DOCKER_CONTEXT"):
        docker.extend(["--context", os.environ["ARCHCOURT_DOCKER_CONTEXT"]])
    worker = formal_engine(docker)
    report = {"scope": "platform-preflight", "worker": worker, "task": task}
    if task is None:
        return report
    if task == "W1":
        from tasks.w1.office import IMAGE
        pins = images({"office": IMAGE}, platform=worker["platform"])
    elif task == "C9":
        if worker["cgroup"] != "2":
            raise ValueError("C9 requires a cgroup v2 timing host")
        from tasks.c9.host.qualification import verify_certificate
        from tasks.c9.host.runtime_images import lock

        path = release / "serial-windowed-plan/acceptance.json"
        desk = json.loads(path.read_bytes())["desk_image"]
        pins = check_pins(lock(desk), ("python", "partner", "observer", "desk"), docker)
        if pins["desk"] != desk:
            raise ValueError("The C9 desk must be pinned by image ID")
        verify_certificate(path, release / "desk/materials")
    elif task == "C10":
        from tasks.flagship.measurement import observer_docker

        observer = observer_docker()
        report["observer"] = formal_engine(observer)
        if report["observer"]["cgroup"] != "2":
            raise ValueError("The frozen C10 observer reads cgroup v2 memory.peak")
        pins = check_c10(release, observer)
    elif task == "C11":
        pins = check_c11(release)
    elif task == "S12":
        from tasks.s12.native_run import gates

        _, certificate = gates(ROOT / "docs/results/s12/v5")
        pins = check_pins(certificate["images"], ("public", "native", "relay"))
    elif task == "S13":
        from tasks.s13.native_run import verify_release

        certificate, _ = verify_release(release)
        pins = check_pins(certificate["images"], ("desk", "native", "relay"))
    else:
        raise ValueError("Unsupported task")
    return {**report, "images": pins}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", nargs="?", type=str.upper, choices=("W1", "C9", "C10", "C11", "S12", "S13"))
    parser.add_argument("release", nargs="?", type=Path, help="C9 edition, C10 freeze.json, C11 author root or S13 data")
    args = parser.parse_args()
    if (args.task in {"C9", "C10", "C11", "S13"}) != (args.release is not None):
        parser.error("Provide a release path only for C9, C10, C11 and S13 (required there)")
    try:
        result = check(args.task, args.release)
    except (ImportError, OSError, ValueError, RuntimeError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"Linux preflight blocked: {exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

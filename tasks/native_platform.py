"""Operator-side checks for native Linux AMD64 and ARM64 Docker workers."""

import json
import os
import platform as host
import re
import subprocess

_ARCHITECTURES = {
    "amd64": "amd64",
    "x86_64": "amd64",
    "arm64": "arm64",
    "aarch64": "arm64",
}


def architecture(value):
    try:
        return _ARCHITECTURES[value.strip().lower()]
    except (AttributeError, KeyError) as exc:
        raise ValueError(f"Unsupported native architecture: {value!r}") from exc


def _inspect(command, fields, docker):
    template = "[" + ",".join("{{json ." + name + "}}" for name in fields) + "]"
    return json.loads(
        subprocess.check_output([*docker, *command, "--format", template], text=True, timeout=30)
    )


def engine(docker=("docker",)):
    system, machine, cgroup, daemon = _inspect(
        ["info"], ("OSType", "Architecture", "CgroupVersion", "ID"), docker
    )
    if not isinstance(daemon, str) or not daemon.strip():
        raise ValueError("Missing Docker daemon identity")
    if system != "linux":
        raise ValueError(f"Expected a Linux Docker daemon, got {system!r}")
    return {"platform": "linux/" + architecture(machine), "cgroup": str(cgroup), "daemon": daemon}


def require_formal_host():
    if host.system() != "Linux" or architecture(host.machine()) != "amd64":
        raise ValueError("Formal acceptance requires a Linux x86-64 host")
    override = os.getenv("DOCKER_DEFAULT_PLATFORM")
    if override and override != "linux/amd64":
        raise ValueError("Unset DOCKER_DEFAULT_PLATFORM or use linux/amd64")


def formal_engine(docker=("docker",)):
    require_formal_host()
    worker = engine(docker)
    if worker["platform"] != "linux/amd64":
        raise ValueError("Formal acceptance requires a Linux x86-64 Docker daemon")
    return worker


def images(references, docker=("docker",), *, platform=None):
    """Return exact image IDs after checking every role against its execution engine."""
    target = platform or engine(docker)["platform"]
    locked = {}
    for role, reference in references.items():
        system, machine, identifier = _inspect(
            ["image", "inspect", reference], ("Os", "Architecture", "Id"), docker
        )
        if system != "linux" or "linux/" + architecture(machine) != target:
            raise ValueError(f"{role} image {reference} is not native on {target}")
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", identifier):
            raise ValueError(f"{role} has no content-addressed Docker image ID")
        locked[role] = identifier
    return locked


def elf_platform(path):
    """Identify a 64-bit little-endian Linux-target executable by its ELF header."""
    with path.open("rb") as stream:
        header = stream.read(20)
    if len(header) != 20 or header[:6] != b"\x7fELF\x02\x01":
        raise ValueError(f"{path.name} is not a 64-bit little-endian ELF")
    machine = int.from_bytes(header[18:20], "little")
    try:
        return {62: "linux/amd64", 183: "linux/arm64"}[machine]
    except KeyError as exc:
        raise ValueError(f"{path.name} has unsupported ELF machine {machine}") from exc

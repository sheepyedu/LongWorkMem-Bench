"""Resolve physical program identities once per host process, before a trial begins."""
from functools import lru_cache
import json
import os
import re
import subprocess

DEFAULTS={
    "desk":"archcourt-desk:dev","partner":"archcourt-partner:dev",
    "observer":"archcourt-observation:dev","python":"python:3.12-slim",
}


@lru_cache(maxsize=None)
def identify(reference,context):
    cmd=["docker"]+(["--context",context] if context else [])
    return subprocess.check_output(cmd+["image","inspect","--format","{{.Id}}",reference],text=True).strip()


def image(role):
    ref=os.environ.get("ARCHCOURT_"+role.upper()+"_IMAGE",DEFAULTS[role])
    return identify(ref,os.environ.get("ARCHCOURT_DOCKER_CONTEXT"))


def docker_command():
    context = os.environ.get("ARCHCOURT_DOCKER_CONTEXT")
    return ["docker", "--context", context] if context else ["docker"]


def native_runtime():
    # C9's published operator modules also run directly from tasks/c9.
    template = '[{{json .OSType}},{{json .Architecture}},{{json .CgroupVersion}}]'
    system, machine, cgroup = json.loads(subprocess.check_output(
        [*docker_command(), "info", "--format", template], text=True
    ))
    machine = {"x86_64": "amd64", "aarch64": "arm64"}.get(machine, machine)
    if system != "linux" or machine not in ("amd64", "arm64"):
        raise ValueError(f"Unsupported C9 Docker host: {system}/{machine}")
    return {"platform": f"linux/{machine}", "cgroup": str(cgroup)}


def native_images(references, platform):
    result = {}
    for role, reference in references.items():
        identity, system, arch = json.loads(subprocess.check_output(
            [*docker_command(), "image", "inspect", "--format",
             '[{{json .Id}},{{json .Os}},{{json .Architecture}}]', reference], text=True
        ))
        if f"{system}/{arch}" != platform or not re.fullmatch(r"sha256:[0-9a-f]{64}", identity):
            raise ValueError(f"C9 {role} image {reference} is not native on {platform}")
        result[role] = identity
    return result


def lock(desk=None):
    references = {role: os.environ.get(f"ARCHCOURT_{role.upper()}_IMAGE", DEFAULTS[role])
                  for role in ("python", "partner", "observer")}
    if desk is not None:
        references["desk"] = desk
    return native_images(references, native_runtime()["platform"])


@lru_cache(maxsize=None)
def build_tag(identifier,context):
    if not re.fullmatch(r"sha256:[0-9a-f]{64}",identifier):
        raise ValueError("expected a locally resolved build base identity")
    # FROM may treat a naked image ID as a registry reference. This immutable
    # local name is shared only by builds using the same image contents.
    alias="archcourt-runtime:"+identifier.split(":",1)[1]
    cmd=["docker"]+(["--context",context] if context else [])
    subprocess.run(cmd+["image","tag",identifier,alias],check=True)
    return alias


def python_base():
    return build_tag(image("python"),os.environ.get("ARCHCOURT_DOCKER_CONTEXT"))


def author_bases():
    context=os.environ.get("ARCHCOURT_DOCKER_CONTEXT")
    platform = native_runtime()["platform"]
    bases = native_images({
        "go": os.environ.get("ARCHCOURT_GO_IMAGE", "golang:1.25.14-bookworm"),
        "python": os.environ.get("ARCHCOURT_PYTHON_IMAGE", DEFAULTS["python"]),
    }, platform)
    return ["--platform", platform, "--build-arg", "GO_BASE=" + build_tag(bases["go"], context),
            "--build-arg", "PYTHON_BASE=" + build_tag(bases["python"], context)]

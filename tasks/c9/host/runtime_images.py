"""Resolve physical program identities once per host process, before a trial begins."""
from functools import lru_cache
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


def lock(desk=None):
    result={k:image(k) for k in ("python","partner","observer")}
    if desk is not None:
        result["desk"]=identify(desk,os.environ.get("ARCHCOURT_DOCKER_CONTEXT"))
    return result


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
    compiler=identify(os.environ.get("ARCHCOURT_GO_IMAGE","golang:1.25.14-bookworm"),context)
    return ["--build-arg","GO_BASE="+build_tag(compiler,context),"--build-arg","PYTHON_BASE="+python_base()]

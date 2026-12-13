"""Fetch workstation utilities on the author host, then build the seat offline."""
from argparse import ArgumentParser
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from ..release import ROOT, docker
from ..runtime_images import author_bases, image
from ..timing_slot import background


@background()
def build(tag):
    arch = docker("run", "--rm", "--network", "none", image("python"), "dpkg", "--print-architecture",
                  capture_output=True, text=True).stdout.strip()
    cache = Path(os.environ.get("XDG_CACHE_HOME", Path.home()/".cache"))/"longworkmem"/"archcourt-seat"/arch
    subprocess.run([sys.executable, ROOT/"desk/tooling/provision.py", cache, "--arch", arch], check=True)
    with TemporaryDirectory() as tmp:
        context = Path(tmp)
        for name in ("Dockerfile", ".dockerignore"):
            shutil.copyfile(ROOT/name, context/name)
        for name in ("participant", "desk", "host/partner", "host/observation"):
            shutil.copytree(ROOT/name, context/name, ignore=shutil.ignore_patterns("__pycache__"))
        staged = context/"desk/tooling/cache"
        staged.mkdir()
        records = json.loads((ROOT/"desk/tooling/packages.json").read_bytes())
        for package in records[arch].values():
            name = Path(package["Filename"]).name
            shutil.copyfile(cache/name, staged/name)
        docker("build", "--network", "none", *author_bases(), "--target", "desk", "-t", tag, context)
    return docker("image", "inspect", "--format", "{{.Id}}", tag, capture_output=True, text=True).stdout.strip()


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--tag", default="archcourt-desk:dev")
    print(build(parser.parse_args().tag))

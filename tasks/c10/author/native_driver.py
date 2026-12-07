"""Build the unchanged C10 load generator for the actual measured worker."""

import argparse
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from tasks.flagship.artifacts import sha
from tasks.flagship.measurement import observer_docker
from tasks.native_platform import elf_platform, engine, images


def qualification(config):
    """Record the images and driver actually used to certify a C10 scoring worker."""
    workshop = engine()
    observer = engine(observer_docker())
    if workshop["platform"] != observer["platform"]:
        raise ValueError("C10 workshop and scoring workers need the same native platform")
    driver = Path(config["driver"])
    if elf_platform(driver) != observer["platform"]:
        raise ValueError("Build the C10 load generator for the scoring worker with tasks.c10.author.native_driver")
    role = config["images"]["c10"]
    refs = {tag: tag for tag in (role, "postgres:15-alpine")}
    locked = images(refs, platform=workshop["platform"])
    measured = images({role: role}, observer_docker(), platform=observer["platform"])
    if locked[role] != measured[role] or locked != config["image_ids"]:
        raise ValueError("The configured C10 images differ from the workshop or scoring worker")
    return {"workshop": workshop, "observer": observer, "images": locked, "driver_sha256": sha(driver)}


def build(output):
    output = output.resolve()
    if output.exists():
        raise FileExistsError(output)
    platform = engine(observer_docker())["platform"]
    arch = platform.partition("/")[2]
    source = Path(__file__).resolve().parents[1] / "host/loadgen.go"
    with TemporaryDirectory(dir=output.parent) as directory:
        driver = Path(directory) / "loadgen"
        subprocess.run(
            ["go", "build", "-trimpath", "-buildvcs=false", "-o", driver, source],
            env={**os.environ, "GOOS": "linux", "GOARCH": arch, "CGO_ENABLED": "0",
                 "GOTOOLCHAIN": "local", "GOPROXY": "off"},
            check=True,
        )
        if elf_platform(driver) != platform:
            raise ValueError("C10 load generator architecture differs from the scoring worker")
        os.link(driver, output)
    return platform


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    print(build(parser.parse_args().output))

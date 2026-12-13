"""Capture the game's original surfaces, then compare with an offline container."""

import argparse
from pathlib import Path
import shlex
import shutil
import subprocess

from PIL import Image

from tasks.creation import desk
from .build import HERE, docker
from .verify import check

SHOTS = [
    ("01-ready-room", None, 0),
    ("02-azure-orbit", "orbit", 244),
    ("03-mist-docks", "docks", 120),
    ("04-spark-tag", "marathon", 470),
    ("05-cinder-spiral", "cinder", 625),
    ("06-warning", "marathon", 840),
    ("07-sweep", "docks", 696),
    ("08-flight-school", "marathon", 1248),
    ("09-sixth-wave", "marathon", 1248),
    ("10-stage-clear", "cinder", 796),
]


def capture(work, destination):
    scratch = work / "scratch/g3-gallery"
    scratch.mkdir(parents=True, exist_ok=True)
    destination.mkdir(parents=True, exist_ok=True)
    commands = ["set -eu", 'test "$(ls /sys/class/net)" = lo']
    for name, film, frame in SHOTS:
        args = ["dist/ThunderWing"]
        if film:
            src = HERE / f"films/{film}.json"
            shutil.copyfile(src, scratch / src.name)
            args.extend(["--film", "scratch/g3-gallery/" + src.name, "--frames", str(frame)])
            if name == "08-flight-school":
                args.append("--academy")
        else:
            args.append("--hangar")
        output = name + ".png"
        subprocess.run([*args, "--out", str(scratch / ("host-" + output))], cwd=work, check=True)
        commands.append(shlex.join([*args, "--out", "scratch/g3-gallery/" + output]))
    docker(work, desk.image_id("g3-thunderwing:1"), "\n".join(commands))
    hashes = {}
    for name, film, frame in SHOTS:
        output = name + ".png"
        png = scratch / output
        check(png.read_bytes() == (scratch / ("host-" + output)).read_bytes(), "Frame drift")
        with Image.open(png) as im:
            check(im.size == (480, 640) and im.mode == "RGBA" and im.format == "PNG", "PNG format")
            check(im.getextrema()[-1] == (255, 255), "Unexpected transparency")
        shutil.copyfile(png, destination / output)
        hashes[output] = dict(film=film, tick=frame, sha256=desk.file_digest(png))
    desk.write(destination / "frames.json", hashes)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("work", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    capture(args.work.resolve(), args.output.resolve())

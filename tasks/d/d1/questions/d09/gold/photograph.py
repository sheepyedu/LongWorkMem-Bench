"""Produce studio prints from the saved scene, plus independent turntable pixel digests."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.d.d1 import blender_runtime as runtime
from .build import ROOT, digest, save, source

SIZES = dict(
    hero=1440,
    night=1280,
    portrait=1280,
    listening=1280,
    rest=1024,
    reverse=1024,
    overhead=1024,
    profile=1024,
    detail=1024,
    study=1024,
)


def gallery(work, output, jobs, names):
    output.mkdir(exist_ok=True, parents=True)
    origin = digest(work / runtime.SCENE)

    def shoot(name):
        with TemporaryDirectory(prefix="d09-portrait-") as tmp:
            script = Path(tmp) / "photograph.py"
            script.write_text(source("studio", f"photo([{name!r}],{SIZES[name]},48,'/output')"))
            result = runtime._run(
                runtime.IMAGE, work, script, output=output, timeout=720, prefix="d09-photo"
            )
            if result["status"]:
                raise RuntimeError(result["output"][-700:])
            info = dict(scene=origin, png=digest(output / (name + ".png")), size=SIZES[name], samples=48)
            save(output / (name + ".json"), info)
            print(name, info["png"], flush=True)

    with ThreadPoolExecutor(jobs) as pool:
        list(pool.map(shoot, names or SIZES))


def pixels(image):
    from PIL import Image

    with Image.open(image) as p:
        assert p.mode == "RGBA" and p.size == (1024, 1024)
        return sha256(p.tobytes()).hexdigest()


def verify(work, output, jobs):
    output.mkdir(exist_ok=True, parents=True)

    def compare(i):
        name = f"view-{i:02d}.png"
        result = runtime.turntable(runtime.IMAGE, work, output, root=ROOT, view=i, resolution=1024)
        if result["status"]:
            raise RuntimeError(result["output"][-700:])
        sealed = work / "previews" / name
        pixel_digest = pixels(sealed)
        if pixel_digest != pixels(output / name):
            raise ValueError(f"Different pixels in {name}")
        print(name, pixel_digest, flush=True)
        return name, dict(rgba=pixel_digest, png=digest(sealed), replay_png=digest(output / name))

    with ThreadPoolExecutor(jobs) as pool:
        results = dict(pool.map(compare, range(8)))
    assert len({c["rgba"] for c in results.values()}) == 8
    save(output / "pixels.json", results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene_root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--names", nargs="+", choices=SIZES)
    args = parser.parse_args()
    if args.verify:
        verify(args.scene_root.resolve(), args.output.resolve(), args.jobs)
    else:
        gallery(args.scene_root.resolve(), args.output.resolve(), args.jobs, args.names)


if __name__ == "__main__":
    main()

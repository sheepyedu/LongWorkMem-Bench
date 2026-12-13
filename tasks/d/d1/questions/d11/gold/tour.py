"""Verify exact travel on the two editions, with optional Cycles MP4 rendering."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from tasks.creation import desk
from tasks.d.d1 import blender_runtime as runtime
from tasks.d.d3.runtime import SCENE, ARCHIVE

HERE = Path(__file__).resolve().parent


def run(image, work, which, script, args, out):
    result = runtime._run(
        image, work, script, scene=which, args=args, output=out, writable=(), timeout=1800, prefix="d11-travel"
    )
    if result["status"]:
        raise RuntimeError(result["output"][-1900:])


def study(root, image):
    output = root / "travel"
    output.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="d11-travel-") as tmp:
        src = Path(tmp) / "travel.py"
        shutil.copyfile(HERE / "travel.py", src)
        for version, scene in [("archive", ARCHIVE), ("final", SCENE)]:
            args = [f"/output/{version}.json", "120"]
            if scene == SCENE:
                args.append("/output/mechanism.blend")
            run(image, root / "snapshots/8", scene, src, args, output)
            print(version, "complete", flush=True)


def movie(root, image, jobs):
    work = root / "travel"
    output = work / "frames"
    output.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="d11-film-") as tmp:
        src = Path(tmp) / "frames.py"
        shutil.copyfile(HERE / "frames.py", src)

        def sequence(k):
            run(image, work, "mechanism.blend", src, [str(k), str(jobs)], output)
            print("frame series", k, "complete", flush=True)

        with ThreadPoolExecutor(max_workers=jobs) as pool:
            list(pool.map(sequence, range(jobs)))
    # Held poses reuse a single still, including the start/end of the loop.
    for first, last in [(1, 11), (58, 68), (104, 116), (163, 175), (253, 264)]:
        for i in range(first + 1, last + 1):
            shutil.copyfile(output / f"{first:04}.png", output / f"{i:04}.png")
    assert all((output / f"{i:04}.png").stat().st_size for i in range(1, 265))
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-framerate",
            "24",
            "-start_number",
            "1",
            "-i",
            str(output / "%04d.png"),
            "-an",
            "-pix_fmt",
            "yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "slow",
            "-crf",
            "15",
            "-movflags",
            "+faststart",
            "-threads",
            "4",
            str(work / "mechanism.mp4"),
        ],
        check=True,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("--movie", action="store_true")
    p.add_argument("--jobs", type=int, default=3)
    args = p.parse_args()
    root = args.run.resolve()
    manifest = desk.load(root, "d3")
    desk.verify(root, manifest)
    if manifest["case"] != "d11" or manifest["sealed"] != 8:
        raise ValueError("Expected a sealed D11 W08")
    if args.movie:
        movie(root, manifest["image"], args.jobs)
    else:
        study(root, manifest["image"])


if __name__ == "__main__":
    main()

"""Render a looping preview from the rig in the sealed Blender scene."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from PIL import Image

from tasks.d.d1 import blender_runtime as runtime
from build import source


def render_range(work, frames, first, last):
    with TemporaryDirectory(prefix="d09-motion-") as tmp:
        script = Path(tmp) / "loop.py"
        script.write_text(
            source("sculpt", "paint", "studio")
            + f"""
s=bpy.context.scene
assert s.frame_end==61 and s.render.fps==24
s.frame_start={first}
s.frame_end={last}
s.camera.location=(.304,-1.619,.478)
s.camera.data.lens=65
look(s.camera,(.006,0,.254))
frame_gate()
s.cycles.samples=12
s.cycles.use_denoising=True
s.cycles.use_animated_seed=False
s.render.use_persistent_data=True
s.render.resolution_x=s.render.resolution_y=512
s.render.filepath='/output/sweep-####.png'
bpy.ops.render.render(animation=True)
"""
        )
        r = runtime._run(runtime.IMAGE, work, script, output=frames, timeout=2700, prefix="d09-sweep")
        if r["status"]:
            raise RuntimeError(r["output"][-1200:])


def animate(work, output, jobs):
    output.mkdir(parents=True, exist_ok=True)
    frames = output / "frames"
    frames.mkdir()
    # Key 61 repeats key 1. Only the first 60 frames are needed in the loop.
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        tasks = [
            pool.submit(render_range, work, frames, 1 + i * 60 // jobs, (i + 1) * 60 // jobs)
            for i in range(jobs)
        ]
        for t in tasks:
            t.result()
    encode(output, frames)


def encode(output, frames):
    clip = output / "perimeter.webp"
    assert len(list(frames.glob("*.png"))) == 60
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-framerate",
            "24",
            "-start_number",
            "1",
            "-i",
            str(frames / "sweep-%04d.png"),
            "-c:v",
            "libwebp_anim",
            "-q:v",
            "87",
            "-loop",
            "0",
            str(clip),
        ],
        check=True,
    )
    with Image.open(clip) as im:
        assert im.n_frames == 60 and im.info["loop"] == 0 and im.size == (512, 512)
    print(clip, clip.stat().st_size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, choices=range(1, 9), default=1)
    args = parser.parse_args()
    animate(args.workspace, args.output, args.jobs)

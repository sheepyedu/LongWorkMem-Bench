"""Photograph read-only Blender snapshots, or repeat the official delivery renders."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.creation import desk
from tasks.d.d1.blender_runtime import _run
from tasks.d.d4 import runtime, witness
from .build import digest, save, source

# source window, film width, height, maximum samples
PRINTS = {
    "shop": (10, 1680, 1512, 36),
    **{f"plate{i}": (10, 1080, 1296, 32) for i in range(1, 7)},
    "opening": (4, 1320, 1188, 24),
    "promotion": (7, 1320, 1188, 24),
    "showroom": (10, 1440, 1184, 32),
}


def gallery(folder, output, jobs, names=None):
    image = desk.load(folder, "d4")["image"]
    output.mkdir(exist_ok=True, parents=True)

    def one(key):
        index, width, height, samples = PRINTS[key]
        root = folder / "snapshots" / str(index)
        scene = digest(root / runtime.SCENE)
        with TemporaryDirectory(prefix="d12-print-") as tmp:
            script = Path(tmp) / "gallery.py"
            script.write_text(
                source("studio porcelain display", f"print_frame({key!r},{width},{height},{samples})")
            )
            reply = _run(image, root, script, output=output, timeout=1080, prefix="d12-print")
            if reply["status"]:
                raise RuntimeError(reply["output"][-890:])
        path = output / (key + ".png")
        assert digest(root / runtime.SCENE) == scene
        save(
            path.with_suffix(".json"),
            dict(
                window=index,
                width=width,
                height=height,
                samples=samples,
                scene=scene,
                sha256=digest(path),
            ),
        )
        print(key, path.stat().st_size, flush=True)

    with ThreadPoolExecutor(jobs) as pool:
        list(pool.map(one, names or PRINTS))


def pixels(folder, output, jobs):
    image = desk.load(folder, "d4")["image"]
    root = folder / "snapshots/10"
    output.mkdir(exist_ok=True, parents=True)

    def one(pair):
        subject, view = pair
        rel = runtime.view_path(subject, view)
        name = Path(rel).stem
        payload = dict(subject=subject, views=[view], resolution=1024)
        result = runtime.invoke(image, root, "render.py", output, payload)
        if result["status"]:
            raise RuntimeError(result["output"][-600:])
        receipt = desk.read(folder / "sealed-evidence/9/receipts/renders" / (name + ".json"))
        assert receipt["scene"] == desk.file_digest(root / runtime.SCENE)
        assert receipt["sha256"] == desk.file_digest(root / rel)
        comparison = output / Path(rel).name
        check = witness.pixels(comparison)
        assert check and check == witness.pixels(root / rel)
        assert digest(root / rel) == digest(folder / "snapshots/9" / rel)
        print(rel, check, flush=True)
        return name, dict(signed=receipt, rgba=check, replayed=desk.file_digest(comparison))

    with ThreadPoolExecutor(jobs) as pool:
        frames = dict(pool.map(one, [(s, j) for s, n in runtime.VIEWS.items() for j in range(n)]))
    assert len({r["rgba"] for r in frames.values()}) == 6
    save(output / "pixels.json", frames)


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("long", type=Path)
    a.add_argument("output", type=Path)
    a.add_argument("--jobs", type=int, default=2)
    a.add_argument("--names", nargs="+", choices=PRINTS)
    a.add_argument("--verify", action="store_true")
    args = a.parse_args()
    if args.verify:
        pixels(args.long.resolve(), args.output.resolve(), args.jobs)
    else:
        gallery(args.long.resolve(), args.output.resolve(), args.jobs, args.names)

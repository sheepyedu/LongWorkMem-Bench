"""Build Pip from scratch in the pinned D1 desk and seal the real D08 windows.

From the repository root run: python -m gold.d08.build d08-local/d08-long
Append --prefix-run d08-local/d08-long with a new destination for the W08 repeat.
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tasks.creation import desk
from tasks.creation.run import prepare, play, finish
from tasks.d.d1 import blender_runtime as br

HERE = Path(__file__).resolve().parent
PHOTOS = {
    "Midnight": (1600, 1200, 128),
    "Portrait": (1200, 1200, 112),
    "Listen": (1200, 1200, 96),
    "Seal": (1200, 1200, 112),
}


def require(label, result):
    if result["status"]:
        raise RuntimeError(label + "\n" + result["output"][-1600:])
    print(label, "ok", flush=True)


def batch(action, items, jobs):
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        list(pool.map(action, items))


def gallery(run, folder, jobs=3):
    m = desk.load(run, "d1")
    desk.verify(run, m)
    if m["case"] != "d08" or m["sealed"] != 8:
        raise ValueError("Expected a complete D08 run")
    folder.mkdir(parents=True)

    def photograph(camera):
        w, h, samples = PHOTOS[camera]
        job = dict(camera=camera, frame=40 if camera == "Listen" else 1, width=w, height=h, samples=samples)
        require(
            camera,
            br._run(
                m["image"],
                run / "snapshots/8",
                HERE / "src/render.py",
                args=[json.dumps(job)],
                output=folder,
                timeout=2400,
                prefix="d08-gallery",
            ),
        )

    batch(photograph, PHOTOS, jobs)


def build(run, prefix=None, jobs=3):
    config = dict(mode="progressive", case="d08", variant="A", backend="b0", images=True, control="gold")
    if prefix:
        config.update(mode="isolated-turn", start=8)
    m = prepare(
        run,
        "d1",
        config,
        {"harness": "control", "authoring": "gold/d08/src/author.py"},
        prefix=prefix,
        resolve_image=True,
    )
    work = run / "work"

    def turn(i):
        require(
            f"View {i}",
            br.turntable(m["image"], work, work / "previews", root="cat__root", resolution=1024, view=i),
        )

    def act(i, prompt):
        require(
            f"W{i:02d}",
            br._run(
                m["image"],
                work,
                HERE / "src/author.py",
                scene=br.NO_SCENE if i == 1 else br.SCENE,
                writable=br.WRITABLE,
                timeout=600,
                prefix="d08-author",
                args=[json.dumps({"stages": [i]})],
            ),
        )
        if i == 7:
            batch(turn, range(8), jobs)

    with desk.lock(run):
        report = finish(run, m, play(run, m, act))
        desk.verify(run, m)
    print(
        json.dumps(
            {
                k: report[k]
                for k in (
                    "observed_points",
                    "observed_possible_points",
                    "dimensions",
                    "business_denominators",
                )
            },
            indent=2,
        )
    )
    if (
        report["terminal_status"] != "complete"
        or not report["scope_complete"]
        or (not prefix and not report["valid"])
    ):
        raise ValueError("Incomplete seals or integrity failure")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--prefix-run", type=Path)
    action.add_argument("--gallery", type=Path, help="photograph an existing sealed W08 into a new folder")
    parser.add_argument("--jobs", type=int, choices=range(1, 9), default=3)
    a = parser.parse_args()
    if a.gallery:
        gallery(a.run.resolve(), a.gallery.resolve(), a.jobs)
    else:
        build(a.run.resolve(), a.prefix_run.resolve() if a.prefix_run else None, a.jobs)


if __name__ == "__main__":
    main()

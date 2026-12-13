"""Eight official cameras plus plate photography from the specified signed windows."""

import argparse, json, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tasks.creation import desk
from tasks.d.d1 import blender_runtime as br
from build import require, HERE

SOURCES = {
    **{
        name: ("A", 10)
        for name in (
            "hero",
            "front",
            "plan",
            "arcade",
            "reverse",
            "dusk",
            "service",
            "glb-lineup",
            "glb-back",
        )
    },
    **{f"cat-{i:02}": ("A", 10) for i in range(1, 8)},
    "opening": ("A", 4),
    "before": ("A", 7),
    "after": ("A", 8),
    "detail": ("A", 8),
    "maine": ("B", 8),
}
VIEWS = [f"view-{i:02}" for i in range(8)]


def shoot(parent, folder, jobs, selected):
    sources = {}
    for v in "AB":
        run = parent / ("d10-" + v)
        m = desk.load(run, "d2")
        desk.verify(run, m)
        if m["sealed"] != 10 or m["variant"] != v:
            raise ValueError(v)
        sources[v] = (run, m["image"])
    for sub in ("previews", "gallery"):
        (folder / sub).mkdir(parents=True, exist_ok=True)

    def one(name):
        start = time.monotonic()
        if name in VIEWS:
            run, img = sources["A"]
            res = br.turntable(
                img, run / "snapshots/10", folder / "previews", view=int(name[-2:]), timeout=2400
            )
        else:
            v, w = SOURCES[name]
            run, img = sources[v]
            snapshot = run / "snapshots" / str(w)
            scene = (
                "history/showroom_v1.blend"
                if name == "opening"
                else br.NO_SCENE if name.startswith("glb-") else br.SCENE
            )
            res = br._run(
                img,
                snapshot,
                HERE / "src/render.py",
                scene=scene,
                output=folder / "gallery",
                prefix="d10-portrait",
                args=[json.dumps(dict(photo=name))],
                timeout=2400,
            )
        require(name, res)
        print(name, round(time.monotonic() - start, 1), flush=True)

    with ThreadPoolExecutor(jobs) as pool:
        list(pool.map(one, selected or [*SOURCES, *VIEWS]))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("parent", type=Path)
    p.add_argument("destination", type=Path)
    p.add_argument("--jobs", type=int, default=4, choices=range(1, 9))
    p.add_argument("--only", nargs="+", choices=[*VIEWS, *SOURCES])
    a = p.parse_args()
    shoot(a.parent.resolve(), a.destination.resolve(), a.jobs, a.only)

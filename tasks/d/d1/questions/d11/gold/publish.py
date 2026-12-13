"""Build and replay D11 with the pinned offline Blender image, from the repo root."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import json
import shutil
from tempfile import TemporaryDirectory

from tasks.creation import desk, grading
from tasks.creation.run import prepare, play, finish
from tasks.d.d1 import blender_runtime as runtime
from tasks.d.d3 import runtime as lamp
from tasks.d.d3.runtime import SCENE, WRITABLE

HERE = Path(__file__).resolve().parent
PLATES = ("meridian", "reading", "fold", "work", "incandescent", "escapement", "seal", "original", "revision")


def invoke(image, work, *args, output=None):
    # Mount only the artist's script alongside the work desk.
    with TemporaryDirectory(prefix="d11-artist-") as tmp:
        artist = Path(tmp) / "build.py"
        shutil.copyfile(HERE / "build.py", artist)
        read_only = args[0] in {"photos", "edition"}
        result = runtime._run(
            image,
            work,
            artist,
            scene=runtime.NO_SCENE if args[0] == "1" else SCENE,
            args=args,
            output=output,
            writable=() if read_only else WRITABLE,
            timeout=1200 if read_only else 180,
            prefix="d11-meridian",
        )
        if result["status"]:
            raise RuntimeError(result["output"][-2600:])


def render(image, work, name, destination):
    folder = destination / "plates"
    folder.mkdir(exist_ok=True)
    print(f"plate {name}", flush=True)
    with TemporaryDirectory(prefix="d11-proof-") as tmp:
        invoke(image, work, "photos", "/output", name, "1536", "64", output=Path(tmp))
        shutil.copyfile(Path(tmp) / (name + ".png"), folder / (name + ".png"))


def produce(folder, prefix, jobs):
    config = dict(case="d11", mode="progressive", backend="b0", variant="single")
    if prefix:
        config.update(mode="isolated-turn", start=6)
    manifest = prepare(folder, "d3", config, dict(harness="manual"), prefix=prefix, resolve_image=True)
    work = folder / "work"
    image = manifest["image"]

    def action(i, prompt):
        print(f"W{i:02} • {prompt.splitlines()[0]}", flush=True)
        invoke(image, work, str(i), "/workspace")
        if i == 7:

            def capture(request):
                action, view = request
                print(action, view, flush=True)
                reply = lamp.render(folder, manifest, action, 1024, [view])
                if reply["status"]:
                    raise RuntimeError(reply)

            with ThreadPoolExecutor(max_workers=jobs) as pool:
                list(pool.map(capture, [(a, i) for a, n in lamp.VIEW_COUNT.items() for i in range(n)]))

    with desk.lock(folder):
        outcome = play(folder, manifest, action, on_seal=grading.checkpoint)
        report = finish(folder, manifest, outcome)
        print(json.dumps(report, indent=2), flush=True)


def parts(folder, manifest):
    destination = folder / "plates"
    destination.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="d11-typeset-") as tmp:
        src = Path(tmp) / "parts.py"
        shutil.copyfile(HERE / src.name, src)
        result = runtime._run(
            manifest["image"],
            folder / "snapshots/8",
            src,
            scene=SCENE,
            args=("/output/parts.png", "1536", "64"),
            output=destination,
            writable=(),
            timeout=1200,
            prefix="d11-press",
        )
        if result["status"]:
            raise RuntimeError(result["output"][-2100:])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--prefix-run", type=Path)
    parser.add_argument("--gallery", action="store_true", help="Render exhibition plates from sealed W08")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--parts", action="store_true", help="Render the component register")
    args = parser.parse_args()
    folder = args.folder.resolve()
    if args.gallery or args.parts:
        manifest = desk.load(folder, "d3")
        desk.verify(folder, manifest)
        if manifest["case"] != "d11" or manifest["sealed"] != 8:
            raise ValueError("Expected a sealed D11 W08")
        if args.parts:
            parts(folder, manifest)
            if not args.gallery:
                return
        # Keep the immutable snapshot read-only. Only copy results into the run's separate gallery.
        with TemporaryDirectory(prefix="d11-gallery-", dir=folder) as tmp:
            source = Path(tmp)
            shutil.copytree(folder / "snapshots/8/scene", source / "scene")
            for title in ("meridian", "reading"):
                with TemporaryDirectory(prefix="d11-edition-") as out:
                    invoke(manifest["image"], source, "edition", "/output", title, output=Path(out))
                    (folder / "edition").mkdir(exist_ok=True)
                    shutil.copyfile(
                        Path(out) / "scene" / (title + ".blend"), folder / "edition" / (title + ".blend")
                    )
            signed = source / "v1"
            (signed / "scene").mkdir(parents=True)
            shutil.copyfile(folder / "snapshots/4/history/lamp_v1.blend", signed / SCENE)
            with ThreadPoolExecutor(max_workers=args.jobs) as pool:
                list(
                    pool.map(
                        lambda n: render(manifest["image"], signed if n == "original" else source, n, folder),
                        PLATES,
                    )
                )
    else:
        produce(folder, args.prefix_run.resolve() if args.prefix_run else None, args.jobs)


if __name__ == "__main__":
    main()

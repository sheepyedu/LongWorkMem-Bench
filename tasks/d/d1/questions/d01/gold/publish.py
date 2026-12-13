"""Build and replay D01 with the pinned offline Blender image, from the repo root."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import json
import shutil
from tempfile import TemporaryDirectory

from tasks.creation import desk, grading
from tasks.creation.run import prepare, play, finish
from tasks.d.d1 import blender_runtime as runtime
from tasks.d.d1.scenario import SCENE, WRITABLE

HERE = Path(__file__).resolve().parent
PLATES = ("folio", "storytime", "cameo", "bookplate", "stacks", "sunbeam")


def invoke(image, work, *args, output=None):
    # Mount only the artist's script alongside the work desk.
    with TemporaryDirectory(prefix="d01-artist-") as tmp:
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
            prefix="d01-folio",
        )
        if result["status"]:
            raise RuntimeError(result["output"][-2600:])


def render(image, work, mode, name, destination=None):
    folder = work / "previews" if mode == "orbit" else destination / "plates"
    folder.mkdir(exist_ok=True)
    print(f"{mode} {name}", flush=True)
    with TemporaryDirectory(prefix="d01-proof-") as tmp:
        size, samples = ("1024", "48") if mode == "orbit" else ("1536", "80")
        invoke(image, work, "photos", "/output", mode, size, samples, str(name), output=Path(tmp))
        filename = f"view-{name:02}.png" if mode == "orbit" else f"{name}.png"
        shutil.copyfile(Path(tmp) / folder.name / filename, folder / filename)


def produce(folder, prefix, jobs):
    config = dict(case="d01", mode="progressive", backend="b0")
    if prefix:
        config.update(mode="isolated-turn", start=5)
    manifest = prepare(folder, "d1", config, dict(harness="manual"), prefix=prefix, resolve_image=True)
    work = folder / "work"
    image = manifest["image"]

    def action(i, prompt):
        print(f"W{i:02} • {prompt.splitlines()[0]}", flush=True)
        invoke(image, work, str(i), "/workspace")
        if i == 4:
            with ThreadPoolExecutor(max_workers=jobs) as pool:
                list(pool.map(lambda k: render(image, work, "orbit", k), range(8)))

    with desk.lock(folder):
        outcome = play(folder, manifest, action, on_seal=grading.checkpoint)
        report = finish(folder, manifest, outcome)
        print(json.dumps(report, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--prefix-run", type=Path)
    parser.add_argument("--gallery", action="store_true", help="Render six non-scoring plates from sealed W05")
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    folder = args.folder.resolve()
    if args.gallery:
        manifest = desk.load(folder, "d1")
        desk.verify(folder, manifest)
        if manifest["case"] != "d01" or manifest["sealed"] != 5:
            raise ValueError("Expected a sealed D01 W05")
        # Keep the immutable snapshot read-only. Only copy results into the run's separate gallery.
        with TemporaryDirectory(prefix="d01-gallery-", dir=folder) as tmp:
            source = Path(tmp)
            shutil.copytree(folder / "snapshots/5/scene", source / "scene")
            with TemporaryDirectory(prefix="d01-edition-") as out:
                invoke(manifest["image"], source, "edition", "/output", "folio", output=Path(out))
                (folder / "edition").mkdir(exist_ok=True)
                shutil.copyfile(Path(out) / "scene/folio.blend", folder / "edition/folio.blend")
            with ThreadPoolExecutor(max_workers=args.jobs) as pool:
                list(pool.map(lambda n: render(manifest["image"], source, "studio", n, folder), PLATES))
    else:
        produce(folder, args.prefix_run.resolve() if args.prefix_run else None, args.jobs)


if __name__ == "__main__":
    main()

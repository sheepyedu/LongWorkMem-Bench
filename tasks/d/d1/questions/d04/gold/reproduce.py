"""Run the original five D04 tickets, then independently repeat the handoff."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from tasks.creation import desk, live
from tasks.creation.run import end_after_error, finish, play, prepare
from tasks.d.d1 import blender_runtime as runtime
from plates import PLATES

HERE = Path(__file__).resolve().parent


def succeed(label, result):
    if result.get("status") != 0:
        raise RuntimeError(f"{label} failed: {str(result)[-1400:]}")
    print(label, flush=True)


def commission(run, prefix=None):
    config = dict(case="d04", backend="b0", mode="progressive", images=True)
    if prefix:
        config.update(mode="isolated-turn", start=5)
    manifest = prepare(
        run, "d1", config, dict(harness="control", source="Marmalade"), prefix=prefix, resolve_image=True
    )
    source = (HERE / "atelier.py").read_text(encoding="utf8")

    def work(index, prompt):
        label = f"{run.name} W{index:02d}"
        code = source + f"\ncommission({index})\n"
        succeed(
            label, live.dispatch(run, manifest, "execute_bpy", dict(code=code, open_existing=index > 1))
        )
        if index == 4:
            for view in range(8):
                succeed(
                    f"{label} view {view}",
                    live.dispatch(
                        run,
                        manifest,
                        "render_multiview",
                        dict(root="cat__root", view=view, resolution=1024),
                    ),
                )

    with desk.lock(run):
        try:
            outcome = play(run, manifest, work)
        except (Exception, KeyboardInterrupt) as exc:
            end_after_error(run, manifest, exc)
            raise
        score = finish(run, manifest, outcome)
        desk.verify(run, desk.load(run, "d1"))
        if not score["scope_complete"] or (not prefix and score["total"] != 100):
            raise RuntimeError(f"Review {run}/grade.json and checks.csv")
        print(run.name, score["observed_points"], "/", score["observed_possible_points"], flush=True)


def render(out, jobs, shots):
    run = out / "d04-full"
    m = desk.load(run, "d1")
    desk.verify(run, m)
    if m["status"] != "complete" or m["case"] != "d04":
        raise ValueError("Expected the completed D04 desk")
    source = run / "snapshots/5"
    gallery = out / "d04-gallery"
    gallery.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="d04-lenses-", dir=out) as tmp:
        script = Path(shutil.copy(HERE / "plates.py", tmp))

        def produce(label):
            if isinstance(label, int):
                result = runtime.turntable(
                    m["image"], source, out / "d04-redraw", root="cat__root", view=label
                )
                succeed(f"redraw {label}", result)
            else:
                result = runtime._run(
                    m["image"],
                    source,
                    script,
                    output=gallery,
                    args=(label, "1024", "48"),
                    timeout=900,
                    prefix="d04-gallery",
                )
                succeed(label, result)

        with ThreadPoolExecutor(max_workers=jobs) as pool:
            selected = (
                [int(name) if name.isdecimal() else name for name in shots]
                if shots
                else ["inspect", *PLATES, *range(8)]
            )
            if len(set(selected)) != len(selected):
                raise ValueError("Duplicate output names")
            list(pool.map(produce, selected))
    desk.verify(run, m)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--only", choices=["full", "prefix", "render"])
    parser.add_argument(
        "--shots",
        nargs="+",
        choices=["inspect", *PLATES, *map(str, range(8))],
        help="Optionally split the render queue into independent, named jobs",
    )
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(exist_ok=True, parents=True)
    if args.only in (None, "full"):
        commission(out / "d04-full")
    if args.only in (None, "prefix"):
        commission(out / "d04-prefix", out / "d04-full")
    if args.only in (None, "render"):
        render(out, args.jobs, args.shots)


if __name__ == "__main__":
    main()

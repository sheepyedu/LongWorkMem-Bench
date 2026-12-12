"""Build the eight Yukino seals, a matched W06, and independent replays. No model/API."""

import argparse
import base64
import json
from pathlib import Path
from shutil import copyfile
import subprocess
import sys

from tasks.creation import desk
from tasks.creation.run import finish, play, prepare
from tasks.d.d1.blender_runtime import NO_SCENE, _run
from tasks.d.d7 import blender_mcp_bridge as bridge, runtime
from tasks.d.d7.reference import CROPS

SRC = Path(__file__).resolve().parent / "src"


def process(
    image, work, program, job, *, scene=runtime.SCENE, write=False, output=None
):
    result = _run(
        image,
        work,
        SRC / program,
        scene=scene,
        prefix="d15-gold",
        args=(json.dumps(job),),
        writable=runtime.WRITABLE if write else (),
        output=output,
        timeout=1500,
    )
    if result["status"]:
        raise RuntimeError(result["output"][-2500:])
    return result["output"]


def session(run, prefix=None):
    config = dict(
        mode="isolated-turn" if prefix else "progressive",
        case="d15",
        images=True,
        start=6 if prefix else None,
        control="gold",
    )
    m = prepare(
        run, "d7", config, {"harness": "control"}, prefix=prefix, resolve_image=True
    )
    cfg = desk.config_of(m)
    work = run / "work"

    def call(tool, args):
        return bridge.call(run, cfg, tool, args)

    def read(tool, args, relative):
        pic = call(tool, args)
        if (
            base64.b64decode(pic["data"], validate=True)
            != (work / relative).read_bytes()
        ):
            raise ValueError("Local bridge read differs from " + relative)

    def commission(i, _prompt):
        print(run.name, "W%02d" % i, flush=True)
        if i == 1:
            for region in CROPS:
                read(
                    "read_reference",
                    dict(region=region),
                    f"input/references/{region}.png",
                )
        log = process(
            cfg["image"],
            work,
            "author.py",
            dict(stage=i),
            write=True,
            scene=NO_SCENE if i == 1 else runtime.SCENE,
        )
        desk.write_text(run / "trace" / f"d15-W{i:02d}.log", log)
        if i == 4 and desk.file_digest(work / runtime.ARCHIVE) != desk.file_digest(
            work / runtime.SCENE
        ):
            raise ValueError("Winter save differs from archive")
        if i == 7:
            for pose, count in runtime.VIEWS.items():
                for view in range(count):
                    args = dict(pose=pose, view=view, resolution=1024)
                    rel = runtime.view_path(pose, view)
                    if call("render_multiview", args).get("paths") != [rel]:
                        raise RuntimeError("Cannot render " + rel)
                    read("read_preview", args, rel)
                    print("W07", rel, desk.file_digest(work / rel), flush=True)
        if i == 8:
            winter = runtime.probe(cfg["image"], work, {}, scene=runtime.ARCHIVE)
            final = runtime.probe(cfg["image"], work, {}, scene=runtime.SCENE)
            delivered = runtime.probe(
                cfg["image"], work, dict(file="exports/yukino.glb"), scene=NO_SCENE
            )
            if not all(s.get("parts") for s in [winter, final, delivered]):
                raise ValueError("Reopen failed")
            if any(
                desk.file_digest(work / p) != desk.file_digest(run / "snapshots/7" / p)
                for p in [
                    runtime.SCENE,
                    runtime.ARCHIVE,
                    *[f.relative_to(work) for f in (work / "previews").glob("*.png")],
                ]
            ):
                raise ValueError("W08 changed a signed artifact")
        return dict(source="gold/d15/src/author.py")

    with desk.lock(run):
        result = finish(run, m, play(run, m, commission))
    print(
        run.name,
        result["valid"],
        result["total"],
        result["observed_points"],
        flush=True,
    )
    # The shared grader reserves valid/total for all eight windows. An isolated
    # run has no full score. Verify its actual scope and the independent audit.
    audit = desk.read(run / "audit.json")["integrity"]
    if (
        not result["scope_complete"]
        or audit["faults"]
        or audit["private_marker_requests"]
        or (not prefix and not result["valid"])
        or (
            prefix and (m["targets"] != [6] or result["observed_possible_points"] != 22)
        )
    ):
        raise RuntimeError(run / "audit.json")
    return result


def validate(root):
    long = root / "d15-long"
    short = root / "d15-short"
    master = desk.read(long / "grade.json")

    def capture(name, module, *args):
        text = subprocess.check_output(
            [sys.executable, "-m", "tasks.d.d7." + module, *args], text=True
        )
        result = json.loads(text)
        desk.write(root / f"d15-{name}.json", result)
        return result

    # Run the repository CLIs unchanged. Record the original evidence before replay.
    for rel in ("grade.json", "checks.csv", "review/d15/evidence.json"):
        copyfile(long / rel, root / ("d15-original-" + Path(rel).name))
    if capture("host", "run", "replay", long) != master:
        raise ValueError("Host replay changed the grade")
    for rel in ("checks.csv", "review/d15/evidence.json"):
        if desk.file_digest(long / rel) != desk.file_digest(
            root / ("d15-original-" + Path(rel).name)
        ):
            raise ValueError("Host evidence changed: " + rel)
    offline = capture("offline", "offline_replay", long)
    matched = capture("compare", "compare", long, short)
    print(
        "Replay",
        offline["delta"],
        "W06",
        matched["long_W06"],
        matched["short_W06"],
        flush=True,
    )
    if (
        master["total"],
        offline["delta"],
        matched["long_W06"],
        matched["short_W06"],
    ) != (100, 0, 22, 22):
        raise RuntimeError("Review the checks before delivery.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="new private D15 run directory")
    args = parser.parse_args()
    root = args.root.resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    long = root / "d15-long"
    session(long)
    session(root / "d15-short", prefix=long)
    validate(root)


if __name__ == "__main__":
    main()

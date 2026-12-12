"""Build the authored D14 edition with the regular desk, then verify both runs."""

import argparse
from pathlib import Path
import re

from tasks.creation import desk, live
from tasks.creation.run import prepare, play, finish, end_after_error
from tasks.d.d6 import compare, offline_replay, references, runtime

HERE = Path(__file__).resolve().parent
CELLS = {
    1: "portrait costume plume",
    2: "portrait costume plume",
    3: "enamel",
    4: "portrait costume plume rig review",
    5: "portrait costume plume rig review exhibition",
    6: "portrait costume plume rig review charge",
    7: "studio",
    8: "rig handoff",
}
JOBS = {
    1: "sculpt()",
    2: "sculpt()",
    3: "enamel()",
    4: "bind()\ncertify(12)\nbpy.ops.file.pack_all()",
    5: "exhibition()\ncertify(16)",
    6: "charge()\ncertify(32)",
    7: "studio()",
    8: "handover()",
}


def atelier():
    source = (HERE / "atelier.py").read_text(encoding="utf-8")
    first, *rest = re.split(r"^# %% (\w+)\s*$", source, flags=re.MULTILINE)
    return {"common": first, **dict(zip(rest[::2], rest[1::2], strict=True))}


def program(index):
    sections = atelier()
    script = [
        f"STEP = {index}",
        sections["common"],
        *(sections[k] for k in CELLS[index].split()),
        JOBS[index],
    ]
    if index != 8:
        script.append("bpy.ops.wm.save_as_mainfile(filepath=SCENE,compress=True)")
    if index == 4:
        script.append("freeze_opening()")
    return "\n".join(script) + "\n"


def edition(run, prefix=None):
    config = dict(case="d14", images=True, mode="progressive", backend="b0")
    if prefix is not None:
        config.update(mode="isolated-turn", start=6)
    origin = dict(harness="authored", model="d14-gold", provider="local")
    manifest = prepare(run, "d6", config, origin, prefix=prefix, resolve_image=True)

    def action(index, prompt):
        live.confirm_release(run, manifest)
        print(run.name, prompt.splitlines()[0], flush=True)

        def call(tool, **kwargs):
            result = live.dispatch(run, manifest, tool, kwargs)
            if result.get("status") or result.get("error"):
                raise RuntimeError(str(result)[-2500:])
            if tool.startswith("read_") and result.get("type") != "image":
                raise RuntimeError("Missing image")

        if index == 1:
            for region in ("full", *references.CROPS):
                call("read_reference", region=region)
        call("execute_bpy", code=program(index), open_existing=index != 1)
        if index == 7:
            frame = dict(pose="hero", view=0, resolution=512)
            call("render_multiview", **frame)
            call("read_preview", **frame)
            for pose, count in runtime.VIEWS.items():
                for view in range(count):
                    print("Photograph", pose, view, flush=True)
                    call("render_multiview", pose=pose, view=view, resolution=1024)

    with desk.lock(run):
        try:
            outcome = play(run, manifest, action)
        except (Exception, KeyboardInterrupt) as exc:
            end_after_error(run, manifest, exc)
            raise
        score = finish(run, manifest, outcome)
    print(run.name, score["observed_points"], flush=True)
    # The creation protocol reserves valid and total for full sessions.
    if (
        not score["scope_complete"]
        or score["terminal_status"] != "complete"
        or (prefix is None and not score["valid"])
    ):
        raise RuntimeError("Invalid run. Inspect audit.json")
    return score


def build(directory):
    directory.mkdir(parents=True, exist_ok=False)
    full = directory / "d14-long"
    isolated = directory / "d14-short"
    score = edition(full)
    short = edition(isolated, full)
    comparison = compare.compare(full, isolated)
    desk.write(directory / "d14-compare.json", comparison)
    if comparison["short_W06"] != short["observed_points"] or comparison["memory_drop"] != 0:
        raise RuntimeError("W06 results differ")
    result = offline_replay.compare(full)
    desk.write(directory / "d14-replay.json", result)
    print("Replay difference", result["delta"])
    if score["total"] != 100:
        raise RuntimeError("Review the sealed checks before publishing")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New, dedicated directory outside gold/")
    build(parser.parse_args().output.resolve())

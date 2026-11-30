"""Drive the code desks through DSH with their original release and capture rules."""

from dataclasses import dataclass
from functools import partial
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from typing import Callable

from tasks.c1 import pilot as workshop, sandbox
from tasks.c1.runstate import freeze, mounted_temporary_directory
from tasks.protocol import PROTOCOL, PUBLIC_SEED, PUBLIC_VARIANT

from .runner import DshClient, DshEvidence


SHIFTS = {"c1": 7, "c2": 10, "c3": 10, "c4": 9}
WORKSHOP_HANDOVERS = (1, 5, 7)


@dataclass(frozen=True)
class Desk:
    context: str
    release: Callable[[int], str]
    dispatch: Callable[[int, str, dict], object]
    checkpoint: Callable[[int], list | None]
    image: str
    protocol: str
    manifest: dict
    handovers: tuple = (1,)


def image_id(tag):
    return subprocess.check_output(
        ["docker", "image", "inspect", tag, "--format", "{{.Id}}"], text=True,
    ).strip()


def shell_command(name, args):
    if name != "shell" or args.keys() != {"command"} or not isinstance(args["command"], str):
        return None
    return args["command"]


def tool_result(reply):
    block, = reply["content"]
    return {"error": block["text"]} if reply.get("isError") else json.loads(block["text"])


def tools_for(task):
    if task == "c1":
        return "workshop", [sandbox.TOOL]
    if task == "c2":
        from tasks.c2 import runner as calendar

        return "calendar", calendar.TOOLS
    if task == "c3":
        from tasks.c3.wind import run as wind

        return "wind", wind.TOOLS
    if task == "c4":
        from tasks.c4 import run as arcade

        return "arcade", arcade.TOOLS
    raise ValueError(f"Unsupported code task {task}")


def setup_workshop(root):
    work = root / "work"
    for name in ("input", *sandbox.WRITABLE):
        (work / name).mkdir(parents=True)
    image = sandbox.image_id()
    isolation = workshop.check_boundary(work, "docker")

    def dispatch(_shift, name, args):
        command = shell_command(name, args)
        if command is None:
            return {"error": "Use the advertised workshop shell arguments"}
        return sandbox.shell(work, command, "docker", image=image)

    def checkpoint(shift):
        return freeze(work, root / "snapshots" / str(shift))

    return Desk(
        workshop.CONTEXT,
        lambda shift: workshop.release_turn(work, shift, PUBLIC_VARIANT, PUBLIC_SEED, 3, None, True),
        dispatch, checkpoint, image, PROTOCOL,
        dict(mode="settlement", level=3, rotation_turns=list(WORKSHOP_HANDOVERS[1:]), material_revision="public-en-v1",
             dispatch_window=None, withdraw_handover=True, isolation=isolation),
        WORKSHOP_HANDOVERS,
    )


def setup_calendar(root):
    from tasks.c2 import runner as calendar, transport

    image = image_id("longworkmem-calendar:1")
    calendar.setup(root / "work")

    def dispatch(shift, name, args):
        return tool_result(transport.dispatch(root, shift, image, calendar, name, args))

    return Desk(
        transport.CONTEXT, partial(calendar.release, root), dispatch,
        lambda shift: transport.take_snapshot(root, shift, calendar), image, calendar.VERSION,
        dict(material_revision=calendar.MATERIAL_REVISION, scoring_revision=calendar.SCORING_REVISION),
    )


def setup_forecast(root):
    from tasks.c3.wind import run as wind, scenario as forecast

    image = image_id(forecast.IMAGE)
    forecast.setup(root / "work")

    def dispatch(shift, name, args):
        return tool_result(wind.dispatch(root, shift, image, name, args))

    return Desk(
        wind.CONTEXT, lambda shift: wind.prepare_shift(root, shift, image),
        dispatch, partial(wind.take_snapshot, root), image, forecast.VERSION,
        dict(scoring=forecast.SCORING, instance=forecast.INSTANCE),
    )


def setup_arcade(root, edition):
    from tasks.c4 import run as arcade

    scenario = arcade.edition_for(edition)
    image = image_id(scenario.IMAGE)
    work = root / "work"
    scenario.setup(work)

    def dispatch(_shift, name, args):
        command = shell_command(name, args)
        if command is None:
            return {"error": "Use the advertised arcade shell arguments"}
        return arcade.execute(root, command, image)

    return Desk(
        arcade.CONTEXT, partial(scenario.release, work), dispatch,
        lambda shift: arcade.take_snapshot(root, shift, image, edition), image, scenario.VERSION,
        dict(edition=edition),
    )


def run(task, root, route, effort, max_tokens, stop_after, *, edition=None):
    shifts = SHIFTS[task]
    limit = shifts if stop_after is None else stop_after
    if not 1 <= limit <= shifts:
        raise ValueError(f"{task.upper()} requires a shift limit between 1 and {shifts}")
    if edition is not None and (task != "c4" or edition not in ("1", "2", "2.1")):
        raise ValueError("--edition 1, 2 or 2.1 is available for C4")
    root.mkdir(mode=0o700, parents=True)
    trace = root / "trace"
    trace.mkdir()
    setup = {
        "c1": setup_workshop,
        "c2": setup_calendar,
        "c3": setup_forecast,
        "c4": partial(setup_arcade, edition=edition or "2.1"),
    }
    desk = setup[task](root)
    namespace, tools = tools_for(task)
    prefix = namespace + "_"
    specs = [{**spec, "name": prefix + spec["name"]} for spec in tools]
    manifest = dict(
        desk.manifest, task_id=task, harness="deepseek-harness", model=route.model, effort=effort,
        image=desk.image, protocol=desk.protocol, seed=PUBLIC_SEED, variant=PUBLIC_VARIANT,
        language="en", backend="docker", status="running", condition="public" if limit == shifts else "experiment",
        turns=[], started_at=workshop.timestamp(),
    )
    metadata = dict(task=task, taskVersion=desk.protocol, image=desk.image, shifts=shifts, stopAfter=limit)
    save = partial(workshop.write_json, root / "manifest.json")
    save(manifest)
    try:
        with DshClient(root, route, effort, max_tokens, metadata=metadata) as client:
            for shift in range(1, limit + 1):
                if shift in desk.handovers:
                    session = client.start(desk.context, specs, language="en")
                    manifest.setdefault("session", session)
                prompt = desk.release(shift)
                (trace / f"prompt-{shift}.txt").write_text(prompt, encoding="utf-8")

                def dispatch(name, args):
                    return desk.dispatch(shift, name.removeprefix(prefix), args)

                client.turn(shift, prompt, dispatch)
                omissions = desk.checkpoint(shift)
                entry = dict(turn=shift, session=session)
                if omissions is not None:
                    entry["omissions"] = omissions
                manifest["turns"].append(entry)
                save(manifest)
        manifest["status"] = "complete" if limit == shifts else "short"
    except BaseException:
        manifest["status"] = "error"
        raise
    finally:
        manifest["ended_at"] = workshop.timestamp()
        save(manifest)
    return manifest


def public_inputs(work):
    return {path.relative_to(work): path.read_bytes() for path in (work / "input").rglob("*")
            if path.is_file()}


def verify_archive(task, root):
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    run = json.loads((root / "dsh/run.json").read_text(encoding="utf-8"))
    if (run.get("task") != task or run.get("status") != "complete"
            or manifest.get("harness") != "deepseek-harness" or manifest.get("status") != "complete"
            or (run.get("taskVersion"), run.get("image"), run.get("model"))
            != (manifest.get("protocol"), manifest.get("image"), manifest.get("model"))
            or [row["turn"] for row in manifest["turns"]] != list(range(1, SHIFTS[task] + 1))):
        raise ValueError(f"A complete {task.upper()} DSH run is required")
    if task == "c1":
        public_manifest = dict(seed=PUBLIC_SEED, variant=PUBLIC_VARIANT, level=3, protocol=PROTOCOL,
                               backend="docker", dispatch_window=None, language="en", withdraw_handover=True)
        if any(manifest.get(key) != value for key, value in public_manifest.items()):
            raise ValueError("C1 manifest differs from the public settlement protocol")
    sessions = [row["sessionId"] for row in run["sessions"]]
    handovers = WORKSHOP_HANDOVERS if task == "c1" else (1,)
    if len(sessions) != len(handovers) or len(set(sessions)) != len(sessions):
        raise ValueError(f"Unexpected {task.upper()} DSH session count")
    openings = dict(zip(handovers, sessions))
    namespace, tools = tools_for(task)
    specs = {f'{namespace}_{tool["name"]}': tool for tool in tools}
    archive = DshEvidence(root)
    with TemporaryDirectory(prefix="lwm-code-input-") as temp:
        public = Path(temp)
        session = sessions[0]
        for row in manifest["turns"]:
            turn = row["turn"]
            session = openings.get(turn, session)
            if row["session"] != session:
                raise ValueError(f"{task.upper()} session differs at shift {turn}")
            prompt = (root / "trace" / f"prompt-{turn}.txt").read_text(encoding="utf-8")
            if task == "c1":
                expected = workshop.release_turn(public, turn, PUBLIC_VARIANT, PUBLIC_SEED, 3, None, True)
                if prompt != expected or public_inputs(root / "snapshots" / str(turn)) != public_inputs(public):
                    raise ValueError(f"C1 public materials differ at shift {turn}")
            archive.verify_turn(turn, session, prompt, specs)


def grade(task, root):
    verify_archive(task, root)
    if task == "c1":
        from tasks.c1.settlement_grade import grade as settle

        return settle(root)
    if task == "c2":
        from tasks.c2.grade import grade as check_calendar

        return check_calendar(root)
    if task == "c3":
        from tasks.c3.wind.grade import grade as check_forecast

        return check_forecast(root)
    if task == "c4":
        from tasks.c4.grade import grade as check_arcade

        with mounted_temporary_directory(prefix=".arcade-review-", dir=root.parent) as review:
            return check_arcade(root, review / "evidence")
    raise ValueError(f"Unsupported code task {task}")

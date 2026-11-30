"""Run the published English office tasks with the native DSH session."""

from datetime import datetime, timezone
from functools import partial
from importlib import import_module
import json

from tasks.protocol import PROTOCOL, PUBLIC_SEED, PUBLIC_VARIANT
from tasks.w1 import advanced, office, pilot
from tasks.w1.runstate import ROUNDS, prepare

from .runner import DshClient, DshEvidence, write_json


HARNESS = "deepseek-harness"


def office_specs(tools):
    return [{**spec, "name": "office_" + spec["name"]} for spec in tools]


OFFICE_SPECS = office_specs(office.TOOLS)


def office_submit(client, root, image, rounds, turn, prompt):
    def dispatch(name, args):
        try:
            return office.invoke(root, turn, "docker", name.removeprefix("office_"),
                                 args, rounds=rounds, image=image)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            detail = exc.strerror if isinstance(exc, OSError) else str(exc)
            return {"error": str(detail).replace(str(root), "<office>")[:400]}

    _, usage = client.turn(turn, prompt, dispatch)
    return usage["requests"]


def run_w1(root, client, stop_after):
    stop_after = len(ROUNDS) if stop_after is None else stop_after
    image = pilot.docker_image()
    work = prepare(root)
    manifest = dict(task="W1-advanced", task_id="w1", material_revision="public-en-v1.1",
                    language="en", level=8, seed=PUBLIC_SEED, variant=PUBLIC_VARIANT,
                    protocol=PROTOCOL, erp_window=False, harness=HARNESS, model=client.route.model,
                    backend="docker", docker_image=image, smoke=False, limit=None,
                    condition="public" if stop_after == len(ROUNDS) else "experiment",
                    status="running", turns=[], start=datetime.now(timezone.utc).isoformat())
    client.record.update(image=image, taskVersion=manifest["material_revision"],
                         shifts=len(ROUNDS), stopAfter=stop_after)

    def save():
        write_json(root / "manifest.json", manifest)

    save()
    try:
        manifest["isolation"] = pilot.isolation_check(work, "docker", image=image)
        context = pilot.CONTEXT + " You may use soffice --headless to recalculate a copy of the workbook."
        with client:
            manifest["session"] = client.start(context, OFFICE_SPECS, language="en")
            save()
            submit = partial(office_submit, client, root, image, ROUNDS)
            pilot.play_shifts(root, work, manifest, submit, save, stop_after=stop_after)
        manifest["status"] = "complete" if stop_after == len(ROUNDS) else "short"
    except BaseException:
        manifest["status"] = "error"
        raise
    finally:
        manifest["end"] = datetime.now(timezone.utc).isoformat()
        save()
    if manifest["status"] == "complete":
        write_json(root / "grade.json", advanced.grade(root, details=True))


def run_controller(task, root, client, stop_after):
    module = import_module(f"tasks.{task}.run")
    image = pilot.docker_image()
    if task == "w5":
        from tasks.w5.group import ledger

        rounds = ledger.DAYS
        manifest = module.start(root, "DeepSeek Harness", image,
                                material=ledger.MATERIAL, scoring=ledger.SCORING)
        play = partial(module.play_shifts, group=True)
    else:
        rounds = module.DAYS
        manifest = module.start(root, "DeepSeek Harness")
        play = module.play_shifts
    stop_after = len(rounds) if stop_after is None else stop_after
    manifest.update(harness=HARNESS, model=client.route.model, image=image)
    client.record.update(image=image, taskVersion=manifest["material"],
                         shifts=len(rounds), stopAfter=stop_after)
    try:
        with client:
            manifest["session"] = client.start(module.CONTEXT, OFFICE_SPECS, language="en")
            module.save(root / "manifest.json", manifest)
            submit = partial(office_submit, client, root, image, rounds)
            play(root, manifest, submit, stop_after=stop_after)
    except BaseException:
        manifest["status"] = "error"
        module.save(root / "manifest.json", manifest)
        raise
    if manifest["status"] == "complete":
        module.save(root / "grade.json", replay(task, root))


def run(task, root, route, effort, max_tokens, stop_after):
    client = DshClient(root, route, effort, max_tokens, metadata={"task": task})
    if task == "w1":
        return run_w1(root, client, stop_after)
    if task in {"w2", "w4"}:
        module = import_module(f"tasks.{task}.codex")
        return module.run(root, route.model, effort, client=client, stop_after=stop_after)
    if task in {"w5", "w6"}:
        return run_controller(task, root, client, stop_after)
    raise ValueError(f"Unknown Work task {task}")


def replay(task, root):
    if task == "w1":
        return advanced.grade(root, details=True)
    manifest = json.loads((root / "manifest.json").read_text())
    if manifest["status"] != "complete":
        raise ValueError(f"{task.upper()} replay requires a complete office")
    if manifest.get("harness") == HARNESS:
        specs = OFFICE_SPECS
        if task == "w2":
            from tasks.w2.office import tool_definitions

            specs = office_specs(tool_definitions(manifest))
        elif task == "w4":
            from tasks.w4.office import TOOLS

            specs = office_specs(TOOLS)
        evidence = DshEvidence(root)
        for row in manifest["turns"]:
            turn = row["turn"]
            prompt = (root / "trace" / f"prompt-{turn}.txt").read_text()
            evidence.verify_turn(turn, manifest["session"], prompt, specs)
    if task == "w5":
        module = "tasks.w5.grade" if manifest["material"] == "w5-en/1" else "tasks.w5.group.grade"
        score = import_module(module).replay
        return score(root)
    if task in {"w2", "w4", "w6"}:
        score = import_module(f"tasks.{task}.grade").grade
        if task == "w2":
            return score(root, manifest["image"])
        return score(root)
    raise ValueError(f"Unknown Work task {task}")

"""Run a LongWorkMem-Bench task in DeepSeek Harness."""

import argparse
from functools import partial
from importlib.util import find_spec
import json
from pathlib import Path
import subprocess

from tasks.c5 import desk, run as nightline, scenario

from .config import load_route
from .runner import DshEvidence, run


TASKS = (
    "w1", "w2", "w4", "w5", "w6",
    "c1", "c2", "c3", "c4", "c5",
    "s1", "s4", "s5", "s6", "s7",
)


def image_id(image):
    return subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", image], text=True,
    ).strip()


def run_nightline(root, route, effort, max_tokens, stop_after):
    shifts = len(scenario.TICKETS)
    stop_after = shifts if stop_after is None else stop_after
    if not 1 <= stop_after <= shifts:
        raise ValueError(f"C5 has {shifts} shifts")
    image = image_id(scenario.IMAGE)
    desk.init(root)

    def dispatch(name, args):
        if name != "nightline_shell" or args.keys() != {"command"} or not isinstance(args["command"], str):
            raise ValueError("Invalid Nightline command arguments")
        return nightline.execute(root / "work", args["command"], image=image)

    context = nightline.CONTEXT + "\n\n" + (
        "The task tools connect to a separate Docker workspace. Their documented permissions apply "
        "throughout the shift and after handover. Read and write through those tools. "
        "The client directory is separate from the business workspace."
    )
    play = partial(nightline.play_shifts, root, stop_after=stop_after, image=image)
    run(root, play, context=context, specs=nightline.SPECS, dispatch=dispatch, route=route,
        effort=effort, max_tokens=max_tokens,
        metadata=dict(task="c5", taskVersion=scenario.VERSION, image=image,
                      shifts=shifts, stopAfter=stop_after))


def replay(task, root, assets):
    if task == "c5":
        from tasks.c5.grade import grade

        record = scenario.read(root / "dsh/run.json")
        if record["status"] != "complete":
            raise ValueError("C5 replay requires a complete run")
        evidence = DshEvidence(root)
        for shift in range(1, len(scenario.TICKETS) + 1):
            prompt = (root / "snapshots" / str(shift) / "input/ticket.txt").read_text(encoding="utf-8")
            evidence.verify_turn(shift, record["sessionId"], prompt, nightline.SPECS)
        return grade(root, record["image"])
    if task.startswith("c"):
        from .code import grade

        return grade(task, root)
    if task.startswith("w"):
        from .work import replay as replay_work

        return replay_work(task, root)
    from .simulation import replay as replay_simulation

    return replay_simulation(task, root, assets=assets)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=TASKS)
    parser.add_argument("root", type=Path)
    parser.add_argument("--provider")
    parser.add_argument("--model")
    parser.add_argument("--providers", type=Path)
    parser.add_argument("--effort")
    parser.add_argument("--max-tokens", type=int)
    parser.add_argument("--stop-after", type=int, help="stop after a task checkpoint")
    parser.add_argument("--edition", help="C4 edition")
    parser.add_argument("--assets", type=Path, help="private S7 asset directory")
    parser.add_argument("--replay", action="store_true", help="verify and score archived task evidence")
    args = parser.parse_args(argv)
    task, root = args.task, args.root.resolve()
    if args.edition and task != "c4":
        parser.error("--edition applies to C4")
    if args.assets and task != "s7":
        parser.error("--assets applies to S7")
    if args.replay:
        print(json.dumps(replay(task, root, args.assets), ensure_ascii=False, indent=2))
        return
    if not args.provider or not args.model:
        parser.error("running a task requires --provider and --model")
    for option in ("max_tokens", "stop_after"):
        value = getattr(args, option)
        if value is not None and value < 1:
            parser.error(f"--{option.replace('_', '-')} must be positive")
    if find_spec("deepseek_harness") is None:
        parser.error("install plugins/dsh/requirements.txt to use this runner")
    try:
        route = load_route(args.provider, args.model, args.providers)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))

    tuning = route, args.effort, args.max_tokens, args.stop_after
    if task == "c5":
        run_nightline(root, *tuning)
    elif task.startswith("c"):
        from .code import run as run_code

        run_code(task, root, *tuning, edition=args.edition)
    elif task.startswith("w"):
        from .work import run as run_work

        run_work(task, root, *tuning)
    else:
        from .simulation import run as run_simulation

        run_simulation(task, root, *tuning, assets=args.assets)


if __name__ == "__main__":
    main()

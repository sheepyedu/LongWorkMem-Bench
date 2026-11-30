"""Run a LongWorkMem-Bench task in DeepSeek Harness."""

import argparse
from functools import partial
from importlib.util import find_spec
from pathlib import Path
import subprocess

from tasks.c5 import desk, run as nightline, scenario

from .config import load_route
from .runner import run


def image_id(image):
    return subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", image], text=True,
    ).strip()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=("c5",))
    parser.add_argument("root", type=Path)
    parser.add_argument("--provider", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--providers", type=Path)
    parser.add_argument("--effort")
    parser.add_argument("--max-tokens", type=int)
    shifts = len(scenario.TICKETS)
    parser.add_argument("--stop-after", type=int, choices=range(1, shifts + 1), default=shifts)
    args = parser.parse_args(argv)
    if args.max_tokens is not None and args.max_tokens < 1:
        parser.error("--max-tokens must be positive")
    if find_spec("deepseek_harness") is None:
        parser.error("install plugins/dsh/requirements.txt to use this runner")
    try:
        route = load_route(args.provider, args.model, args.providers)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))

    root = args.root.resolve()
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
    play = partial(nightline.play_shifts, root, stop_after=args.stop_after, image=image)
    run(root, play, context=context, specs=nightline.SPECS, dispatch=dispatch, route=route,
        effort=args.effort, max_tokens=args.max_tokens,
        metadata=dict(task=args.task, taskVersion=scenario.VERSION, image=image,
                      shifts=shifts, stopAfter=args.stop_after))


if __name__ == "__main__":
    main()

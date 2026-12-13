"""Run or verify the optional DeepSeek Harness adapter for C5."""

import argparse
from importlib.util import find_spec
import json
from pathlib import Path

from .config import load_route
from .nightline import SHIFTS, replay, start


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=("c5",))
    parser.add_argument("root", type=Path)
    parser.add_argument("--provider")
    parser.add_argument("--model")
    parser.add_argument("--providers", type=Path)
    parser.add_argument("--effort")
    parser.add_argument("--max-tokens", type=int)
    parser.add_argument("--stop-after", type=int, choices=range(1, SHIFTS + 1), default=SHIFTS)
    parser.add_argument("--replay", action="store_true")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if args.replay:
        print(json.dumps(replay(root), ensure_ascii=False, indent=2))
        return
    if not args.provider or not args.model:
        parser.error("running C5 requires --provider and --model")
    if args.max_tokens is not None and args.max_tokens < 1:
        parser.error("--max-tokens must be positive")
    if find_spec("deepseek_harness") is None:
        parser.error("install plugins/dsh/requirements.txt for live runs")
    route = load_route(args.provider, args.model, args.providers)
    start(root, route, effort=args.effort, max_tokens=args.max_tokens, stop_after=args.stop_after)


if __name__ == "__main__":
    main()

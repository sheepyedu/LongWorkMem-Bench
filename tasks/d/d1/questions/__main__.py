"""List, open or run an individual staged 3D question."""

import argparse
import json
import os
from pathlib import Path

from tasks.codex_client import MODEL as CODEX_MODEL
from tasks.creation import desk
from tasks.creation.grading import checkpoint
from tasks.creation.run import prepare, run_control, run_live

from . import QUESTIONS, ROOT

PROVIDER = "volcengine-ark"
MODEL = "deepseek-v4-1-flash-261017"
PROVIDERS = ROOT / "ark.yml"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("list", "preview", "answer", "control"))
    parser.add_argument("question", nargs="?", choices=tuple(QUESTIONS))
    parser.add_argument("run", nargs="?", type=Path)
    parser.add_argument("--variant", choices=("A", "B", "single"))
    parser.add_argument("--harness", choices=("codex", "dsh", "claude-code"), default="codex")
    parser.add_argument("--model")
    parser.add_argument("--effort")
    parser.add_argument("--images", action="store_true", help="Enable visual tool responses during an answer run")
    parser.add_argument("--checkpoints", action="store_true", help="Grade every sealed window before releasing the next")
    parser.add_argument("--control", default="reference", help="Submission to use with the control action")
    parser.add_argument("--stop-after", type=int, help="Last window to attempt in an answer or control run")
    parser.add_argument("--prefix-run", type=Path, help="Run with the sealed predecessor for a one-window comparison")
    parser.add_argument("--start", type=int, help="Window to open with --prefix-run")
    parser.add_argument("--dotenv", type=Path, default=desk.REPO / ".env")
    args = parser.parse_args()
    if args.action == "list":
        for question in QUESTIONS.values():
            adapter = desk.suite(question.task)
            variant = getattr(adapter, "VARIANTS", ("A", "B"))[0]
            count = len(adapter.windows({"case": question.code, "variant": variant, "mode": "progressive"}))
            print(f"{question.code}\t{count} 轮\t{question.title}")
        return
    if not args.question or args.run is None:
        parser.error("Select a question and a fresh run directory")
    if args.stop_after is not None and args.stop_after < 1:
        parser.error("--stop-after must be positive")
    question = QUESTIONS[args.question]
    run = args.run.resolve()
    adapter = desk.suite(question.task)
    variants = getattr(adapter, "VARIANTS", ("A", "B"))
    if args.variant is not None and args.variant not in variants:
        parser.error(f"{question.code} only supports {', '.join(variants)}")
    config = dict(case=question.code, mode="progressive", backend="b0", variant=args.variant or variants[0])
    if args.images:
        config["images"] = True
    on_seal = checkpoint if args.checkpoints else None
    prefix = args.prefix_run.resolve() if args.prefix_run else None
    if args.start is not None and prefix is None:
        parser.error("--start needs --prefix-run")
    if prefix is not None:
        count = len(desk.suite(question.task).windows(config))
        start = args.start if args.start is not None else getattr(adapter, "ISOLATED_WINDOW", 8 if question.task == "d2" else count)
        config.update(mode="isolated-turn", start=start)
    if args.action == "preview":
        manifest = prepare(run, question.task, config, {"harness": "manual"}, prefix=prefix)
        with desk.lock(run):
            desk.release(run, manifest)
        result = dict(question=question.code, windows=manifest["windows"],
                      ticket=str(run / "work" / "input" / "ticket.md"), work=str(run / "work"))
    elif args.action == "control":
        if args.control not in desk.suite(question.task).CONTROLS:
            parser.error(f"Unknown control {args.control}")
        result = run_control(run, question.task, config | {"control": args.control},
                             stop_after=args.stop_after, prefix=prefix, on_seal=on_seal)
    elif args.harness == "codex":
        result = run_live(run, question.task, config, harness="codex", model=args.model or CODEX_MODEL,
                          effort=args.effort or "low", provider="codex-account",
                          stop_after=args.stop_after, prefix=prefix, on_seal=on_seal)
    elif args.harness == "claude-code":
        if not args.model:
            parser.error("--model is required with Claude Code")
        result = run_live(run, question.task, config, harness="claude-code", model=args.model,
                          effort=args.effort or "low", stop_after=args.stop_after,
                          prefix=prefix, on_seal=on_seal)
    else:
        from dotenv import dotenv_values

        if args.model and args.model != MODEL:
            parser.error(f"The Ark profile supports {MODEL}")
        key = dotenv_values(args.dotenv, interpolate=False).get("doubao_key")
        if not key:
            parser.error("Missing doubao_key in the selected .env file")
        os.environ["LWM_ARK_API_KEY"] = key
        result = run_live(
            run, question.task, config, harness="dsh", provider=PROVIDER,
            providers=PROVIDERS, model=MODEL, effort=args.effort, stop_after=args.stop_after,
            prefix=prefix, on_seal=on_seal,
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

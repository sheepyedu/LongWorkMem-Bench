"""Prepare, run, control or replay a single creative benchmark instance."""

import argparse
import json
import os
from pathlib import Path
import subprocess

from . import desk, live
from .grading import grade


def prepare(run, task, config, runtime, *, prefix=None, resolve_image=False):
    adapter = desk.suite(task)
    config = {key: value for key, value in config.items() if value is not None}
    if task in ("d1", "d2", "d3", "d4", "d5", "d6", "d7", "d8", "d9"):
        config.setdefault("backend", "b0")
    config.update(desk.image_config(adapter, config, pin=resolve_image))
    runtime = {
        **runtime,
        "tool_specs": live.specs(adapter, config),
        "context": live.CONTEXT,
        "base_3d_backend": config.get("backend") or "none",
        "images_pinned": resolve_image,
        "git_revision": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=desk.REPO, text=True, timeout=10
        ).strip(),
    }
    if getattr(adapter, "STAGED_MCP", False):
        if runtime["harness"] not in ("manual","control") and not config.get("images"):
            raise ValueError("This commission requires --images")
        runtime["window_tools"] = {window: adapter.tools(dict(config, turn=i))
                                   for i,window in enumerate(adapter.windows(config),1)}
        runtime["context"] = adapter.CONTEXT
    return desk.initialize(run, task, config, runtime, prefix)


def finish(run, manifest, outcome):
    manifest.update(status=outcome, ended_at=desk.stamp())
    desk.write(run / "manifest.json", manifest)
    desk.status(run, outcome)
    try:
        result = grade(run, manifest)
    except Exception as exc:
        desk.status(run, "failed", error_type=type(exc).__name__, detail=str(exc))
        raise
    desk.status(
        run, "scored" if result["valid"] else result["terminal_status"],
        valid=result["valid"], observed_points=result["observed_points"],
    )
    return result


def play(run, manifest, action, stop_after=None, on_seal=None):
    for index in manifest["targets"]:
        if stop_after is not None and index > stop_after:
            return "early_exit"
        prompt = desk.release(run, manifest)
        first_tool = live.tool_count(run) + 1
        activity = action(index, prompt) or {}
        activity.update(first_tool=first_tool, last_tool=live.tool_count(run))
        block = desk.seal(run, manifest, activity)
        if on_seal is not None:
            on_seal(run, manifest, block)
    return "complete"


def end_after_error(run, manifest, exc):
    outcome = "interrupted" if isinstance(exc, KeyboardInterrupt) else "failed"
    try:
        finish(run, manifest, outcome)
    except Exception as grading_error:
        exc.add_note(f"Partial grading also failed: {grading_error}")
    desk.status(run, outcome, error_type=type(exc).__name__, detail=str(exc))


def run_live(run, task, config, *, harness, model, effort="low", provider="deepseek-official",
             providers=None, max_tokens=None, request_cap=None, stop_after=None, prefix=None, on_seal=None):
    if task == "d6" and not config.get("images"):
        raise ValueError("D14 live runs require --images")
    if not model:
        raise ValueError("A live run requires a model")
    if config.get("control"):
        raise ValueError("Use the control subcommand for calibration submissions")
    if request_cap is not None and (request_cap < 1 or harness != "claude-code"):
        raise ValueError("An upstream request cap is supported by the Claude Code gateway")
    if harness == "codex" and provider == "deepseek-official":
        provider = "codex-account"
    runtime = dict(harness=harness, model=model, provider=provider, effort=effort,
                   max_tokens=max_tokens, request_cap=request_cap, stop_after=stop_after,
                   requires_images=(harness == "dsh" or task in ("d5", "d6", "d7", "d8")) and bool(config.get("images")))
    manifest = prepare(run, task, config, runtime, prefix=prefix, resolve_image=True)
    options = dict(providers=providers, max_tokens=max_tokens)
    with desk.lock(run):
        try:
            with live.TRANSPORTS[harness](run, manifest, options) as turn:
                def action(index, prompt):
                    live.confirm_release(run, manifest)
                    return turn(index, prompt)

                outcome = play(run, manifest, action, stop_after, on_seal)
        except live.BudgetStopped:
            outcome = "budget_stopped"
        except (Exception, KeyboardInterrupt) as exc:
            end_after_error(run, manifest, exc)
            raise
        return finish(run, manifest, outcome)


def run_control(run, task, config, *, stop_after=None, prefix=None, on_seal=None):
    adapter = desk.suite(task)
    name = config.get("control")
    if not name or not hasattr(adapter, "control"):
        raise ValueError("Select a named task control")
    manifest = prepare(run, task, config, {"harness": "control"}, prefix=prefix, resolve_image=True)
    with desk.lock(run):
        try:
            outcome = play(run, manifest, lambda index, _: adapter.control(
                run, desk.config_of(manifest), index
            ), stop_after, on_seal)
        except (Exception, KeyboardInterrupt) as exc:
            end_after_error(run, manifest, exc)
            raise
        return finish(run, manifest, outcome)


def command_config(args):
    general = {
        "command", "run", "task", "prefix_run", "harness", "provider", "providers",
        "model", "effort", "max_tokens", "request_cap", "reason", "stop_after", "tool_env_file",
    }
    return {key: str(value) if isinstance(value, Path) else value
            for key, value in vars(args).items() if key not in general and value is not None}


def main(task=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("preview", "init", "release", "seal", "finish",
                                            "control", "live", "replay", "serve"))
    parser.add_argument("run", type=Path, help=f"Run directory, typically under {desk.DATA}")
    if task is None:
        parser.add_argument("--task", required=True, choices=desk.TASKS)
        # Task extensions can add arguments for direct task entry points.
    else:
        parser.set_defaults(task=task)
    parser.add_argument("--mode", choices=("one-click", "progressive", "isolated-turn"), default="progressive")
    parser.add_argument("--variant", choices=getattr(desk.suite(task), "VARIANTS", ("A", "B"))
                        if task else ("A", "B", "single"))
    parser.add_argument("--start", type=int, default=getattr(desk.suite(task), "ISOLATED_WINDOW", 8) if task else 8, help="Window index for the isolated condition")
    parser.add_argument("--prefix-run", type=lambda path: Path(path).resolve())
    parser.add_argument("--case")
    parser.add_argument("--backend")
    parser.add_argument("--image", help="Preloaded participant Docker tag or ID")
    parser.add_argument("--control", help="Named calibration submission")
    parser.add_argument("--harness", choices=live.TRANSPORTS, default="codex")
    parser.add_argument("--model")
    parser.add_argument("--effort", default="low")
    parser.add_argument("--provider", default="deepseek-official")
    parser.add_argument("--providers", type=Path)
    parser.add_argument("--max-tokens", type=int)
    parser.add_argument("--images", action="store_true", help="Enable image tool responses with a compatible client")
    parser.add_argument("--request-cap", type=int, help="Experimental Claude Code gateway request cap")
    parser.add_argument("--stop-after", type=int, help="Experimental last window to attempt")
    parser.add_argument("--reason", choices=("early_exit", "budget_stopped", "interrupted"))
    parser.add_argument("--tool-env-file", type=Path, help=argparse.SUPPRESS)
    if task is not None:
        adapter = desk.suite(task)
        if hasattr(adapter, "add_options"):
            adapter.add_options(parser)
    args = parser.parse_args()
    if args.stop_after is not None and args.stop_after < 1:
        parser.error("The stopping window must be positive")
    run = args.run.resolve()
    config = command_config(args)
    if args.command == "serve":
        if args.tool_env_file:
            allowed = getattr(desk.suite(args.task), "TOOL_ENV", ())
            os.environ.update({key: value for key, value in desk.read(args.tool_env_file).items()
                               if key in allowed})
        live.serve(run, args.task)
        return
    if args.command in ("preview", "init"):
        manifest = prepare(run, args.task, config, {"harness": "manual"}, prefix=args.prefix_run)
        if args.command == "preview":
            with desk.lock(run):
                desk.release(run, manifest)
        result = dict(work=str(run / "work"), manifest=str(run / "manifest.json"),
                      released=manifest["turn"] if args.command == "preview" else None)
    elif args.command == "live":
        result = run_live(run, args.task, config, harness=args.harness, model=args.model,
                          effort=args.effort, provider=args.provider, providers=args.providers,
                          max_tokens=args.max_tokens, request_cap=args.request_cap,
                          stop_after=args.stop_after, prefix=args.prefix_run)
    elif args.command == "control":
        result = run_control(run, args.task, config, stop_after=args.stop_after, prefix=args.prefix_run)
    else:
        with desk.lock(run):
            manifest = desk.load(run, args.task)
            if args.command == "release":
                print(desk.release(run, manifest))
                return
            if args.command == "seal":
                result = desk.seal(run, manifest)
            elif args.command == "replay":
                result = grade(run, manifest)
            else:
                if manifest["status"] != "running":
                    raise ValueError("The run already has a terminal status")
                if not args.reason and manifest["sealed"] != manifest["targets"][-1]:
                    raise ValueError("Complete the remaining windows or record an early stop")
                result = finish(run, manifest, args.reason or "complete")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

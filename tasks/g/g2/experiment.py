"""Launch the full paired campaigns and the three-window memory experiment."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
from pathlib import Path
import subprocess
import sys

from tasks.creation import desk

from .suite import SCORE_EDITIONS

MODELS = {
    "terra": {"harness": "codex", "model": "gpt-6.1-terra", "effort": "high", "provider": "codex-account"},
    "deepseek": {"harness": "claude-code", "model": "deepseek-v4-1-flash-261017",
                 "effort": "high", "provider": "deepseek-official"},
}


def design(model_keys, screen_only=False):
    tasks = []
    if not screen_only:
        for variant in "AB":
            for family in model_keys:
                tasks.append((f"{family}-campaign-{variant.lower()}", family, variant, "continuous", False))
    for condition in ("continuous", "reset-with-notes", "gold"):
        for family in model_keys:
            tasks.append((f"{family}-screen-{condition}", family, "B", condition, True))
    return tasks


def launch(root, job, screen_bank="original", score_edition="frozen"):
    name, family, variant, condition, screen = job
    requested = MODELS[family]
    run = root / name
    argv = [sys.executable, "-m", "tasks.g.g2.run", "live", str(run), "--case", "campaign",
            "--variant", variant, "--session-condition", condition, "--score-edition", score_edition]
    for key, value in requested.items():
        argv += ["--" + key, value]
    if screen:
        argv += ["--screen", "--screen-bank", screen_bank]
    if family == "terra":
        argv.append("--images")
    env = dict(os.environ)
    if family == "terra":
        for key in ("CREATION_UPSTREAM_KEY", "CREATION_UPSTREAM_URL"):
            env.pop(key, None)
    else:
        for key in tuple(env):
            if key.lower() in ("http_proxy", "https_proxy", "all_proxy", "no_proxy"):
                env.pop(key)
    print(f"{name} | running", flush=True)
    with (root / f"{name}.log").open("x") as log:
        proc = subprocess.run(argv, cwd=desk.REPO, env=env, stdout=log, stderr=subprocess.STDOUT, check=False)
    grade = run / "grade.json"
    outcome = dict(status="no_grade", exit=proc.returncode)
    if grade.is_file():
        data = desk.read(grade)
        outcome.update(status=data["terminal_status"], valid=data["valid"], total=data["total"])
    print(f"{name} | {outcome}", flush=True)
    return name, outcome


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--acceptance", type=Path, required=True)
    parser.add_argument("--families", nargs="+", choices=MODELS, default=list(MODELS))
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--screen-only", action="store_true")
    parser.add_argument("--screen-bank", choices=("original", "combined"), default="original")
    args = parser.parse_args()
    proof = desk.read(args.acceptance)
    if proof["status"] != "accepted" or len(proof["offline"]) != 16 or len(proof["single_defect"]) != 16:
        parser.error("The complete offline acceptance receipt is required")
    edition = proof.get("scoring_edition", "frozen")
    if not isinstance(edition, str) or edition not in SCORE_EDITIONS:
        parser.error("The acceptance receipt specifies an unknown scoring edition")
    if args.screen_bank == "combined" and not proof.get("combined_screen", {}).get("valid"):
        parser.error("The combined input bank needs its own accepted control")
    if "deepseek" in args.families and any(not os.environ.get(key) for key in (
        "CREATION_UPSTREAM_KEY", "CREATION_UPSTREAM_URL",
    )):
        parser.error("Claude Code needs the authorized DeepSeek upstream configuration")
    root = args.root.resolve()
    root.mkdir(parents=True, mode=0o700)
    jobs = design(args.families, args.screen_only)
    desk.write(root / "experiment.json", {
        "models": MODELS, "paired_variant": "B", "request_cap": None, "seed": 17217,
        "acceptance_sha256": desk.file_digest(args.acceptance), "screen_bank": args.screen_bank,
        "score_edition": edition, "jobs": jobs,
    })
    results = {}
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = {pool.submit(launch, root, job, args.screen_bank, edition): job[0] for job in jobs}
        for future in as_completed(futures):
            try:
                name, result = future.result()
            except (OSError, ValueError) as exc:
                name, result = futures[future], {"status": "launcher_error", "detail": str(exc)}
            results[name] = result
            desk.write(root / "experiment-status.json", results)
    return int(any(not result.get("valid") for result in results.values()))


if __name__ == "__main__":
    raise SystemExit(main())

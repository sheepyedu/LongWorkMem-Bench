"""Run the canonical native campaign once for each selected harness and model."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
from pathlib import Path
import subprocess
import sys

from tasks.creation import desk

from . import acceptance, suite

MODELS = {
    "terra": {"harness": "codex", "model": "gpt-6.1-terra", "effort": "high", "provider": "codex-account"},
    "deepseek": {"harness": "claude-code", "model": "deepseek-v4-1-flash-261017",
                 "effort": "high", "provider": "deepseek-official"},
}


def design(model_keys):
    return [(f"{family}-campaign", family) for family in dict.fromkeys(model_keys)]


def launch(root, job):
    name, family = job
    requested = MODELS[family]
    run = root / name
    argv = [sys.executable, "-m", "tasks.g.g2.run", "live", str(run), "--case", "campaign", "--visual-frames"]
    for key, value in requested.items():
        argv += ["--" + key, value]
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
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    proof = desk.read(args.acceptance)
    if (proof["status"] != "accepted" or set(proof["offline"]) != {item[0] for item in acceptance.MATRIX} or
            set(proof["single_defect"]) != set(acceptance.controls.REPAIRS) or
            (proof.get("material_version"), proof.get("scoring_version")) != (suite.MATERIAL, suite.SCORING)):
        parser.error("The complete offline acceptance receipt is required")
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    if "deepseek" in args.families and any(not os.environ.get(key) for key in (
        "CREATION_UPSTREAM_KEY", "CREATION_UPSTREAM_URL",
    )):
        parser.error("Claude Code needs the authorized DeepSeek upstream configuration")
    root = args.root.resolve()
    root.mkdir(parents=True, mode=0o700)
    jobs = design(args.families)
    desk.write(root / "experiment.json", {
        "models": {key: MODELS[key] for _, key in jobs}, "canonical_variant": suite.DEFAULT_VARIANT,
        "request_cap": None, "seed": 17217, "scoring_version": suite.SCORING,
        "acceptance_sha256": desk.file_digest(args.acceptance), "jobs": jobs,
    })
    results = {}
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = {pool.submit(launch, root, job): job[0] for job in jobs}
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

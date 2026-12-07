"""Run the sealed continuous comparison using the two authorized providers."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
import subprocess
import sys
from types import SimpleNamespace

from tasks.w10.gateway import ENDPOINTS

from ..campaign import credentials
from ..common import load, save, system_disk
from ..native import IMAGE, KEYS
from .acceptance import admit
from .native import audit


def condition(args, family, key):
    run = args.output / f"{family}-continuous"
    executable = getattr(args, family)
    command = [sys.executable, "-m", "tasks.w16.long.native", family,
               str(args.case), str(executable), str(run), "--seal", str(args.seal),
               "--image", args.image, "--timeout", str(args.timeout)]
    if family == "codex":
        command += ["--catalog", str(args.catalog)]
    env = {k: v for k, v in os.environ.items() if k not in KEYS.values()}
    env[KEYS[family]] = key
    log = args.output / f"{family}-continuous.log"
    status = 1
    for retry in range(3):
        if retry and (status != 3 or not (run / "native-receipt.json").is_file()):
            break
        with log.open("ab") as output:
            launched = subprocess.run(command + (["--resume-incomplete"] if retry else []),
                                      env=env, stdout=output, stderr=subprocess.STDOUT)
        status = launched.returncode
        if status == 0:
            break
    result = {"family": family, "mode": "continuous", "exit": status}
    if (run / "journal.jsonl").is_file():
        observation = audit(args.case, run)
        save(run / "audit.json", observation, mode=0o600)
        result.update(score=observation["replayed_score"]["total"],
                      awards=[observation["replayed_score"]["initial_award"], observation["replayed_score"]["award"]],
                      filed=observation["seat"].get("rounds", []),
                      usage=observation["usage"], findings=len(observation["findings"]),
                      lines=sum(d["lines"] for d in observation["source_files"].values()))
    return result


def main():
    p = ArgumentParser()
    p.add_argument("case", type=system_disk)
    p.add_argument("seal", type=system_disk)
    p.add_argument("output", type=system_disk)
    p.add_argument("--codex", type=system_disk, required=True)
    p.add_argument("--claude", type=system_disk, required=True)
    p.add_argument("--catalog", type=system_disk, required=True)
    p.add_argument("--image", default=IMAGE)
    p.add_argument("--timeout", type=int, default=5400)
    p.add_argument("--private-input", action="store_true")
    args = p.parse_args()
    for family, prefix in (("codex", "OPENAI"), ("claude", "ARK")):
        executable = getattr(args, family)
        admit(SimpleNamespace(case=args.case, seal=args.seal, family=family, mode="continuous",
                              executable=executable, catalog=args.catalog if family == "codex" else None, image=args.image))
        endpoint, model = ENDPOINTS[family]
        if os.getenv(prefix + "_BASE_URL", endpoint).rstrip("/") != endpoint or os.getenv(prefix + "_MODEL", model) != model:
            raise RuntimeError("The environment is inconsistent with the authorized provider and model")
    keyring = credentials(args.private_input, KEYS)
    args.output.mkdir(parents=True, exist_ok=False)
    results = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {pool.submit(condition, args, family, key): family for family, key in keyring.items()}
        for job in as_completed(jobs):
            try:
                observed = job.result()
            except (OSError, RuntimeError, ValueError, KeyError) as exc:
                observed = {"exit": 1, "error_type": type(exc).__name__}
            results[jobs[job]] = observed
            save(args.output / "campaign-summary.json", results, mode=0o600)
            print(json.dumps({jobs[job]: observed}, ensure_ascii=False), flush=True)
    return 0 if len(results) == len(KEYS) and all(row.get("exit") == 0 for row in results.values()) else 3


if __name__ == "__main__":
    raise SystemExit(main())

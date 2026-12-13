"""Launch sealed native conditions and audit each complete history."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import termios
from types import SimpleNamespace

from tasks.w10.gateway import ENDPOINTS

from .acceptance import admit
from .audit import audit
from .common import system_disk, save
from .native import IMAGE, KEYS


CONDITIONS = tuple((family, mode) for mode in ("continuous", "reset") for family in KEYS)


@contextmanager
def private_input():
    fd = sys.stdin.fileno()
    previous = termios.tcgetattr(fd) if os.isatty(fd) else None
    if previous:
        muted = previous[:]
        muted[3] &= ~termios.ECHO
        termios.tcsetattr(fd, termios.TCSANOW, muted)
    try:
        yield
    finally:
        if previous:
            termios.tcsetattr(fd, termios.TCSANOW, previous)


def credentials(read_private, families):
    if read_private:
        with private_input():
            print("Awaiting authorized provider credentials on the controller input.", flush=True)
            try:
                supplied = json.loads(sys.stdin.buffer.readline(8192))
            except (UnicodeError, ValueError) as exc:
                raise RuntimeError("The controller credential envelope is invalid") from exc
    else:
        supplied = os.environ
    keyring = {family: supplied.get(KEYS[family], "") for family in families}
    if not all(isinstance(value, str) and len(value) > 24 for value in keyring.values()):
        raise RuntimeError("All selected provider credentials are required in the trusted controller")
    return keyring


def run_condition(args, target, family, mode, key):
    folder = target / f"{family}-{mode}"
    executable = args.codex if family == "codex" else args.claude
    base = [sys.executable, "-m", "tasks.w16.native", family, str(args.case), str(executable), str(folder),
            "--seal", str(args.seal), "--image", args.image, "--mode", mode, "--timeout", str(args.timeout)]
    if family == "codex":
        base += ["--catalog", str(args.catalog)]
    environment = {name: value for name, value in os.environ.items() if name not in KEYS.values()}
    environment[KEYS[family]] = key
    log = target / f"{family}-{mode}.log"
    with log.open("wb") as output:
        result = subprocess.run(base, env=environment, stdout=output, stderr=subprocess.STDOUT)
    summary = {"family": family, "mode": mode, "exit": result.returncode, "score": None, "usage": {}, "findings": 0}
    if (folder / "journal.jsonl").is_file():
        review = audit(args.case, folder)
        save(folder / "audit.json", review, mode=0o600)
        summary.update({"score": review["replayed_score"]["total"], "usage": review["usage"],
                        "findings": len(review["findings"]), "accepted_rounds": review["seat"].get("rounds", ()),
                        "lines": sum(x["lines"] for x in review["source_files"].values())})
    return summary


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
    p.add_argument("--condition", action="append", choices=[f"{family}-{mode}" for family, mode in CONDITIONS],
                   help="repeat a named condition from a previously completed offline acceptance")
    a = p.parse_args()
    selected = set(a.condition or ())
    conditions = tuple((family, mode) for family, mode in CONDITIONS if not selected or f"{family}-{mode}" in selected)
    families = dict.fromkeys(family for family, _ in conditions)
    for family, mode in conditions:
        args = SimpleNamespace(case=a.case, seal=a.seal, family=family, mode=mode,
                               executable=getattr(a, family), catalog=a.catalog if family == "codex" else None,
                               image=a.image)
        admit(args)
    for family, prefix in (("codex", "OPENAI"), ("claude", "ARK")):
        if family not in families:
            continue
        endpoint, model = ENDPOINTS[family]
        if os.getenv(prefix + "_BASE_URL", endpoint).rstrip("/") != endpoint or os.getenv(prefix + "_MODEL", model) != model:
            raise RuntimeError("The controller endpoint or model differs from the requested benchmark configuration")
    keyring = credentials(a.private_input, families)
    a.output.mkdir(parents=True, exist_ok=False)
    results = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {pool.submit(run_condition, a, a.output, family, mode, keyring[family]): f"{family}-{mode}"
                for family, mode in conditions}
        for job in as_completed(jobs):
            try:
                results[jobs[job]] = job.result()
            except (OSError, ValueError, RuntimeError, KeyError) as exc:
                results[jobs[job]] = {"status": "error", "error_type": type(exc).__name__}
            print(json.dumps({jobs[job]: results[jobs[job]]}, ensure_ascii=False), flush=True)
            save(a.output / "campaign-summary.json", results, mode=0o600)
    return 0 if all(item.get("exit") == 0 for item in results.values()) else 3


if __name__ == "__main__":
    raise SystemExit(main())

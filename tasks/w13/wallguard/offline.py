"""Build and verify a WallGuard candidate freeze without using provider credentials."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from .baselines import RANGES, run_baseline
from .corpus import CHAINS, build
from .corpus_gate import measure
from .docker_runner import evaluate_offline
from .dispatch_packet import render
from .native import Client
from .native_preflight import run as preflight
from .session import encode
from .scenario import make_session

IMAGE_NAMES = {role: f"w13-wallguard-long-{role}:dev" for role in ("participant", "evaluator")}
O200K_VOCAB_SHA256 = "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d"
O200K_URL = "https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken"


def _run(*args):
    result = subprocess.run(args, capture_output=True, check=True, timeout=120)
    return result.stdout


def git_hash():
    return _run("git", "rev-parse", "HEAD").decode().strip()


def image_ids():
    return {role: _run("docker", "image", "inspect", "--format", "{{.Id}}", name).decode().strip()
            for role, name in IMAGE_NAMES.items()}


def checked_tokenizer(vocabulary, output):
    data = vocabulary.read_bytes()
    if hashlib.sha256(data).hexdigest() != O200K_VOCAB_SHA256:
        raise ValueError("Invalid offline o200k_base vocabulary.")
    cache = output / "tokenizer-cache"
    cache.mkdir()
    (cache / hashlib.sha1(O200K_URL.encode()).hexdigest()).write_bytes(data)
    import tiktoken

    previous = os.environ.get("TIKTOKEN_CACHE_DIR")
    os.environ["TIKTOKEN_CACHE_DIR"] = str(cache)
    try:
        return tiktoken.get_encoding("o200k_base")
    finally:
        if previous is None:
            del os.environ["TIKTOKEN_CACHE_DIR"]
        else:
            os.environ["TIKTOKEN_CACHE_DIR"] = previous


def _write(path, data):
    path.write_bytes(encode(data))


def verify(output, vocabulary, bin_dir):
    if _run("git", "status", "--porcelain", "--untracked-files=normal").strip():
        raise RuntimeError("Freeze requires a clean worktree.")
    output.mkdir(parents=True, mode=0o700)
    initial_commit = git_hash()
    tests = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                           check=True, capture_output=True)
    (output / "unit-tests.txt").write_bytes(tests.stdout + tests.stderr)
    encoding = checked_tokenizer(vocabulary, output)
    manifest_sha = build(output / "corpus")
    repeated_sha = build(output / "reproduction")
    if manifest_sha != repeated_sha:
        raise RuntimeError("Corpus manifest failed reproduction.")
    manifest_path = output / "corpus" / "release-manifest.json"
    corpus = measure(output / "corpus" / "body", json.loads(manifest_path.read_bytes()),
                     encoding.encode_ordinary, CHAINS)
    inherited = corpus["metrics"]["tokens_by_round"][0]
    if not 300_000 <= inherited <= 390_000:
        corpus["failures"].append("Inherited corpus token count is outside the required interval.")
    session = make_session()
    dispatch_tokens = []
    for number in range(1, len(session.rounds) + 1):
        session.open_round()
        dispatch_tokens.append(len(encoding.encode_ordinary(render(session))))
        session.submit(encode({"round": number, "actions": []}))
        session.advance()
    corpus["metrics"]["dispatch_tokens"] = dispatch_tokens
    if not 12_000 <= min(dispatch_tokens) or max(dispatch_tokens) > 20_000:
        corpus["failures"].append("Dispatch packets fell outside their token interval.")
    _write(output / "corpus-gates.json", corpus)
    if corpus["failures"]:
        raise RuntimeError("Corpus gate failed.")

    roles = {}
    for role, image in IMAGE_NAMES.items():
        with (output / f"{role}-build.log").open("wb") as log:
            subprocess.run(["docker", "build", "--network=none", "--target", role, "-t", image, "."],
                           check=True, stdout=log, stderr=subprocess.STDOUT, timeout=120)
        raw = _run("docker", "run", "--pull", "never", "--rm", "--network", "none", "--read-only",
                   image, "python", "/opt/probe.py", role)
        roles[role] = json.loads(raw)

    baselines = {}
    journal_directory = output / "baseline-journals"
    journal_directory.mkdir()
    for name, (floor, ceiling) in RANGES.items():
        result, session = run_baseline(name)
        container = evaluate_offline(session.events)
        snapshot_matches = encode(container["snapshot"]) == encode(session.snapshot())
        baselines[name] = {**result, "within_range": floor <= float(result["total"]) <= ceiling,
                           "replay_error": "0.00" if result == container["score"] and snapshot_matches else None,
                           "container_resource": container["resource"]}
        _write(journal_directory / f"{name}.json", session.events)
    _write(output / "baselines.json", baselines)
    if any(not row["within_range"] or row["replay_error"] is None for row in baselines.values()):
        raise RuntimeError("Offline baseline or replay gate failed.")

    clients = []
    for family, model in (("codex", "gpt-6.1-terra"), ("claude", "deepseek-v4-1-flash-261017")):
        executable = (bin_dir / family).absolute()
        result = preflight(Client(family, executable, model), output / "preflight" / family)
        result["version"] = _run(str(executable), "--version").decode().strip()
        clients.append(result)
    if initial_commit != git_hash() or _run("git", "status", "--porcelain").strip():
        raise RuntimeError("The worktree changed during validation.")
    summary = {"commit": initial_commit, "manifest_sha256": manifest_sha, "images": image_ids(),
               "roles": roles, "clients": clients, "tokenizer": "o200k_base"}
    _write(output / "freeze.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--vocabulary", required=True, type=Path)
    parser.add_argument("--bin-dir", required=True, type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    print(json.dumps(verify(args.output.resolve(), args.vocabulary.resolve(), args.bin_dir.resolve())))


if __name__ == "__main__":
    main()

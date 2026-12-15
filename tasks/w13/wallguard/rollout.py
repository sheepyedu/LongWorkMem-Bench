"""Launch a single guarded native rollout and archive its auditable artifacts."""

import argparse
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from .dispatch_packet import render
from .docker_runner import evaluate_offline, initialize_workspace, read_commit
from .gateway import Gateway, Upstream, anthropic_base
from .native import Client
from .offline import git_hash, image_ids
from .participant import instructions
from .protocol import SyntaxError
from .scenario import make_session
from .session import encode
from .tool_bridge import ToolBridge, serve


def _settings(family):
    if family == "codex":
        return (Upstream(os.environ["OPENAI_BASE_URL"], os.environ["OPENAI_MODEL"], "responses"),
                os.environ.pop("OPENAI_API_KEY"))
    endpoint = anthropic_base(os.environ["ARK_BASE_URL"])
    return (Upstream(endpoint, os.environ["ARK_MODEL"], "messages"), os.environ.pop("ARK_API_KEY"))


def _validate_freeze(freeze, client):
    data = json.loads((freeze / "freeze.json").read_bytes())
    commit = git_hash()
    if commit != data["commit"] or subprocess.check_output(
        ["git", "status", "--porcelain", "--untracked-files=normal"],
    ).strip():
        raise RuntimeError("Run from the exact clean offline freeze commit.")
    if image_ids() != data["images"]:
        raise RuntimeError("Offline role images differ from the validated images.")
    manifest = (freeze / "corpus" / "release-manifest.json").read_bytes()
    if hashlib.sha256(manifest).hexdigest() != data["manifest_sha256"]:
        raise RuntimeError("Frozen corpus manifest changed.")
    version = subprocess.check_output([str(client.executable), "--version"], text=True).strip()
    matches = [item for item in data["clients"] if item["client"] == client.family
               and item["version"] == version and item["successful_rounds"] >= 2]
    if not matches:
        raise RuntimeError("Installed client version has not passed the offline preflight.")
    return data, version


def _write(path, data):
    path.write_bytes(encode(data))


def run(family, executable, freeze, output):
    upstream, key = _settings(family)
    client = Client(family, executable, upstream.model)
    manifest, version = _validate_freeze(freeze, client)
    output.mkdir(parents=True, exist_ok=False, mode=0o700)
    session = make_session()
    gateway = Gateway(upstream, key, output / "wire", lambda: session.round_number)
    # The CLI runs in an empty host directory, with only a scoped bridge and a
    # disposable client token. All model-generated shell runs are separate.
    report = {"client": family, "version": version, "model": client.model,
              "commit": manifest["commit"], "manifest_sha256": manifest["manifest_sha256"], "rounds": []}
    _write(output / "run.json", report)
    started = time.monotonic()
    try:
        with TemporaryDirectory(prefix="w13-") as directory, gateway.serve() as endpoint:
            private = Path(directory)
            writable = private / "writable"
            initialize_workspace(writable)
            workdir = private / "client"
            workdir.mkdir()
            user_state = output / "native-state"
            user_state.mkdir(mode=0o700)
            socket = private / "desk.sock"
            bridge = ToolBridge(session, private / "rounds", writable, output / "tool-events.jsonl")
            with serve(socket, bridge):
                session_id = None
                for number in range(1, len(session.rounds) + 1):
                    bridge.open_round()
                    prompt = instructions(number) + render(session)
                    stem = output / f"round-{number}"
                    stem.with_suffix(".prompt").write_text(prompt)
                    round_started = time.monotonic()
                    code, session_id = client.run(endpoint, gateway.local_token, socket, workdir,
                                                  user_state, prompt, stem, session_id)
                    status = "submitted"
                    if code != 0 or not session_id:
                        provider_errors = gateway.errors_during_round(number)
                        failure = {"round": number, "client_exit": code, "provider_errors": provider_errors}
                        if session.phase != "committed" or (not session_id and number < len(session.rounds)):
                            report["failure"] = failure
                            raise RuntimeError(f"Native client failed in round {number}.")
                        report.setdefault("post_commit_client_errors", []).append(failure)
                    if session.phase != "committed":
                        try:
                            session.submit(read_commit(writable, number))
                            status = "file_intake"
                        except (SyntaxError, OSError, ValueError):
                            status = "omission"
                            session.submit(encode({"round": number, "actions": []}))
                    report["rounds"].append({"round": number, "intake": status, "session_id": session_id,
                                             "seconds": round(time.monotonic() - round_started, 3)})
                    if status != "omission":
                        stem.with_suffix(".commit.json").write_bytes(read_commit(writable, number))
                    session.advance()
                    _write(output / "run.json", report)
                    _write(output / "journal.json", session.events)
            audit = evaluate_offline(session.events)
            _write(output / "frozen-evaluation.json", audit)
            report["score"] = audit["score"]
    finally:
        report["elapsed_seconds"] = round(time.monotonic() - started, 3)
        report["wire_requests"] = gateway.count
        _write(output / "journal.json", session.events)
        _write(output / "run.json", report)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("family", choices=("codex", "claude"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--freeze", required=True, type=Path)
    parser.add_argument("--executable", required=True, type=Path)
    args = parser.parse_args()
    result = run(args.family, args.executable.absolute(), args.freeze.resolve(), args.output.resolve())
    print(json.dumps(result))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Optional D16 PATH shim for the native Codex CLI on the signed-in host.

Select streaming HTTP Responses so that the native transport can report JSON
bodies. Retain only outbound inference bodies, never authentication traffic,
headers or raw diagnostics. The parent client records stderr under trace/.
"""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


def body(line):
    plain = re.sub(r"\x1b\[[0-9;]*m", "", line)
    match = re.search(
        r"codex_http_client::transport: POST to [^ ]+/responses(?:/compact)?[?]?[^ ]*: (\{.*\})$",
        plain,
    )
    if not match:
        return None
    try:
        value = json.loads(match[1])
    except ValueError:
        return None
    if isinstance(value, dict) and "model" in value and "input" in value:
        return match[1]
    return None


def main():
    search = [
        d
        for d in os.get_exec_path()
        if (Path(d) / "codex").resolve() != Path(__file__).resolve()
    ]
    binary = shutil.which("codex", path=os.pathsep.join(search))
    if not binary:
        raise SystemExit("Native Codex CLI is missing")
    args = [binary, *sys.argv[1:]]
    if "app-server" not in args:
        os.execv(binary, args)
    if not any("model_provider=" in a for a in args):
        args.extend(
            [
                "-c",
                'model_provider="d16"',
                "-c",
                'model_providers.d16={name="OpenAI",requires_openai_auth=true,wire_api="responses",supports_websockets=false}',
            ]
        )
    env = dict(os.environ, RUST_LOG="codex_http_client::transport=trace")
    proc = subprocess.Popen(
        args, stderr=subprocess.PIPE, env=env, text=True, errors="replace"
    )
    with proc.stderr as stream:
        for line in stream:
            request = body(line)
            if request is not None:
                print(request, file=sys.stderr, flush=True)
    raise SystemExit(proc.wait())


if __name__ == "__main__":
    main()

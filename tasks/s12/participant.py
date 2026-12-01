"""One isolated native app-server with an internal, endpoint-only provider bridge."""

from contextlib import ExitStack
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
from threading import Thread
from tasks.codex_client import Client
from .provider_trace import Inputs


def docker(*args, **kwargs):
    return subprocess.run(["docker", *args], check=True, **kwargs)


class IsolatedClient(Client):
    def __init__(self, run, network, native, relay, remote, effort="low"):
        super().__init__(
            run,
            "gpt-6.1-terra",
            effort,
            provider_url="http://provider:8788/v1",
            single_agent=True,
        )
        self.network, self.native, self.relay, self.remote = (
            network,
            native,
            relay,
            remote,
        )

    def __enter__(self):
        self.resources = ExitStack()
        try:
            docker(
                "network",
                "create",
                "--internal",
                self.network,
                stdout=subprocess.DEVNULL,
            )
            self.resources.callback(
                docker, "network", "rm", self.network, stdout=subprocess.DEVNULL
            )
            shared = [
                "--read-only",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges",
                "--user",
                "65534:65534",
            ]
            relay_name = self.network + "-provider"
            cmd = [
                "docker",
                "run",
                "--rm",
                "-i",
                "--name",
                relay_name,
                "--network",
                self.network,
                "--network-alias",
                "provider",
                *shared,
                self.relay,
            ]
            self.bridge = subprocess.Popen(
                cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE
            )
            self.resources.callback(self.stop_bridge, relay_name)
            self.provider_error = None
            thread = Thread(target=self.serve, daemon=True)
            thread.start()
            bindir = Path(self.resources.enter_context(tempfile.TemporaryDirectory()))
            shim = bindir / "codex"
            real = shutil.which("docker")
            context = subprocess.check_output(
                [real, "context", "show"], text=True
            ).strip()
            endpoint = subprocess.check_output(
                [
                    real,
                    "context",
                    "inspect",
                    context,
                    "--format",
                    "{{.Endpoints.docker.Host}}",
                ],
                text=True,
            ).strip()
            args = [
                real,
                "--host",
                endpoint,
                "run",
                "--rm",
                "-i",
                "--network",
                self.network,
                *shared,
                "--tmpfs",
                "/seat/client:rw,nosuid,nodev,uid=65534,gid=65534,mode=0700",
                "--tmpfs",
                "/tmp:rw,nosuid,nodev",
                "-e",
                "OPENAI_API_KEY=local-bridge",
                self.native,
            ]
            native_flags = [
                "-c",
                'model_catalog_json="/etc/s12-model-catalog.json"',
                "--disable",
                "code_mode",
                "--disable",
                "code_mode_only",
                "--disable",
                "code_mode_host",
                "--disable",
                "multi_agent_v2_dynamic_tools",
            ]
            shim.write_text(
                "#!/bin/sh\nexec "
                + shlex.join(args)
                + ' "$@" '
                + shlex.join(native_flags)
                + "\n"
            )
            shim.chmod(0o700)
            # The inherited client supplies the native flags; its cwd is
            # translated to the empty directory inside the separate container.
            oldpath = os.environ["PATH"]
            placeholder = os.environ.get("OPENAI_API_KEY")
            os.environ["PATH"] = str(bindir) + os.pathsep + oldpath
            os.environ["OPENAI_API_KEY"] = "local-bridge"
            try:
                result = super().__enter__()
                self.desk = "/seat/desk"
                return result
            finally:
                os.environ["PATH"] = oldpath
                if placeholder is None:
                    os.environ.pop("OPENAI_API_KEY", None)
                else:
                    os.environ["OPENAI_API_KEY"] = placeholder
        except BaseException:
            self.resources.close()
            raise

    def serve(self):
        provider = (Path(__file__).parent / "native" / "provider.py").read_text()
        envfile = os.environ.get("S12_REMOTE_ENV_FILE")
        source = ("set -a; . " + shlex.quote(envfile) + "; set +a; ") if envfile else ""
        remote_script = source + "exec python3 -c " + shlex.quote(provider)
        trace = self.run / "trace" / "upstream.jsonl"
        try:
            with (
                trace.open("x", buffering=1) as audit,
                Inputs(self.run / "trace") as inputs,
            ):
                for i, line in enumerate(self.bridge.stdout):
                    packet = json.loads(line)
                    inputs.record(packet, i)
                    path = packet["path"]
                    print(
                        json.dumps({"index": i, "event": "attempt", "path": path}),
                        file=audit,
                    )
                    p = subprocess.Popen(
                        ["ssh", "-o", "BatchMode=yes", self.remote, remote_script],
                        stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE,
                    )
                    p.stdin.write(line)
                    p.stdin.close()
                    first = p.stdout.readline()
                    if not first:
                        p.wait()
                        raise RuntimeError(
                            "Credential host closed before sending response headers"
                        )
                    head = json.loads(first)
                    print(
                        json.dumps(
                            {"index": i, "event": "headers", "path": path, **head}
                        ),
                        file=audit,
                    )
                    self.bridge.stdin.write(first)
                    self.bridge.stdin.flush()
                    for chunk in p.stdout:
                        metadata = json.loads(chunk)
                        if metadata.get("done"):
                            print(
                                json.dumps(
                                    {
                                        "index": i,
                                        "event": "end",
                                        "path": path,
                                        **metadata,
                                    }
                                ),
                                file=audit,
                            )
                        self.bridge.stdin.write(chunk)
                        self.bridge.stdin.flush()
                    p.stdout.close()
                    if p.wait():
                        raise RuntimeError("Credential host interrupted the response")
        except (OSError, ValueError, RuntimeError) as exc:
            self.provider_error = str(exc)
            if self.bridge.poll() is None:
                self.bridge.terminate()

    def stop_bridge(self, name):
        subprocess.run(
            ["docker", "rm", "-f", name],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.bridge.wait(timeout=15)
        self.bridge.stdin.close()
        self.bridge.stdout.close()

    def __exit__(self, *exc):
        try:
            super().__exit__(*exc)
        finally:
            self.resources.close()

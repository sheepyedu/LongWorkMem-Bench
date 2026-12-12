"""Three business tools exposed to Claude Code over MCP stdio.

The host service never executes agent commands directly. The shell sees a
read-only office and three writable folders, with no upstream credentials.
"""
import contextlib
import json
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys
import tempfile

from .mail import act

IMAGE = "longworkmem-office:1"
WRITABLE = ("out", "notes", "scratch")
SHELL_TIMEOUT = 60


def shell(work: Path, command: str, backend: str, *, writable=WRITABLE, timeout=SHELL_TIMEOUT,
          image=None, mount="/office", check_runtime=False, runtime_roots=(),
          memory="640m", pids=96, tmpfs="128m", image_platform=None, container_prefix=None) -> dict:
    if not isinstance(command, str) or not command or len(command) > 100_000:
        raise ValueError("Expected a shell command up to 100,000 characters")
    work = work.resolve(strict=True)
    if any((work / name).is_symlink() for name in writable):
        raise ValueError("Invalid writable directory")
    if backend == "docker":
        argv = ["docker", "run", "--rm", "--pull=never", "--network", "none", "--read-only", "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges", "--pids-limit", str(pids), "--memory", memory,
                "--user", f"{os.getuid()}:{os.getgid()}", "--tmpfs", f"/tmp:rw,nosuid,nodev,size={tmpfs}",
                "-e", f"HOME={mount}/notes", "-e", "PYTHONDONTWRITEBYTECODE=1",
                "-v", f"{work}:{mount}:ro", "-w", mount]
        if container_prefix:
            from uuid import uuid4
            argv.extend(("--name", f"{container_prefix}-{uuid4().hex}"))
        if image_platform:
            argv.extend(("--platform", image_platform))
        for name in writable:
            argv.extend(["-v", f"{work / name}:{mount}/{name}:rw"])
        argv.extend([image or os.getenv("W1_OFFICE_IMAGE_ID") or IMAGE, "/bin/sh", "-c", command])
        environment = os.environ.copy()
    elif backend == "seatbelt" and platform.system() == "Darwin":
        literal = json.dumps
        roots = ["/bin", "/sbin", "/usr/bin", "/usr/sbin", "/usr/lib", "/usr/share", "/System",
                 "/Library/Apple", "/private/var/select", "/private/etc/apache2/mime.types", str(Path(sys.base_prefix).resolve()), str(Path(sys.prefix).resolve()), str(work)]
        roots = sorted(set(roots) | set(runtime_roots))
        rules = ["(version 1)", "(deny default)", '(import "system.sb")', "(allow process-exec process-fork)",
                 "(allow sysctl-read)", "(allow file-read-metadata)",
                 '(allow file-read* (literal "/dev/null") (literal "/dev/urandom") (literal "/dev/random"))',
                 '(allow file-write* (literal "/dev/null"))',
                 '(allow mach-lookup (global-name "com.apple.system.logger") (global-name "com.apple.system.opendirectoryd.libinfo"))',
                 "(allow file-read* " + " ".join("(subpath " + literal(p) + ")" for p in roots) + ")",
                 "(allow file-write* " + " ".join("(subpath " + literal(str(work / x)) + ")" for x in writable) + ")"]
        argv = ["/usr/bin/sandbox-exec", "-p", "\n".join(rules), "/bin/zsh", "-f", "-c", command]
        environment = {"PATH": str(Path(sys.executable).parent) + ":/usr/bin:/bin:/usr/sbin",
                       "HOME": str(work / "notes"), "TMPDIR": str(work / "scratch"),
                       "TMPPREFIX": str(work / "scratch/sh"), "LANG": "en_US.UTF-8", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONNOUSERSITE": "1"}
    else:
        raise ValueError("Select docker, or seatbelt on macOS")
    with tempfile.TemporaryDirectory(prefix=(container_prefix or "office") + "-command-") as custody, tempfile.TemporaryFile() as output:
        cid = Path(custody) / "cid"
        if backend == "docker":
            argv[2:2] = ["--cidfile", str(cid)]
        proc = subprocess.Popen(argv, cwd=work, stdout=output, stderr=subprocess.STDOUT, env=environment,
                                stdin=subprocess.DEVNULL, start_new_session=True)
        try:
            status = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            status = 124
        finally:
            # Prevent a shell background job from mutating a later business turn.
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
            if backend == "docker" and status == 124 and cid.exists():
                subprocess.run(["docker","rm","-f",cid.read_text().strip()],env=environment,
                               stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=20)
        cid_created = cid.exists()
        length = output.tell()
        output.seek(0)
        content = output.read(24_000).decode(errors="replace")
    if check_runtime and backend == "docker" and status == 125 and not cid_created:
        raise RuntimeError("Docker could not start the sandbox: " + content[:600])
    if length > 24_000:
        content += (f"\n[Output truncated: showing 24000 of {length} bytes. "
                    "Redirect long output to a file in scratch/ and read it in smaller sections.]")
    return {"status": status, "output": content}


def tool(name, description, entries):
    return {"name": name, "description": description, "inputSchema": {"type": "object",
            "properties": {k: {"type": "string", "description": v} for k, v in entries.items()},
            "required": list(entries), "additionalProperties": False}}


TOOLS = [tool("shell", "Run a shell command at the department drive root. Python 3 and openpyxl are available. Read input/ and inbox/; write out/, notes/ and scratch/. Each command starts a new process; files persist.", {"command": "shell command"}),
         *[tool(name, desc, {"recipient": "One internal email address", "attachment": "Drive-relative attachment path including the out/ prefix, for example out/invoice.csv", "subject": "Email subject"})
           for name, desc in [("draft", "Save an internal email draft with its attachment and return its draft ID."),
                              ("deliver", "Deliver an internal email with its attachment and return the receipt. Each call sends one email.")]]]


def serve(run: Path, turn: int, backend: str, *, rounds=None) -> None:
    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue
        response = {"jsonrpc": "2.0", "id": request["id"]}
        method = request.get("method")
        try:
            if method == "initialize":
                result = {"protocolVersion": request["params"]["protocolVersion"], "capabilities": {"tools": {}},
                          "serverInfo": {"name": "office", "version": "1.0"}}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                params = request["params"]
                name, args = params["name"], params["arguments"]
                if name == "shell":
                    value = shell(run / "work", args["command"], backend)
                elif name in ("draft", "deliver"):
                    value = {"receipt": act(run, turn, name, **args, **({"rounds": rounds} if rounds is not None else {}))}
                else:
                    raise ValueError("Unknown business tool")
                result = {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False)}]}
            elif method == "ping":
                result = {}
            else:
                response["error"] = {"code": -32601, "message": "Method not found"}
                result = None
            if result is not None:
                response["result"] = result
        except (OSError, ValueError, KeyError, TypeError) as exc:
            detail = exc.strerror if isinstance(exc, OSError) else str(exc)
            response["result"] = {"isError": True, "content": [{"type": "text", "text": detail}]}
        print(json.dumps(response, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    serve(Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3])

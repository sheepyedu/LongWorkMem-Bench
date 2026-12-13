"""Restricted stdio environment; host opens windows, participants call four tools."""
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys

from tasks.protocol import S1V2_INTERFACE, S1V2_MATERIAL

IMAGE = "longworkmem-s1v2:en-v3"


def exchange(process, *values):
    process.stdin.write(json.dumps(values, ensure_ascii=False) + "\n")
    process.stdin.flush()
    line = process.stdout.readline()
    if not line:
        raise RuntimeError("S1v2 engine stopped before replying")
    response = json.loads(line)
    if "invalid_form" in response:
        raise ValueError(response["invalid_form"])
    return response["value"]


@contextmanager
def open_engine(image=IMAGE):
    image_id = subprocess.check_output(["docker", "image", "inspect", "-f", "{{.Id}}", image], text=True).strip()
    args = ["docker", "run", "--rm", "-i", "--network", "none", "--read-only", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--pids-limit", "64", "--memory", "128m", image_id]
    process = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
    try:
        ready = exchange(process, "ready")
        if ready != dict(interface=S1V2_INTERFACE, material=S1V2_MATERIAL):
            raise RuntimeError("Unexpected S1v2 engine version")
        yield process, image_id
    finally:
        process.stdin.close()
        try:
            code = process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            raise RuntimeError("Engine shutdown timed out")
        finally:
            process.stdout.close()
        if code:
            raise RuntimeError("S1v2 container exited with " + str(code))


def serve():
    from .runtime import Runtime
    runtime = Runtime(json.loads(Path(__file__).with_name("data").joinpath("runtime.json").read_text()))
    for line in sys.stdin:
        try:
            request = json.loads(line)
            if not isinstance(request, list) or not request:
                raise ValueError("Expected an operation array")
            op, *args = request
            if op == "ready" and not args:
                value = dict(interface=S1V2_INTERFACE, material=S1V2_MATERIAL)
            elif op == "configure" and len(args) == 1 and runtime.next_turn == 1 and runtime.opened is None:
                from .schema import note_limits
                runtime.limits = note_limits(args[0])
                runtime.note_budget = args[0]
                value = dict(note_budget=args[0], limits=runtime.limits)
            elif op == "prompt" and len(args) == 1:
                value = runtime.prompt(*args)
            elif op == "forfeit" and len(args) == 2:
                value = runtime.forfeit(*args)
            elif op == "tool" and len(args) == 2:
                value = runtime.tool(*args)
            else:
                raise ValueError("Unsupported operation or arguments")
            reply = {"value": value}
        except (ValueError, TypeError, KeyError) as exc:
            reply = {"invalid_form": str(exc)}
        print(json.dumps(reply, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    serve()

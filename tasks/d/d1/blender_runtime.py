"""Isolate Blender execution and keep its result channels outside participant mounts."""

from contextlib import suppress
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from tasks.c1.runstate import mounted_temporary_directory

from .scenario import SCENE, WRITABLE

IMAGE = "lwm-d1-blender:4.2.5"
IMAGE_PLATFORM = "linux/amd64"
SCRIPTS = Path(__file__).resolve().with_name("blender")
NO_SCENE = object()


def directory(work, subfolder):
    path = work / subfolder
    return path if path.is_dir() and not path.is_symlink() else None


def artifact(work, path):
    path = Path(path)
    if path.is_absolute() or ".." in path.parts:
        return None
    candidate = work / path
    if not candidate.is_file() or candidate.is_symlink() or candidate.stat().st_nlink != 1:
        return None
    if any(folder.is_symlink() for folder in candidate.parents if folder.is_relative_to(work)):
        return None
    return candidate


def _run(image, work, script_path, *, scene=SCENE, args=(), output=None, writable=(), timeout=180, prefix="lwm-blender"):
    work = work.resolve(strict=True)
    container = f"{prefix}-{uuid4().hex}"
    command = ["docker", "run", "--rm", "--pull=never", "--name", container, "--platform", IMAGE_PLATFORM,
               "--network", "none", "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
               "--pids-limit", "384", "--memory", "5g", "--user", f"{os.getuid()}:{os.getgid()}",
               "--tmpfs", "/tmp:rw,nosuid,nodev,size=384m", "-e", "HOME=/tmp",
               "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "OPENBLAS_NUM_THREADS=1",
               "-v", f"{work}:/workspace:ro", "-v", f"{script_path.parent}:/scripts:ro",
               "--workdir", "/workspace"]
    for name in writable:
        child = directory(work, name)
        if child is None:
            raise ValueError(f"Missing writable desk directory {name}")
        command.extend(("-v", f"{child}:/workspace/{name}:rw"))
    if output:
        command.extend(("-v", f"{output.resolve()}:/output:rw"))
    command.extend((image or IMAGE, "blender", "-b", "--factory-startup", "--disable-autoexec",
                    "--offline-mode", "--threads", "4", "--python-exit-code", "66"))
    if scene is not NO_SCENE:
        if not artifact(work, scene):
            return {"status": 2, "output": f"Missing scene {scene}"}
        command.append(f"/workspace/{scene}")
    command.extend(("--python", f"/scripts/{script_path.name}", "--", *args))

    with TemporaryDirectory(prefix=f"{prefix}-log-") as storage:
        log = Path(storage) / "blender.log"
        with log.open("wb") as sink:
            try:
                status = subprocess.run(command, check=False, stdout=sink, stderr=subprocess.STDOUT,
                                        stdin=subprocess.DEVNULL, timeout=timeout).returncode
            except subprocess.TimeoutExpired:
                with suppress(subprocess.SubprocessError):
                    subprocess.run(["docker", "rm", "-f", container], check=False,
                                   timeout=15, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return {"status": 124, "output": "Blender operation timed out"}
            except FileNotFoundError as exc:
                raise RuntimeError("Docker is required for Blender operations") from exc
        with log.open("rb") as stream:
            stream.seek(max(0, log.stat().st_size - 16000))
            content = stream.read().decode(errors="replace")
    if status in (125, 126, 127):
        raise RuntimeError(f"Could not start the Blender desk: {content[-700:]}")
    return {"status": status, "output": content}


def inspect(image, work, operation, payload, scene=SCENE):
    with mounted_temporary_directory(prefix="lwm-blender-report-") as output:
        result = _run(image, work, SCRIPTS / "inspect_blend.py", scene=scene,
                      args=(operation, json.dumps(payload, allow_nan=False)), output=output)
        report = output / "report.json"
        if result["status"] or not report.is_file():
            return {"error": result["output"][-480:]}
        return {"result": json.loads(report.read_text())}


def execute(image, work, source, open_existing=True, *, writable=WRITABLE, prefix="lwm-blender"):
    if not isinstance(source, str) or not source or len(source) > 150_000:
        raise ValueError("Expected Blender Python source of at most 150,000 characters")
    with mounted_temporary_directory(prefix=f"{prefix}-script-") as directory:
        script = directory / "agent.py"
        script.write_text(source)
        scene = SCENE if open_existing and artifact(work, SCENE) else NO_SCENE
        return _run(image, work, script, scene=scene, writable=writable, timeout=120, prefix=prefix)


def turntable(image, work, destination, *, root=None, resolution=1024, view=None, timeout=1200):
    if resolution not in (256, 512, 1024):
        raise ValueError("Render resolution must be 256, 512, or 1024")
    if view is not None and (type(view) is not int or not 0 <= view < 8):
        raise ValueError("Turntable view must be an index from 0 to 7")
    destination.mkdir(parents=True, exist_ok=True)
    return _run(image, work, SCRIPTS / "render_turntable.py",
                args=(json.dumps({"root": root, "resolution": resolution, "view": view}),),
                output=destination, timeout=timeout)


def control(image, work, config):
    scene = SCENE if artifact(work, SCENE) else NO_SCENE
    result = _run(image, work, SCRIPTS / "build_control.py", scene=scene,
                  args=(json.dumps(config),), writable=WRITABLE)
    if result["status"]:
        raise RuntimeError(f"Blender control failed: {result['output'][-1600:]}")

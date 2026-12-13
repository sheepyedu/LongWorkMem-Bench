"""Author-only reproducible code mutations. None of these files enter the desk image."""

from pathlib import Path
import shutil
import subprocess
import uuid
from .catalog import pages, encode
from tasks.creation import desk

NAMES = (
    "reference",
    "blank",
    "wrong_order",
    "scaled_burst",
    "unpatched",
    "naive",
    "legacy_loss",
    "resurrection",
    "drift",
)
SOURCE = Path(__file__).parent / "reference"


def build(root, image, name):
    if name not in (*NAMES, "reduced") or name == "blank":
        raise ValueError(name)
    if (SOURCE / "src/atlas.json").read_text() != encode(pages()):
        raise ValueError("Stale content tables")
    root.mkdir(exist_ok=True, parents=True)
    target = root / "g5-target"
    target.mkdir(exist_ok=True)
    binary = root / ("g5-" + name) / "dist/cindercrypt"
    binary.parent.mkdir(parents=True, exist_ok=True)
    argv = [
        "docker",
        "run",
        "--name",
        "g5-build-" + uuid.uuid4().hex[:12],
        "--pull=never",
        "--rm",
        "--network=none",
        "--read-only",
        "--tmpfs",
        "/tmp:rw,nosuid,nodev,size=256m",
        "-v",
        f"{SOURCE.resolve()}:/workspace/game:ro",
        "-v",
        f"{target.resolve()}:/g5-cache:rw",
        "-e",
        "CARGO_TARGET_DIR=/g5-cache",
        "-w",
        "/workspace/game",
        "-e",
        f"G5_CONTROL={name}",
        image,
        "cargo",
        "build",
        "--release",
        "--offline",
        "--locked",
    ]
    subprocess.run(argv, check=True, timeout=180)
    shutil.copy2(target / "x86_64-unknown-linux-gnu/release/cindercrypt", binary)
    return binary


def control(run, config, index):
    if index != 1 or config["control"] == "blank":
        return
    name = config["control"]
    src = build(run / "g5-author", config["image"], name)
    shutil.copy2(src, run / "work/dist/cindercrypt")
    shutil.rmtree(run / "g5-author/g5-target")
    desk.write(run / "g5-control.json", dict(control=name, binary=desk.file_digest(src)))

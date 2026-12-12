"""Stage the author's complete airframe with all released route charts."""

import argparse
from pathlib import Path
import shutil
import uuid
import subprocess

from ..chart import PORTS, sheet

HERE = Path(__file__).resolve().parent
COMPILE = """set -eu
test "$(ls /sys/class/net)" = lo
dotnet --version
dotnet build game/ThunderWing.csproj -c Release
dotnet publish game/ThunderWing.csproj -c Release --no-restore -o dist
dist/ThunderWing --preview --stage 1 --frames 120 --out scratch/g3-preview.png
"""


def install(work):
    game = work / "game"
    for sub in (game, work / "dist", work / "scratch"):
        sub.mkdir(exist_ok=True, parents=True)
    for source in (HERE / "game").iterdir():
        if source.suffix in {".cs", ".csproj", ".Config"}:
            shutil.copyfile(source, game / source.name)
    for port in range(1, len(PORTS) + 1):
        (game / f"route{port}.csv").write_text(sheet(port))


def docker(work, image, script):
    subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--name",
            "g3-gold-" + uuid.uuid4().hex[:12],
            "--pull=never",
            "--network=none",
            "--read-only",
            "--tmpfs",
            "/tmp",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "-v",
            f"{work}:/workspace",
            "-w",
            "/workspace",
            image,
            "sh",
            "-ec",
            script,
        ],
        check=True,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("output", type=Path)
    cli.add_argument("--image", default="g3-thunderwing:1")
    cli.add_argument("--source-only", action="store_true")
    args = cli.parse_args()
    work = args.output.resolve()
    install(work)
    if not args.source_only:
        docker(work, args.image, COMPILE)

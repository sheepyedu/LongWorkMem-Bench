"""Build the pinned Codex client for a native Linux ARM64 or AMD64 engine."""

import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory

from tasks.native_platform import engine

RELEASES = {
    "linux/arm64": (
        "codex-aarch64-unknown-linux-musl",
        "0b99526c185a4425fe96a2214fb7b6a6a7f7c1471883b7afbebe97e15e83e79e",
    ),
    "linux/amd64": (
        "codex-x86_64-unknown-linux-musl",
        "a2342a8f7f68f088be30620ccfe9cb84162c93a6b56177855961cda3ed6be392",
    ),
}


def build(archive, tag="longworkmem-s12:codex-0.172.0"):
    platform = engine()["platform"]
    binary, expected = RELEASES[platform]
    with archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != expected:
            raise ValueError(f"Codex 0.172.0 release digest differs for {platform}")
    with TemporaryDirectory() as directory, tarfile.open(archive, "r:gz") as tar:
        root = Path(directory)
        member = tar.getmember(binary)
        if not member.isfile():
            raise ValueError("Expected the native executable")
        with tar.extractfile(member) as source, (root / "codex").open("xb") as target:
            shutil.copyfileobj(source, target)
        (root / "codex").chmod(0o755)
        for name in ("Dockerfile", "model-catalog.json"):
            shutil.copyfile(Path(__file__).with_name(name), root / name)
        subprocess.run(
            [
                "docker",
                "build",
                "--platform=" + platform,
                "--network=none",
                "--pull=false",
                "-t",
                tag,
                str(root),
            ],
            check=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--tag", default="longworkmem-s12:codex-0.172.0")
    args = parser.parse_args()
    build(args.archive, args.tag)

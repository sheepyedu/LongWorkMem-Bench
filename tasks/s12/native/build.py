"""Build the frozen Linux arm64 Codex image from a locally cached official release."""

import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory

SHA256 = "0b99526c185a4425fe96a2214fb7b6a6a7f7c1471883b7afbebe97e15e83e79e"
BINARY = "codex-aarch64-unknown-linux-musl"


def build(archive):
    with archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != SHA256:
            raise ValueError("Codex 0.172.0 release digest differs")
    with TemporaryDirectory() as directory, tarfile.open(archive, "r:gz") as tar:
        root = Path(directory)
        member = tar.getmember(BINARY)
        if not member.isfile():
            raise ValueError("Expected the native executable")
        with tar.extractfile(member) as source, (root / BINARY).open("xb") as target:
            shutil.copyfileobj(source, target)
        (root / BINARY).chmod(0o755)
        for name in ("Dockerfile", "model-catalog.json"):
            shutil.copyfile(Path(__file__).with_name(name), root / name)
        subprocess.run(
            [
                "docker",
                "build",
                "--network=none",
                "--pull=false",
                "-t",
                "longworkmem-s12:codex-0.172.0",
                str(root),
            ],
            check=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    build(parser.parse_args().archive)

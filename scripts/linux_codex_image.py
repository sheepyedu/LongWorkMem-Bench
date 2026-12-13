"""Stage the x86-64 Codex 0.172.0 client without modifying the frozen S12 tree."""

import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory

from tasks.native_platform import elf_platform, formal_engine, images
from tasks.s12.native.build import BINARY as ARCHIVED_MEMBER

SOURCE = Path(__file__).resolve().parents[1] / "tasks/s12/native"
MEMBER = "codex-x86_64-unknown-linux-musl"
SHA256 = "a2342a8f7f68f088be30620ccfe9cb84162c93a6b56177855961cda3ed6be392"


def stage(archive, root):
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SHA256:
            raise ValueError("Codex 0.172.0 linux/amd64 archive digest differs")
        stream.seek(0)
        with tarfile.open(fileobj=stream, mode="r:gz") as tar:
            member = tar.getmember(MEMBER)
            if not member.isfile():
                raise ValueError("Missing native Codex binary")
            binary = root / MEMBER
            with tar.extractfile(member) as src, binary.open("xb") as dest:
                shutil.copyfileobj(src, dest)
    if elf_platform(binary) != "linux/amd64":
        raise ValueError("Unexpected Codex executable architecture")
    binary.chmod(0o755)
    recipe = (SOURCE / "Dockerfile").read_text()
    if recipe.count(ARCHIVED_MEMBER) != 1:
        raise ValueError("Review the changed S12 Dockerfile before building")
    (root / "Dockerfile").write_text(recipe.replace(ARCHIVED_MEMBER, MEMBER))
    shutil.copyfile(SOURCE / "model-catalog.json", root / "model-catalog.json")


def build(archive, tag):
    worker = formal_engine()
    with TemporaryDirectory() as directory:
        stage(archive, Path(directory))
        subprocess.run([
            "docker", "build", "--platform=linux/amd64", "--network=none",
            "--pull=false", "-t", tag, directory,
        ], check=True)
    return images({"native": tag}, platform=worker["platform"])["native"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--tag", required=True, help="Use a fresh local image tag")
    args = parser.parse_args()
    print(build(args.archive, args.tag))

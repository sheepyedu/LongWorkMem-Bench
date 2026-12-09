"""Pack the public office runtime once. Restore two rootfs trees without a daemon or network."""

import argparse
import gzip
from hashlib import sha256
from pathlib import Path
import shutil
import tarfile

from .images import TASK


def pack(public, runtime, target):
    if (public / "opt/c8/tasks").exists():
        raise ValueError("Only a public office root may be packed")
    target.parent.mkdir(parents=True, exist_ok=True)

    def normalize(member):
        member.uid = member.gid = member.mtime = 0
        member.uname = member.gname = ""
        return member

    with (
        target.open("xb") as raw,
        gzip.GzipFile(
            fileobj=raw, filename="", mode="wb", mtime=0, compresslevel=5
        ) as gz,
    ):
        with tarfile.open(fileobj=gz, mode="w|") as tar:
            tar.add(public, arcname="participant", filter=normalize)
            tar.add(runtime, arcname="runtime/crun", filter=normalize)
    checksum = sha256(target.read_bytes()).hexdigest()
    target.with_suffix(".sha256").write_text(checksum + "  " + target.name + "\n")
    return checksum


def stage_host(images):
    private = images / "host-sim"
    shutil.copytree(images / "participant", private, symlinks=True)
    dest = private / "opt/c8/tasks/w11"
    created = []
    parent = dest
    while not parent.exists():
        created.append(parent)
        parent = parent.parent
    dest.mkdir(parents=True)
    for src in TASK.glob("*.py"):
        shutil.copy2(src, dest / src.name)
    if (TASK / "assets").is_dir():
        shutil.copytree(TASK / "assets", dest / "assets")
    # The host simulator runs as a mapped UID even if the checkout was private.
    for path in [*created, *dest.rglob("*")]:
        if path.is_dir():
            path.chmod(0o755)
        else:
            path.chmod(0o755 if path.stat().st_mode & 0o111 else 0o644)
    shutil.copy2(TASK / "Dockerfile", images / "Dockerfile")


def restore(archive, out):
    expected = archive.with_suffix(".sha256").read_text().split()[0]
    if sha256(archive.read_bytes()).hexdigest() != expected:
        raise ValueError("The offline runtime differs from its release fingerprint")
    out.mkdir(parents=True, exist_ok=False)
    # Trusted and fingerprinted office root; absolute package symlinks resolve inside OCI.
    with tarfile.open(archive, "r:gz") as tar:
        for m in tar.getmembers():
            name = Path(m.name)
            if (
                name.is_absolute()
                or ".." in name.parts
                or name.parts[0] not in ("participant", "runtime")
            ):
                raise ValueError("Unexpected runtime entry")
            if not (m.isfile() or m.isdir() or m.issym() or m.islnk()):
                raise ValueError("Unexpected runtime file type")
        tar.extractall(out, filter="fully_trusted")
    stage_host(out)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    choices = p.add_subparsers(dest="cmd", required=True)
    command = choices.add_parser("pack")
    for name in ("public", "runtime", "target"):
        command.add_argument(name, type=Path)
    command = choices.add_parser("restore")
    for name in ("archive", "out"):
        command.add_argument(name, type=Path)
    a = vars(p.parse_args())
    fn = {"pack": pack, "restore": restore}[a.pop("cmd")]
    fn(**a)

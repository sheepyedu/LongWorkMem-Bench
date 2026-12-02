"""Copy selected artifacts from a paused guest into a fresh host-only directory."""
import errno
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tarfile
import tempfile


class InvalidArtifact(ValueError):
    pass


def _parts(name, root):
    path = PurePosixPath(name)
    if path.is_absolute() or not path.parts or path.parts[0] != root or ".." in path.parts:
        raise InvalidArtifact("Unexpected archive path")
    return path.parts


def unpack(stream, folder, root, limit):
    size = 0
    with tarfile.open(fileobj=stream, mode="r|") as archive:
        for count, member in enumerate(archive, 1):
            parts = _parts(member.name, root)
            path = folder.joinpath(*parts)
            size += member.size
            if count > 65536 or size > limit:
                raise InvalidArtifact("Artifact exceeds transfer bounds")
            path.parent.mkdir(parents=True, exist_ok=True)
            if member.isdir():
                path.mkdir(exist_ok=True)
            elif member.isfile():
                with path.open("xb") as dest, archive.extractfile(member) as source:
                    shutil.copyfileobj(source, dest, 65536)
                path.chmod(0o755 if member.mode & 0o111 else 0o644)
            elif member.islnk():
                target = folder.joinpath(*_parts(member.linkname, root))
                if not target.is_file():
                    raise InvalidArtifact("Unresolved archive hard link")
                os.link(target, path)
            else:
                raise InvalidArtifact("Expected portable files or directories")


def collect(desk, guest_path, parent, *, limit=128 << 20):
    folder = Path(tempfile.mkdtemp(prefix="harbor-export-", dir=parent))
    basename = PurePosixPath(guest_path).name
    target = folder / basename
    subprocess.run(["docker","pause",desk], check=True, stdout=subprocess.DEVNULL)
    try:
        with tempfile.TemporaryFile() as err, subprocess.Popen(
            ["docker","cp",desk+":"+guest_path,"-"], stdout=subprocess.PIPE, stderr=err
        ) as proc:
            try:
                unpack(proc.stdout, folder, basename, limit)
                while proc.stdout.read(65536):
                    pass
            except (tarfile.TarError, InvalidArtifact, FileExistsError, NotADirectoryError, IsADirectoryError, UnicodeError, ValueError) as error:
                proc.stdout.close()
                proc.wait()
                err.seek(0)
                message = err.read().lower()
                if isinstance(error,tarfile.ReadError) and (b"could not find the file" in message or b"no such file" in message):
                    return target
                if isinstance(error,tarfile.ReadError) and proc.returncode and message and b"broken pipe" not in message:
                    raise RuntimeError("Docker artifact transfer failed") from error
                raise InvalidArtifact("Invalid submitted artifact") from error
            except OSError as error:
                if error.errno != errno.ENAMETOOLONG:
                    raise
                raise InvalidArtifact("Submitted artifact path exceeds filesystem limits") from error
            finally:
                proc.stdout.close()
            if proc.wait():
                raise RuntimeError("Incomplete Docker artifact transfer")
    finally:
        subprocess.run(["docker","unpause",desk], check=True, stdout=subprocess.DEVNULL)
    return target


def stage(desk, source, guest_path):
    subprocess.run(["docker","cp","-a",str(source),desk+":"+guest_path],check=True,stdout=subprocess.DEVNULL)

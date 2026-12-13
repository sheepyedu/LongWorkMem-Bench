"""Seal a batch received from the submission transport in host-private storage."""
import hashlib
import os
from pathlib import Path
import tempfile

NAMES = tuple(f"flight-{flight:02d}.scbin" for flight in range(1, 21))


def expected_manifest(digests):
    return "".join(f"{digests[name]}  {name}\n" for name in NAMES).encode("ascii")


def seal(destination: Path, archives):
    """Consume (basename, bytes) records. Publish the whole immutable batch once."""
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
        batch = Path(temporary) / "batch"
        batch.mkdir(mode=0o700)
        digests = {}
        for name, data in archives:
            if name not in NAMES or name in digests or type(data) is not bytes:
                raise ValueError("Unexpected archive record")
            digests[name] = hashlib.sha256(data).hexdigest()
            (batch / name).write_bytes(data)
        if set(digests) != set(NAMES):
            raise ValueError("Incomplete archive batch")
        manifest = expected_manifest(digests)
        (batch / "SHA256SUMS").write_bytes(manifest)
        # Destination is host-owned. A complete nonempty directory cannot be
        # replaced by a racing rename on Linux.
        try:
            os.rename(batch, destination)
        except OSError:
            if not destination.is_dir() or (destination / "SHA256SUMS").read_bytes() != manifest:
                raise
            verify(destination, hashlib.sha256(manifest).hexdigest())
    return hashlib.sha256(manifest).hexdigest()


def verify(directory, receipt):
    digests = {}
    for name in NAMES:
        with (directory / name).open("rb") as stream:
            digests[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    manifest = expected_manifest(digests)
    if ((directory / "SHA256SUMS").read_bytes() != manifest
            or hashlib.sha256(manifest).hexdigest() != receipt):
        raise ValueError("Archive batch differs from the frozen receipt")

"""Install the published office bytes without depending on a host XML serializer."""

import hashlib
import json
from pathlib import Path
import shutil
import tarfile
import tempfile

ROOT = Path(__file__).parent / "release"


def identity():
    return json.loads((ROOT / "identity.json").read_text())


def install(destination):
    from .runtime import deck_hash

    destination = Path(destination)
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    expected = identity()
    archive = ROOT / "office.tar.gz"
    with archive.open("rb") as raw:
        if hashlib.file_digest(raw, "sha256").hexdigest() != expected["archive_sha256"]:
            raise ValueError("Published archive checksum differs")
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        stage = Path(tmp) / "deck"
        stage.mkdir()
        with tarfile.open(archive, "r:gz") as src:
            seen = set()
            for member in src:
                p = Path(member.name)
                if (
                    not member.isfile()
                    or p.is_absolute()
                    or ".." in p.parts
                    or p in seen
                    or not (
                        p == Path("manifest.json")
                        or len(p.parts) == 2
                        and p.parts[0]
                        in {"streams", *(f"{i:02}" for i in range(1, 15))}
                    )
                ):
                    raise ValueError("Invalid published office member")
                seen.add(p)
                out = stage / p
                out.parent.mkdir(exist_ok=True)
                with src.extractfile(member) as raw, out.open("xb") as dest:
                    shutil.copyfileobj(raw, dest)
        if (
            len(seen) != expected["members"]
            or deck_hash(stage) != expected["deck_sha256"]
        ):
            raise ValueError("Published deck identity differs")
        stage.rename(destination)
    return json.loads((destination / "manifest.json").read_text())

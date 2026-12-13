"""Prepare the two signed-index Debian packages used by the offline engineering seat."""
from argparse import ArgumentParser
from hashlib import file_digest
import json
from pathlib import Path
import subprocess
from tempfile import NamedTemporaryFile
from urllib.request import urlopen
import shutil


def prepare(cache, arch):
    metadata = json.loads(Path(__file__).with_name("packages.json").read_bytes())
    if arch not in metadata:
        raise ValueError("unsupported seat architecture " + arch)
    cache.mkdir(exist_ok=True, parents=True)
    packages = []
    for record in metadata[arch].values():
        archive = cache / Path(record["Filename"]).name
        def verified(path):
            with path.open("rb") as contents:
                return file_digest(contents, "sha256").hexdigest() == record["SHA256"]
        if not archive.exists():
            url = "https://deb.debian.org/debian/" + record["Filename"]
            with NamedTemporaryFile(dir=cache, delete=False) as tmp:
                partial = Path(tmp.name)
            try:
                with urlopen(url, timeout=60) as src, partial.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                if not verified(partial):
                    raise ValueError("download differs from pinned package " + archive.name)
                partial.replace(archive)
            finally:
                partial.unlink(missing_ok=True)
        if not verified(archive):
            raise ValueError("cached file differs from pinned package " + archive.name)
        packages.append(archive)
    return packages


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("cache", type=Path)
    parser.add_argument("--arch")
    parser.add_argument("--extract", type=Path)
    args = parser.parse_args()
    arch = args.arch or subprocess.check_output(["dpkg", "--print-architecture"], text=True).strip()
    for package in prepare(args.cache, arch):
        if args.extract:
            subprocess.run(["dpkg-deb", "--extract", package, args.extract], check=True)

"""Prepare a host-only corpus and portraits. No game assets go into Git."""

import argparse
import hashlib
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

from .engine import DB_SHA
from .images import PORTRAITS

DB_URL = "https://raw.githubusercontent.com/arda-y/elysia/b17f09b6b5f7da912fe9d30a11d00febf0b2cb14/db/DiscoElysium.db"
IMAGE_URL = "https://disco-elysium-scribe.pages.dev/portraits/"


def fetch(url, path, expected):
    if path.exists():
        if hashlib.sha256(path.read_bytes()).hexdigest() == expected:
            return
        raise ValueError(f"Existing file differs: {path}")
    with urlopen(url, timeout=45) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Source edition differs: {path.name}")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    Path(f.name).replace(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--database-only", action="store_true",
                        help="prepare the pinned dialogue corpus for play with schematic PNGs")
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    fetch(DB_URL, args.directory / "game.db", DB_SHA)
    if not args.database_only:
        prepare_portraits(args.directory)
    print(args.directory.resolve())


def prepare_portraits(directory):
    from .portrait_hashes import HASHES

    def image(name):
        fetch(IMAGE_URL + name, directory / name, HASHES[name])

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(image, PORTRAITS.values()))


if __name__ == "__main__":
    main()

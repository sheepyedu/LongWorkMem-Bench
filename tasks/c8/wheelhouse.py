"""Fetch the exact operator wheelhouse once, ahead of offline image staging."""

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import tempfile
from urllib.request import urlopen


def prepare(directory):
    directory.mkdir(parents=True, exist_ok=True)
    lock = json.loads(Path(__file__).with_name("wheels.lock.json").read_bytes())
    for row in lock:
        filename, expected = row["filename"], row["sha256"]
        dest = directory / filename
        if dest.exists():
            with dest.open("rb") as source:
                if file_digest(source, "sha256").hexdigest() != expected:
                    raise ValueError(f"existing wheel differs from lock: {filename}")
            continue
        name, version = filename.split("-")[:2]
        with urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=60) as response:
            candidates = [p for p in json.load(response)["urls"] if p["filename"] == filename]
        if len(candidates) != 1 or candidates[0]["digests"]["sha256"] != expected:
            raise ValueError(f"release does not contain the locked wheel: {filename}")
        with tempfile.NamedTemporaryFile(dir=directory) as tmp:
            with urlopen(candidates[0]["url"], timeout=120) as response:
                while block := response.read(1024 * 1024):
                    tmp.write(block)
            tmp.seek(0)
            if file_digest(tmp, "sha256").hexdigest() != expected:
                raise ValueError(f"download differs from lock: {filename}")
            # Publish after verifying the whole archive, even if two operators stage at once.
            try:
                os.link(tmp.name, dest)
            except FileExistsError:
                with dest.open("rb") as existing:
                    if file_digest(existing, "sha256").hexdigest() != expected:
                        raise ValueError(f"concurrent wheel differs from lock: {filename}")
    return len(lock)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    print(f"{prepare(parser.parse_args().directory)} locked wheels verified")

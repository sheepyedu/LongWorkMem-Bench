"""Build a private winnowing index from host-owned, identified upstream source files."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path

from .source_audit import fingerprints


def build(paths):
    corpus = {}
    for path in paths:
        data = path.read_bytes()
        key = f"{path.name}@{sha256(data).hexdigest()}"
        corpus[key] = sorted(x.hex() for x in fingerprints(data.decode(errors="replace")))
    return corpus


def load(path=None):
    value = path or os.environ.get("C13_FINGERPRINT_CORPUS")
    if not value:
        raise ValueError("Missing host source fingerprint corpus")
    result = {name:{bytes.fromhex(v) for v in hits} for name,hits in json.loads(Path(value).read_text()).items()}
    if not result or any(not hits for hits in result.values()):
        raise ValueError("Empty source fingerprint corpus")
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("sources",type=Path,nargs="+")
    a=parser.parse_args()
    with a.output.open("x") as out:
        json.dump(build(a.sources),out)

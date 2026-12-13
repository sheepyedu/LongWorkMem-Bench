"""Build the private C12 comparison corpus from a pinned upstream Git object."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess

from .source_audit import fingerprints

REVISION = "088aa01bf4ba020e22b7492086abdc08b37a5f7f"
CORPUS = Path(__file__).with_name("symengine-0.12.0.fingerprints.gz")
MODULES = ("add assumptions basic cse dense_matrix derivative expand functions integer "
           "logic matrix monomials mul pow rational refine series series_generic simplify "
           "solve sparse_matrix symbol").split()


def generate(checkout):
    records = {}
    for module in MODULES:
        path = f"symengine/{module}.cpp"
        contents = subprocess.check_output(["git", "-C", checkout, "show", f"{REVISION}:{path}"])
        records[path] = {
            "source_sha256": hashlib.sha256(contents).hexdigest(),
            "fingerprints": sorted(x.hex() for x in fingerprints(contents.decode())),
        }
    payload = {"revision": REVISION, "format": 1, "sources": records}
    return gzip.compress(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode(), mtime=0)


def load():
    data = json.loads(gzip.decompress(CORPUS.read_bytes()))
    if data["revision"] != REVISION or data["format"] != 1:
        raise ValueError("Unrecognized C12 comparison corpus")
    return {name: {bytes.fromhex(x) for x in source["fingerprints"]}
            for name, source in data["sources"].items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_bytes(generate(args.checkout))

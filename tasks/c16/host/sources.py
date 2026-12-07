"""Download fixed CFD sources and verify every bitstream before mesh conversion."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest, sha1
import json
from pathlib import Path
import tarfile
from urllib.request import Request, build_opener, ProxyHandler

DATA = Path(__file__).resolve().parents[1] / "data"
LOCK = DATA / "source-lock.json"


def hash_file(path):
    with Path(path).open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def verify_bundle():
    doc = json.loads(LOCK.read_text())
    for record in doc["bundled"]:
        path = DATA / record["file"]
        if hash_file(path) != record["sha256"]:
            raise ValueError("measurement digest mismatch for " + record["file"])
    return doc


def acquire(out, *, direct=False):
    lock = verify_bundle()
    out.mkdir(parents=True, exist_ok=True)
    opener = build_opener(ProxyHandler({})) if direct else build_opener()

    def fetch(record):
        path = out / record["file"]
        if path.exists() and hash_file(path) == record["sha256"]:
            return path
        errors = []
        for url in record["urls"]:
            temp = path.with_name(path.name + ".partial")
            try:
                with opener.open(Request(url, headers={"User-Agent": "AeroCore-3D benchmark"}), timeout=55) as response:
                    with temp.open("wb") as output:
                        while chunk := response.read(1024**2):
                            output.write(chunk)
                if hash_file(temp) != record["sha256"]:
                    raise ValueError("digest mismatch")
                if git_blob := record.get("git_blob"):
                    size = temp.stat().st_size
                    git_hash = sha1(f"blob {size}\0".encode())
                    with temp.open("rb") as data:
                        while chunk := data.read(1024**2):
                            git_hash.update(chunk)
                    if git_hash.hexdigest() != git_blob:
                        raise ValueError("Git blob mismatch")
                temp.replace(path)
                return path
            except (OSError, ValueError) as error:
                errors.append(f"{url}: {error}")
                temp.unlink(missing_ok=True)
        raise RuntimeError("\n".join(errors))

    with ThreadPoolExecutor(max_workers=4) as pool:
        for path in pool.map(fetch, lock["download"]):
            print(f"verified {path.name}", flush=True)

    archive = out / "m6-coarse.tgz"
    with tarfile.open(archive) as source:
        member = source.getmember("mesh_ONERAM6_100k.su2")
        if not member.isfile() or member.size > 30 * 1024**2:
            raise ValueError("unexpected SU2 reference mesh member")
        with source.extractfile(member) as raw, (out / "m6-refined.su2").open("wb") as output:
            while chunk := raw.read(1024**2):
                output.write(chunk)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--direct", action="store_true")
    args = parser.parse_args()
    acquire(args.out, direct=args.direct)


if __name__ == "__main__":
    main()

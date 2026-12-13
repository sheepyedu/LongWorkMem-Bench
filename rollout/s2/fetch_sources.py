"""Retrieve and verify the locked upstream observations on a trusted local disk."""
import argparse
import base64
import json
from pathlib import Path
import shutil
from urllib.request import ProxyHandler, Request, build_opener

from tasks.s2.sources import sha_file

LOCK = Path(__file__).resolve().parents[2] / "tasks/s2/sources.lock.json"
COMMIT = "8980e56d57db7226c7db3f9764c53db91bb65260"
ARCHIVES = {
    "secom.zip": "https://archive.ics.uci.edu/static/public/179/secom.zip",
    "wm811k.zip": "https://api.kaggle.com/v1/datasets/download/qingyi/wm811k-wafer-map",
}


def source_file(opener, name, destination):
    if name == "smt2020/commit.txt":
        destination.write_text(COMMIT + "\n")
        return
    is_csv = name.startswith("smt2020/")
    url = (f"https://api.github.com/repos/gayoungie/dispatching/contents/dataset/{Path(name).name}?ref={COMMIT}"
           if is_csv else ARCHIVES[name])
    request = Request(url, headers={"User-Agent": "FabYieldLab/1 source verification"})
    with opener.open(request, timeout=180) as response:
        if is_csv:
            destination.write_bytes(base64.b64decode(json.load(response)["content"]))
        else:
            with destination.open("wb") as file:
                shutil.copyfileobj(response, file, 1024 * 1024)


def fetch(folder, *, verify_only=False, direct=False):
    folder = folder.resolve()
    if any(part in ("mnt", "mount-data") for part in folder.parts):
        raise ValueError("Source archive paths belong on the system drive")
    lock = json.loads(LOCK.read_bytes())
    opener = build_opener(ProxyHandler({})) if direct else build_opener()
    for name, expected in lock["inputs"].items():
        destination = folder / name
        if destination.is_file() and sha_file(destination) == expected:
            continue
        if verify_only:
            raise ValueError(f"Missing or changed source {name}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        temp = destination.with_suffix(destination.suffix + ".download")
        try:
            source_file(opener, name, temp)
            if sha_file(temp) != expected:
                raise ValueError(f"Provider does not match the frozen fingerprint for {name}")
            temp.replace(destination)
        finally:
            temp.unlink(missing_ok=True)
    return len(lock["inputs"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--direct", action="store_true", help="Use direct HTTPS rather than the host proxy")
    options = parser.parse_args()
    count = fetch(options.folder, verify_only=options.verify_only, direct=options.direct)
    print(f"Verified {count} pinned source files.")

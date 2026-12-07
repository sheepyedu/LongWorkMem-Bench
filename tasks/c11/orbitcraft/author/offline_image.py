"""Build the calibration toolchain from the native worker’s Debian content lock."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse, hashlib, json, shutil, subprocess, tempfile, urllib.request

from tasks.native_platform import engine, images

HERE = Path(__file__).resolve().parent


def obtain(record, cache):
    p = cache / record["name"]

    def valid(f):
        return (
            f.is_file()
            and f.stat().st_size == record["bytes"]
            and hashlib.sha256(f.read_bytes()).hexdigest() == record["sha256"]
        )

    if valid(p):
        return
    tmp = p.with_suffix(".partial")
    with (
        urllib.request.urlopen(record["url"], timeout=120) as src,
        tmp.open("wb") as out,
    ):
        shutil.copyfileobj(src, out)
    if not valid(tmp):
        raise ValueError(("Debian package differs", record["name"]))
    tmp.replace(p)


def build(cache):
    platform = engine()["platform"]
    arch = platform.partition("/")[2]
    cache.mkdir(exist_ok=True, parents=True)
    rows = json.loads((HERE / f"build-cache.{arch}.json").read_bytes())
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda row: obtain(row, cache), rows))
    with tempfile.TemporaryDirectory() as td:
        stage = Path(td)
        (stage / "debs").mkdir()
        for r in rows:
            shutil.copy2(cache / r["name"], stage / "debs" / r["name"])
        for name in ("public/sdk/mission.hpp", "author/verify.cpp"):
            dest = stage / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(HERE.parent / name, dest)
        for target in ("seat", "referee"):
            subprocess.run(
                [
                    "docker",
                    "build",
                    "--platform=" + platform,
                    "--network=none",
                    "--target",
                    target,
                    "-f",
                    str(HERE / "Dockerfile.offline"),
                    "-t",
                    f"orbitcraft-{target}:2",
                    str(stage),
                ],
                check=True,
            )
    return images({role: f"orbitcraft-{role}:2" for role in ("seat", "referee")}, platform=platform)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    print(json.dumps(build(p.parse_args().cache), indent=2))

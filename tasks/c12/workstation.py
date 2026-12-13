"""Assemble a released, participant-visible C12 fixture tree from pinned inputs."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from statistics import median, quantiles
from tempfile import TemporaryDirectory

from .plugins import stage_plugins
from .upstream import ROOT, stage

COUNTS = {"R1": 270, "R2": 288, "R3": 298, "R4": 316, "R5": 324}


def inventory(tree):
    sizes = []
    entries = []
    for path in sorted(tree.rglob("*")):
        if not path.is_file():
            continue
        data = path.read_bytes()
        sizes.append(len(data))
        entries.append([path.relative_to(tree).as_posix(), path.stat().st_mode & 0o111 != 0,
                        hashlib.sha256(data).hexdigest()])
    digest = hashlib.sha256(json.dumps(entries, separators=(",", ":")).encode()).hexdigest()
    p25, _, p75 = quantiles(sizes, method="inclusive")
    return dict(files=len(entries), bytes=sum(sizes), median_bytes=median(sizes),
                p25_bytes=p25, p75_bytes=p75, fingerprint=digest)


def fixture_mode(path):
    return 0o755 if path.is_dir() or path.stat().st_mode & 0o111 else 0o644


def assemble(destination, release):
    if release not in COUNTS:
        raise ValueError("Unknown C12 release")
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    stats = {}
    with TemporaryDirectory(dir=destination.parent) as tmp:
        staged = Path(tmp) / "workspace"
        stage(staged)
        stage_plugins(staged / "legacy_plugins")
        for name, expected in COUNTS.items():
            source = ROOT / "materials" / name
            for path in sorted(source.rglob("*")):
                if not path.is_file() or "__pycache__" in path.parts or path.suffix == ".pyc":
                    continue
                target = staged / path.relative_to(source)
                if target.exists():
                    raise ValueError(f"Duplicate fixture: {target.relative_to(staged)}")
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)
            stats[name] = inventory(staged)
            if stats[name]["files"] != expected:
                raise ValueError(f"{name}: expected {expected} files, got {stats[name]['files']}")
            if name == release:
                break
        staged.chmod(fixture_mode(staged))
        for path in staged.rglob("*"):
            path.chmod(fixture_mode(path))
        staged.rename(destination)
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--round", default="R1", choices=COUNTS)
    args = parser.parse_args()
    print(json.dumps(assemble(args.destination, args.round), indent=2))

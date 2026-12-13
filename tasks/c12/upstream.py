"""Stage the pinned SymPy reading corpus from an already installed wheel."""
import argparse
import hashlib
import json
import shutil
from importlib.metadata import distribution
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
VERSION = "1.13.1"


def stage(destination: Path) -> None:
    package = distribution("sympy")
    if package.version != VERSION:
        raise ValueError(f"Expected SymPy {VERSION}, found {package.version}")
    if destination.exists():
        raise FileExistsError(destination)

    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        staged = Path(tmp) / "corpus"
        for name, entry in json.loads((ROOT / "upstream.lock.json").read_text()).items():
            data = package.locate_file(entry["upstream"]).read_bytes()
            if hashlib.sha256(data).hexdigest() != entry["sha256"]:
                raise ValueError(f"Upstream content mismatch for {entry['upstream']}")
            path = staged / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        shutil.copyfile(ROOT / "LICENSE.sympy", staged / "LICENSE.sympy")
        staged.rename(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    stage(parser.parse_args().destination)

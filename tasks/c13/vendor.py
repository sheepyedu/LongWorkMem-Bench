"""Repack the exact upstream revision into the offline public source and test fixture."""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

REVISION = "3226f6b5f292bba4bb5a097e9f525c34bac8630a"
VERSION = "25.34.1"
DIRECTORY = Path(__file__).resolve().parent
ARCHIVE = DIRECTORY / "sqlglot-25.34.1-public.zip"


def selected(paths):
    tests = {"tests/" + path for path in ("__init__.py", "helpers.py", "fixtures/identity.sql")}
    tests.update(f"tests/test_{name}.py" for name in
                 "build diff expressions generator helper lineage parser schema serde time tokens transforms".split())
    chosen = {}
    for path in paths:
        if path in ("LICENSE", "README.md", "sqlglot/py.typed") or (path.startswith("sqlglot/") and path.endswith(".py")):
            chosen[path] = "sqlglot_baseline/" + path
        elif path in tests or (path.startswith("tests/dialects/") and path.endswith(".py")):
            chosen[path] = "upstream_tests/" + path
    return chosen


def build(repo, output):
    def git(*args):
        return subprocess.check_output(["git", "-C", repo, *args])
    if git("rev-parse", "HEAD").decode().strip() != REVISION:
        raise ValueError("Mismatched SQLGlot revision")
    sources = selected(git("ls-tree", "-r", "--name-only", REVISION).decode().splitlines())
    if len(sources) != 114:
        raise ValueError("Unexpected upstream source/test inventory")
    with ZipFile(output, "x") as archive:
        for source, dest in sorted(sources.items()):
            info = ZipInfo(dest, (1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            archive.writestr(info, git("show", f"{REVISION}:{source}"), compress_type=ZIP_DEFLATED)
    return sha256(output.read_bytes()).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    print(build(args.repo, args.archive))

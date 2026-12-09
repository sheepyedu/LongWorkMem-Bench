"""Launch the frozen C12 grader with its host-side Python dependencies."""
import argparse
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_root", type=Path)
    parser.add_argument("dependency_root", type=Path)
    parser.add_argument("grader_args", nargs=argparse.REMAINDER)
    args = parser.parse_args()

    source_root = args.source_root.resolve()
    dependency_root = args.dependency_root.resolve()
    if not (source_root / "tasks/c12/host/grade_oci.py").is_file():
        parser.error(f"C12 evaluator source is missing under {source_root}")
    for package in ("sympy", "mpmath"):
        if not (dependency_root / package / "__init__.py").is_file():
            parser.error(f"C12 grader dependency {package} is missing under {dependency_root}")

    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(map(str, (source_root, dependency_root)))
    os.chdir(source_root)
    os.execve(
        sys.executable,
        [sys.executable, "-B", "-m", "tasks.c12.host.grade_oci", *args.grader_args],
        environment,
    )


if __name__ == "__main__":
    main()

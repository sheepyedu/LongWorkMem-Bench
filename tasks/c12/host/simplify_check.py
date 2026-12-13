"""Bounded host arithmetic on data-only expression trees received from a verifier."""
import json
import os
from pathlib import Path
import resource
import subprocess
import sys

from ..upstream import VERSION as SYMPY_VERSION

HOST_ENV = {"PATH": os.defpath, "LC_ALL": "C.UTF-8"}
HOST_ROOT = Path(__file__).resolve().parents[3]
HOST_FLAGS = ("-E", "-s")


def check_host_dependencies():
    """Check the pinned imports in the same isolated interpreter as the workers."""
    message = (
        f"Install sympy=={SYMPY_VERSION} and mpmath==1.3.0 in the host Python "
        f"environment used by {sys.executable}. The scorer imports them with -E -s."
    )
    try:
        result = subprocess.run(
            [sys.executable, *HOST_FLAGS, "-c",
             "import sympy, mpmath; print(sympy.__version__, mpmath.__version__)"],
            cwd=HOST_ROOT, env=HOST_ENV, capture_output=True, text=True, timeout=15,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"Checking the host math dependencies timed out. {message}") from exc
    if result.returncode != 0 or result.stdout.strip() != f"{SYMPY_VERSION} 1.3.0":
        raise RuntimeError(message)


def bounded(case, tree, mode, options=(), timeout=8):
    payload = json.dumps([case,tree],allow_nan=False).encode()
    if len(payload) > 16384:
        raise ValueError("Oversized expression response")
    try:
        result = subprocess.run([sys.executable,*HOST_FLAGS,"-m",__spec__.name,mode,*options],input=payload,
                                cwd=HOST_ROOT, env=HOST_ENV,
                                stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                                timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError("Symbolic comparison timed out") from exc
    if result.returncode != 0:
        raise ValueError("Symbolic verification failed")
    return json.loads(result.stdout)


def check(case, tree, timeout=8):
    return tuple(bounded(case,tree,"--simplify",timeout=timeout))


def check_solutions(case, rows, library, points_seed):
    return bounded(case,rows,"--solvers",(str(Path(library).resolve()),str(points_seed)))


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CPU,(6,7))
    resource.setrlimit(resource.RLIMIT_AS,(768<<20,768<<20))
    import sympy
    from .simplification import measure
    case, tree = json.loads(sys.stdin.buffer.read(16385))
    if sys.argv[1] == "--simplify":
        result = measure(sympy,case,tree)
    elif sys.argv[1] == "--solvers":
        from .solvers import verify, load_probe
        result = verify(sympy,case,tree,load_probe(sys.argv[2]),int(sys.argv[3]))
    else:
        raise ValueError("Unknown host check")
    print(json.dumps(result,allow_nan=False))

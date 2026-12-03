"""Bounded host arithmetic on data-only expression trees received from a verifier."""
import json
import os
from pathlib import Path
import resource
import subprocess
import sys


def bounded(case, tree, mode, options=(), timeout=8):
    payload = json.dumps([case,tree],allow_nan=False).encode()
    if len(payload) > 16384:
        raise ValueError("Oversized expression response")
    try:
        result = subprocess.run([sys.executable,"-E","-s","-m",__spec__.name,mode,*options],input=payload,
                                cwd=Path(__file__).resolve().parents[3],
                                env={"PATH":os.defpath,"LC_ALL":"C.UTF-8"},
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

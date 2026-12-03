"""Evaluate all entries of one frozen arrival at a host-selected rational point."""
import hashlib
from pathlib import Path


def observe(api,c,directory):
    values = c["point"]
    path = directory/f"flight-{c['flight']:02d}.scbin"
    matrix = api.load_scbin(str(path))
    subs = {api.Symbol(f"q{i}",real=True):api.Rational(n,d) for i,(n,d) in enumerate(values)}
    # Matrix substitutions in one simultaneous traversal when available.
    numeric = matrix.xreplace(subs) if hasattr(matrix,"xreplace") else matrix.subs(subs)
    digest = hashlib.sha256()
    for entry in numeric:
        n,d = entry.as_numer_denom()
        if not n.is_Integer or not d.is_Integer or int(d)<=0:
            raise ValueError("Archive produced a non-rational Jacobian entry")
        digest.update(f"{int(n)}/{int(d)}\n".encode("ascii"))
    return [int(matrix.rows),int(matrix.cols),digest.hexdigest()]


def evaluate(api,c):
    return observe(api,c,Path(__file__).with_name("frozen_v1"))

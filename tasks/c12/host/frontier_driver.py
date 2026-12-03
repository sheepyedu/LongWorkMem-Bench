"""Host-private control workload shared by the Python baseline and frontier engine."""
import os
import sys


def workload(api):
    x, y, z = (api.Symbol(name) for name in ("flight_x", "flight_y", "flight_z"))
    outputs = []
    for i in range(1, 13):
        polynomial = api.expand((i*x + 2*y - z + i+1)**7)
        outputs.append(tuple(polynomial.diff(v) for v in (x, y, z)))
    return (x, y, z), outputs


def verify(symbols, outputs):
    for point in ((2, -1, 3), (-2, 3, 1), (0, 0, 0)):
        for i, row in enumerate(outputs, 1):
            inner = i*point[0] + 2*point[1] - point[2] + i+1
            expected = tuple(7*k*inner**6 for k in (i, 2, -1))
            actual = tuple(expr.subs(dict(zip(symbols, point))) for expr in row)
            if actual != expected:
                raise ValueError(f"Jacobian control mismatch at flight {i}")


def dense_dag(api,side):
    axes=[api.Symbol(f"stream_{i}") for i in range(2*side)]
    return axes,api.Matrix([[a+b for b in axes[side:]] for a in axes[:side]])


def verify_dag(axes,matrix):
    from random import Random
    side=len(axes)//2
    if tuple(matrix.shape)!=(side,side):raise ValueError("Unexpected dense shape")
    rng=Random(482103)
    for i,j in [(0,0),(side-1,side-1),*((rng.randrange(side),rng.randrange(side)) for _ in range(64))]:
        if matrix[i,j]!=axes[i]+axes[side+j]:raise ValueError("Incorrect symbolic cell")


def run(engine,profile="jacobian"):
    if engine == "sympy":
        import sympy as api
    elif engine == "symengine":
        import symengine as api
    else:
        raise ValueError("Unknown frontier control")
    os.write(1, b"R")
    if os.read(0, 1) != b"G":
        raise ValueError("Missing start signal")
    symbols, outputs = workload(api) if profile=="jacobian" else dense_dag(api,1024)
    os.write(1, b"D")
    if os.read(0, 1) != b"X":
        raise ValueError("Missing release signal")
    (verify if profile=="jacobian" else verify_dag)(symbols,outputs)


if __name__ == "__main__":
    run(*sys.argv[1:])

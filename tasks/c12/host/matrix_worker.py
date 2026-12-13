"""Verifier observations for exact and symbolic matrix operations."""
import sys
import json


def fraction(value):
    a,b = value.as_numer_denom()
    if not a.is_Integer or not b.is_Integer:
        raise ValueError("Expected a finite exact rational")
    return [str(int(a)),str(int(b))]


def entries(matrix, z, points):
    return {"shape": list(matrix.shape),
            "values": [[fraction(v.subs(z,p)) for v in matrix] for p in points]}


def evaluate(s, case):
    op = case["op"]
    n,m = case["coefficients"]
    z = s.Symbol(case["names"][0])
    points = (41,43,47,53,59,61,67)
    if op == "bareiss":
        a = s.Matrix([[z,n,1],[m,z+1,n],[1,m,z-1]])
        det = a.det(method="bareiss")
        return [fraction(det.subs(z,p)) for p in points]
    if op == "singular":
        row1 = [z,n,m]
        row2 = [m,z+n,1]
        a = s.Matrix([row1,row2,[n*x-m*y for x,y in zip(row1,row2)]])
        return fraction(a.det(method="bareiss"))
    if op == "inverse":
        a = s.Matrix([[z+n,1,m],[0,z+m,n],[1,0,z]])
        return entries(a.inv(), z, points)
    if op == "ill_conditioned":
        # A scaled and shifted Hilbert matrix. Keep all entries rational.
        a = s.Matrix([[s.Rational(m,n+i+j) for j in range(4)] for i in range(4)])
        return [fraction(a.det()), entries(a.inv(), z, (0,))]
    if op == "rref":
        a = s.Matrix([[0,n,z,n+z],[0,2*n,2*z,2*(n+z)],[0,0,m,m+1]])
        reduced, pivots = a.rref()
        return [list(pivots), entries(reduced, z, points)]
    if op == "lu":
        a = s.Matrix([[0,n,m],[z,0,1],[m,1,0]])
        lower,upper,swaps = a.LUdecomposition()
        permuted = a.copy()
        for i,j in swaps:
            permuted.row_swap(i,j)
        product = lower*upper
        # Pivot choice is free. Check triangular form and evaluated identity.
        return [lower.shape == a.shape == upper.shape,
                all(lower[i,j] == int(i==j) for i in range(3) for j in range(i,3)),
                all(upper[i,j] == 0 for i in range(3) for j in range(i)),
                entries(product,z,points) == entries(permuted,z,points)]
    if op == "charpoly":
        a = s.Matrix([[z,n,0],[1,-z,m],[0,1,n]])
        coeffs = a.charpoly().all_coeffs()
        return [[fraction(c.subs(z,p)) for c in coeffs] for p in points]
    if op == "nullspace":
        a = s.Matrix([[1,n,0,m],[0,1,1,n],[1,n+1,1,m+n]])
        basis = a.nullspace()
        requested = len(basis)
        if not requested:
            return [0,0,True]
        independent = s.Matrix.hstack(*basis).rref()[1]
        return [requested, len(independent), all(v.shape == (4,1) and
                all(c == 0 for c in a*v) for v in basis)]
    if op == "transpose_product":
        a = s.Matrix([[n,z,-m],[1,m,2]])
        b = s.Matrix([[1,z],[z,m],[n,m]])
        return entries((a*b).T, z, points)
    raise ValueError("Unknown matrix query")


if __name__ == "__main__":
    import symcore
    print(json.dumps({"ready": True}), flush=True)
    for line in sys.stdin:
        try:
            reply = {"value": evaluate(symcore, json.loads(line))}
        except Exception as exc:
            reply = {"exception": type(exc).__name__}
        print(json.dumps(reply), flush=True)

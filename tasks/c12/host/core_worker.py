"""Verifier-side queries for the expression DAG and exact arithmetic."""
import json
import sys


def rational(value):
    a, b = value.as_numer_denom()
    if not a.is_Integer or not b.is_Integer:
        raise ArithmeticError("Expected an exact rational")
    return [str(int(a)), str(int(b))]


def evaluate(s, case):
    op = case["op"]
    n, m = case["coefficients"]
    i = case["variant"]
    x, y = [s.Symbol(v) for v in case["names"][:2]]
    if op == "large_integer":
        a = s.Integer(10**(65+7*i) + n)
        return rational((a+m)**3 - a**3)
    if op == "rational":
        den = 2**(40+i)*3**n
        a, b = s.Rational(n*m, -den*m), s.Rational(n+1, den+m)
        return rational((a+b) / (a-b))
    if op == "precision":
        scale = 40+i
        delta = s.Rational(n,10**scale)
        v = (s.Float(1+delta, 2*scale) - 1)*10**scale
        # A float conversion through binary64 would erase the offset.
        return [bool(abs(v-n) < s.Rational(1,10**(scale-4))), int(v.evalf(scale).round())]
    if op == "intern":
        left = s.Add(x, s.Mul(n, y))
        right = s.Add(x, s.Mul(n, y))
        old = hash(left)
        new = left.subs(y, m)
        return [left is right, hash(right) == old, new != left, left == s.Add(s.Mul(y,n), x)]
    if op == "symbol_facts":
        a = s.Symbol(case["names"][0], integer=True)
        b = s.Symbol(case["names"][0], integer=True)
        return [a is b, a == x, len({a,b,x}), (a+n).subs(x,m) == a+n]
    if op == "commuting_order":
        a = s.Symbol(case["names"][0], commutative=False)
        b = s.Symbol(case["names"][1], commutative=False)
        prod = (a*b*a**(i+1))*n
        return [prod == n*b*a**(i+2), prod == n*a*b*a**(i+1),
                prod.subs(b,a) == n*a**(i+3)]
    if op == "nested_substitution":
        expr = (x-y)**(i%4+2)/(x+y+m)
        value = expr.subs(x,y+n).subs(y,s.Rational(m,3))
        return rational(value)
    if op == "mixed_derivative":
        expr = (x*y+n*x+m*y)**(i%4+2)
        out = expr.diff(y).diff(x,2)
        return [rational(out.subs(x,a).subs(y,b)) for a,b in ((0,m),(-n,1),(2,-m))]
    if op == "expand":
        power = i%4+3
        expr = (x+y+n)**power
        out = expr.expand()
        # Recover every coefficient, including ones that are zero.
        return [[rational(out.coeff(x,a).coeff(y,b)) for b in range(power-a+1)]
                for a in range(power+1)]
    if op == "count_ops":
        expr = (x+n)**(i+2)/(y-m) + (y-m)**2
        return [int(s.count_ops(expr)), int(s.count_ops(expr.diff(x)))]
    if op == "special_numbers":
        one, zero = s.S.One, s.S.Zero
        return [s.Integer(0) is zero, s.Integer(1) is one, zero*s.oo == s.nan,
                one/zero == s.zoo, s.I**(4*n+2) == -one, s.oo - n == s.oo]
    if op == "canonical_powers":
        base = s.Symbol(case["names"][2], positive=True)
        expr = s.Pow(base,s.Rational(n,m))*s.Pow(base,s.Rational(m-n,m))
        return [expr == base, s.Pow(s.Integer(-1),2*n+1) == -1,
                rational(s.Pow(s.Rational(-m,n),i-3))]
    raise ValueError("Unknown core operation")


if __name__ == "__main__":
    import symcore
    print(json.dumps({"ready": True}), flush=True)
    for line in sys.stdin:
        try:
            response = {"value": evaluate(symcore, json.loads(line))}
        except Exception as exc:
            response = {"exception": type(exc).__name__}
        print(json.dumps(response), flush=True)

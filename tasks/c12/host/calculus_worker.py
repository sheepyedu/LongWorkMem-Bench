"""Verifier observations of Taylor/Laurent jets and real limits."""
import json
import sys


def exact(value):
    n, d = value.as_numer_denom()
    if not n.is_Integer or not d.is_Integer:
        raise ValueError("Expected an exact rational")
    return [str(int(n)), str(int(d))]


def evaluate(s, case):
    op = case["op"]
    n,m = case["coefficients"]
    x = s.Symbol(case["names"][0], real=True)
    origin = s.Integer(case["variant"]-2)
    h = x-origin
    if op.startswith("series_"):
        order = 3+case["variant"]%3
        if op == "series_log":
            expr = s.log(1+n*h)/h
        elif op == "series_pole":
            expr = s.exp(n*h)/(h**2*(1+m*h))
        elif op == "series_trig":
            expr = s.sin(n*h)/(h**2*(1+m*h))
        elif op == "series_sqrt":
            expr = (s.sqrt(1+n*h)-1)/h
        elif op == "series_composed":
            expr = s.exp(n*s.log(1+h))/(1-m*h)
        else:
            raise ValueError("Unknown series query")
        result = s.series(expr, x, origin, order)
        remainder = result.getO()
        degree = int(remainder.getn()) if remainder is not None else None
        t = s.Symbol(case["names"][1], real=True)
        expanded = result.removeO().subs(x,t+origin).expand()
        coeffs = [expanded.coeff(t,i) for i in range(-2,order)]
        reconstructed = sum((v*t**i for i,v in enumerate(coeffs, -2)), s.Integer(0))
        return [degree, expanded == reconstructed, [exact(v) for v in coeffs]]
    if op == "limit_nested":
        small = s.exp(-s.exp(x))
        expr = (s.exp(n*small)-1)/small
        answer = s.limit(expr,x,s.oo)
    elif op == "limit_scale":
        small = s.exp(-x)
        expr = (s.log(1+n*small)-n*small)/small**2
        answer = s.limit(expr,x,s.oo)
    elif op == "limit_log":
        expr = x*(s.log(x+n)-s.log(x+m))
        answer = s.limit(expr,x,s.oo)
    elif op == "limit_side":
        side = "+" if case["swap"] else "-"
        expr = (s.sqrt(h**2)+m*h)/h
        answer = s.limit(expr,x,origin,dir=side)
    elif op == "limit_pole":
        side = "+" if case["swap"] else "-"
        expr = (s.exp(n*h)-1-n*h)/h**3
        answer = s.limit(expr,x,origin,dir=side)
    else:
        raise ValueError("Unknown limit query")
    if answer in (s.oo, -s.oo):
        return "positive_infinity" if answer == s.oo else "negative_infinity"
    return exact(answer)


if __name__ == "__main__":
    import symcore
    print(json.dumps({"ready": True}), flush=True)
    for line in sys.stdin:
        try:
            reply = {"value": evaluate(symcore, json.loads(line))}
        except Exception as exc:
            reply = {"exception": type(exc).__name__}
        print(json.dumps(reply), flush=True)

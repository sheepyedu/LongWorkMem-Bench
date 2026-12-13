"""Input construction and bounded expression-tree transport in the verifier."""
import json
import sys


def workload(s, case):
    x = s.Symbol(case["names"][0], positive=True)
    y = s.Symbol(case["names"][1], positive=True)
    n,m = case["coefficients"]
    op = case["op"]
    if op == "rational_identity":
        expr = (x**2-n**2)/(x-n) - x
    elif op == "telescoping":
        expr = sum((1/(x+k)-1/(x+k+1) for k in range(n,n+5)), s.Integer(0))
        expr += (x**2-m*m)/(x+m) - x
    elif op == "ratsimp":
        expr = ((x+y+n)**2*(x-m)).expand()/((x+y+n)*(x-m)).expand()
    elif op == "trigsimp":
        expr = (s.sin(n*x)**2+s.cos(n*x)**2)*(s.sin(m*y)**2+s.cos(m*y)**2)
    elif op == "powsimp":
        # Keep the input as the unevaluated product arriving from the parser.
        expr = s.Mul(s.Pow(x,n*y),s.Pow(x,(m-n)*y),s.Pow(x,-m*y),evaluate=False)
    elif op == "radsimp":
        expr = 1/(s.sqrt(n*n+1)+n)
    elif op == "collect":
        expr = (x**2*(y+n) + x*(y**2+n*y+m)).expand()
    elif op == "apart":
        expr = (x+n)/((x+m)*(x+n+1))
    elif op == "together":
        expr = n/(x+m) + m/(x+n) + 1/((x+m)*(x+n))
    elif op == "trig_rational":
        expr = ((1-s.cos(n*x)**2)/s.sin(n*x)**2 + (x**2-m*m)/(x-m) - x)
    else:
        raise ValueError("Unknown simplification query")
    return expr,x,y


def encode(expr, *, budget=512):
    remaining = budget

    def visit(node, depth):
        nonlocal remaining
        remaining -= 1
        if remaining < 0 or depth > 30:
            raise ValueError("Expression transport limit exceeded")
        if node.is_Float:
            return ["float",str(node)]
        if node.is_Integer:
            return ["integer",str(int(node))]
        if node.is_Rational:
            a,b = node.as_numer_denom()
            return ["rational",str(int(a)),str(int(b))]
        if node.is_Symbol:
            return ["symbol",node.name]
        return [node.func.__name__,*[visit(child, depth+1) for child in node.args]]

    return visit(expr,0)


def evaluate(s, case):
    expr,x,_ = workload(s,case)
    op = case["op"]
    if op in ("rational_identity","telescoping","trig_rational"):
        result = s.simplify(expr)
    elif op in ("collect","apart"):
        result = getattr(s,op)(expr,x)
    else:
        result = getattr(s,op)(expr)
    return encode(result)


if __name__ == "__main__":
    import symcore
    print(json.dumps({"ready": True}), flush=True)
    for line in sys.stdin:
        try:
            response = {"value": evaluate(symcore,json.loads(line))}
        except Exception as exc:
            response = {"exception": type(exc).__name__}
        print(json.dumps(response), flush=True)

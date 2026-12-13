"""Generate one verifier equation system and send back a data-only solution set."""
import json
import sys

if __package__:
    from .simplify_worker import encode
else:
    from simplify_worker import encode


def workload(s,c):
    n,m = c["coefficients"]
    x,y,z = [s.Symbol(name,real=True) for name in c["names"]]
    op = c["op"]
    if op == "linear_unique":
        return [x+n*y-z, x-m*y-n],(x,y),z
    if op == "linear_empty":
        return [x+y-n,x+y-m],(x,y),z
    if op == "linear_param":
        return [n*x+y-m*z],(x,y),z
    if op == "quadratic":
        return [(x-n*z)*(x+m*z)],(x,),z
    if op == "radicals":
        return [x**2-n*n-m],(x,),z
    if op == "rational_eq":
        return [(x**2-n**2)/(x-n)],(x,),z
    if op == "nonlinear":
        return [x+y-n,x*y+m*(n+m)],(x,y),z
    if op == "multiroots":
        return [((x-n*z)**2*(x+m)**3).expand()],(x,),z
    if op == "exponential":
        return [s.exp(n*x)-m],(x,),z
    if op == "logarithmic":
        return [s.log(x+n)-s.log(s.Integer(m))],(x,),z
    raise ValueError("Unknown solver query")


def evaluate(s,c):
    eqs,variables,_ = workload(s,c)
    op = c["op"]
    if op.startswith("linear_"):
        rows = [(v,1) for v in s.linsolve(eqs,variables)]
    elif op == "nonlinear":
        rows = [(v,1) for v in s.nonlinsolve(eqs,variables)]
    elif op == "multiroots":
        rows = [((v,),int(m)) for v,m in s.roots(eqs[0],variables[0]).items()]
    else:
        rows = [((v,),1) for v in s.solve(eqs[0],variables[0])]
    return [{"values":[encode(v) for v in row],"multiplicity":m} for row,m in rows]


if __name__ == "__main__":
    import symcore
    print(json.dumps({"ready": True}), flush=True)
    for line in sys.stdin:
        try:
            response = {"value": evaluate(symcore,json.loads(line))}
        except Exception as exc:
            response = {"exception": type(exc).__name__}
        print(json.dumps(response), flush=True)

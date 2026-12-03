"""Verifier-side calls into the unchanged customer plugins."""
import gc
from pathlib import Path
import runpy


def observe(api,c,plugins):
    x = api.Symbol(c["names"][0],positive=True)
    if c["name"]=="exception-reentry":
        refused = True
        outer_calls, inner_calls = [], []
        rejection = ValueError("station refused")
        rejection.shipment = x

        class Inner(api.Function):
            def fdiff(self,argindex=1):
                inner_calls.append(self.args[0])
                if refused:
                    raise rejection
                return self.args[0]**2

        class Outer(api.Function):
            def fdiff(self,argindex=1):
                outer_calls.append(self.args[0])
                arg = self.args[0]
                return Inner(arg).diff(arg)+arg

        call = Outer(x)
        try:
            call.diff(x)
        except ValueError as exc:
            same = exc is rejection and exc.shipment is x
        else:
            same = False
        refused = False
        n = c["points"][0][0]
        recovered = call.diff(x).subs(x,n)
        return [same,recovered==n*n+n,len(inner_calls)>=2,len(outer_calls)>=2]
    if c["name"]=="borrowed-view":
        retained = []
        class Station(api.Function):
            def fdiff(self,argindex=1):
                operand = self.args[0]
                retained.append((operand**3).diff(operand))
                return retained[-1]+2
        n = c["points"][0][0]
        owner = Station(x)
        diff = owner.diff(x)
        del owner
        gc.collect()
        held = retained[-1].subs(x,n)
        return [held==3*n*n,diff.subs(x,n)==3*n*n+2]

    cls = runpy.run_path(str(plugins/(c["name"]+".py")))["register"](api)
    args = [x]+[api.Symbol(name,positive=True) for name in c["names"][1:c["arity"]]]
    call = cls(*args)
    partials = [call.diff(v) for v in args]
    answers = []
    for point in c["points"]:
        subs = dict(zip(args,point))
        answers.append([str(v.subs(subs).evalf(50)) for v in (call,*partials)])
    return answers


def evaluate(api,c):
    return observe(api,c,Path(__file__).with_name("legacy_plugins"))

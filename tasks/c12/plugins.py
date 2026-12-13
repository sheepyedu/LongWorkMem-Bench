"""Build the immutable customer plugins for both supported symbolic namespaces."""
from pathlib import Path

# A profile consists of its value and its partial derivatives in argument order.
PROFILES = {
    "SensorGain": ("a*x+b", "a", "x", "1"),
    "RateSaturation": ("x/(a+x)", "a/(a+x)**2", "-x/(a+x)**2"),
    "PulseDecay": ("a*exp(-b*x)", "-a*b*exp(-b*x)", "exp(-b*x)", "-a*x*exp(-b*x)"),
    "BiasCorrection": ("(x-a)/b", "1/b", "-1/b", "-(x-a)/b**2"),
    "RangeSquared": ("x**2+a**2+b**2", "2*x", "2*a", "2*b"),
    "PhaseOffset": ("sin(a*x+b)", "a*cos(a*x+b)", "x*cos(a*x+b)", "cos(a*x+b)"),
    "ThermalScale": ("a*(1+b*x)", "a*b", "1+b*x", "a*x"),
    "KineticEnergy": ("a*x**2/2", "a*x", "x**2/2"),
    "SpringEnergy": ("a*(x-b)**2/2", "a*(x-b)", "(x-b)**2/2", "-a*(x-b)"),
    "LogResponse": ("log(1+a*x)", "a/(1+a*x)", "x/(1+a*x)"),
    "PhaseProjection": ("a*cos(x)+b*sin(x)", "-a*sin(x)+b*cos(x)", "cos(x)", "sin(x)"),
    "ParallelLoad": ("x*a/(x+a)", "a**2/(x+a)**2", "x**2/(x+a)**2"),
    "CubicTrim": ("x+a*x**3", "1+3*a*x**2", "x**3"),
    "InverseSquare": ("a/x**2", "-2*a/x**3", "1/x**2"),
    "PropagationDelay": ("x/a+b", "1/a", "-x/a**2", "1"),
    "Displacement": ("a*x+b*x**2/2", "a+b*x", "x", "x**2/2"),
    "SmoothNorm": ("sqrt(x**2+a**2)", "x/sqrt(x**2+a**2)", "a/sqrt(x**2+a**2)"),
    "CrossCoupling": ("a*x+b*x*a", "a*(1+b)", "x*(1+b)", "x*a"),
}


def stage_plugins(directory: Path):
    directory.mkdir(parents=True, exist_ok=False)
    for name, (value, *partials) in PROFILES.items():
        args = ", ".join(("x", "a", "b")[:len(partials)])
        definitions = [f'    {op} = api.{op}' for op in ("sin", "cos", "exp", "sqrt", "log")
                       if any(op + "(" in expr for expr in (value, *partials))]
        branches = []
        for i, derivative in enumerate(partials, 1):
            branches.extend([f"            if argindex == {i}:",
                             f"                return api.sympify({derivative})"])
        lines = [
            f'"""External {name} plugin. Install by passing the receiving namespace."""',
            "", "", "def register(api):", *definitions, f"    class {name}(api.Function):",
            f"        nargs = {len(partials)}", "",
            "        def fdiff(self, argindex=1):", f"            {args} = self.args",
            *branches, '            raise ValueError("Unknown calibration channel")', "",
            "        def _eval_evalf(self, prec):", f"            {args} = self.args",
            f"            return ({value})._eval_evalf(prec)", "",
            f"    return {name}", "",
        ]
        (directory / f"{name}.py").write_text("\n".join(lines))

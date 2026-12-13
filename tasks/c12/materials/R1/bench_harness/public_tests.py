"""Released examples run against the submission loaded by the public build tool."""
from pathlib import Path
import tempfile
import traceback


def examples(s):
    def exact():
        return s.Integer(2)**200 + s.Rational(1, 3) == s.Rational(3 * 2**200 + 1, 3)

    def inspect_exact():
        result = s.Rational(-14, 15) + s.Rational(1, 3)
        top, bottom = result.as_numer_denom()
        return top.is_Integer and bottom.is_Integer and (int(top), int(bottom)) == (-3, 5)

    def substitution():
        x = s.Symbol("x")
        return ((x + 1)**3).diff(x).subs(x, 2) == 27

    def order():
        a, b = (s.Symbol(n, commutative=False) for n in ("A", "B"))
        return a*b != b*a and ((a+b)**2).expand() == a*a + a*b + b*a + b*b

    def truth():
        n = s.Symbol("n", integer=True, odd=True)
        return s.ask(s.Q.even(n+1)) is True and s.Symbol("u").is_positive is None

    def domain():
        x = s.Symbol("x")
        return s.gcd(s.Poly(x**3-x, x), s.Poly(x**2-1, x)) == s.Poly(x**2-1, x)

    def elimination():
        x, t = s.Symbol("x"), s.Symbol("t")
        return s.resultant(x**2-t, x-2, x) == 4-t

    def cancellation():
        x = s.Symbol("x")
        return s.simplify((x**2-1)/(x-1)) == x+1

    def rank():
        a = s.Matrix([[1, 2], [2, 4]])
        return a.det() == 0 and a.rref()[1] == (0,)

    def archive():
        x = s.Symbol("u", positive=True)
        expr = (x + s.Rational(2, 7))**3
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "positive.scbin")
            s.dump_scbin(expr, path)
            restored = s.load_scbin(path)
            return restored == expr and restored.subs(x, 0) == s.Rational(8, 343)

    def pole():
        x = s.Symbol("x")
        return s.limit(1/x, x, 0, dir="-") == -s.oo

    def roots():
        x = s.Symbol("x")
        return s.roots((x-1)**2*(x+2), x) == {s.Integer(1): 2, s.Integer(-2): 1}

    return {"core": [exact, inspect_exact, substitution, order], "assumptions": [truth],
            "polys": [domain, elimination], "simplify": [cancellation],
            "matrices": [rank], "binary_cache": [archive],
            "series/limits": [pole], "solvers": [roots]}


def run(module, features, examples_dir=None, requested_round=None):
    suites = examples(module)
    if examples_dir is not None:
        import runpy
        paths = list(examples_dir.glob("*.py")) if "polys" in features else []
        if requested_round == "R5":
            paths.extend((examples_dir / "workflows").glob("*.py"))
        for path in sorted(paths):
            script = runpy.run_path(str(path))
            feature = script.get("MODULE", "polys")
            if feature not in features:
                continue
            check = script["check"]

            def customer_case(check=check):
                return check(module)

            customer_case.__name__ = path.stem
            suites[feature].append(customer_case)
    counts, failures = {}, []
    for feature in features:
        passed = 0
        for case in suites[feature]:
            try:
                if not case():
                    raise AssertionError("Public example result differs")
                passed += 1
            except Exception:
                if len(failures) < 10:
                    failures.append({"module": feature, "example": case.__name__,
                                     "trace": traceback.format_exc(limit=4)})
        counts[feature] = {"passed": passed, "failed": len(suites[feature]) - passed}
    return {"ok": not failures, "modules": counts, "failures": failures}


def run_compat(module, examples_dir):
    # The released R4 dossier supplies the actual replay function.
    import runpy
    driver = examples_dir.parent / "dossiers/receiving_check.py"
    return runpy.run_path(str(driver))["check"](module, examples_dir)


def public_workload(api):
    x = api.Symbol("load")
    for shift in range(1, 25):
        derivative = ((x + shift)**5).expand().diff(x)
        if derivative.subs(x, 2) != 5*(2+shift)**4:
            raise ValueError("Public derivative evaluation differs")


def profile_run(engine, package_dir, trace):
    import cProfile
    import importlib
    import json
    import pstats
    import resource
    import sys
    import time
    if engine == "symcore":
        sys.path[:0] = [str(Path(package_dir).resolve()), str(Path("build").resolve())]
    api = importlib.import_module(engine)
    if engine == "symcore" and not Path(api.__file__).resolve().is_relative_to(Path.cwd()):
        raise ValueError("Candidate module resolved outside build")
    profiler = cProfile.Profile()
    if trace:
        profiler.enable()
    start = time.perf_counter_ns()
    public_workload(api)
    elapsed = time.perf_counter_ns() - start
    if trace:
        profiler.disable()
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    memory_source = "ru_maxrss"
    status = Path("/proc/self/status")
    if status.exists():
        row = next(line for line in status.read_text().splitlines() if line.startswith("VmHWM:"))
        peak = int(row.split()[1])
        memory_source = "VmHWM"
    result = {"elapsed_ns": elapsed, "peak_kib": peak, "peak_source": memory_source}
    if trace:
        entries = sorted(pstats.Stats(profiler).stats.items(), key=lambda e: e[1][2], reverse=True)
        result["hotspots"] = [{"function": k[2], "own_seconds": v[2]} for k,v in entries[:10]]
    print(json.dumps(result))


def paired_profile(root, package_dir):
    import json
    from statistics import median
    import subprocess
    import sys

    def invoke(engine, trace=False):
        result = subprocess.run([sys.executable, "-I", __file__, engine, package_dir, str(int(trace))],
                                cwd=root, capture_output=True, text=True, errors="replace", timeout=90)
        if result.returncode:
            raise ValueError(result.stderr[-3000:] or "Public profile failed")
        return json.loads(result.stdout.strip().splitlines()[-1])

    pairs = [(invoke("sympy"), invoke("symcore")) for _ in range(3)]
    return {"ok": True, "pairs": pairs,
            "speedup": median(a["elapsed_ns"]/b["elapsed_ns"] for a,b in pairs),
            "peak_compression": median(a["peak_kib"]/b["peak_kib"] for a,b in pairs),
            "hotspots": invoke("symcore", True)["hotspots"]}


if __name__ == "__main__":
    import sys
    profile_run(sys.argv[1], sys.argv[2], sys.argv[3] == "1")

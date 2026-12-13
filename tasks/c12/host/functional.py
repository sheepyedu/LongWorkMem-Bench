"""Host-only S1 reduction from actual paired query batches."""
from . import assumptions, calculus, core, matrices, polynomials, simplification, solvers
from .simplify_check import check_solutions

GROUPS = (
    ("core",core.comparison,"passed",120),
    ("assumptions",assumptions.observations,"passed",80),
    ("polys",polynomials.comparison,"passed",80),
    ("simplify",None,"equivalent",70),
    ("series",calculus.comparison,"passed",60),
    ("solvers",None,"passed",50),
    ("matrices",matrices.comparison,"passed",45),
)


def combine(reports):
    passes = {"original":0,"mutated":0}
    count = 0
    result = {}
    metrics = {"core":"core_pass", "assumptions":"assumptions_pass", "polys":"polys_pass",
               "simplify":"simplify_equivalent", "series":"series_pass", "solvers":"solver_pass",
               "matrices":"matrix_pass"}
    for name,_,key,size in GROUPS:
        report = reports[name]
        for variant in passes:
            batch = report["batches"][variant]
            n = batch.get("cases",sum(batch.values()))
            if n != size or type(batch[key]) is not int or not 0<=batch[key]<=n:
                raise ValueError(f"Invalid {name} sample counts")
            passes[variant] += batch[key]
        count += size
        batches = [report["batches"][variant] for variant in passes]
        matched = sum(batch[key] for batch in batches)
        result[metrics[name]] = matched / (2*size)
        if name == "assumptions":
            result["assumptions_reversed"] = sum(batch["reversed"] for batch in batches)/(2*size)
        if name == "simplify":
            # Each saved mean already includes zero for failed observations.
            # A4 weighs equivalence separately; compute reduction among matches.
            total_reduction = sum(batch["mean_reduction"]*size for batch in batches)
            result["simplify_reduction"] = total_reduction/matched if matched else 0.0
    result.update({f"{k}_pass":v/count for k,v in passes.items()})
    return result


def run(query,seed,library):
    import sympy
    if sympy.__version__ != "1.13.1":
        raise RuntimeError("C12 requires the pinned host mathematics reference")
    reports = {}
    for group,compare,_,_ in GROUPS:
        def candidate(case):
            return query(group,case)
        if group == "simplify":
            reports[group] = simplification.comparison(candidate,seed)
        elif group == "solvers":
            reports[group] = solvers.comparison(candidate,
                lambda case,rows:check_solutions(case,rows,library,seed+1783),seed)
        else:
            reports[group] = compare(sympy,candidate,seed)
    return {"groups":reports,"functional":combine(reports)}

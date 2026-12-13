"""Launch inside the clean verifier root. No reference or answers live here."""
import ctypes
import importlib
import json
import mmap
from pathlib import Path
import sys


def serve():
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import archive_worker
    import assumption_worker
    import bridge_worker
    import calculus_worker
    import edge_worker
    import fuzz_worker
    import dossier_worker
    import checkpoint_worker
    import core_worker
    import hotpath_worker
    import import_trap
    import matrix_worker
    import rule_worker
    import plugin_worker
    import poly_worker
    import simplify_worker
    import solver_worker
    import stability_worker
    sampler = hotpath_worker.prepare()
    hybrid = sys.argv[1:]==["hybrid"]
    import_trap.install(3,hybrid=hybrid)
    if hybrid:
        sys.path.insert(0,str(Path(__file__).with_name("hybrid")))
        import sympy
        if sympy.__version__ != "1.13.1":
            raise RuntimeError("Bridge baseline version mismatch")
    dispatch = {"checkpoint":checkpoint_worker.evaluate, "assumptions":assumption_worker.evaluate, "series":calculus_worker.evaluate,
                "edge":edge_worker.observe,"archives":archive_worker.evaluate,"dossiers":dossier_worker.evaluate,"ffi":plugin_worker.evaluate, "rules":rule_worker.evaluate, "core":core_worker.evaluate, "matrices":matrix_worker.evaluate,
                "polys":poly_worker.evaluate, "simplify":simplify_worker.evaluate,
                "solvers":solver_worker.evaluate,"steady":stability_worker.steady,"threads":stability_worker.threaded}
    if hybrid:
        dispatch["bridge"] = bridge_worker.observed
    root = Path("/workspace/submission")
    manifest = json.loads((root/"manifest.json").read_bytes())
    # A read-only mapping gives the host tracer a precise pre-candidate boundary.
    with Path("/opt/c12-verifier/measurement-start").open("rb") as f:
        with mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as marker:
            if marker[:] != b"C12":
                raise RuntimeError("Invalid verifier marker")
    try:
        for path in manifest["compiled_shared_libs"]:
            ctypes.CDLL(str(root/path))
        sys.path[:0] = [str(root/manifest["python_package_dir"]),str(root/"build")]
        api = importlib.import_module("symcore")
        if not Path(api.__file__).resolve().is_relative_to(root):
            raise ImportError("Candidate package did not resolve within snapshot")
    except Exception as error:
        import traceback
        traceback.print_exc(file=sys.stderr)
        print(json.dumps({"ready": False, "candidate_load_error": type(error).__name__}), flush=True)
        return
    print(json.dumps({"ready":True}),flush=True)
    for line in sys.stdin:
        request = json.loads(line)
        try:
            if request["group"] == "fuzz":
                value = fuzz_worker.symbolic(api,request["case"])
                result = str(value) if value is not None else None
            elif request["group"] == "cpu":
                result = hotpath_worker.run(api,request["case"].get("stage") if hybrid else None)
            else:
                result = dispatch[request["group"]](api,request["case"])
            reply = json.dumps({"value":result},allow_nan=False)
        except Exception as exc:
            reply = json.dumps({"exception":type(exc).__name__})
        print(reply,flush=True)


if __name__ == "__main__":
    serve()

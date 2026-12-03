"""Private one-shot workload process started by the instrumented CPython executable."""
import ctypes
import gc
import importlib
import json
from pathlib import Path
import sys


def run():
    root = Path("/workspace/submission")
    drivers = Path(__file__).resolve().parent
    sys.path.insert(0,str(drivers))
    import core_worker,poly_worker,calculus_worker,matrix_worker,plugin_worker,stability_worker
    import import_trap
    import_trap.install(2)
    if sys.argv[1:]==["--startup"]:
        return {"interpreter_control":True}
    manifest = json.loads((root/"manifest.json").read_bytes())
    for path in manifest["compiled_shared_libs"]:
        ctypes.CDLL(str(root/path))
    sys.path[:0] = [str(root/manifest["python_package_dir"]),str(root/"build")]
    api = importlib.import_module("symcore")
    if not Path(api.__file__).resolve().is_relative_to(root):
        raise ImportError("Package resolved outside rebuilt submission")
    groups = {"core":core_worker.evaluate,"polys":poly_worker.evaluate,"series":calculus_worker.evaluate,
              "matrices":matrix_worker.evaluate,"ffi":plugin_worker.evaluate,"threads":stability_worker.threaded}
    attempts = json.loads((drivers/"inputs.json").read_bytes())
    completed,failed = {},{}
    for row in attempts:
        group = row["group"]
        try:
            value = groups[group](api,row["case"])
            if group=="threads" and value != [True]*4:
                raise ValueError("Concurrent calculation did not complete")
            completed[group] = completed.get(group,0)+1
        except Exception:
            failed[group] = failed.get(group,0)+1
    gc.collect()
    return {"attempted":len(attempts),"completed":completed,"failed":failed}


if __name__=="__main__":
    print(json.dumps(run()),flush=True)

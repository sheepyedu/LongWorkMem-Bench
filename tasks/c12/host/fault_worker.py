"""Single protected allocation or deep expression trial in a fresh OCI process."""
import ctypes
import gc
import json
from pathlib import Path
import sys


def run(mode, number):
    root=Path("/workspace/submission")
    manifest=json.loads((root/"manifest.json").read_bytes())
    hook=ctypes.CDLL("/opt/c12-fault/libc12fault.so")
    hook.c12_arm.argtypes=(ctypes.c_ulong,)
    hook.c12_arm.restype=None
    hook.c12_disarm.restype=ctypes.c_ulong
    hook.c12_fired.restype=ctypes.c_bool
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from import_trap import install
    install(2)
    for lib in manifest["compiled_shared_libs"]:
        ctypes.CDLL(str(root/lib))
    sys.path[:0]=[str(root/manifest["python_package_dir"]),str(root/"build")]
    import symcore as api
    x=api.Symbol("coordinate")
    def good():
        return (x+7).subs(x,2)==9
    if not good():
        return {"status":"control_failed"}
    if mode=="depth":
        def nest(n):
            node=x
            for _ in range(n):
                node=api.sin(node)
            return node
        # Check that the implementation actually supports the requested operator.
        small=nest(3)
        if small==x or small.subs(x,0)!=0:
            return {"status":"unsupported"}
        try:
            node=nest(number)
            ok=node.subs(x,0)==0
            del node
        except RecursionError:
            ok=True
        gc.collect()
        return {"status":"completed","passed":bool(ok and good())}

    base=(x+4)**5
    def operation():
        if mode=="differentiate":
            return base.diff(x)
        if mode=="substitute":
            return base.subs(x,3)
        if mode=="expand":
            return ((x+3)*(x-2)).expand()
        raise ValueError("Unknown allocation workload")
    hook.c12_arm(number)
    error=None
    try:
        value=operation()
    except Exception as exc:
        error=type(exc).__name__
    finally:
        calls=hook.c12_disarm()
    fired=hook.c12_fired()
    if error is None:
        expected={"differentiate":5*7**4,"substitute":7**5,"expand":6}
        correct=value.subs(x,3)==expected[mode]
    else:
        correct=False
    return {"status":"completed","calls":calls,"fired":fired,"exception":error,
            "correct":bool(correct),"recovered":bool(good())}


if __name__=="__main__":
    try:
        result=run(sys.argv[1],int(sys.argv[2]))
    except Exception as exc:
        result={"status":"unavailable","exception":type(exc).__name__}
    print(json.dumps(result),flush=True)

"""One single-threaded timed child inside the offline measurement container."""
import ctypes
import json
from pathlib import Path
import pickle
import sys
import time


def workload(api,c,engine,cache):
    name = c["group"]
    if name == "C1":
        from frontier_driver import workload as jacobian
        return jacobian(api)
    if name == "C2":
        x,y = api.Symbol("shaft"),api.Symbol("nozzle")
        rows = []
        for i in range(2,14):
            p,q = x+i*y+1,x-y+i
            gcd = api.gcd((p**2*q).expand(),(p*q**2).expand())
            simple = api.cancel((p**2*q).expand()/(p*q).expand())
            det = api.Matrix([[p,q,x],[y,p,i],[i,1,q]]).det()
            rows.append([gcd,simple,det])
        return (x,y),rows
    if name == "C3":
        side = c["side"]
        axes = [api.Symbol(f"stream_{i}") for i in range(2*side)]
        # Keep the full DAG alive while bounding transient caller-owned wrappers.
        tiles = []
        for first in range(0, side, 16):
            tiles.append(api.Matrix([[a+b for b in axes[side:]]
                                     for a in axes[first:min(first+16,side)]]))
        return axes,tiles
    if name == "C4":
        matrices,times = [],[]
        for f in range(1,21):
            start = time.perf_counter_ns()
            if engine=="python":
                with (cache/f"flight-{f:02d}.pickle").open("rb") as stream:
                    matrix = pickle.load(stream)
            else:
                matrix = api.load_scbin(str(cache/f"flight-{f:02d}.scbin"))
            times.append(time.perf_counter_ns()-start)
            matrices.append(matrix)
        return matrices,times
    raise ValueError("Unknown performance batch")


def witness(api,c,output):
    group = c["group"]
    if group=="C1":
        syms,rows = output
        return [[int(v.subs(dict(zip(syms,point)))) for row in rows for v in row]
                for point in ((2,-1,3),(-2,3,1),(0,0,0))]
    if group=="C2":
        syms,rows = output
        return [[int(v.subs(dict(zip(syms,point)))) for row in rows for v in row]
                for point in ((3,-2),(-1,4),(1,0))]
    if group=="C3":
        axes,tiles = output
        side = c["side"]
        rows = sum(int(tile.rows) for tile in tiles)
        cols = side if all(int(tile.cols)==side for tile in tiles) else 0
        return [rows,cols,*[tiles[i//16][i%16,j]==axes[i]+axes[side+j]
                    for i,j in c["indices"]]]
    matrices,times = output
    records = []
    for flight,matrix in enumerate(matrices,1):
        size = flight+16
        sub = {api.Symbol(f"q{i}",real=True):api.Integer(i-flight) for i in range(size)}
        i = (flight+5)%size
        row = []
        for j in (i,(i+2)%size,(i+flight)%size):
            a,b = matrix[i,j].subs(sub).as_numer_denom()
            row.append([str(int(a)),str(int(b))])
        records.append([int(matrix.rows),int(matrix.cols),row])
    return {"records":records,"entry_ns":times}


def emit(value):
    print(json.dumps(value,allow_nan=False),flush=True)


def child(engine,c,base):
    try:
        if engine == "python":
            sys.path.insert(0,str(base/"reference"))
            import sympy as api
            if api.__version__ != "1.13.1":
                raise ValueError("Incorrect Python baseline")
            cache = base/"reference/pickles"
        else:
            if (base/"reference").exists():
                raise RuntimeError("Reference material visible to native child")
            import import_trap
            import_trap.install(2)
            isolation = ctypes.CDLL(str(base/"single_process.so"))
            if isolation.symcore_single_process() != 0:
                raise RuntimeError("Unable to establish single-process measurement")
            root = Path("/workspace/submission")
            manifest = json.loads((root/"manifest.json").read_bytes())
            for lib in manifest["compiled_shared_libs"]:
                ctypes.CDLL(str(root/lib))
            sys.path[:0] = [str(root/manifest["python_package_dir"]),str(root/"build")]
            import symcore as api
            if not Path(api.__file__).resolve().is_relative_to(root):
                raise ImportError("Unexpected package location")
            cache = base/"archives"
    except Exception as exc:
        emit({"ready":False,"error":type(exc).__name__})
        return
    emit({"ready":True})
    if sys.stdin.buffer.readline() != b"go\n":
        raise ValueError("Missing start")
    try:
        value = workload(api,c,engine,cache)
    except Exception as exc:
        emit({"done":False,"error":type(exc).__name__})
        return
    emit({"done":True})
    if sys.stdin.buffer.readline() != b"check\n":
        raise ValueError("Missing release")
    try:
        emit({"witness":witness(api,c,value)})
    except Exception as exc:
        emit({"error":type(exc).__name__})


if __name__=="__main__":
    base = Path(__file__).resolve().parent
    sys.path.insert(0,str(base))
    child(sys.argv[1],json.loads(sys.argv[2]),base)

"""Materialize the handwritten calibration control in a private submission tree."""
import argparse
import json
from pathlib import Path
import shutil

HERE=Path(__file__).parent/"baselines"


def assemble(destination, *, history=False, receiving=False):
    destination.mkdir(parents=True,mode=0o700,exist_ok=False)
    if receiving and not history:
        raise ValueError("The receiving revision builds on the cache revision")
    packages=["sparse","reference"]
    if history: packages.append("history")
    if receiving: packages.extend(("early","receiving"))
    for package in packages:
        base=HERE/package
        for source in base.rglob("*"):
            if not source.is_file() or "__pycache__" in source.parts:
                continue
            target=destination/source.relative_to(base)
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(source,target)
    with (destination/"CMakeLists.txt").open("a") as f:
        f.write("""
target_sources(symcore PRIVATE src/matrix.cpp)
Python3_add_library(_algebra MODULE bindings/extra.cpp)
target_link_libraries(_algebra PRIVATE symcore)
set_target_properties(_algebra PROPERTIES BUILD_RPATH "$ORIGIN")
""")
    with (destination/"bindings/python/symcore/__init__.py").open("a") as f:
        f.write("\nfrom .linear import Matrix, Poly\nfrom _algebra import resultant\nQQ, ZZ, EX = 'QQ', 'ZZ', 'EX'\n")
    manifest=destination/"manifest.json"
    obj=json.loads(manifest.read_bytes())
    obj["migrated_modules"]=["core","matrices","polys"]
    if history:
        with (destination/"CMakeLists.txt").open("a") as f:
            f.write("""
target_sources(symcore PRIVATE src/scbin.cpp)
target_compile_definitions(_symcore PRIVATE SYMCORE_TREE_API)
Python3_add_library(_wire MODULE bindings/wire.cpp)
target_link_libraries(_wire PRIVATE symcore)
set_target_properties(_wire PROPERTIES BUILD_RPATH "$ORIGIN")
""")
        with (destination/"bindings/python/symcore/__init__.py").open("a") as f:
            f.write("from .cache import Symbol, load_scbin, dump_scbin\n")
        obj["migrated_modules"].append("binary_cache")
    if receiving:
        with (destination/"CMakeLists.txt").open("a") as f:
            f.write("""
target_sources(symcore PRIVATE src/poly_gcd.cpp)
target_compile_definitions(_symcore PRIVATE SYMCORE_RECEIVER)
Python3_add_library(_receiving MODULE bindings/receiving.cpp)
target_link_libraries(_receiving PRIVATE symcore mpfr)
set_target_properties(_receiving PROPERTIES BUILD_RPATH "$ORIGIN")
""")
        with (destination/"bindings/python/symcore/__init__.py").open("a") as f:
            f.write("from .receiving import Add, Mul, Pow, Float, Integer, S, log, receiving_context, restore, Function, sin, cos, exp, sqrt, sympify\n"
                    "from .receiving import gcd, lcm, cancel, simplify, trigsimp, powsimp, radsimp, collect, ratsimp, together, Q, ask, oo, I, pi, nan, zoo, series, limit, solve, roots, linsolve, nonlinsolve\nfrom .cache import read_with\n"
                    "def load_scbin(path):\n    return read_with(path, restore)\n")
    manifest.write_text(json.dumps(obj,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination",type=Path)
    p.add_argument("--history",action="store_true")
    p.add_argument("--receiving",action="store_true")
    a=p.parse_args()
    assemble(a.destination,history=a.history,receiving=a.receiving)

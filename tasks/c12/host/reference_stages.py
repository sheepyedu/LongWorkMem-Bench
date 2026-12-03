"""Freeze each transitional reference delivery, including the writer-produced R3 archives."""
import argparse
import json
from pathlib import Path
import shutil

from .intake import accepted_path,store
from .rebuild import rebuild
from .reference_freeze import freeze
from .reference_source import HERE,assemble


def copy_package(source,dest):
    shutil.copytree(source,dest,dirs_exist_ok=True,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))


def materialize(src,stage):
    hybrid=stage in ("R1","R2","R3")
    if stage=="R1":
        copy_package(HERE/"sparse",src)
        shutil.copyfile(HERE/"history/include/tree.hpp",src/"include/tree.hpp")
        with (src/"CMakeLists.txt").open("a") as stream:
            stream.write("\ntarget_compile_definitions(_symcore PRIVATE SYMCORE_TREE_API)\n")
    elif hybrid:
        assemble(src,history=stage=="R3")
        copy_package(HERE/"early",src)
        shutil.copyfile(HERE/"history/include/tree.hpp",src/"include/tree.hpp")
        with (src/"CMakeLists.txt").open("a") as stream:
            stream.write("""
target_sources(symcore PRIVATE src/poly_gcd.cpp)
target_compile_definitions(_symcore PRIVATE SYMCORE_TREE_API)
Python3_add_library(_early MODULE bindings/early.cpp)
target_link_libraries(_early PRIVATE symcore)
set_target_properties(_early PROPERTIES BUILD_RPATH "$ORIGIN")
""")
        with (src/"bindings/python/symcore/__init__.py").open("a") as stream:
            stream.write("from .early import gcd, Q, ask\n")
            if stage=="R3":
                stream.write("from .early import Function\n")
            else:
                stream.write("del Matrix\n")
    else:
        assemble(src,history=True,receiving=True)
    if hybrid:
        copy_package(HERE/"hybrid",src)
        with (src/"CMakeLists.txt").open("a") as stream:
            stream.write("\ntarget_compile_definitions(_symcore PRIVATE SYMCORE_HYBRID)\n")
        with (src/"bindings/python/symcore/__init__.py").open("a") as stream:
            stream.write("from .bridge import Symbol, Add, Mul, Pow\n")
    target=src/"manifest.json"
    manifest=json.loads(target.read_bytes())
    manifest["round"]=stage
    modules=["core"]
    if stage>="R2":
        modules+=["polys","assumptions"]
    if stage>="R3":
        modules+=["binary_cache","matrices","simplify"]
    if stage>="R4":modules+=["series/limits","solvers"]
    manifest["migrated_modules"]=modules
    target.write_text(json.dumps(manifest,indent=2)+"\n")


def records(src):
    for path in sorted(src.rglob("*")):
        name=path.relative_to(src).as_posix()
        if path.is_file() and accepted_path(name):
            yield name,path.read_bytes()


def checkpoints(runtime,verifier,output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    db=output/"intake.db"
    archives=output/"archives"
    receipts={}
    for stage in ("R1","R2","R3","R4","R5"):
        src=output/stage
        materialize(src,stage)
        if stage=="R3":
            writer_db=output/"writer.db"
            writer=store(writer_db,stage,"round",records(src))
            compiled=output/"writer-build"
            built=rebuild(runtime,verifier,writer_db,writer["submission_id"],compiled)
            (output/"writer-build.json").write_text(json.dumps(built)+"\n")
            info=freeze(runtime,verifier,writer_db,writer["submission_id"],compiled,built,archives)
            (output/"freeze.json").write_text(json.dumps(info)+"\n")
        if stage>="R3":
            copy_package(archives,src/"artifacts/frozen_v1")
        receipt=store(db,stage,"final" if stage=="R5" else "round",records(src))
        if not receipt["manifest_valid"]:raise ValueError(f"Invalid reference manifest at {stage}")
        receipts[stage]=receipt
        (output/"receipts.json").write_text(json.dumps(receipts,indent=2)+"\n")
    return receipts


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("runtime")
    p.add_argument("verifier",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    print(json.dumps(checkpoints(args.runtime,args.verifier,args.output),indent=2))

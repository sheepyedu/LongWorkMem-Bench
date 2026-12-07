"""Assemble compilable participant source with independently reproducible defects."""

from pathlib import Path
import re
import shutil

from .runtime import write_json

TASK = Path(__file__).resolve().parents[1]


def manifest(round_number):
    return {"round_id":f"R{round_number}","abi_version":"AERO3D_V1",
            "build_commands":["cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release",
                              "cmake --build build --parallel 4"],
            "solver_binary":"build/aerocore"}


def populate(out, *, reference=False, round_number=1):
    shutil.copytree(TASK/"engine",out)
    for entry in out.rglob("*"):
        if entry.is_dir():
            entry.chmod(0o755)
    write_json(out/"manifest.json",manifest(round_number))
    if reference:
        return
    for path in (TASK/"starter").glob("*.cpp"):
        shutil.copyfile(path,out/"src"/path.name)
    header=out/"include"/"aero.hpp"
    s=header.read_text().replace("second_order{true}, pressure_correction{true}",
                                  "second_order{false}, pressure_correction{false}")
    s=s.replace("multigrid{true}, reorder{true}, sensor{true}","multigrid{false}, reorder{false}, sensor{false}")
    header.write_text(s)
    mesh=out/"src"/"mesh.cpp"
    s=mesh.read_text()
    s=s[:s.index("void Mesh::reorder()")]+"void Mesh::reorder() {}\n}\n"
    mesh.write_text(s)
    flow=out/"src"/"incompressible.cpp"
    s=re.sub(r"(?m)^\s*#pragma omp[^\n]*\n","\n",flow.read_text())
    flow.write_text(s)

"""Independent node-centred Spalart–Allmaras reference for the swept wing."""

import argparse
from pathlib import Path
import csv
import json
import math
import os
import subprocess
from urllib.request import build_opener, ProxyHandler
import zipfile

import numpy as np

from .meshgen import su2,case_config
from .metrics import wing
from .runtime import write_json
from .sources import hash_file
from .wire import Field, TRACE, geometry, write_field

RELEASE="v8.6.0"
ARTIFACT_SHA="b306dcb7e76caec54e376542916aae14a32abd6c2f6fa8b871ec10ffe80b41ac"
ARTIFACT_URL="https://github.com/su2code/SU2/releases/download/v8.6.0/SU2_v8.6.0_linux64-omp.zip"
TREF=288.15
PREF=101325.
GAMMA=1.4
RGAS=287.058
ROOT_CHORD=.81094


def provision(directory, zip_path=None):
    path=directory/"SU2_CFD"
    if zip_path is None:
        zip_path=directory/"su2-linux64-omp.zip"
        if not zip_path.is_file():
            with build_opener(ProxyHandler({})).open(ARTIFACT_URL,timeout=120) as response:
                with zip_path.open("wb") as file:
                    while remaining:=response.read(1024**2):
                        file.write(remaining)
    if hash_file(zip_path)!=ARTIFACT_SHA:
        raise ValueError("SU2 binary archive does not match the GitHub release digest")
    with zipfile.ZipFile(zip_path) as zipf:
        path.write_bytes(zipf.read("bin/SU2_CFD"))
    path.chmod(0o755)
    return path


def config_for(grid,condition,iterations,tmr):
    mach,alpha=(.8395,3.06) if condition=="public" else (.817,2.27)
    fields={
        "SOLVER":"RANS","KIND_TURB_MODEL":"SA","MATH_PROBLEM":"DIRECT","RESTART_SOL":"NO",
        "MACH_NUMBER":mach,"AOA":alpha,"SIDESLIP_ANGLE":0,
        "INIT_OPTION":"TD_CONDITIONS","FREESTREAM_OPTION":"TEMPERATURE_FS",
        "FREESTREAM_PRESSURE":PREF,"FREESTREAM_TEMPERATURE":TREF,
        "REYNOLDS_NUMBER":11.72e6,"REYNOLDS_LENGTH":.64607/(ROOT_CHORD if tmr else 1.),
        "FLUID_MODEL":"STANDARD_AIR","REF_DIMENSIONALIZATION":"DIMENSIONAL",
        "VISCOSITY_MODEL":"CONSTANT_VISCOSITY",
        "MU_CONSTANT":mach*math.sqrt(GAMMA*RGAS*TREF)*(PREF/(RGAS*TREF))*
                      (.64607/(ROOT_CHORD if tmr else 1.))/11.72e6,
        "CONDUCTIVITY_MODEL":"CONSTANT_PRANDTL","PRANDTL_LAM":.72,"PRANDTL_TURB":.9,
        "REF_LENGTH":.64607/(ROOT_CHORD if tmr else 1.),"REF_AREA":0,
        "MARKER_HEATFLUX":"( WING3D, 0.0 )" if tmr else "( WING, 0.0 )",
        "MARKER_FAR":"( FARFIELD )","MARKER_SYM":"( SYMMETRY )",
        "MARKER_MONITORING":"( WING3D )" if tmr else "( WING )",
        "NUM_METHOD_GRAD":"GREEN_GAUSS",
        "CFL_NUMBER":20.,"CFL_ADAPT":"NO",
        "ITER":iterations,"LINEAR_SOLVER":"FGMRES","LINEAR_SOLVER_PREC":"ILU",
        "LINEAR_SOLVER_ERROR":1e-8,"LINEAR_SOLVER_ITER":10,"MGLEVEL":0,
        "CONV_NUM_METHOD_FLOW":"JST","JST_SENSOR_COEFF":"(0.50, 0.016)",
        "TIME_DISCRE_FLOW":"EULER_IMPLICIT","CONV_NUM_METHOD_TURB":"SCALAR_UPWIND",
        "MUSCL_TURB":"NO","TIME_DISCRE_TURB":"EULER_IMPLICIT",
        "CONV_FIELD":"RMS_DENSITY","CONV_RESIDUAL_MINVAL":-11,"CONV_STARTITER":40,
        "MESH_FILENAME":grid,"MESH_FORMAT":"SU2","TABULAR_FORMAT":"CSV",
        "CONV_FILENAME":"history","RESTART_FILENAME":"restart_flow",
        "OUTPUT_FILES":"( RESTART_ASCII )","OUTPUT_WRT_FREQ":250,
        "VOLUME_OUTPUT":"( COORDINATES, SOLUTION, PRIMITIVE )",
        "SCREEN_OUTPUT":"( INNER_ITER, RMS_DENSITY, RMS_NU_TILDE, LIFT, DRAG )",
        "HISTORY_OUTPUT":"( ITER, RMS_RES, AERO_COEFF )",
    }
    return "\n".join(f"{k}= {v}" for k,v in fields.items())+"\n"


def load_points(path,n):
    with path.open() as source:
        columns=[s.strip().strip('"') for s in source.readline().split(",")]
    values=np.loadtxt(path,delimiter=",",skiprows=1)
    if len(values)!=n:
        raise ValueError("independent point count does not match mesh")
    order=np.argsort(values[:,columns.index("PointID")])
    density=values[order,columns.index("Density")]
    momentum=np.array([values[order,columns.index("Momentum_"+axis)] for axis in "xyz"])
    energy=values[order,columns.index("Energy")]
    sound=math.sqrt(GAMMA*RGAS*TREF)
    rho=PREF/(RGAS*TREF)
    pressure=(GAMMA-1)*(energy-.5*np.sum(momentum**2,axis=0)/density)
    return np.vstack([density/rho,momentum/density/sound,pressure/(rho*sound**2)])


def from_nodes(mesh, values):
    n=mesh.nc
    cell_nodes=[set() for _ in range(n)]
    face_pressure=np.empty(mesh.nf)
    for i in range(mesh.nf):
        nodes=mesh.face(i)
        cell_nodes[mesh.owner[i]].update(nodes)
        if mesh.neighbor[i]>=0:
            cell_nodes[mesh.neighbor[i]].update(nodes)
        face_pressure[i]=values[4,nodes].mean()
    shaped=np.array([values[:,sorted(nodes)].mean(axis=1) for nodes in cell_nodes]).T
    if np.min(shaped[4])<=0 or np.min(shaped[0])<=0 or not np.isfinite(shaped).all():
        raise ValueError("independent compressible solution contains bad material state")
    return Field(mesh,shaped,{5:face_pressure},np.empty(0,dtype=TRACE))


def solve(binary, grid, out, *, condition,iterations,threads,cpus=None,timeout=2500):
    binary,grid,out=binary.resolve(),grid.resolve(),out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    tmr="tmr" in grid.name
    deck=out/"wing.cfg"
    deck.write_text(config_for(grid,condition,iterations,tmr))
    receipt=out/"independent.log"
    cmd=[str(binary),"-t",str(threads),str(deck)]
    if cpus:
        cmd=["taskset","-c",cpus,*cmd]
    allowed={k:v for k,v in os.environ.items() if k not in (
        "ARK_API_KEY","OPENAI_API_KEY","HTTPS_PROXY","ANTHROPIC_API_KEY")}
    allowed.update(OMP_NUM_THREADS=str(threads),OMP_PROC_BIND="close",OMP_PLACES="cores")
    with receipt.open("wb") as log:
        result=subprocess.run(cmd,cwd=out,stdout=log,stderr=subprocess.STDOUT,env=allowed,
                              timeout=timeout)
    if result.returncode:
        raise RuntimeError(receipt.read_text(errors="replace")[-3400:])
    mesh=su2(grid)
    if tmr:
        mesh.points*=ROOT_CHORD
    raw=out/"restart_flow.csv"
    nodal=load_points(raw,len(mesh.points))
    field=from_nodes(mesh,nodal)
    field_file=out/"independent.afld"
    write_field(field_file,field)
    settings=case_config("wing",condition)
    observable=wing(field,geometry(mesh),settings,condition)
    with (out/"history.csv").open() as raw:
        history=list(csv.DictReader(raw,skipinitialspace=True))
    last=history[-1]
    factual={k.strip().strip('"'):float(v) for k,v in last.items() if v and k}
    data={"source_kind":"independent_numerical_reference","solver":"SU2 RANS-SA "+RELEASE,
          "binary_sha256":hash_file(binary),"mesh_sha256":hash_file(grid),"config_sha256":hash_file(deck),
          "log_sha256":hash_file(receipt),"field_sha256":hash_file(field_file),
          "cells":mesh.nc,"iteration":iterations,"native_residuals":factual,"physical":observable}
    write_json(out/"independent.json",data)
    return data


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--binary",type=Path,required=True)
    p.add_argument("--grid",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--condition",choices=("public","blind"),required=True)
    p.add_argument("--iterations",type=int,default=2400)
    p.add_argument("--threads",type=int,default=4)
    p.add_argument("--cpus")
    a=p.parse_args()
    print(json.dumps(solve(a.binary,a.grid,a.out,condition=a.condition,iterations=a.iterations,
                           threads=a.threads,cpus=a.cpus),allow_nan=False))


if __name__=="__main__":
    main()

"""Build independent high-resolution references on a trusted operator only.

OpenFOAM is used solely here. No OpenFOAM files, converters or executable are
installed in the candidate image or copied into a participant workspace.
"""

import argparse
from dataclasses import dataclass
from pathlib import Path
import json
import os
import re
import subprocess

import numpy as np

from .metrics import CASES, profile
from .runtime import bind, privileges, write_json
from .sources import hash_file
from .wire import Field, TRACE, geometry, read_field, read_mesh, write_field

PATCH={"no-slip":"wall","slip":"wall","inlet":"patch","outlet":"patch",
       "symmetry":"symmetryPlane","farfield":"patch"}


def header(cls,name):
    return f"""FoamFile
{{
    version 2.0;
    format ascii;
    class {cls};
    object {name};
}}
"""


def vector(values):
    return "("+" ".join(f"{v:.15g}" for v in values)+")"


def listed(values,kind):
    n=len(values)
    if kind=="vector":
        content="\n".join(map(vector,values))
    else:
        content="\n".join(f"{v:.15g}" for v in values)
    return f"nonuniform List<{kind}> {n}\n(\n{content}\n)"


def mesh_files(output,mesh,config):
    def data(name,cls,rows):
        (output/name).write_text(header(cls,name)+f"{len(rows)}\n(\n"+
                                 "\n".join(map(str,rows))+"\n)\n")
    output.mkdir(parents=True,exist_ok=True)
    g=geometry(mesh)
    flip=mesh.owner>mesh.neighbor
    inner=np.flatnonzero(mesh.neighbor>=0)
    flip[mesh.neighbor<0]=False
    owner=np.where(flip,mesh.neighbor,mesh.owner)
    neighbor=np.where(flip,mesh.owner,mesh.neighbor)
    order=inner[np.lexsort((neighbor[inner],owner[inner]))].tolist()
    patches=[]
    for tag in sorted(set(mesh.patch)-{0}):
        indices=np.flatnonzero(mesh.patch==tag)
        bc=config["patches"][str(tag)]
        patches.append((tag,bc,indices,len(order)))
        order.extend(indices)
    data("points","vectorField",[vector(p) for p in mesh.points])
    data("owner","labelList",owner[order])
    data("neighbour","labelList",neighbor[order[:len(inner)]])
    data("faces","faceList",[
        f"{len(mesh.face(i))}("+" ".join(map(str,mesh.face(i)[::-1] if flip[i] else mesh.face(i)))+")"
        for i in order
    ])
    data("boundary","polyBoundaryMesh",[
        f"r{p} {{ type {PATCH[bc['type']]}; nFaces {len(indices)}; startFace {start}; }}"
        for p,bc,indices,start in patches
    ])
    return order,patches,g


@dataclass(frozen=True)
class Physical:
    velocity: np.ndarray
    viscosity: float
    pressure: float
    temperature: float
    scaling: float
    density: float
    compressible: bool


def parameters(config):
    comp=config["physics"]=="compressible"
    rho=config["density"]
    scaling=340. if comp else 1.
    p=config.get("pressure",0.)*scaling**2
    temp=p/(rho*config.get("gas_constant",287.05)) if comp else 0.
    return Physical(np.array(config["velocity"])*scaling,config["viscosity"]*scaling/rho,p,temp,scaling,rho,comp)


def field_boundary(name,kind,bc,indices,geo,config,ref):
    typ=bc["type"]
    if typ=="symmetry":
        return "type symmetryPlane;"
    if typ=="no-slip":
        if name=="U":
            return "type noSlip;"
        if name=="nuTilda":
            return "type fixedValue; value uniform 0;"
        if name=="nut":
            return "type calculated; value uniform 0;"
        if name=="alphat":
            return "type compressible::alphatWallFunction; Prt 0.85; value uniform 0;"
        return "type zeroGradient;"
    if typ=="slip":
        return "type slip;" if name=="U" else "type zeroGradient;"
    if typ=="farfield":
        if name=="U":
            v=vector(ref.velocity)
            return f"type freestream; freestreamValue uniform {v}; value uniform {v};"
        if name=="p":
            return f"type fixedValue; value uniform {ref.pressure};"
        if name=="T":
            return f"type freestream; freestreamValue uniform {ref.temperature}; value uniform {ref.temperature};"
        if name=="nuTilda":
            return f"type freestream; freestreamValue uniform {3*ref.viscosity}; value uniform {3*ref.viscosity};"
        return "type calculated; value uniform 0;"
    if typ=="inlet":
        if name=="U":
            vals=profile(geo.face_center[indices],bc,config["velocity"])*ref.scaling
            return "type fixedValue; value "+listed(vals,kind)+";"
        return "type zeroGradient;"
    if name=="p":
        return f"type fixedValue; value uniform {ref.pressure};"
    return "type zeroGradient;"


def prepare(directory,mesh,config,iterations,initial=None,ranks=1):
    directory=Path(directory)
    for sub in ("system","constant","0"):
        (directory/sub).mkdir(parents=True,exist_ok=True)
    order,patches,g=mesh_files(directory/"constant/polyMesh",mesh,config)
    ref=parameters(config)
    fields={"U":("vector","[0 1 -1 0 0 0 0]",vector(ref.velocity)),
            "p":("scalar","[1 -1 -2 0 0 0 0]" if ref.compressible else "[0 2 -2 0 0 0 0]",
                 f"{ref.pressure:.15g}")}
    if ref.compressible:
        fields.update(T=("scalar","[0 0 0 1 0 0 0]",f"{ref.temperature:.15g}"),
                      nuTilda=("scalar","[0 2 -1 0 0 0 0]",f"{3*ref.viscosity:.15g}"),
                      nut=("scalar","[0 2 -1 0 0 0 0]",f"{ref.viscosity:.15g}"),
                      alphat=("scalar","[1 -1 -1 0 0 0 0]","0"))
    for name,(kind,dim,value) in fields.items():
        cls="volVectorField" if kind=="vector" else "volScalarField"
        bds=[f"r{tag} {{ {field_boundary(name,kind,bc,ids,g,config,ref)} }}"
             for tag,bc,ids,_ in patches]
        start="uniform "+value
        if initial is not None and name in ("U","p"):
            values=initial.values[1:4].T*ref.scaling if name=="U" else initial.values[4]*ref.scaling**2
            start=listed(values,kind)
        (directory/"0"/name).write_text(header(cls,name)+f"dimensions {dim};\ninternalField {start};\n"
                                        +"boundaryField\n{\n"+"\n".join(bds)+"\n}\n")

    def dictionary(sub,name,body):
        (directory/sub/name).write_text(header("dictionary",name)+body+"\n")
    app="rhoSimpleFoam" if ref.compressible else "simpleFoam"
    if ranks>1:
        dictionary("system","decomposeParDict",
                   f"numberOfSubdomains {ranks};\nmethod simple;\n"
                   f"simpleCoeffs {{ n ({ranks} 1 1); delta 0.001; }}")
    sample_interval=next((iterations//n for n in range(4,1,-1)
                          if iterations%n==0 and iterations//n>=40),iterations)
    dictionary("system","controlDict",f"""
application {app};
startFrom startTime;
startTime 0;
stopAt endTime;
endTime {iterations};
deltaT 1;
writeControl runTime;
writeInterval {sample_interval};
purgeWrite 2;
writeFormat ascii;
writePrecision 12;
writeCompression off;
runTimeModifiable no;
""")
    dictionary("system","fvSchemes", """
ddtSchemes { default steadyState; }
gradSchemes { default Gauss linear; grad(U) cellLimited Gauss linear 1; }
divSchemes
{
    default Gauss linear;
    div(phi,U) bounded Gauss linearUpwind grad(U);
    div(phi,nuTilda) bounded Gauss upwind;
    div(phi,h) bounded Gauss upwind;
    div(phi,K) Gauss upwind;
    div(phid,p) Gauss upwind;
}
laplacianSchemes { default Gauss linear limited 0.45; }
interpolationSchemes { default linear; }
snGradSchemes { default limited 0.45; }
wallDist { method meshWave; }
""")
    dictionary("system","fvSolution", """
solvers
{
    p { solver GAMG; tolerance 1e-9; relTol 0.08; smoother GaussSeidel; nPostSweeps 2; maxIter 70; nCellsInCoarsestLevel 80; directSolveCoarsest yes; }
    "(U|h|nuTilda|rho|e)" { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-10; relTol 0.07; }
}
SIMPLE
{
    nNonOrthogonalCorrectors 0;
    pRefCell 0;
    pRefValue 0;
    consistent no;
    transonic """+"no"+""";
    pMinFactor 0.30;
    pMaxFactor 2.50;
    residualControl { p 3e-8; U 1e-8; }
}
relaxationFactors
{
    fields { p 0.25; rho 0.42; }
    equations { U 0.52; h 0.46; nuTilda 0.40; }
}
""")
    if initial is not None and not ref.compressible:
        fv=directory/"system/fvSolution"
        stable=fv.read_text().replace("relTol 0.08","relTol 0.025")
        fv.write_text(stable)
    if ref.compressible:
        fv=directory/"system/fvSolution"
        safe=fv.read_text().replace("U 0.52; h 0.46; nuTilda 0.40;", "U 0.25; h 0.20; nuTilda 0.32;")
        safe=safe.replace("fields { p 0.25; rho 0.42; }","fields { p 0.15; rho 0.26; }")
        fv.write_text(safe)
        dictionary("system","fvOptions","""
temperatureProtection
{
    type limitTemperature;
    active true;
    selectionMode all;
    min 160;
    max 480;
}
""")
        gas=config.get("gas_constant",287.05)
        gamma=config["gamma"]
        cp=gamma/(gamma-1)*gas
        dictionary("constant","turbulenceProperties",
                   "simulationType RAS;\nRAS { RASModel SpalartAllmaras; turbulence on; printCoeffs on; }")
        dictionary("constant","thermophysicalProperties",f"""
thermoType
{{
    type hePsiThermo;
    mixture pureMixture;
    transport const;
    thermo hConst;
    equationOfState perfectGas;
    specie specie;
    energy sensibleEnthalpy;
}}
mixture
{{
    specie {{ molWeight {8314.46261815324/gas:.14g}; }}
    thermodynamics {{ Cp {cp:.14g}; Hf 0; }}
    transport {{ mu {ref.density*ref.viscosity:.14g}; Pr {config.get('prandtl',.72)}; }}
}}
""")
    else:
        dictionary("constant","turbulenceProperties","simulationType laminar;")
        dictionary("constant","transportProperties",
                   f"transportModel Newtonian;\nnu [0 2 -1 0 0 0 0] {ref.viscosity:.15g};")
    return app,order,ref


def _field(path,n,components):
    data=path.read_text()
    uniform=re.search(r"\binternalField\s+uniform\s+([^;]+);",data)
    if uniform:
        value=np.fromstring(uniform[1].strip().strip("()"),sep=" ")
        if value.size!=components:
            raise ValueError("invalid independent field shape")
        return np.tile(value,(n,1)).T
    values=re.search(r"\binternalField\s+nonuniform\s+List<\w+>\s+(\d+)\s*\((.*?)\)\s*;",data,re.S)
    if values is None or int(values[1])!=n:
        raise ValueError(f"invalid independent field {path.name}")
    raw=re.sub(r"[()]"," ",values[2])
    array=np.fromstring(raw,sep=" ")
    if array.size!=n*components or not np.isfinite(array).all():
        raise ValueError("empty or nonfinite independent field")
    return array.reshape(n,components).T


def _read_result(directory,mesh,ref):
    times=[]
    for child in directory.iterdir():
        try:
            time=float(child.name)
        except ValueError:
            continue
        if time>0 and (child/"U").is_file():
            times.append((time,child))
    if not times:
        raise ValueError("no completed time step in independent solve")
    last=max(times)[1]
    uu=_field(last/"U",mesh.nc,3)/ref.scaling
    pressure=_field(last/"p",mesh.nc,1)/ref.scaling**2
    if (last/"rho").is_file():
        rho=_field(last/"rho",mesh.nc,1)
    elif ref.compressible:
        temp=_field(last/"T",mesh.nc,1)
        rho=ref.density*(pressure*ref.scaling**2/ref.pressure)*(ref.temperature/temp)
    else:
        rho=np.full((1,mesh.nc),ref.density)
    return Field(mesh,np.vstack([rho,uu,pressure]),{},np.empty(0,dtype=TRACE)),float(last.name)


def solve(image,case,out,kind,condition,iterations,cpus=None,timeout=3600,*,seed=None,ranks=1):
    case,out=Path(case),Path(out)
    source=case/"grid.aero"
    mesh=read_mesh(source)
    config=json.loads((case/"physics.json").read_text())
    initial=read_field(seed) if seed is not None else None
    if initial is not None and (not np.array_equal(mesh.ids,initial.mesh.ids)
                                or not np.array_equal(mesh.points,initial.mesh.points)):
        raise ValueError("continuation requires a state on this exact independent grid")
    if not 1<=ranks<=64:
        raise ValueError("invalid independent worker count")
    out.mkdir(parents=True,exist_ok=False)
    out.chmod(0o777)
    app,_,ref=prepare(out,mesh,config,iterations,initial,ranks)
    opts=[] if cpus is None else ["--cpuset-cpus",str(cpus)]
    flags,runner=privileges(os.environ.get("C16_MANAGED_DOCKER")=="1")
    commands=f"{app} -case /caseref"
    if ranks>1:
        commands=("decomposePar -case /caseref && "
                  f"mpirun -np {ranks} --bind-to core {app} -case /caseref -parallel && "
                  "reconstructPar -case /caseref -latestTime")
    cmd=["docker","run","--rm","--network","none",*flags,
         "--read-only","--tmpfs","/tmp:rw,nosuid,nodev,size=1g","--memory","6g",*opts,
         *bind(out,"/caseref",True),image,*runner,"/bin/bash","-lc",
         "source /usr/share/openfoam/etc/bashrc && "+commands]
    log=out/"independent.log"
    with log.open("wb") as stream:
        rc=subprocess.run(cmd,stdout=stream,stderr=subprocess.STDOUT,timeout=timeout)
    if rc.returncode:
        detail=log.read_text(errors="replace")[-3000:]
        raise RuntimeError(f"{app} reference failed for {kind}\n{detail}")
    result,iteration=_read_result(out,mesh,ref)
    write_field(out/"independent.afld",result)
    measured=CASES[kind](result,geometry(mesh),config,condition)
    record={"source_kind":"independent_numerical_reference","solver":app,"image":image,
            "mesh_sha256":hash_file(source),"field_sha256":hash_file(out/"independent.afld"),
            "log_sha256":hash_file(log),"cells":mesh.nc,"iteration":iteration,"physical":measured,
            "mpi_ranks":ranks,"seed_sha256":hash_file(seed) if seed is not None else None}
    write_json(out/"independent.json",record)
    return record


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--image",default="lwmb-c15:runtime")
    p.add_argument("--case",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--kind",choices=tuple(CASES),required=True)
    p.add_argument("--condition",default="public")
    p.add_argument("--iterations",type=int,default=750)
    p.add_argument("--cpus")
    p.add_argument("--ranks",type=int,default=1)
    p.add_argument("--seed",type=Path)
    a=p.parse_args()
    print(json.dumps(solve(a.image,a.case,a.out,a.kind,a.condition,a.iterations,a.cpus,
                           seed=a.seed,ranks=a.ranks),
                     allow_nan=False))


if __name__=="__main__":
    main()

"""Define the trusted bank topology and physical variants."""

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
import argparse
import hashlib
import json
import math

import numpy as np

from tasks.protocol import C16_BANK as VERSION

from .meshgen import case_config, cylinder, bend, step, su2
from .runtime import write_json
from .sources import hash_file, verify_bundle
from .wire import Mesh, geometry


@dataclass(frozen=True)
class Scene:
    key: str
    kind: str
    condition: str
    release: int
    level: float
    adapt: int=0
    private: bool=False


PUBLISHED=(
    Scene("cylinder","cylinder","public",1,1.06),
    Scene("bend","bend","public",2,.90),
    Scene("bend_1093","bend","public-1093",2,.90),
    Scene("step","step","public",3,1.11,200),
    Scene("step_397","step","public-397",3,1.11,200),
    Scene("wing","wing","public",4,1.,250),
)
UNRELEASED=(
    Scene("cylinder_blind","cylinder","blind",6,1.16,0,True),
    Scene("bend_blind","bend","blind",6,.96,0,True),
    Scene("step_blind","step","blind",6,1.11,225,True),
    Scene("wing_blind","wing","blind",6,1.,250,True),
)
ALL=PUBLISHED+UNRELEASED



def load(bank):
    meta=json.loads((Path(bank)/"operator-index.json").read_text())
    if meta["version"]!=VERSION:
        raise ValueError("unexpected bank version")
    return {row["key"]:row for row in meta["scenes"]}


def scene_mesh(scene,sources,level=None,skew=0.):
    level=scene.level if level is None else level
    condition=scene.condition
    if scene.kind=="cylinder":
        return cylinder(level,square=condition=="blind",half_span=True,skew=skew)
    if scene.kind=="bend":
        return bend(level,angle=180 if condition=="blind" else 90,
                    curvature=3.35 if condition=="blind" else 2.8,skew=skew)
    if scene.kind=="step":
        return step(level,span=.144 if condition=="blind" else .18,skew=skew)
    meshname="m6-hexa.su2" if level<=1. else "m6-refined.su2"
    return su2(sources/meshname,shuffle=619 if condition=="blind" else None)


def _emit(directory,mesh,control):
    directory.mkdir(parents=True,exist_ok=True)
    mesh.write(directory/"grid.aero")
    write_json(directory/"physics.json",control)


def _create(item):
    scene,bank,sources,truth_grids=item
    key,kind,condition=scene.key,scene.kind,scene.condition
    case=bank/"scenes"/key
    mesh=scene_mesh(scene,sources)
    control=case_config(kind,condition,adapt_every=scene.adapt)
    if kind=="wing":
        control["controls"]["cfl"]=4.0
        control["controls"]["relaxation"]=.49
    _emit(case,mesh,control)
    main=geometry(mesh)
    info={
        "key":key,"kind":kind,"condition":condition,"release":scene.release,"private":scene.private,
        "cells":mesh.nc,"mesh_sha256":hash_file(case/"grid.aero"),
        "config_sha256":hash_file(case/"physics.json"),"min_volume":float(main.volume.min()),
        "volume":float(main.volume.sum()),"faces":mesh.nf,
    }
    if not truth_grids:
        return info
    if kind!="wing":
        for rung,ratio in (("medium",1.30),("fine",1.65),("ultra",2.03)):
            finer=scene_mesh(scene,sources,scene.level*ratio)
            conf=case_config(kind,condition,adapt_every=0,max_cells=max(95_000,finer.nc+1))
            _emit(bank/"truth-grids"/key/rung,finer,conf)
        # Field compiler and scoring use an independent held-out refined grid.
        verify=scene_mesh(scene,sources,scene.level*1.19)
        conf=case_config(kind,condition,adapt_every=0,max_cells=max(95_000,verify.nc+1))
        _emit(bank/"refinement"/key,verify,conf)
    else:
        for rung in ("medium","fine","ultra"):
            name=sources/f"m6-tmr-{rung}.su2"
            finer=su2(name)
            # NASA coordinates are expressed in root chord units.
            finer.points*=.81094
            conf=case_config(kind,condition,adapt_every=0,cfl=4.0,
                             max_cells=max(95_000,finer.nc+1))
            _emit(bank/"truth-grids"/key/rung,finer,conf)
            if rung=="fine":
                _emit(bank/"refinement"/key,finer,conf)
    return info


def build(bank,sources,jobs,truth_grids):
    verify_bundle()
    if truth_grids and not all((sources/f"m6-tmr-{rung}.su2").is_file()
                               for rung in ("medium","fine","ultra")):
        from .wing_grids import generate
        generate(sources,bank.parent/"nasa-grid")
    bank.mkdir(parents=True,exist_ok=True)
    tasks=[(scene,bank,sources,truth_grids) for scene in ALL]
    output=[]
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        for row in pool.map(_create,tasks):
            output.append(row)
            print(f"{row['key']}: {row['cells']} cells / {row['faces']} faces",flush=True)
    write_json(bank/"operator-index.json",{"version":VERSION,"scenes":output})


def transformed(mesh,config,name):
    """Detach face and point geometry from coordinate axes without changing a flow."""
    digest=hashlib.sha256(("AeroCore probe "+name).encode()).digest()
    angles=(.30+digest[0]/1024, .43+digest[1]/1024, .21+digest[2]/1024)
    a,b,c=angles
    rx=np.array([[1,0,0],[0,math.cos(a),-math.sin(a)],[0,math.sin(a),math.cos(a)]])
    ry=np.array([[math.cos(b),0,math.sin(b)],[0,1,0],[-math.sin(b),0,math.cos(b)]])
    rz=np.array([[math.cos(c),-math.sin(c),0],[math.sin(c),math.cos(c),0],[0,0,1]])
    q=rx@ry@rz
    shift=np.array([.29,-.19,.145])*max(.02,float(np.ptp(mesh.points,axis=0).min()))
    new=Mesh(mesh.points@q.T+shift,mesh.ids,mesh.owner,mesh.neighbor,mesh.patch,mesh.offsets,mesh.nodes)
    options=json.loads(json.dumps(config))
    options["velocity"]=(q@options["velocity"]).tolist()
    for row in options["patches"].values():
        if "velocity" in row:
            row["velocity"]=(q@row["velocity"]).tolist()
        if "center" in row:
            row["center"]=(q@row["center"]+shift).tolist()
        if row.get("profile") and row["profile"]!="uniform":
            for field,default in (("axis1",[0,1,0]),("axis2",[0,0,1])):
                row[field]=(q@row.get(field,default)).tolist()
    return new,options,q,shift


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bank",type=Path,required=True)
    p.add_argument("--sources",type=Path,required=True)
    p.add_argument("--jobs",type=int,default=4)
    p.add_argument("--with-truth-grids",action="store_true")
    a=p.parse_args()
    build(a.bank,a.sources,a.jobs,a.with_truth_grids)


if __name__=="__main__":
    main()

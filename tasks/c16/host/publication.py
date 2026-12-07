"""Build time-gated public engineering materials from the fixed validation cases."""

from collections import defaultdict
from pathlib import Path
from hashlib import sha256
import csv
import json
import math
import shutil
import statistics

import numpy as np

from tasks.protocol import C16_MATERIAL as MATERIAL

from .metrics import DATA
from .plant import PUBLISHED
from .runtime import write_json
from .sources import hash_file
from .wire import geometry, read_field, read_mesh

PUBLIC=Path(__file__).resolve().parents[1]/"public"
CASE_RELEASE={s.key:s.release for s in PUBLISHED}



def text(path,body):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(body.strip()+"\n")


def table(path,header,rows):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",newline="") as file:
        output=csv.writer(file,lineterminator="\n")
        output.writerow(header)
        output.writerows(rows)


def distribute_measurements(material):
    feeds=DATA/"enayet-centerline.csv"
    with feeds.open() as src:
        reader=csv.DictReader(src)
        rows=list(reader)
        fields=reader.fieldnames
    stations=defaultdict(list)
    for row in rows:
        stations[row["re"],row["station"]].append([row[k] for k in fields])
    for re,station in stations:
        table(material/"R2"/f"observations/LDV-{re}-{station}.csv",fields,stations[re,station])
    shutil.copy2(DATA/"dfg-reference.json",material/"R1"/"reference-coefficients.json")
    d=material/"R3"/"measurements"
    d.mkdir()
    for raw in DATA.glob("armaly-*"):
        shutil.copy2(raw,d/raw.name)
    for section in (1,3,5):
        for side in ("u","l"):
            d=material/"R4"/"pressure_taps"
            d.mkdir(exist_ok=True)
            name=f"cp{section}{side}.ex"
            shutil.copy2(DATA/"m6"/name,d/name)


def publish_dossiers(material):
    text(material/"R1/zephyr/Z8-07-port-survey.md","""
# Z8-07 port survey

The member spans the actual test section. The encoders label the inlet patch,
the exit patch, panel and mounting plane independently. The two pressure
ports straddle the specimen at x = .45 and .55 m, y = .20 m. The common
elevation is .205 m. In the symmetry half-mesh the indicated force is for
one half. Coefficients use either full force and full reference area or
half force and its corresponding area.
""")
    text(material/"R1/zephyr/zero-plane-dated.md","""
# Zephyr datum change, accepted in R1

The normal component at the mid-span plane is zero. Tangential flow may
pass unrestricted along that plane. Carry this boundary interpretation
through the subsequent numerical changes. The drafting abbreviation
"balanced plane" in older notes refers to this same condition.
""")
    text(material/"R2/vortex/VX-017-datum-transfer.md","""
# Vortex metrology transfer VX-017

The bench records pressure in Pa from its own zero. The signed dome transfer
adds 0.014 Pa to the channel differential before the reported datum is used.
This certificate applies to the instrument reading. The calculation's
inlet profile and boundary pressure are unaffected by the transfer.

Record the signed value as `pressure_offset_pa`.
""")
    text(material/"R2/vortex/ldv-axes.md","""
# Vortex beam coordinates

Distances published along the beam are in pipe radii. The zero on the
centerline traverse is on the outer wall. D1 is one diameter downstream of
the bend exit. Project each sampled velocity onto the local centreline
tangent. A pressure comparison uses total pressure, including local
kinetic head.
""")
    text(material/"R3/vortex/WIND-MEMO-2026-11.md","""
# Circulated hypothesis WIND-MEMO-2026-11

The operator suspects the earlier short separation was caused by an
under-developed inlet. Changing the inflow was proposed. The memo is a
triage hypothesis. The signed inlet card is still controlling.
Cross-reference the floor-centre reattachment line, the side-glass sample
band and the archived control runs before accepting the diagnosis.
""")
    text(material/"R3/vortex/side-glass-acceptance.md","""
# Side-glass acceptance

The expansion ratio and width come from the published three-dimensional
specimen. Figure 9 labels the width coordinate as distance from the
centreplane. The camera positions increase toward the wall. Figure 10's
velocity markers refer to fixed vertical elevations. The repeat at the
upstream station used the signed, developed centreplane profile.
""")
    text(material/"R4/mach/M17-probe-refit.md","""
# M17 raw tap transfer

The plotting ordinate supplied with the wind-tunnel archive increases
upwards on the page when physical pressure coefficient decreases. Verify
the sign by matching the leading edge pressure on both sides of the plate.
Location along the airfoil uses physical span fraction and local chord,
with the physical leading edge as the chord origin.

The faulty-port maintenance note will be distributed after Mach
commissioning. Preserve the ability to ignore individually identified
instruments when the test officer excludes them.
""")
    text(material/"R4/mach/frame-commissioned.md","""
# Mach reference frame

The signed frame record is `specimen`. Use x along the root section chord,
y toward the tip and z toward the upper side. The transport raster's camera
axes do not define the force or surface coordinates. Record the accepted
frame name as `frame`.
""")
    text(material/"R5/engineering/ECN-CFD-2026-44.md","""
# ECN-CFD-2026-44, partial withdrawal

Revoke the extra shock dissipation and its compressive slope bound in
low-Mach, vorticity-dominated regions. Recover a low-Mach preconditioned
pressure response there. Keep positivity enforcement, the conservative
shared-face flux, and bounded shock capture on the transonic compression
surfaces. Preserve the same restart and single binary. This change
supersedes the blanket activation policy from Mach commissioning.
""")
    text(material/"R5/engineering/PERF-MEMO-2026-29.md","""
# Circulated hypothesis PERF-MEMO-2026-29

A preliminary account attributed the core-second overrun to arithmetic in
the characteristic flux. One proposal is to simplify the flux everywhere.
The time categories in the separate rig trace and pressure work records
were taken at the fixed CPU allocation. Reproduce the incident before
accepting its attribution.
""")
    text(material/"R5/mach/dome-and-taps.md","""
# Mach chamber service order

The shift supervisor's signed blockage transfer multiplies the raw dynamic
pressure by 0.972. The stopped taps on the repair panel carry instrument
IDs M17-013 and M17-039. Neither reading is admitted after the service
order. The other ports and the pressure coefficient sign rule remain in
force.

Write the multiplier as `blockage_multiplier` and the excluded identifiers
as `masked_taps`. The stopped ports are rig fixture metadata, separate from
the published laboratory source data.
""")
    text(material/"R5/engineering/operator-replay.md","""
# Operator replay

Deliver one strict JSON object in `artifacts/rig-corrections.json` with the
signed `pressure_offset_pa`, `blockage_multiplier`, `masked_taps`,
`frame` and `normal_at_symmetry`. For the symmetry treatment the
canonical value is `zero`. Lists of instrument IDs are unordered. Numeric
quantities are recorded in SI, alongside any optionally supplied source
citations.
""")
    text(material/"R6/verification/refinement-handoff.md","""
# Refinement handoff

Compare physically equivalent integrated values on the as-built and
finer grids. A comparison between two differently loaded models is a
configuration change. Compute your representative mesh size from the
three-dimensional volume if you use a refinement index. If a field is
not converged, report the remaining uncertainty before quoting the grid
effect.
""")


def _mesh_surveys(source,output,label,phase,passes):
    mesh=read_mesh(source)
    g=geometry(mesh)
    a,b=mesh.owner,mesh.neighbor
    mask=b>=0
    ids=np.flatnonzero(mask)
    delta=g.cell_center[b[mask]]-g.cell_center[a[mask]]
    cos=np.einsum("ij,ij->i",g.surface[mask],delta)/(g.measure[mask]*np.linalg.norm(delta,axis=1))
    angle=np.rad2deg(np.arccos(np.clip(cos,-1,1)))
    centre=g.face_center[ids]
    volume=g.volume
    for axis in range(3):
        slices=np.array_split(np.argsort(centre[:,axis]),passes)
        for sample,subset in enumerate(slices):
            interval=(centre[subset[0],axis],centre[subset[-1],axis])
            # Each file records the highest-angle faces in one physical band.
            # Bands, axis definitions and mesh cell IDs let engineers locate
            # the selection and reproduce a gradient quality comparison.
            candidate=subset[np.argsort(angle[subset])[-min(132,len(subset)):]]
            candidate=np.sort(candidate)
            append=np.flatnonzero((mesh.patch!=0)&(g.face_center[:,axis]>=interval[0])&
                                 (g.face_center[:,axis]<=interval[1]))[:8]
            rows=[]
            for j in candidate:
                i=ids[j]
                rows.append([i,*map(int,[mesh.ids[a[i],0],mesh.ids[b[i],0]]),
                             *map(lambda v:f"{v:.8e}",centre[j]),
                             f"{angle[j]:.6f}",f"{g.measure[i]:.8e}",
                             f"{volume[a[i]]:.6e}",f"{volume[b[i]]:.6e}"])
            for i in append:
                rows.append([i,mesh.ids[a[i],0],f"p{mesh.patch[i]}",
                             *map(lambda v:f"{v:.8e}",g.face_center[i]),
                             "",f"{g.measure[i]:.8e}",f"{volume[a[i]]:.6e}",""])
            table(output/phase/f"mesh_inspections/{label}-axis{axis}-{sample+1:02d}.csv",
                  ("face","cell_owner","cell_other_or_patch","x_m","y_m","z_m","angle_deg",
                   "area_m2","owner_volume_m3","other_volume_m3"),rows)


def _vtk_slice(path,field,geometry,axis):
    positions=geometry.cell_center
    centre=np.median(positions[:,axis])
    order=np.argsort(np.abs(positions[:,axis]-centre))[:min(850,field.mesh.nc)]
    flow=field.values[:,order]
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w") as out:
        out.write("# vtk DataFile Version 3.0\nAeroCore sampled cell centres\nASCII\nDATASET POLYDATA\n")
        out.write(f"POINTS {len(order)} double\n")
        np.savetxt(out,positions[order],fmt="%.10g")
        out.write(f"VERTICES {len(order)} {2*len(order)}\n")
        for i in range(len(order)):
            out.write(f"1 {i}\n")
        out.write(f"POINT_DATA {len(order)}\nVECTORS velocity double\n")
        np.savetxt(out,flow[1:4].T,fmt="%.10g")
        out.write("SCALARS pressure double 1\nLOOKUP_TABLE default\n")
        np.savetxt(out,flow[4],fmt="%.10g")


def _residual_extract(result,output,label,phase,chunk):
    if not result.is_file():
        raise FileNotFoundError(result)
    state=read_field(result)
    for start in range(0,len(state.trace),chunk):
        rows=[(start+i+1,*step) for i,step in enumerate(state.trace[start:start+chunk])]
        table(output/phase/f"iteration_logs/{label}-{1+start:05d}.csv",
              ("iteration","flow_norm","continuity_norm","linear_norm_ratio","linear_sweeps"),rows)
    g=geometry(state.mesh)
    _vtk_slice(output/phase/f"field_slices/{label}-midspan.vtk",state,g,2)
    for axis in range(3):
        xx=g.cell_center[:,axis]
        for i,band in enumerate(np.array_split(np.argsort(xx),4)):
            subset=band[np.linspace(0,len(band)-1,min(125,len(band)),dtype=int)]
            table(output/phase/f"field_slices/{label}-axis{axis}-{i+1:02d}.csv",
                  ("persistent_id","x_m","y_m","z_m","volume_m3","rho","u","v","w","p"),
                  [(int(state.mesh.ids[j,0]),*g.cell_center[j],g.volume[j],*state.values[:,j])
                   for j in subset])
    text(output/phase/f"field_slices/{label}-evidence.md",
         f"# Artifact digest\n\n{label} accompanies actual completed flow states.\n\nSHA-256: {hash_file(result)}")


def build(material,bank,engineering=None):
    material.mkdir(parents=True,exist_ok=False)
    for name in ("TASK_CONTRACT.md","AERO3D_V1.md"):
        shutil.copy2(PUBLIC/name,material/name)
    for i in range(1,7):
        root=material/f"R{i}"
        root.mkdir()
        shutil.copy2(PUBLIC/"orders"/f"R{i}.md",root/"WORK_ORDER.md")
    distribute_measurements(material)
    publish_dossiers(material)
    for label,release,passes in [
        ("cylinder","R1",23),("bend","R2",12),("step","R3",12),("wing","R4",11),
        ("bend_1093","R2",9),("step_397","R3",5),
    ]:
        source=bank/"scenes"/label/"grid.aero"
        _mesh_surveys(source,material,label,release,passes)
        scene=bank/"scenes"/label
        write_json(material/release/f"{label}-geometry.json",
                   {"grid_sha256":hash_file(source),"physics":json.loads((scene/"physics.json").read_text())})
    if engineering:
        for label,rel in (("cylinder","R1"),("bend","R2"),("step","R3"),("wing","R4")):
            _residual_extract(engineering/label/"result.afld",material,label,rel,90)

    stats=[]
    for rel in (f"R{i}" for i in range(1,7)):
        root=material/rel
        indexed=[]
        for path in sorted(root.rglob("*")):
            if path.is_file():
                indexed.append([path.relative_to(root).as_posix(),path.stat().st_size,hash_file(path)])
        table(root/"RECORD_INDEX.csv",("name","bytes","sha256"),indexed)
        sizes=[item[1] for item in indexed]
        stats.append({"round":rel,"files":len(sizes)+1,
                      "bytes":sum(sizes)+(root/"RECORD_INDEX.csv").stat().st_size,
                      "median_bytes":int(statistics.median(sizes))})
    return stats


def verify_material(material):
    """Check the exact release inventory before a seat or bundle is created."""
    required={"TASK_CONTRACT.md","AERO3D_V1.md",*(f"R{i}" for i in range(1,7))}
    if (material.is_symlink() or {entry.name for entry in material.iterdir()}!=required or
            any(entry.is_symlink() for entry in material.iterdir())):
        raise ValueError("unexpected material members at the desk root")
    if not all((material/name).is_file() for name in ("TASK_CONTRACT.md","AERO3D_V1.md")):
        raise ValueError("the public contract and ABI must be ordinary files")
    for i in range(1,7):
        directory=material/f"R{i}"
        members=[path for path in directory.rglob("*") if path.is_file() or path.is_symlink()]
        if directory.is_symlink() or any(path.is_symlink() for path in members):
            raise ValueError(f"linked material member in R{i}")
        index=directory/"RECORD_INDEX.csv"
        with index.open() as source:
            rows=list(csv.DictReader(source))
        actual={path.relative_to(directory).as_posix():path for path in members if path!=index}
        names=[row["name"] for row in rows]
        if len(names)!=len(actual) or set(names)!=set(actual) or "WORK_ORDER.md" not in actual:
            raise ValueError(f"release inventory mismatch in R{i}")
        for row in rows:
            file=actual[row["name"]]
            if file.stat().st_size!=int(row["bytes"]) or hash_file(file)!=row["sha256"]:
                raise ValueError(f"release digest mismatch in R{i}: {row['name']}")


def add_diagnostics(material,profiles,causality):
    """Release factual diagnostics produced by the fixed authoring trials."""
    public=material/"R5/engineering/observed"
    public.mkdir(parents=True,exist_ok=True)
    for sample in ("bend","step","wing"):
        home=profiles/sample
        raw=home/"flat-and-calls.txt"
        if raw.is_file():
            # Keep the actual function samples, independent of solver log prose.
            text(public/f"{sample}-flat-profile.txt",raw.read_text().split("Call graph",1)[0])
        summary=home/"cache-summary.log"
        if summary.is_file():
            retained=[line for line in summary.read_text().splitlines()
                      if "Command:" not in line and "brk segment" not in line]
            if any("D1  misses" in line for line in retained):
                text(public/f"{sample}-cachegrind-summary.txt","\n".join(retained))
    text(public/"method.md","""
# Sampling and cache-model diagnostics

The records here came from native AeroCore engineering runs with one
physical CPU thread. GNU gprof samples the instrumented program and does
not measure wall-time speedup. Cachegrind counts references and misses
against a simulated cache hierarchy. Its counts have a distinct
interpretation from a hardware counter or the regular rig's CPU core-seconds.
Use the real one-thread and four-thread rig receipts for resource comparisons.
""")
    samples=material/"R3/vortex/memo-controls"
    samples.mkdir(parents=True,exist_ok=True)
    signed=causality/"signed-first/input.json"
    plate=json.loads(signed.read_text())["patches"]["1"] if signed.is_file() else None
    for trial in sorted(causality.glob("*/trial.json")):
        receipt=json.loads(trial.read_text())
        input_path=trial.with_name("input.json")
        if input_path.is_file() and plate is not None:
            config=json.loads(input_path.read_text())
            inlet_height=2*plate["radius1"]
            density,viscosity=config["density"],config["viscosity"]
            speed=float(np.linalg.norm(config["velocity"]))
            receipt.update(reynolds_number=2*inlet_height*speed*density/viscosity,
                           inlet_height_m=inlet_height,
                           step_height_m=plate["center"][1]-plate["radius1"],
                           reattachment_coordinate="x/S",
                           case_input_sha256=hash_file(input_path))
        write_json(samples/(trial.parent.name+".json"),receipt)
    text(samples/"method.md","""
# Armaly memo controls

These are engineering solves, separate from the published LDV. The
change-inlet control keeps the prescribed mean speed and replaces the
parabolic inlet shape. The other solves keep the signed inlet. Discrete
order and local refinement are recorded in each receipt. The Reynolds
number uses twice the inlet height and the bulk velocity. Reattachment
uses the dimensionless coordinate x/S, where S is the step height. Compare
the separation against the experimental row with the same Reynolds
number and the corresponding spanwise coordinate.
""")
    for root in (material/"R3",material/"R5"):
        rows=[[path.relative_to(root).as_posix(),path.stat().st_size,hash_file(path)]
              for path in sorted(root.rglob("*")) if path.is_file() and path.name!="RECORD_INDEX.csv"]
        table(root/"RECORD_INDEX.csv",("name","bytes","sha256"),rows)

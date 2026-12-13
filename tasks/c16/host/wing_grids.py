"""Produce a separate grid ladder from the frozen NASA TMR mesher."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import shutil
import subprocess
import zipfile

PRESET = {
    "medium": (18, 5, 48),
    "fine": (25, 6, 49),
    "ultra": (32, 8, 56),
}


def generate(source, out):
    src = Path(source)/"m6-tmr.zip"
    out = Path(out).resolve()
    out.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(src) as archive:
        for name in ("hcf_wing_v5p0.f90","input.nml_strct","om6_wing_section_sharp.dat"):
            (out/name).write_bytes(archive.read(f"wing_release_072319/{name}"))
    binary=out/"hcf"
    cmd=["gfortran","-O2","-std=legacy","-o",str(binary),str(out/"hcf_wing_v5p0.f90")]
    subprocess.run(cmd,cwd=out,check=True,capture_output=True)
    template=(out/"input.nml_strct").read_text()

    def mesh(item):
        name,(span,tip,radial)=item
        work=out/name
        work.mkdir(exist_ok=True)
        shutil.copy2(out/"om6_wing_section_sharp.dat",work)
        assigned={
            "nnodes_cylinder_input":str(span),"nr_gs":str(tip),"nre":str(radial),
            "target_y_plus":"4.0","R_outer":"16.0",
            "generate_p3d_ufmt_file":"F","generate_ugrid_file":"F",
            "generate_k_file":"F","generate_line_file_nc":"F","generate_line_file_cc":"F",
            "generate_tec_file_b":"F",
        }
        nml=template
        for key,value in assigned.items():
            nml=re.sub(rf"(?m)^(\s*{key}\s*=\s*)[^!\n]+",lambda m:m[1]+value+" ",nml)
        (work/"input.nml").write_text(nml)
        with (work/"generation.log").open("w") as log:
            subprocess.run([binary],cwd=work,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=240)
        candidates=list(work.glob("*.su2"))
        if len(candidates)!=1:
            raise RuntimeError("NASA mesh generator did not emit one SU2 file")
        target=Path(source)/f"m6-tmr-{name}.su2"
        shutil.copy2(candidates[0],target)
        return target

    with ThreadPoolExecutor(3) as pool:
        for target in pool.map(mesh,PRESET.items()):
            print(target,flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sources",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    generate(a.sources,a.out)


if __name__=="__main__":
    main()

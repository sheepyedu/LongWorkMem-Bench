"""Build one independently loadable SciPy extension per work order."""
import os, platform, shlex, subprocess, sysconfig, sys
import numpy as np
from pathlib import Path

stage = int(sys.argv[1])
if stage not in range(1,6):
    raise ValueError("stage must be 1..5")
root = Path(os.environ.get("SCIPY_PARTS","/build"))
out = Path(os.environ.get("RANK_OUT","/app")) / f"r{stage}"
out.mkdir(parents=True,exist_ok=True)
src = root/"src"
original = (src/"ni_filters.c").read_text()
pos = original.index("    npy_intp fsize", original.index("int NI_RankFilter("))
hook = """
    if (PyArray_NDIM(input)==2 && PyArray_NDIM(footprint)==2 &&
        (PyArray_TYPE(input)==NPY_UBYTE || PyArray_TYPE(input)==NPY_USHORT) &&
        PyArray_TYPE(output)==PyArray_TYPE(input) && PyArray_ISCARRAY(output) &&
        PyArray_ISNOTSWAPPED(input) && PyArray_ISCARRAY_RO(footprint) &&
        (mode==NI_EXTEND_REFLECT || mode==NI_EXTEND_NEAREST) &&
        PyArray_SIZE(input)>0 && PyArray_SIZE(input)<100000000 &&
        PyArray_DIM(footprint,0)<=127 && PyArray_DIM(footprint,1)<=127) {
        int ok;
        NPY_BEGIN_THREADS_DEF;
        NPY_BEGIN_THREADS;
        ok=rank_kernel(PyArray_DATA(input),PyArray_ITEMSIZE(input),
            PyArray_DIM(input,0),PyArray_DIM(input,1),PyArray_STRIDE(input,0),PyArray_STRIDE(input,1),
            PyArray_DATA(footprint),PyArray_DIM(footprint,0),PyArray_DIM(footprint,1),
            origins[0],origins[1],mode==NI_EXTEND_NEAREST,0,0,
            PyArray_DIM(input,0),PyArray_DIM(input,1),&rank,1,PyArray_DATA(output));
        NPY_END_THREADS;
        if (ok) return 1;
    }
"""
custom = out/"ni_filters.c"
stock = "--stock" in sys.argv[2:]
if stock:
    out = Path(os.environ.get("RANK_OUT","/app"))/"baseline"
    out.mkdir(parents=True,exist_ok=True)
    custom=out/"ni_filters.c"
custom.write_text(original if stock else '#include "kernel.c"\n'+original[:pos]+hook+original[pos:])
units = [src/(name+".c") for name in ("nd_image","ni_fourier","ni_interpolation","ni_measure","ni_morphology","ni_splines","ni_support")]
cc = shlex.split(os.environ.get("CC","cc"))
if cc==["python","-m","ziglang","cc"]:
    cc+=["-target",platform.machine()+"-linux-gnu.2.36"]
cmd=cc+["-std=c11","-D_GNU_SOURCE","-O3","-fPIC","-shared","-Wno-deprecated-declarations",
        "-I"+str(Path(__file__).resolve().parent),"-I"+str(src),"-I"+str(root/"includes"),
        "-I"+sysconfig.get_path("include"),"-I"+np.get_include(),str(custom),*map(str,units),
        "-lm","-o",str(out/"_nd_image.so")]
subprocess.run(cmd,check=True)

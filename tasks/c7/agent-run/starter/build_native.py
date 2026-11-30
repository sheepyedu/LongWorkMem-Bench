"""Build the upstream scipy.ndimage._nd_image module from the writable checkout."""
from pathlib import Path
import os,shlex,subprocess,sys,sysconfig
import numpy as np
root=Path("/work/scipy-src/scipy")
src=root/"ndimage/src"
units="nd_image ni_filters ni_fourier ni_interpolation ni_measure ni_morphology ni_splines ni_support".split()
subprocess.run(shlex.split(os.getenv("CC","cc"))+["-O3","-std=c11","-D_GNU_SOURCE","-fPIC","-shared",
    "-I"+str(root/"_build_utils/src"),"-I"+str(root/"_lib/src"),"-I/work/include","-I"+sysconfig.get_path("include"),
    "-I"+np.get_include(),*[str(src/(n+".c")) for n in units],"-lm","-o",sys.argv[1]],check=True)

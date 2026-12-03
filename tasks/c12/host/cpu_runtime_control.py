"""Compare the same libc vector scan called by a rebuilt C shim and plain ctypes."""
import ctypes
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time

from .cpu_profile import measure

SHIM = """
#include <string.h>
#include <stddef.h>
int scan(const char *p, size_t size) {
    const void *value = memchr(p, 255, size);
    return value != NULL;
}
"""


def run(sampler):
    with TemporaryDirectory() as temp:
        core = Path(temp)/"libsymcore.so"
        subprocess.run(["cc","-Wall","-Werror","-O2","-fPIC","-shared","-x","c","-","-o",core],
                       input=SHIM,text=True,check=True)
        native = ctypes.CDLL(str(core)).scan
        native.argtypes = (ctypes.c_void_p,ctypes.c_size_t)
        libc = ctypes.CDLL(None).memchr
        libc.argtypes = (ctypes.c_void_p,ctypes.c_int,ctypes.c_size_t)
        libc.restype = ctypes.c_void_p
        data = ctypes.create_string_buffer(8<<20)
        size = len(data)
        def burn(step):
            end = time.process_time()+.6
            while time.process_time()<end:
                if step():
                    raise ValueError("Unexpected match in control buffer")
        return {"extension":measure(sampler,[core],lambda:burn(lambda:native(data,size))),
                "python_ctypes":measure(sampler,[core],lambda:burn(lambda:libc(data,255,size)))}


if __name__=="__main__":
    import json
    import sys
    print(json.dumps(run(Path(sys.argv[1]))))

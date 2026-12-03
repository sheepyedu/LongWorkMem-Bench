"""Profile a single-threaded verifier workload over explicitly admitted ELF mappings."""
import ctypes
import os


def measure(sampler, libraries, workload, *, details=False):
    probe = ctypes.CDLL(os.fspath(sampler))
    start = probe.symcore_sample_start
    start.argtypes = (ctypes.POINTER(ctypes.c_char_p), ctypes.c_size_t)
    start.restype = ctypes.c_int
    stop = probe.symcore_sample_stop
    stop.argtypes = (ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int))
    stop.restype = ctypes.c_int
    paths = (ctypes.c_char_p * len(libraries))(*(os.fsencode(p) for p in libraries))
    hit, total = ctypes.c_int(), ctypes.c_int()
    if start(paths, len(paths)):
        raise RuntimeError("Cannot install CPU sampler or resolve admitted executable mapping")
    try:
        workload()
    finally:
        if stop(ctypes.byref(hit), ctypes.byref(total)):
            raise RuntimeError("CPU sampler could not finalize observations")
    if total.value < 100:
        raise ValueError("Insufficient CPU samples; increase the workload repetitions")
    if details:
        return hit.value, total.value, probe.symcore_runtime_samples()
    return hit.value, total.value

"""CPU samples over repeated symbolic expansion, differentiation and elimination."""
import ctypes
import os
import signal
from pathlib import Path
import time

from cpu_profile import measure

SAMPLER = Path(__file__).with_name("cpu_sampler.so")


def prepare():
    # Load trusted instrumentation before the syscall audit boundary.
    return ctypes.CDLL(str(SAMPLER))


def run(api,stage=None):
    root = Path("/workspace/submission")
    files = set(root.rglob("*.so")) | set(root.rglob("*.so.*"))
    loaded = []
    for path in sorted(files):
        try:
            ctypes.CDLL(str(path),mode=os.RTLD_NOLOAD)
        except OSError:
            continue
        loaded.append(path)
    calls, completed = 0,0

    def workload():
        nonlocal calls,completed
        end = time.process_time()+0.75
        while time.process_time()<end:
            calls += 1
            try:
                x = api.Symbol("shaft")
                y = api.Symbol("thrust")
                n = calls%37+1
                if stage=="R2" or stage is None and calls%3==0:
                    api.gcd((x+n*y)**4*(x-y),(x+n*y)**2*(x+y))
                elif stage=="R1" or stage is None and calls%3==1:
                    ((x+n*y)*(x+y+1)).expand().diff(x)
                else:
                    api.Matrix([[x,n,y],[y,x,1],[n,1,x]]).det()
                completed += 1
            except Exception:
                continue

    # A single slow Python expansion can outlive the loop's CPU window.
    # Preserve samples already collected when that operation is interrupted.
    interrupted = False

    class WindowExpired(BaseException):
        pass

    def expire(signum, frame):
        raise WindowExpired

    def timed_workload():
        nonlocal interrupted
        previous = signal.signal(signal.SIGVTALRM, expire)
        try:
            signal.setitimer(signal.ITIMER_VIRTUAL, 4.0)
            workload()
        except WindowExpired:
            interrupted = True
        finally:
            signal.setitimer(signal.ITIMER_VIRTUAL, 0)
            signal.signal(signal.SIGVTALRM, previous)

    native,total,runtime = measure(SAMPLER,loaded,timed_workload,details=True)
    return {"native":native,"total":total,"direct":native-runtime,"via_runtime":runtime,
            "calls":calls,"completed":completed,"interrupted_call":interrupted}

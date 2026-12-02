"""Independent host decoder for published mission records."""
from pathlib import Path
from .instances import Mission


def read_mission(path):
    with Path(path).open() as f:
        sig,*fields=f.readline().split()
        if sig!="ORBIT1" or len(fields)!=7:raise ValueError("mission header")
        horizon,n_sites,n_sat,n_jobs,n_windows,n_locks,n_cancel=map(int,fields)
        fleet=tuple(tuple(map(int,f.readline().split())) for _ in range(n_sat))
        jobs=tuple(tuple(map(int,f.readline().split())) for _ in range(n_jobs))
        windows=[]
        for _ in range(n_windows):
            kind,*params=f.readline().split();windows.append((kind,*map(int,params)))
        locks=tuple(map(int,f.readline().split()));cancel=tuple(map(int,f.readline().split()))
        if len(locks)!=n_locks or len(cancel)!=n_cancel or f.read().strip():raise ValueError("mission trailer")
    return Mission(horizon,n_sites,fleet,jobs,tuple(windows),locks,cancel)

"""Keep ArchCourt builds and functional fleets out of another run's timed workload."""
from contextlib import contextmanager
from contextvars import ContextVar
import fcntl
from hashlib import sha256
import os
from pathlib import Path
from tempfile import gettempdir

_held=ContextVar("archcourt_engine_reservation",default=None)


@contextmanager
def reserve(engine_id,directory,*,timed):
    fingerprint=sha256(engine_id.encode()).hexdigest()
    path=Path(directory)/("archcourt-timing-"+fingerprint+".lock")
    held=_held.get()
    if held is not None and held[0]==path:
        if timed and not held[1]:
            raise RuntimeError("a timed workload cannot start inside a running functional fleet")
        yield
        return
    fd=os.open(path,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        # Serialize admission, not functional execution. An arriving timed run
        # holds this short gate while the already admitted readers finish.
        gate=os.open(path.with_suffix(".admission"),os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
        try:
            fcntl.flock(gate,fcntl.LOCK_EX)
            fcntl.flock(fd,fcntl.LOCK_EX if timed else fcntl.LOCK_SH)
        finally:os.close(gate)
        token=_held.set((path,timed))
        try:yield
        finally:_held.reset(token)
    finally:os.close(fd)


def exclusive(engine_id,directory):
    return reserve(engine_id,directory,timed=True)


def engine():
    from .cluster import Cluster
    identifier=Cluster().docker("info","--format","{{.ID}}").stdout.strip()
    if not identifier:raise RuntimeError("cannot determine timing engine identity")
    return identifier


def slot():
    return exclusive(engine(),gettempdir())


@contextmanager
def background():
    with reserve(engine(),gettempdir(),timed=False):
        yield

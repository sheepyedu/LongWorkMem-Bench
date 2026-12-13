"""Order the writers of one SQLite owner without serializing its reads or peer calls."""
from collections import deque
from contextlib import contextmanager, nullcontext
from pathlib import Path
from threading import Event, Lock, get_ident
import sqlite3


class WriterAdmission:
    def __init__(self):
        self.lock=Lock()
        self.waiting=deque()
        self.owner=None

    def release(self):
        if self.waiting:
            self.owner,ready=self.waiting.popleft()
            ready.set()
        else:
            self.owner=None

    @contextmanager
    def turn(self):
        thread=get_ident()
        ready=None
        with self.lock:
            if self.owner==thread:raise sqlite3.OperationalError("cannot start a transaction within a transaction")
            if self.owner is None:
                self.owner=thread
            else:
                ready=Event()
                self.waiting.append((thread,ready))
        try:
            if ready is not None:ready.wait()
            yield
        finally:
            with self.lock:
                if self.owner==thread:self.release()
                else:self.waiting.remove((thread,ready))


def local_writers(schema):
    if Path(schema).name in ("ledger.sql","booking.sql"):
        return WriterAdmission().turn
    return nullcontext

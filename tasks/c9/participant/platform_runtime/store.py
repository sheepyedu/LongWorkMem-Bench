"""Per-service database ownership. Each HTTP thread has an independent connection."""
from contextlib import contextmanager
from pathlib import Path
from . import ownership_trace
import sqlite3
import threading


class Store:
    def __init__(self, path, schema):
        self.path = str(path)
        self.local = threading.local()
        with self.connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript(Path(schema).read_text())

    def connect(self):
        if not hasattr(self.local, "db"):
            connection = sqlite3.connect(self.path, timeout=4, isolation_level=None)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA synchronous=FULL")
            self.local.db = connection
        return self.local.db

    @contextmanager
    def write(self):
        connection = self.connect()
        ownership_trace.emit("writer-request")
        try:
            connection.execute("BEGIN IMMEDIATE")
        except BaseException:
            ownership_trace.emit("writer-refused")
            raise
        ownership_trace.emit("writer-acquired")
        try:
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            ownership_trace.emit("writer-released")

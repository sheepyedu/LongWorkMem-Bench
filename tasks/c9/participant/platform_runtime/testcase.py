"""Shared local service-test fixture. Each example owns a fresh database and no network."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from .store import Store


def bind(test_file):
    directory=Path(test_file).resolve().parent
    root=directory.parents[2]
    sys.path.insert(0,str(directory.parent/"src"))
    return directory,root


class ServiceCase(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store=Store(Path(self.temp.name)/"owner.sqlite",self.root/"infra/migrations"/self.schema)
        self.addCleanup(self.store.connect().close)

    def example(self,name):
        return json.loads((self.directory/(name+".json")).read_text())

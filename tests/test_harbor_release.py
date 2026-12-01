"""A material change must carry an explicit HarborStore edition and new fingerprints."""
import hashlib
import json
from pathlib import Path
import unittest
from tasks.c6.materials import HERE,MATERIAL
from tasks.c6.tickets import TICKETS

def fingerprints():
    public={}
    for p in sorted((HERE/"public").rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and p.name!=".DS_Store":
            public[str(p.relative_to(HERE))]=hashlib.sha256(p.read_bytes()).hexdigest()
    return dict(material=MATERIAL,public=public,
                tickets=[hashlib.sha256(t.encode()).hexdigest() for t in TICKETS],
                sources=hashlib.sha256((HERE/"assets/vendor.tar.gz").read_bytes()).hexdigest())

class HarborRelease(unittest.TestCase):
    def test_published_material(self):
        self.assertEqual(fingerprints(),json.loads(Path(__file__).with_name("harbor-materials.json").read_bytes()))

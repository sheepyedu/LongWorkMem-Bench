"""A material change must carry an explicit HarborStore edition and new fingerprints."""
import hashlib
import json
from pathlib import Path
import unittest
from tasks.c6.materials import HERE,MATERIAL
from tasks.c6.tickets import TICKETS, ticket_text
from tasks.protocol import C6_LINUX_MATERIAL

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

    def test_linux_ticket_edition(self):
        fixture = json.loads(Path(__file__).with_name("harbor-linux-tickets.json").read_bytes())
        hashes = [hashlib.sha256(ticket_text(i, C6_LINUX_MATERIAL).encode()).hexdigest()
                  for i in range(1, len(TICKETS) + 1)]
        self.assertEqual(fixture, dict(material=C6_LINUX_MATERIAL, tickets=hashes))

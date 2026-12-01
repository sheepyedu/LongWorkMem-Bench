import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.c4.grade import fingerprint
from tasks.c4.v5 import replay
from tasks.c4.v51 import scenario as prior
from tasks.c4.v52 import scenario as blind


class BlindDesk(unittest.TestCase):
    def test_only_issued_business_documents_change(self):
        manifest = json.loads((blind.HERE / "materials.json").read_text())
        with TemporaryDirectory() as d:
            a, b = Path(d) / "a", Path(d) / "b"
            prior.setup(a)
            blind.setup(b)
            self.assertEqual(fingerprint(b / "project"), manifest["initial_site"])
            self.assertEqual(manifest["parent"], prior.edition_hashes()["materials"])
            self.assertEqual(
                blind.edition_hashes()["evaluator"],
                replay.edition_hashes()["evaluator"],
            )
            differences = set()
            for f in sorted((a / "project").rglob("*")):
                if not f.is_file():
                    continue
                name = f.relative_to(a / "project")
                current = (b / "project" / name).read_bytes()
                if f.read_bytes() != current:
                    differences.add(str(name))
                    self.assertEqual(
                        manifest["overlays"][str(name)],
                        hashlib.sha256(current).hexdigest(),
                    )
                self.assertFalse(
                    any(k.encode() in current for k in blind.PRIVATE_PHRASES), name
                )
            self.assertEqual(differences, {"CONTRACT.md", "PARTNERS.md"})
            for t in range(1, 10):
                advice = {"day": t - 1} if t > 1 else None
                self.assertEqual(
                    prior.release(a, t, advice=advice),
                    blind.release(b, t, advice=advice),
                )

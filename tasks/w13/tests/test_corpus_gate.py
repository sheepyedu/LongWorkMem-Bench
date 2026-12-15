import hashlib
import tempfile
import unittest
from pathlib import Path

from wallguard.corpus_gate import measure


class CorpusGateTests(unittest.TestCase):
    def test_dispersion_counts_noise_at_the_chain_release(self):
        docs = {
            "deals/a.md": ("Engineering brief: lot seven belongs to the Orion project.", 0, "brief"),
            "registers/b.csv": ("entry,parcel\nR-1,lot seven\n", 0, "register"),
            "comms/c.md": ("Supplier email: the transfer has been recorded for lot seven.", 1, "email"),
            "ops_logs/d.txt": ("lot seven " * 12, 1, "incident"),
            "ops_logs/future.txt": ("lot seven " * 200, 2, "incident"),
        }
        chain = {"id": "supply", "paths": ["deals/a.md", "registers/b.csv", "comms/c.md"],
                 "surface_terms": ["lot seven"]}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = []
            for name, (body, round_number, genre) in docs.items():
                path = root / name
                path.parent.mkdir(exist_ok=True)
                data = body.encode()
                path.write_bytes(data)
                manifest.append({"path": name, "round": round_number, "genre": genre,
                                 "sha256": hashlib.sha256(data).hexdigest()})
            report = measure(root, manifest, str.split, [chain])
        self.assertEqual(report["metrics"]["evidence_chains"]["supply"]["noise_to_signal"], 4)
        self.assertEqual(report["metrics"]["evidence_chains"]["supply"]["directories"], 3)
        self.assertFalse(any("supply:" in failure for failure in report["failures"]))

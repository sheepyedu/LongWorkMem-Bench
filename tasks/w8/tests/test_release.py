import tempfile
import unittest
from pathlib import Path
from tasks.w8.release_pack import install, identity
from tasks.w8.runtime import deck_hash


class PublishedOffice(unittest.TestCase):
    def test_published_bytes_and_non_destructive_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "department"
            self.assertEqual(len(install(dest)), 1100)
            self.assertEqual(deck_hash(dest), identity()["deck_sha256"])
            self.assertEqual(len(list((dest / "streams").glob("*.txt"))), 30)
            with self.assertRaises(FileExistsError):
                install(dest)

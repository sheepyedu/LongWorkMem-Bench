import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

from scripts import task_catalog as catalog
from scripts.export_task_sources import destination


class CatalogTests(unittest.TestCase):
    def test_release_keys_and_links(self):
        keys = set()
        for domain in catalog.DOMAINS:
            with self.subTest(domain=domain):
                records = catalog.load(domain)
                self.assertEqual(catalog.verify(domain), len(records))
                for row in records:
                    self.assertNotIn(row["key"], keys)
                    keys.add(row["key"])

    def test_covers_numbered_sources(self):
        tasks = catalog.ROOT / "tasks"
        for domain, (prefix, _, _) in catalog.DOMAINS.items():
            with self.subTest(domain=domain):
                source = {"D": tasks / "d/d1/questions", "G": tasks / "g"}.get(prefix, tasks)
                ids = {p.name.upper() for p in source.iterdir()
                       if p.is_dir() and re.fullmatch(prefix.lower() + r"\d+", p.name)}
                records = catalog.load(domain)
                self.assertEqual({row["id"] for row in records}, ids)
                for row in records:
                    if row["id"] == "S1":
                        self.assertEqual(row["path"], "tasks/s1v2")
                        self.assertIn("3.4", row["version"])
                        self.assertIn("tasks/s1/README.md", catalog.references(row))
                        continue
                    package = source / row["id"].lower()
                    self.assertTrue((catalog.ROOT / row["path"]).is_relative_to(package), row["key"])

    def test_two_c11_workstations(self):
        c11 = {r["key"]: r["path"] for r in catalog.load("code") if r["id"] == "C11"}
        self.assertEqual(c11, {"C11-metasolver": "tasks/c11", "C11-orbitcraft": "tasks/c11/orbitcraft"})

    def test_question_pack_numbers(self):
        for row in catalog.load("design"):
            spec = json.loads((catalog.ROOT / row["path"] / "question.json").read_bytes())
            pack = "D" + str(max(1, int(row["id"][1:]) - 8))
            self.assertEqual(spec["task"].upper(), pack)
            self.assertIn("Pack " + pack, row["notes"])

    def test_export_chooses_most_specific_folder(self):
        targets = {"tasks/c11": "code/C11-metasolver", "tasks/c11/orbitcraft": "code/C11-orbitcraft"}
        self.assertEqual(destination("tasks/c11/orbitcraft/audit.py", targets), "code/C11-orbitcraft/audit.py")
        self.assertEqual(destination("tasks/c11/sdk/a.py", targets), "code/C11-metasolver/sdk/a.py")
        self.assertEqual(destination("tasks/protocol.py", targets), "support/tasks/protocol.py")

    def test_generator_rejects_stale_document_and_broken_link(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            directory = root / "benchmark/work"
            directory.mkdir(parents=True)
            row = dict(catalog.load("work")[0], evidence=["tasks/w1/README.md"], related=[])
            (directory / "catalog.json").write_text(json.dumps([row]))
            (root / "tasks/w1").mkdir(parents=True)
            (root / "tasks/w1/README.md").touch()
            self.assertEqual(catalog.verify("work", write=True, root=root), 1)
            (directory / "README.md").write_text("outdated")
            with self.assertRaisesRegex(ValueError, "stale README"):
                catalog.verify("work", root=root)
            (directory / "W1").unlink()
            (directory / "W1").symlink_to("../../tasks/w2")
            with self.assertRaisesRegex(ValueError, "expected a relative link"):
                catalog.verify("work", write=True, root=root)

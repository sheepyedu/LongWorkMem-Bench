import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from host.qualification import tree_hash


class SourceIdentity(unittest.TestCase):
    def test_build_exclusions_and_execution_mode_belong_to_the_frozen_edition(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            script = root / "arch-cli"
            script.write_text("exit 0\n")
            os.chmod(script, 0o644)
            initial = tree_hash(root)
            os.chmod(script, 0o755)
            executable = tree_hash(root)
            self.assertNotEqual(initial, executable)
            ignore = root / ".dockerignore"
            ignore.write_text("artifacts\n")
            excluding = tree_hash(root)
            self.assertNotEqual(executable, excluding)
            cache = root / "__pycache__"
            cache.mkdir()
            (cache / "main.pyc").write_bytes(b"local cache")
            self.assertEqual(excluding, tree_hash(root))
            (root / "linked").symlink_to(script)
            with self.assertRaisesRegex(ValueError, "linked input"):
                tree_hash(root)


class FrozenMaterialDistribution(unittest.TestCase):
    def test_preserves_executable_bits_and_requires_both_frozen_identities(self):
        from host.materials.edition import install,pack
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            work=Path(tmp)
            sample=work/"source"
            (sample/"cold").mkdir(parents=True)
            original=sample/"cold/r1.jsonl"
            original.write_text('{"at":123,"observed":"sample"}\n')
            original.chmod(0o755)
            receipt=pack(sample,work/"first.tar.gz")
            self.assertEqual(pack(sample,work/"second.tar.gz"),receipt)
            self.assertEqual(install(work/"first.tar.gz",receipt,work/"destination"),receipt["material_sha256"])
            self.assertTrue((work/"destination/cold/r1.jsonl").stat().st_mode & 0o111)
            for field in ("archive_sha256","material_sha256"):
                with self.assertRaises(ValueError):
                    install(work/"first.tar.gz",{**receipt,field:"incorrect"},work/"wrong")
                self.assertFalse((work/"wrong").exists())


class WorkOrderSearch(unittest.TestCase):
    def test_retains_business_words_numbers_units_and_overlapping_names(self):
        from host.materials.retrieval import work_order_terms,term_lines
        from tempfile import TemporaryDirectory
        from pathlib import Path
        terms=work_order_terms("Both may submit a work order for R3. It has 50,000 lines within 512 MiB. Read incident-audit.json.")
        self.assertTrue({"r3","work","order","submit","50,000","512","mib","incident-audit.json","audit"}<=terms)
        self.assertFalse({"both","may","has","within"} & terms)
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/"incident.txt"
            p.write_text("incident-audit.json incident-audit.json\nresubmit audit\n")
            self.assertEqual(term_lines([str(p)],"incident-audit.json"),[(str(p),1)])
            self.assertEqual(term_lines([str(p)],"audit"),[(str(p),1),(str(p),2)])
            self.assertEqual(term_lines([str(p)],"submit"),[])


class RuntimePins(unittest.TestCase):
    def test_explicit_participant_image_does_not_require_a_development_tag(self):
        from unittest.mock import patch
        from host.runtime_images import lock
        from hashlib import sha256
        import json

        calls = []
        def image_id(reference):
            return "sha256:" + sha256(reference.encode()).hexdigest()

        def docker(command, *, text):
            if "info" in command:
                return json.dumps(["linux", "x86_64", "2"])
            ref = command[-1]
            calls.append(ref)
            if ref == "archcourt-desk:dev":
                raise ValueError("uninstalled development desk")
            return json.dumps([image_id(ref), "linux", "amd64"])

        with patch("host.runtime_images.subprocess.check_output", side_effect=docker):
            base = lock()
            self.assertEqual(set(base), {"python", "observer", "partner"})
            with_desk = lock("sealed-desk")
        self.assertEqual(with_desk["desk"], image_id("sealed-desk"))
        self.assertNotIn("archcourt-desk:dev", calls)

    def test_ascii_edges_and_punctuation_without_optional_regex_features(self):
        from host.materials.retrieval import term_lines
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as tmp:
            f=Path(tmp)/'original'
            f.write_text("批次ORDER已发\norder_book orders preOrder\n(order),order.\n50,000 orders\n150,000 orders\n")
            self.assertEqual(term_lines([str(f)],"order"),[(str(f),1),(str(f),3)])
            self.assertEqual(term_lines([str(f)],"50,000"),[(str(f),4)])

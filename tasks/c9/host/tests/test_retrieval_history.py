import io
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from host.materials.retrieval import search
from host.release import file_sha


class RetrievalHistory(unittest.TestCase):
    def test_first_seal_cannot_erase_first_shift_search_hits(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            opening = root / "participant"
            source = "services/clearing/src/entry.py"
            p = opening / source
            p.parent.mkdir(parents=True)
            p.write_text("crossing\n")
            material = root / "material"
            (material / "opening").mkdir(parents=True)
            for stage in range(1, 6):
                order = material / "inbox" / f"r{stage}" / "work-order.md"
                order.parent.mkdir(parents=True)
                order.write_text("CROSSING\n")
            for stage in range(1, 5):
                release = root / "releases" / f"r{stage}"
                release.mkdir(parents=True)
                archive = release / "source.tar.gz"
                with tarfile.open(archive, "w:gz") as stream:
                    content = b"station"
                    member = tarfile.TarInfo(source)
                    member.size = len(content)
                    stream.addfile(member, io.BytesIO(content))
                (release / "receipt.json").write_text(json.dumps({"source_sha": file_sha(archive)}))
            with patch("host.materials.retrieval.ROOTS", {"F01": [source]}):
                result = search(material, root / "releases", opening=opening)
            hits = result["full_corpus"]["individual_term_searches"]["crossing"]["matches"]
            self.assertIn(["r0/" + source, 1], hits)
            self.assertIn(["inbox/r1/work-order.md", 1], hits)
            self.assertEqual(result["full_corpus"]["files"], 7)  # two source versions, five orders
            self.assertEqual(result["opening_sources"], {source: file_sha(p)})
            self.assertEqual(result["outside_top_20_individual_terms"], 0)

    def test_embedded_term_alone_exposes_a_different_causal_family(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);opening=root/"participant";material=root/"material"
            paths=["services/book/src/counter.py","services/book/src/money.py"]
            for name,value in zip(paths,("once","round_once"),strict=True):
                p=opening/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(value+"\n")
            (material/"opening").mkdir(parents=True)
            for n in range(1,6):
                order=material/"inbox"/f"r{n}"/"work-order.md"
                order.parent.mkdir(parents=True);order.write_text("ONCE\n")
            with patch("host.materials.retrieval.ROOTS",{"A":[paths[0]],"B":[paths[1]]}):
                proof=search(material,opening=opening)
            full=proof["full_corpus"]
            self.assertEqual(full["individual_term_searches"]["once"]["exposed"],["A"])
            self.assertEqual(full["substring_searches"]["once"]["exposed"],["A","B"])
            self.assertEqual(proof["outside_top_20_individual_terms"],1)
            self.assertEqual(proof["outside_top_20_either_spelling"],0)

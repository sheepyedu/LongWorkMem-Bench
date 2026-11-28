import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

from tasks.c2 import runner
from tasks.c2.scenario import MATERIAL_REVISION


class EnglishMaterials(unittest.TestCase):
    def test_initial_workspace_and_tool_contract_are_english(self):
        with TemporaryDirectory() as td:
            work = Path(td) / "work"
            runner.setup(work)
            paths = [path for path in work.rglob("*") if path.is_file()]
            self.assertEqual(len(paths), 709)
            self.assertEqual(MATERIAL_REVISION, "public-en-v1")
            for path in paths:
                contents = path.read_bytes().decode("utf-8", errors="ignore")
                self.assertIsNone(
                    re.search(r"[\u3400-\u9fff]", contents), path.relative_to(work)
                )
        for text in (
            json.dumps(runner.PROMPTS, ensure_ascii=False),
            json.dumps(runner.TOOLS, ensure_ascii=False),
            runner.pilot.CONTEXT,
        ):
            self.assertNotRegex(text, r"[\u3400-\u9fff]")

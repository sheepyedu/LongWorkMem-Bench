import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from wallguard.archive import COUNTS
from wallguard.corpus import build
from wallguard.scenario import make_session


class CorpusPackageTests(unittest.TestCase):
    def test_exported_corpus_matches_round_releases(self):
        import hashlib

        session = make_session()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = root / "first"
            second = root / "second"
            self.assertEqual(build(first), build(second))
            manifest = json.loads((first / "release-manifest.json").read_text())
            self.assertEqual(Counter(item["round"] for item in manifest), dict(enumerate(COUNTS)))
            entries = {(item.path, item.round): hashlib.sha256(item.body).hexdigest()
                       for item in session.releases}
            self.assertEqual(entries, {
                (item["path"], item["round"]): item["sha256"] for item in manifest
            })

    def test_dated_mails_and_minutes_exist_by_their_release(self):
        import re

        session = make_session()
        dated = re.compile(rb"^(?:Date|Meeting date): (\d{4}-\d{2}-\d{2})$", re.MULTILINE)
        for item in session.releases:
            if "/arc-" in item.path and (match := dated.search(item.body)):
                self.assertLessEqual(match[1].decode(), item.timestamp[:10], item.path)

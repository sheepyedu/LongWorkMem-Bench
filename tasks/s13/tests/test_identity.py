import sqlite3
import tempfile
import unittest
from pathlib import Path

from tasks.s13.identity_patch import mask, revise
from tasks.s13.vault import create, insert_doc


class IdentityProjection(unittest.TestCase):
    def test_named_issuers_and_ordinary_words(self):
        self.assertEqual(
            mask("Aehr and NAPCO supplied Ichor; Integra®"),
            "EQ02 and EQ10 supplied EQ04; EQ16",
        )
        self.assertEqual(
            mask("An award of merit and mercury concentration."),
            "An award of merit and mercury concentration.",
        )
        self.assertEqual(
            mask("Lockheed and Northrop announced."), "PEER-25 and PEER-27 announced."
        )

    def test_opaque_id_and_full_text_index_are_reconciled(self):
        with tempfile.TemporaryDirectory() as tmp:
            one = Path(tmp) / "one.sqlite"
            two = Path(tmp) / "two.sqlite"
            db = create(one)
            record = insert_doc(
                db,
                10,
                "news_wire",
                "Aehr increased output",
                "Aehr lifted output at the new plant.",
                "sample",
                ["EQ02"],
            )
            db.close()
            info = revise(one, two)
            self.assertEqual(info["changed_ids"], [record])
            con = sqlite3.connect(two)
            self.assertEqual(
                con.execute("select doc_id from docs").fetchone()[0], record
            )
            self.assertEqual(
                con.execute("select count(*) from ft where ft match 'Aehr'").fetchone()[
                    0
                ],
                0,
            )
            self.assertEqual(
                con.execute("select count(*) from ft where ft match 'EQ02'").fetchone()[
                    0
                ],
                1,
            )
            con.close()

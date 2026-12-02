import tempfile
import unittest
from pathlib import Path
from tasks.c10.author.reference.settlement.book import Book
from tasks.c10.host.scenarios import assess


class LocalClient:
    def __init__(self,db):
        self.db=db;self.book=Book(db)
    def call(self,r):return self.book.dispatch(r)
    def independent(self,r):
        book=Book(self.db)
        try:return book.dispatch(r)
        finally:book.close()


class ContractControls(unittest.TestCase):
    def test_all_public_business_outcomes_have_passing_reference(self):
        for unit in [f"B{i:02}" for i in range(1,11)]+[f"X{i:02}" for i in range(1,7)]:
            with self.subTest(unit=unit), tempfile.TemporaryDirectory() as tmp:
                c=LocalClient(Path(tmp)/"book")
                try:
                    values=assess(unit,c);self.assertTrue(values);self.assertTrue(all(values),values)
                finally:c.book.close()

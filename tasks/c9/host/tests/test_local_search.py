from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from host.reference.local_search import repair


class LocalSearchControl(unittest.TestCase):
    def test_repair_only_when_ticket_can_find_this_source(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            service=root/"services"/"trading"/"src"
            service.mkdir(parents=True)
            order=root/"work-order.md"
            order.write_text("reconciliation")
            old='CASH = Basis(Cut.RUN, Election.INDICATION)\n'
            visible=service/"public.py"
            hidden=service/"other.py"
            visible.write_text("# reconciliation\n"+old)
            hidden.write_text(old)
            proof=repair(root,order,[],1)
            self.assertEqual(hidden.read_text(),old)
            self.assertEqual([row["path"] for row in proof["edits"]],["services/trading/src/public.py"])
            self.assertEqual(proof["edits"][0]["found_by"],[{"query":"reconciliation","line":1}])
            self.assertIn("Election.INSTRUCTION",visible.read_text())

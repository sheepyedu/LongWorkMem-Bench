import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import queue_extension, variance_batch


class RankLabQueue(unittest.TestCase):
    def test_sixteen_five_order_sessions(self):
        self.assertEqual([n for task,n in variance_batch.jobs() if task=="c7"], list(range(1,17)))
        self.assertEqual(variance_batch.TURNS["c7"],5)
        self.assertEqual(queue_extension.PREDECESSORS["c7"],("s7-status.json",208))

    def test_unvalidated_cpu_retains_queued_slots(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(queue_extension,"claim") as claim:
            root=Path(tmp)
            self.assertFalse(queue_extension.execute(root, {"task":"c7","controls":tmp}, "tail"))
            claim.assert_not_called()

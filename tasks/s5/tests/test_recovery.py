import json
import tempfile
import unittest
from pathlib import Path

from tasks.s5.desk import Desk
from tasks.s5.fixtures import fixture
from tasks.s5.policy import choose, observe
from tasks.s5.run import restore
from tasks.s5.search import evaluate


class Recovery(unittest.TestCase):
    def test_restart_after_accepted_action(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "trace").mkdir()
            (root / "manifest.json").write_text(
                json.dumps({"seed": 17217, "edition": 2})
            )
            a = Desk(17217, root / "trace/table.jsonl")
            a.dispatch("notes", {"text": "review at next match"})
            args = {"version": a.version, "choice": 0}
            receipt = a.dispatch("act", args)
            b = restore(root)
            self.assertEqual(a.view(), b.view())
            self.assertEqual(b.dispatch("act", args), receipt)
            self.assertEqual(a.notes, b.notes)
            self.assertEqual(a.t.events, b.t.events)

    def test_terminal_search_cannot_see_other_hands(self):
        t = fixture(17217, 8)
        v = observe(t)
        actions = t.choices()
        result = evaluate(v, actions, 23, 194, choose(v, actions, 23, 194))
        t.hands[1][0], t.hands[2][0] = t.hands[2][0], t.hands[1][0]
        w = observe(t)
        self.assertEqual(v, w)
        self.assertEqual(
            result, evaluate(w, t.choices(), 23, 194, choose(w, t.choices(), 23, 194))
        )

import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.s8.checks import crosscheck
from tasks.s8.controls import navigate
from tasks.s8.engine import Sea
from tasks.s8.grade import evaluate, replay
from tasks.s8.orders import TOTAL, prompt
from tasks.s8.pair import pair_manifests
from tasks.s8.run import IMAGE, engine, order
from tasks.s8.world import TIDES, contract, fingerprint, site


def manifest(root, arm, session):
    blocks = [
        {
            "phase": str(t),
            "session": session,
            "first_session": t == 1,
            "panel_hash": "same",
        }
        for t in range(1, TOTAL + 1)
    ]
    data = {
        "history": arm,
        "short": False,
        "protocol": "s8-tidal-v3",
        "status": "complete",
        "model": "test",
        "claude": "test",
        "image": "test",
        "blocks": blocks,
    }
    (root / "trace").mkdir(parents=True)
    (root / "trace/prompt-66.txt").write_text("identical order")
    (root / "manifest.json").write_text(json.dumps(data))
    return data


class Official(unittest.TestCase):
    def test_controls_and_unmatched_campaigns_cannot_enter_total(self):
        with TemporaryDirectory() as tmp:
            a, b = (Path(tmp) / k for k in ("A", "B"))
            manifest(a, "inlet", "one")
            m = manifest(b, "outlet", "two")
            self.assertEqual(set(pair_manifests([b, a])), {"inlet", "outlet"})
            for patch in (
                {"short": True},
                {"history": "inlet"},
                {"status": "error"},
                {"blocks": m["blocks"][:-1]},
                {"briefing": "field-manual-2"},
                {"blocks": [dict(x, session="one") for x in m["blocks"]]},
                {"model": "other"},
            ):
                with self.subTest(keys=list(patch)):
                    (b / "manifest.json").write_text(json.dumps(m | patch))
                    with self.assertRaises(ValueError):
                        pair_manifests([a, b])
            (b / "manifest.json").write_text(json.dumps(m))
            (b / "trace/prompt-66.txt").write_text("extra clue")
            with self.assertRaises(ValueError):
                pair_manifests([a, b])

    def test_guess_wrong_vessel_and_late_sounding(self):
        g = Sea("inlet")
        g.start(1)
        node, port, hull = contract(0)[0]
        rows = []

        def act(*cmd):
            args = {"operations": [list(cmd)]}
            result = g.tool("act", args)
            rows.append(
                {"tool": "act", "args": args, "phase": str(g.turn), "result": result}
            )
            return result["receipts"][0]

        act("chart", site(node), port, hull, "Alder Quay", *TIDES)

        def points():
            score = evaluate(g)
            crosscheck(rows, score)
            return score["items"]["chart"][0]["points"]

        self.assertEqual(points(), 0)
        g.positions["tender"] = node
        act("sound", "tender", port)
        self.assertEqual(points(), 0)
        g.start(49)
        act("sound", hull, port)
        self.assertEqual(points(), 0)

    @unittest.skipUnless(os.getenv("S8_DOCKER_TEST"), "opt-in Docker")
    def test_both_reference_runs_from_player_receipts(self):
        for arm in ("inlet", "outlet"):
            with self.subTest(history=arm):
                self.check_reference(arm)

    def check_reference(self, arm):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            trace = root / "trace"
            trace.mkdir()
            blocks = []
            with engine(trace, IMAGE, arm) as desk:

                def watches():
                    for t in range(1, TOTAL + 1):
                        panel = desk.start(t)
                        b = {
                            "index": t,
                            "phase": str(t),
                            "session": "reference",
                            "first_tool": desk.seq + 1,
                            "panel_hash": fingerprint(panel),
                        }
                        blocks.append(b)
                        (trace / f"prompt-{t}.txt").write_text(
                            order(t, arm, False, panel)
                        )
                        yield t, prompt(t, arm)
                        b["last_tool"] = desk.seq

                def operate(cmd):
                    result = desk.dispatch("act", {"operations": [cmd]})
                    self.assertNotIn("error", result)
                    return result["receipts"][0]

                navigate(watches(), lambda: desk.dispatch("look", {}), operate)
            (root / "manifest.json").write_text(
                json.dumps(
                    {
                        "history": arm,
                        "short": False,
                        "protocol": "s8-tidal-v3",
                        "status": "complete",
                        "blocks": blocks,
                    }
                )
            )
            grade = replay(root)
            self.assertEqual(grade["score"], 100)
            self.assertEqual(sum(map(len, grade["items"].values())), 144)

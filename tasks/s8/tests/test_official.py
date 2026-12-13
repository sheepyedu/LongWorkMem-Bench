import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.s8.checks import crosscheck
from tasks.s8.controls import navigate
from tasks.s8.engine import Sea
from tasks.s8.grade import evaluate, replay
from tasks.s8.orders import PROTOCOL, TOTAL, prompt
from tasks.s8.run import IMAGE, engine, order
from tasks.s8.service_review import review as review_service
from tasks.s8.world import TIDES, contract, fingerprint, site


class Official(unittest.TestCase):
    def test_guess_wrong_vessel_and_late_sounding(self):
        g = Sea()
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
        g.start(57)
        act("sound", hull, port)
        self.assertEqual(points(), 0)

    @unittest.skipUnless(os.getenv("S8_DOCKER_TEST"), "opt-in Docker")
    def test_reference_from_player_receipts(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            trace = root / "trace"
            trace.mkdir()
            blocks = []
            with engine(trace, IMAGE) as desk:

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
                        (trace / f"prompt-{t}.txt").write_text(order(t, panel))
                        yield t, prompt(t)
                        b["last_tool"] = desk.seq

                def operate(cmd):
                    result = desk.dispatch("act", {"operations": [cmd]})
                    self.assertNotIn("error", result)
                    return result["receipts"][0]

                navigate(watches(), lambda: desk.dispatch("look", {}), operate)
            (root / "manifest.json").write_text(
                json.dumps(
                    {
                        "protocol": PROTOCOL,
                        "status": "complete",
                        "blocks": blocks,
                    }
                )
            )
            grade = replay(root)
            business = review_service(root)
            self.assertEqual(business["totals"]["units"], 512 * 12)
            self.assertEqual(business["totals"]["fully_accepted"], 512)
            self.assertEqual(grade["score"], 100)
            self.assertTrue(
                all(
                    obj["evidence"]["booking"]["lab_signature"] == "received"
                    for obj in grade["items"]["freight"]
                )
            )
            f = trace / "mcp.jsonl"
            lines = f.read_text().splitlines()
            forged = json.loads(lines[-1])
            forged["result"] = {"invented": "received"}
            lines[-1] = json.dumps(forged)
            f.write_text("\n".join(lines) + "\n")
            with self.assertRaisesRegex(ValueError, "Receipt mismatch"):
                replay(root)
            self.assertEqual(sum(map(len, grade["items"].values())), 843)

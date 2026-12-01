import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.codex_trace import empty_resource_listing
from tasks.s8.engine import Sea
from tasks.s8.relief import BOUNDARIES, notice, restore_prefix, shift_starts
from tasks.s8.run import order
from tasks.s8.service_review import unpack_order
from tasks.s8.world import fingerprint


class LocalDesk:
    def __init__(self):
        self.state = Sea()
        self.seq = 0

    def start(self, t):
        self.state.start(t)
        return self.state.look()

    def dispatch(self, name, args):
        self.seq += 1
        return self.state.tool(name, args)


class ReliefTests(unittest.TestCase):
    def test_empty_resource_listing_is_not_a_resource_read(self):
        item = {
            "type": "mcpToolCall",
            "tool": "list_mcp_resources",
            "server": "codex",
            "arguments": {},
            "status": "completed",
            "result": {"content": [{"type": "text", "text": '{"resources":[]}'}]},
        }
        self.assertTrue(empty_resource_listing(item))
        for changed in (
            {"tool": "read_mcp_resource"},
            {"server": "other"},
            {"arguments": {"server": "other"}},
            {
                "result": {
                    "content": [{"type": "text", "text": '{"resources":["private"]}'}]
                }
            },
            {"result": dict(item["result"], structuredContent={"data": "private"})},
        ):
            self.assertFalse(empty_resource_listing(item | changed))

    def test_handover_notice_is_outside_the_live_panel(self):
        base = 'Load order\nLive panel: {"ticket_clearance":{}}'
        suffix = notice(65, True, dispatch_only=True)
        self.assertEqual(
            unpack_order(base + suffix, 65, (1, 65)),
            ("Load order", {"ticket_clearance": {}}),
        )
        with self.assertRaises(ValueError):
            unpack_order(base + suffix + " extra", 65, (1, 65))
        with self.assertRaises(ValueError):
            unpack_order(base + suffix, 65, (1,))

    def test_one_handover_only_at_dispatch(self):
        self.assertEqual(shift_starts({"crew_condition": "dispatch-handover"}), (1, 65))
        shown = [t for t in range(1, 81) if notice(t, True, dispatch_only=True)]
        self.assertEqual(shown, [65])

    def test_schedule_and_notice(self):
        self.assertEqual(shift_starts({}), (1,))
        self.assertEqual(
            shift_starts({"crew_condition": "relief-after-32"}), BOUNDARIES
        )
        self.assertFalse(notice(1, True))
        self.assertFalse(notice(34, True))
        self.assertIn("notes", notice(33, True))
        with self.assertRaises(ValueError):
            shift_starts({"crew_condition": "invented"})

    def test_verified_prefix_carries_player_notes_and_identities(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "source"
            dest = root / "comparison"
            tr = src / "trace"
            tr.mkdir(parents=True)
            (dest / "trace").mkdir(parents=True)
            meta = {
                k: "fixed"
                for k in (
                    "model",
                    "effort",
                    "protocol",
                    "image",
                    "briefing",
                    "native_compact_at",
                )
            }
            first = LocalDesk()
            blocks = []
            rows = []
            for t in range(1, 33):
                panel = first.start(t)
                before = first.seq
                if t == 1:
                    args = {
                        "op": "write",
                        "name": "shift",
                        "text": "remember the original",
                    }
                    got = first.dispatch("notes", args)
                    rows.append(
                        {
                            "seq": 1,
                            "phase": "1",
                            "table": "harbour",
                            "tool": "notes",
                            "args": args,
                            "result": got,
                        }
                    )
                blocks.append(
                    {
                        "phase": str(t),
                        "index": t,
                        "first_tool": before + 1,
                        "last_tool": first.seq,
                        "session": "first-crew",
                        "panel_hash": fingerprint(panel),
                    }
                )
                (tr / f"prompt-{t}.txt").write_text(order(t, panel))
                (tr / f"turn-{t}.jsonl").write_text(json.dumps({"watch": t}) + "\n")
            (tr / "mcp.jsonl").write_text("".join(json.dumps(v) + "\n" for v in rows))
            (tr / "threads.jsonl").write_text("{}\n")
            (src / "manifest.json").write_text(
                json.dumps(
                    meta
                    | {"blocks": blocks, "revision": "source-rev", "start": "frozen"}
                )
            )
            after = LocalDesk()
            output = meta.copy()
            restore_prefix(src, dest, output, after, order)
            self.assertEqual(output["shared_prefix"]["source_session"], "first-crew")
            self.assertEqual(after.state.notes, first.state.notes)
            self.assertEqual(after.seq, 1)
            (tr / "prompt-2.txt").write_text("extra clue")
            with self.assertRaisesRegex(ValueError, "differs"):
                restore_prefix(src, dest, meta.copy(), LocalDesk(), order)

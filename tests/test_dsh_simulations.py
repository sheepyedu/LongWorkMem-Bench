"""Run public simulator adapters through a real DSH runtime and scripted API."""

from contextlib import closing, contextmanager
from importlib.util import find_spec
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from plugins.dsh.config import Route
from plugins.dsh.simulation import replay, run
from tasks.protocol import PUBLIC_SEED, PUBLIC_VARIANT

from .test_dsh_integration import TEST_KEY, chat_stream, fake_api, user_texts


def chat_tool(name, arguments, index):
    chunks = list(chat_stream(command="", index=index))
    function = chunks[1]["choices"][0]["delta"]["tool_calls"][0]["function"]
    function.update(name=name, arguments=json.dumps(arguments))
    del chunks[2]
    return chunks


@unittest.skipUnless(find_spec("deepseek_harness"), "requires the pinned DSH SDK")
class SimulatorDSHTest(unittest.TestCase):
    @contextmanager
    def play(self, task, replies, stop_after=None, *, assets=None):
        with TemporaryDirectory(dir=os.environ.get("DSH_TEST_ROOT")) as temp, fake_api(
            "/v1/chat/completions", replies
        ) as (base, requests):
            root = Path(temp) / "trial"
            route = Route("lab-chat", "model-b", "BENCH_LAB_KEY", {
                "api": "openai-completions", "baseURL": f"{base}/v1",
                "apiKeyEnv": "BENCH_LAB_KEY",
                "models": [{"id": "model-b", "contextWindow": 64000, "maxTokens": 4096,
                            "input": ["text", "image"]}],
                "retryPolicy": {"mode": "normal", "maxRetries": 0},
            })
            with patch.dict(os.environ, {"BENCH_LAB_KEY": TEST_KEY}):
                score = run(task, root, route, None, None, stop_after, assets=assets)
            self.assertEqual(len(requests), len(replies))
            yield root, score, [query for _, query in requests]

    @unittest.skipUnless(os.environ.get("DSH_TEST_DOCKER") == "1", "requires the S1 Docker image")
    def test_circuit_retries_and_regrades_after_real_handover(self):
        from tasks.s1.circuit import Circuit, REGISTER_PHASE

        circuit = Circuit(PUBLIC_SEED, PUBLIC_VARIANT, 10, 2, 2, version=3, language="en")
        briefing = "Keep this task-authored handover note."
        replies = [chat_stream(text="malformed", index=0)]
        for turn, (desk, stage) in enumerate(circuit.schedule, 1):
            answer = {}
            if turn == 40:
                answer["note"] = briefing
            if stage in REGISTER_PHASE:
                answer["register"] = {team: ["P4", "38", "O", "N"]
                                      for team in circuit.register_teams(desk, stage)}
            replies.append(chat_stream(text=json.dumps(answer), index=turn))
        with self.play("s1", replies) as (root, score, requests):
            manifest = json.loads((root / "manifest.json").read_text())
            first, takeover = manifest["turns"][39:41]
            self.assertNotEqual(first["session"], takeover["session"])
            self.assertEqual(manifest["turns"][0]["attempts"], [1, 81])
            handover = list(user_texts(requests[41]))
            self.assertEqual(len(handover), 1)
            self.assertIn(briefing, handover[0])
            self.assertFalse(any(query.get("tools") for query in requests))
            self.assertEqual(replay("s1", root), score)

    @unittest.skipUnless(os.environ.get("DSH_TEST_DOCKER") == "1", "requires the S4 Docker image")
    def test_board_reuses_original_phase_and_receipt_replay(self):
        from tasks.s4.schedule import PHASES

        replies = [chat_tool("look", {"board": True}, 0)]
        replies.extend(chat_stream(text="No transaction.", index=n)
                       for n in range(1, len(PHASES) + 1))
        with self.play("s4", replies) as (root, score, requests):
            self.assertEqual({row["function"]["name"] for row in requests[0]["tools"]},
                             {"look", "act", "notes"})
            self.assertEqual(len((root / "trace/mcp.jsonl").read_text().splitlines()), 1)
            self.assertEqual(replay("s4", root), score)

    def test_partnership_deal_short_run_keeps_four_seat_result(self):
        from tasks.s5.desk import Desk
        from tasks.s5.verify import verify

        desk = Desk(PUBLIC_SEED)
        replies = [chat_tool("look", {}, 0)]
        while desk.phase != "break":
            args = {"version": desk.version, "choice": 0}
            self.assertNotIn("error", desk.dispatch("act", args))
            replies.append(chat_tool("act", args, len(replies)))
        replies.append(chat_stream(text="Deal closed.", index=len(replies)))
        with self.play("s5", replies, 1) as (root, score, _):
            self.assertEqual(score["completed"], 1)
            self.assertEqual(set(score["deals"][0]["order"]), set(range(4)))
            self.assertIsNone(score["total"])
            self.assertEqual(verify(root)["status"], "short")

    def test_century_cup_replays_two_closed_windows(self):
        from tasks.s6.desk import Desk
        from tasks.s6.input_contract import CURRENT_INPUT

        desk = Desk(PUBLIC_SEED, input_version=CURRENT_INPUT)
        replies = []
        for stage in range(2):
            if stage:
                desk.next_round()
            while not desk.game.closed:
                state = desk.view()
                args = ({"op": "leave"} if "leave" in state["operations"]
                        else {"op": "play", "cards": state["hand"][:1]})
                args["version"] = state["version"]
                self.assertNotIn("error", desk.dispatch("act", args))
                replies.append(chat_tool("act", args, len(replies)))
            if desk.reflection_due:
                args = {"op": "skip", "revision": desk.revision}
                self.assertNotIn("error", desk.dispatch("notes", args))
                replies.append(chat_tool("notes", args, len(replies)))
            replies.append(chat_stream(text="Window closed.", index=len(replies)))
        with self.play("s6", replies, 2) as (root, score, _):
            self.assertFalse(score["complete"])
            self.assertIsNone(score["score"])
            self.assertEqual(replay("s6", root), score)

    @unittest.skipUnless(os.environ.get("S7_DSH_ASSETS"), "requires prepared S7 assets")
    def test_casebook_png_and_first_filing_match_sqlite_receipts(self):
        from tasks.s7.case import CHAPTERS
        from tasks.s7.dsh import portrait_directory
        from tasks.s7.engine import Session, corpus

        assets = Path(os.environ["S7_DSH_ASSETS"])
        replies = []
        with TemporaryDirectory() as temp, closing(corpus(assets / "game.db")) as db:
            game = Session(db, Path(temp) / "reference.sqlite", portrait_directory(assets))
            with closing(game.log):
                view = game.request({})

                def act(action, **fields):
                    nonlocal view
                    args = dict(action=action, version=view["version"], **fields)
                    result = game.request(args)
                    replies.append(chat_tool("investigate", args, len(replies)))
                    if "version" in result:
                        view = result

                act("map")
                act("open Waking thoughts")
                for idx in (1, 31, 72, 23, 7, 28, 47, 8, 60, 9, 61, 70, 67, 74):
                    action = f"reply {idx}"
                    if action in view["actions"]:
                        act(action)
                for action in ("open Ceiling fan", "choose fan", "leave", "go lobby",
                               "open Lena", "choose city", "leave",
                               "open Officer in orange", "choose partner", "leave"):
                    act(action)
                act("file", answer=CHAPTERS[0].correct)
                self.assertEqual(game.progress()[0], 1)
        replies.append(chat_stream(text="First filing complete.", index=len(replies)))
        with self.play("s7", replies, 1, assets=assets) as (root, score, requests):
            self.assertFalse(score["complete"])
            self.assertIn("data:image/png;base64,", json.dumps(requests[1]))
            self.assertEqual(replay("s7", root, assets=assets), score)

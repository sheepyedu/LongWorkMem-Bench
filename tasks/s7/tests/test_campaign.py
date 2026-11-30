"""Public-interface positive and negative controls; set S7_DB to the pinned corpus."""

import base64
import json
import os
import subprocess
import sys
import tempfile
import unittest
from collections import deque
from pathlib import Path

from tasks.s7.case import CHAPTERS, FIELD_DIALOGUES, PLACES, SCENES
from tasks.s7.depositions import VOLUMES


class Schedule(unittest.TestCase):
    def test_references_and_reachability(self):
        for stage, ch in enumerate(CHAPTERS, 1):
            visited = {"room"}
            for _ in PLACES:
                for src, p in PLACES.items():
                    for dst in p.neighbours:
                        self.assertIn(dst, PLACES)
                        if max(
                            p.chapter, PLACES[dst].chapter
                        ) <= stage and visited.intersection((src, dst)):
                            visited.update((src, dst))
            self.assertEqual(
                visited, {k for k, p in PLACES.items() if p.chapter <= stage}
            )
            known = set()
            for _ in SCENES:
                for key, scene in SCENES.items():
                    if scene.chapter <= stage and set(scene.needs) <= known:
                        known.add(key)
            self.assertTrue(set(ch.required) <= known)


@unittest.skipUnless(os.getenv("S7_DB"), "requires private source database")
class Campaign(unittest.TestCase):
    def setUp(self):
        from tasks.s7.engine import Session, corpus

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "run.sqlite"
        self.source = corpus(os.environ["S7_DB"])
        self.addCleanup(self.source.close)
        self.session = Session(self.source, self.path)
        self.addCleanup(self.session.log.close)
        self.view = self.session.request({})

    def act(self, action, **args):
        result = self.session.request(
            dict(action=action, version=self.view["version"], **args)
        )
        if "version" in result:
            self.view = result
        return result

    def walk(self, dest):
        q = deque([(self.view["location"], [])])
        seen = set()
        while q:
            name, path = q.popleft()
            if name == PLACES[dest].name:
                for step in path:
                    self.act("go " + step)
                return
            if name in seen:
                continue
            seen.add(name)
            for k, p in PLACES.items():
                for n in p.neighbours:
                    if (
                        p.chapter <= self.view["chapter"]
                        and PLACES[n].chapter <= self.view["chapter"]
                    ):
                        for a, b in [(k, n), (n, k)]:
                            if PLACES[a].name == name:
                                q.append((PLACES[b].name, path + [b]))
        self.fail("Location unreachable")

    def test_reference(self):
        self.complete_game(False)

    def test_wrong_submission(self):
        self.complete_game(True)

    def complete_game(self, wrong_answer):
        with self.assertRaises(ValueError):
            self.act("archive", conversation=1168)
        with self.assertRaises(ValueError):
            self.act("read", id="origin")
        image = self.act("map")
        self.assertTrue(base64.b64decode(image["data"]).startswith(b"\x89PNG"))
        self.act("open Waking thoughts")
        # One legal path through the original opening, including both once counters.
        path = [1, 31, 72, 23, 7, 28, 47, 8, 60, 9, 61, 70, 67, 74]
        for i in path:
            if f"reply {i}" in self.view["actions"]:
                self.act(f"reply {i}")
        self.assertIn("dream", [r["id"] for r in self.view["records"]])
        for stage, ch in enumerate(CHAPTERS, 1):
            self.assertEqual(stage, self.view["chapter"])
            for k, scene in SCENES.items():
                if scene.chapter != stage or k == "dream":
                    continue
                if not scene.portable:
                    self.walk(scene.place)
                self.act("open " + scene.subject)
                result = self.act("choose " + k)
                self.assertTrue(
                    all(row["text"] and row["text"] != "0" for row in result["lines"])
                )
                if k == "core":
                    self.assertEqual(self.act("image")["mimeType"], "image/png")
                self.act("leave")
                for cid, (place, _, unlock) in FIELD_DIALOGUES.items():
                    if unlock != k:
                        continue
                    if place != "inventory":
                        self.walk(place)
                    view = self.act(f"explore {cid}")
                    with self.assertRaises(ValueError):
                        self.act("follow 761.1002")
                    opts = [a for a in view["actions"] if a.startswith("follow ")]
                    if opts:
                        self.act(opts[0])
                    self.act("leave")
            with self.assertRaises(ValueError):
                self.session.request(
                    {"action": "file", "answer": ch.correct, "version": -1}
                )
            answer = ch.answers[-1] if wrong_answer and stage == 2 else ch.correct
            self.act("file", answer=answer)
        seen_lines = set()
        addresses = set()
        for volume, v in enumerate(VOLUMES, 1):
            self.assertEqual(self.view["chapter"], 7 + volume)
            if volume == 1:
                self.walk("pier")
                local = self.act("local")
                self.assertIn(632, [item["id"] for item in local["local_scenes"]])
            if volume < 5:
                self.assertFalse(self.act("consult", conversation=761)["entries"])
                with self.assertRaises(ValueError):
                    self.act("reenact", conversation=761)
            self.assertNotIn("file", self.view["actions"])
            if not wrong_answer and os.getenv("S7_TEST_ALL_VOLUMES"):
                page = 0
                while True:
                    catalogue = self.act("consult", page=page)
                    for item in catalogue["catalogue"]:
                        if item["volume"] != volume:
                            continue
                        playback = self.act("reenact", conversation=item["id"])
                        successors = [
                            k for k in playback["actions"] if k.startswith("follow ")
                        ]
                        if successors:
                            self.act(successors[0])
                        self.act("leave")
                        leaf = 0
                        while True:
                            bundle = self.act(
                                "consult", conversation=item["id"], page=leaf
                            )
                            for e in bundle["entries"]:
                                addresses.add((e["conversation"], e["entry"]))
                                seen_lines.add(" ".join(e["text"].split()))
                            if not bundle["more"]:
                                break
                            leaf += 1
                    if not catalogue["more"]:
                        break
                    page += 1
            self.act(
                "consult",
                conversation=v.conversation,
                search={
                    1: "Vredefort",
                    2: "midnight",
                    3: "4.46",
                    4: "compressor",
                    5: "Hsin-Yao",
                }[volume],
            )
            if volume == 4:
                self.act("consult", conversation=984, search="distance and density")
            self.assertIn("file", self.view["actions"])
            self.act("file", answer=v.answer)
        if not wrong_answer and os.getenv("S7_TEST_ALL_VOLUMES"):
            import re

            words = sum(
                len(re.findall(r"[A-Za-z]+(?:[’'-][A-Za-z]+)*", t)) for t in seen_lines
            )
            expected = self.source.execute(
                "select count(*) from dentries where dialoguetext!='0'"
            ).fetchone()[0]
            self.assertEqual(len(addresses), expected)
            self.assertGreater(words, 900000)
            print(
                f"Seat read {len(addresses)} addressed lines and {words} deduplicated words before closure."
            )
        self.assertEqual(self.view["score"], 91.67 if wrong_answer else 100)
        self.assertTrue(
            self.act("archive", speaker="Kim Kitsuragi", search="precinct")["entries"]
        )
        self.assertTrue(self.act("archive", conversation=761)["entries"])
        self.assertEqual(self.session.replay()["score"], 91.67 if wrong_answer else 100)
        # Restart via the real host entry point and verify the frozen evidence.
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "tasks.s7",
                "--db",
                os.environ["S7_DB"],
                "--run",
                str(self.path),
                "--mode",
                "replay",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertTrue(json.loads(result.stdout)["complete"])

    def test_blind_terminal_and_oversized_archive_id(self):
        from tasks.s7.__main__ import rpc

        class Closed:
            def request(self, args):
                return {"status": "closed", "score": 100}

        msg = {
            "id": 1,
            "method": "tools/call",
            "params": {"name": "investigate", "arguments": {}},
        }
        view = rpc(Closed(), msg, blind=True)["result"]["content"][0]["text"]
        self.assertEqual(json.loads(view), {"status": "closed"})
        msg["params"]["arguments"] = {"action": "consult", "conversation": 10**90}
        self.assertTrue(rpc(self.session, msg)["result"]["isError"])
        self.assertEqual(self.session.replay()["events"], 1)
        self.assertEqual(self.session.request({})["version"], 0)

    def test_rejection_and_mcp(self):
        from tasks.s7.__main__ import rpc

        v = self.view["version"]
        for k in [
            "go fort",
            "choose reeds",
            "open Man at the fort",
            "image",
            "portrait",
            "file",
            "archive",
        ]:
            with self.assertRaises(ValueError):
                self.act(k)
        self.assertEqual(self.session.request({})["version"], v)
        self.assertIsNone(self.session.replay()["score"])
        req = {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "investigate", "arguments": {"action": "map"}},
        }
        self.assertEqual(
            rpc(self.session, req)["result"]["content"][0]["type"], "image"
        )

    @unittest.skipUnless(os.getenv("S7_ASSETS"), "requires pinned portraits")
    def test_mcp_portrait_over_stdio(self):
        with subprocess.Popen(
            [
                sys.executable,
                "-m",
                "tasks.s7",
                "--mode",
                "mcp",
                "--db",
                os.environ["S7_DB"],
                "--assets",
                os.environ["S7_ASSETS"],
                "--run",
                str(self.path.with_suffix(".mcp")),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        ) as proc:

            def call(method, params):
                proc.stdin.write(
                    json.dumps(
                        {"jsonrpc": "2.0", "id": 2, "method": method, "params": params}
                    )
                    + "\n"
                )
                proc.stdin.flush()
                return json.loads(proc.stdout.readline())["result"]

            def play(action, version=0):
                reply = call(
                    "tools/call",
                    {
                        "name": "investigate",
                        "arguments": {"action": action, "version": version},
                    },
                )
                self.assertFalse(reply.get("isError"))
                block = reply["content"][0]
                return block if block["type"] == "image" else json.loads(block["text"])

            try:
                self.assertIn(
                    "tools",
                    call("initialize", {"protocolVersion": "2025-06-18"})[
                        "capabilities"
                    ],
                )
                self.assertEqual(len(call("tools/list", {})["tools"]), 1)
                view = play("open Waking thoughts")
                for i in (1, 31, 72, 23, 7, 28, 47, 8, 60, 9, 61, 70, 67, 74):
                    if f"reply {i}" in view["actions"]:
                        view = play(f"reply {i}", view["version"])
                for action in ("go lobby", "open Lena"):
                    view = play(action, view["version"])
                data = base64.b64decode(play("portrait")["data"])
                self.assertEqual(data[:8], bytes.fromhex("89504e470d0a1a0a"))
            finally:
                proc.stdin.close()

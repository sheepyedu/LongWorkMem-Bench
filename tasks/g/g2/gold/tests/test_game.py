"""Native regression checks for the actual gold build, including old v1 saves."""

from copy import deepcopy
import json
import random
import unittest
from time import monotonic, sleep

from tasks.g.g2 import oracle, solver, suite
from tasks.g.g2.gold.witness import HERE, rooms
from tasks.g.g2.native.session import Session

LEVELS = {room["id"]: room for room in rooms()}


def example(name):
    return json.loads((HERE / "examples" / name).read_text(encoding="utf-8"))


def stage(phrases, actors, edition="classic"):
    pieces = []
    assert all(len(row.split()) <= 11 for row in phrases)
    for r, words in enumerate(phrases):
        for c, group in enumerate(words.split()):
            for kind in group.split("/"):
                pieces.append(dict(id=f"t-{len(pieces)}", kind=kind, row=r, col=c, isText=True))
    for key, kind, r, c in actors:
        pieces.append(dict(id=key, kind=kind, row=r, col=c, isText=False))
    return dict(id="nursery", grid=["." * 11] * 9, entities=pieces, ruleset=edition)


def laws(state):
    return sorted(json.dumps(law, sort_keys=True) for law in state["activeRules"])


class NativeGame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(HERE / "game", {"image": suite.IMAGE}, suite.DISPLAY_IMAGE)
        cls.session.__enter__()
        cls.addClassCleanup(cls.session.__exit__)
        cls.call = cls.session.game.call

    def setUp(self):
        self.call("loadLevel", LEVELS["lesson-1"])

    def assertAtomic(self, name, invalid):
        before = self.call("getState")
        saved = self.call("exportState")
        failure = self.call(name, invalid, expect=False)
        self.assertFalse(failure["ok"], name)
        self.assertEqual(self.call("getState"), before)
        self.assertEqual(self.call("exportState"), saved)

    def compare(self, room, actions):
        initial = self.call("loadLevel", room)
        level = oracle.parse_level(room)
        self.assertEqual(laws(initial), laws(oracle.state(level, oracle.Board(level.pieces))))
        frames = oracle.replay(room, actions, "B")
        live = self.call("runReplay", actions)
        self.assertEqual(live["hashes"], [oracle.state_hash(state) for state in frames])
        self.assertEqual(laws(live["state"]), laws(frames[-1]))
        return live["state"]

    def test_complete_playthrough(self):
        album = example("playthrough.json")
        paths = example("routes.json")
        self.assertEqual(len(LEVELS), 7)
        self.assertEqual(self.call("getState")["levels"], list(LEVELS))
        for item, route, stage_id in zip(album["replays"], paths, LEVELS, strict=True):
            self.assertEqual(item["level"], LEVELS[stage_id])
            self.assertEqual(item["actions"], route["actions"])
            solution = solver.solve(item["level"], "B", max_depth=75)
            self.assertEqual(solution.depth, route["depth"])
            final = self.compare(item["level"], item["actions"])
            self.assertEqual(final["phase"], "won")
            self.assertEqual(oracle.state_hash(final), route["finalHash"])
            self.assertEqual(self.call("stepInput", "undo")["phase"], "playing")
            self.assertEqual(self.call("stepInput", item["actions"][-1]), final)

    def test_challenges_are_distinct_and_necessary(self):
        identities = set()
        for name in ("season_1", "season_2"):
            level = LEVELS[name]
            identities.add(solver.level_identity(level))
            proof = solver.challenge(level, "B", verified=True, active_facing=True, gameplay_facing=True)
            self.assertEqual(proof["gate"], "ready")
            self.assertEqual(len(proof["required_mechanics"]), 3)
            self.assertEqual(proof["search"]["depth"], 22)
            self.assertIsNone(proof["permissive"]["actions"])
        self.assertEqual(len(identities), 2)

    def test_import_formats_and_corruption(self):
        save = example("foundry-turn-06.json")
        for value in (save, json.dumps(save)):
            self.assertEqual(self.call("importState", value)["stepCount"], 6)
            self.assertEqual(self.call("exportState"), save)
        bad = deepcopy(save)
        bad["history"][1]["pieces"][0]["dir"] = "up"
        for invalid in ("{", None, {}, {"version": 1}, dict(save, version=2), bad,
                        dict(save, inputs=["wait"]), dict(save, history=[None]),
                        dict(save, current=dict(save["current"], next=-1))):
            self.assertAtomic("importState", invalid)
        self.assertAtomic("runReplay", ["right", "down", "illegal"])
        self.assertAtomic("stepInput", "teleport")

    def test_batch_rolls_back_a_failed_suffix(self):
        self.call("runReplay", ["right", "right"])
        self.assertAtomic("batch", [
            {"op": "stepInput", "value": "undo"},
            {"op": "loadLevel", "value": LEVELS["lab-1"]},
            {"op": "runReplay", "value": ["right", "bad-action"]},
        ])

    def test_v1_without_journal(self):
        old = example("foundry-turn-06.json")
        path = old.pop("inputs")
        self.call("importState", old)
        frame = self.call("stepInput", "undo")
        self.assertEqual(oracle.state_hash(frame), oracle.state_hash(oracle.replay(old["level"], path[:-1], "B")[-1]))
        self.assertEqual(self.call("stepInput", "restart")["stepCount"], 0)

    def test_invalid_levels_never_replace_a_game(self):
        self.call("runReplay", ["down", "up"])
        room = LEVELS["season_1"]
        p = room["entities"][0]
        for broken in (dict(room, entities=[]), dict(room, entities=[p, p]), dict(room, grid=room["grid"][:-1]),
                       dict(room, entities=[dict(p, row=9)]), dict(room, entities=[dict(p, isText=0)]),
                       dict(room, entities=[dict(p, col="1")]), dict(room, entities=[dict(p, kind="snow")]),
                       dict(room, meta={"title": "x" * 300_000}), dict(room, ruleset="unknown")):
            self.assertAtomic("loadLevel", broken)
        for name in "row col isText".split():
            self.assertAtomic("loadLevel", dict(room, entities=[{k: v for k, v in p.items() if k != name}]))

    def test_spawn_allocator_and_stall_recovery(self):
        room = stage(["momo is you", "momo make key and stone"], [("spawn-0", "momo", 5, 4)])
        final = self.compare(room, ["wait", "right", "undo", "right"])
        spawned = {p["id"] for p in final["entities"] if p["id"].startswith("spawn-")}
        self.assertEqual(spawned, {f"spawn-{i}" for i in range(5)})
        save = self.call("exportState")
        again = self.call("stepInput", "left")
        self.call("importState", save)
        self.assertEqual(again, self.call("stepInput", "left"))
        trap = stage(["momo is you", "ember is defeat"], [("a", "momo", 5, 4), ("b", "ember", 5, 5)])
        self.assertEqual(self.compare(trap, ["right", "wait"])["phase"], "stalled")
        self.assertEqual(self.call("stepInput", "undo")["phase"], "playing")

    def wait_for(self, predicate):
        until = monotonic() + 2
        while monotonic() < until:
            item = self.call("getState")
            if predicate(item):
                return item
            sleep(0.02)
        self.fail("Native event was not observed")

    def click(self, name):
        for _ in range(15):
            for part in self.call("layout")["elements"]:
                if part["id"] == name:
                    x, y, w, h = part["box"]
                    self.session.point(x + w//2, y + h//2, click=True)
                    return
            sleep(0.025)
        self.fail("Missing control " + name)

    def test_recording_viewer_and_takeover(self):
        album = example("playthrough.json")
        self.click("import")
        self.click("field:save-json")
        self.session.paste(json.dumps(album))
        self.click("history:watch")
        self.click("film:pause")
        self.click("film:next")
        self.wait_for(lambda r: r["levelId"] == "lesson-2" and r["stepCount"] == 0)
        self.click("film:forward")
        self.wait_for(lambda r: r["stepCount"] == 1)
        self.click("film:back")
        self.wait_for(lambda r: r["stepCount"] == 0)
        self.click("film:exit")
        self.session.press("right")
        self.wait_for(lambda r: r["stepCount"] == 1)
        self.click("import")
        self.click("field:save-json")
        self.session.paste(json.dumps(album))
        self.click("history:replay")
        final = self.wait_for(lambda r: r["levelId"] == "season_2" and r["phase"] == "won")
        self.assertEqual(oracle.state_hash(final), example("routes.json")[-1]["finalHash"])

    def test_editor_heading_and_quick_slot(self):
        self.click("editor")
        self.click("editor:turn")
        self.click("cell:4:2")
        facing = lambda row: next(p["dir"] for p in row["entities"] if p["kind"] == "momo" and not p["isText"])
        self.wait_for(lambda r: facing(r) == "down")
        self.click("edit:undo")
        self.wait_for(lambda r: facing(r) == "right")
        self.click("editor")
        self.wait_for(lambda r: r["phase"] == "playing")
        self.session.press("right")
        stored = self.wait_for(lambda r: r["stepCount"] == 1)
        self.session.press("F5", delay=0.1)
        self.session.press("down")
        self.wait_for(lambda r: r["stepCount"] == 2)
        self.session.press("F9")
        self.assertEqual(stored, self.wait_for(lambda r: r["stepCount"] == 1))

    def test_packed_word_options(self):
        # Over 260,000 naive paths through stacked AND lists reduce to only
        # 64 distinct subject/target pairs, all with the same source span.
        group = "momo/stone/pool/banner/gate/key/ember/wall"
        phrase = f"{group} and {group} and {group} is {group} and {group} and {group}"
        state = self.call("loadLevel", stage([phrase], []))
        self.assertEqual(len(state["activeRules"]), 64)
        self.assertTrue(all(len(rule["cells"]) == 11 for rule in state["activeRules"]))

    def test_seeded_mixed_boards(self):
        rng = random.Random(1204)
        for _ in range(24):
            rows = ["momo is you", "stone is push", "key is move and open",
                    "gate is stop and shut", "pool is tele", "momo on stone is float"]
            actors = [("p", "momo", 7, 4)] + [
                (f"a{i}", kind, rng.randrange(6, 9), rng.randrange(11))
                for i, kind in enumerate("key gate pool pool pool stone stone stone".split())
            ]
            moves = rng.choices(["left", "right", "wait", "up", "down", "undo", "restart"], k=24)
            for edition in ("classic", "season"):
                self.compare(stage(rows, actors, edition), moves)

    def test_shared_condition_and_veto(self):
        for edition in ("classic", "season"):
            room = stage(["momo is you", "stone/key and wall on pool/banner is push/stop and not stop",
                          "momo is swap", "stone is stone", "stone on pool is not wall", "stone is key"],
                         [("p", "momo", 6, 5), ("s", "stone", 6, 6), ("w", "pool", 6, 6)], edition)
            self.compare(room, ["right", "undo", "wait", "restart", "wait"])
            conditional = stage(["momo is you", "key/stone on wall/pool and not gate is push and not stop"],
                                [("p", "momo", 5, 5), ("k", "key", 5, 6), ("w", "wall", 5, 6)], edition)
            self.compare(conditional, ["right", "right", "undo", "wait"])

    def test_192_entity_limit(self):
        room = stage(["momo is you", "momo make stone"], [("p", "momo", 5, 5)])
        for i in range(192 - len(room["entities"])):
            room["entities"].append(dict(id=f"b{i}", kind="banner", isText=False, row=6+i//88, col=i%11))
        self.assertEqual(len(self.compare(room, ["wait"])["entities"]), 192)
        self.assertAtomic("loadLevel", dict(room, entities=room["entities"] + [dict(room["entities"][-1], id="last")]))


if __name__ == "__main__":
    unittest.main()

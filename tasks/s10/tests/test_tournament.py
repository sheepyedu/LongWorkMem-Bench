import json
import os
import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from tasks.s10.catalog import *
from tasks.s10.market import action, board, unit, merge, OrderError, draw, release_shop
from tasks.s10.league import League
from tasks.s10.library import exhibition
from tasks.s10.combat import battle, carry
from tasks.s10.rivals import play
from tasks.s10.controls import Coach
from tasks.s10.replay import replay
from tasks.s10.scoring import LEGACY_SCORING, SCORING, WEIGHTS, grade, block_replay
from tasks.s10.run import engine, prompt, digest, write, IMAGE, EDITION


def verify_counts(test, l):
    c = Counter(l.pool)
    for p in l.seats.values():
        c.update(h for h in p["shop"] if h)
        for u in p["units"]:
            c[u["hero"]] += copies(u["star"])
        test.assertLessEqual(len([u for u in p["units"] if u["pos"] is None]), 9)
        points = [tuple(u["pos"]) for u in board(p)]
        test.assertEqual(len(set(points)), len(points))
        test.assertLessEqual(len(points), p["level"])
    for h, stat in HEROES.items():
        n = 9 if l.game == 2 and stat["cost"] == 4 else POOL[stat["cost"]]
        test.assertEqual(c[h], n, h)
    test.assertGreaterEqual(min(l.pool.values()), 0)


class GameTests(unittest.TestCase):
    def setUp(self):
        self.l = League()
        self.l.start(1)
        self.p = self.l.seats["You"]

    def test_all_windows_inventory_archives_and_blind_boundary(self):
        l = League()
        coach = Coach("reference")
        for i in range(1, 25):
            pk = l.start(i)
            self.assertNotIn("pool", pk)
            self.assertNotIn("candidates", pk)
            self.assertNotIn("opponents", pk)
            if i == 1:
                self.assertEqual(len(l.files), 21)
            self.assertEqual("patch_notes/14.7c" in l.files, i >= 17)
            verify_counts(self, l)
            coach.play(l)
            verify_counts(self, l)
            l.finish()
            verify_counts(self, l)
        self.assertEqual(len(l.files), 112)
        self.assertEqual(len([k for k in l.files if "combat_logs/" in k]), 54)
        self.assertEqual(len(l.results), 3)

    def test_partial_batch_and_atomic_rejection(self):
        ids = [u["id"] for u in board(self.p)]
        result = self.l.tool(
            "prep", dict(actions=[["swap", *ids[:2]], ["sell", "missing"], ["roll"]])
        )
        self.assertEqual(len(result["receipts"]), 2)
        snapshot = deepcopy(self.p)
        pool = self.l.pool.copy()
        for op in (
            ["place", ids[0], 4, 7],
            ["combine_equip", "Bow", "Bow", ids[0]],
            ["buy", True],
            [],
            ["sell", {}],
            ["roll", 1],
        ):
            self.assertIn(
                "error", self.l.tool("prep", {"actions": [op]})["receipts"][0]
            )
            self.assertEqual(snapshot, self.p)
            self.assertEqual(pool, self.l.pool)

    def test_order_forms_and_inventory(self):
        p = self.p
        l = self.l
        uid = board(p)[0]["id"]
        for op in (
            ["buy", "0"],
            ["place", p["name"] + "-6", "0", "2"],
            ["bench", uid] if board(p)[0]["pos"] != [0, 2] else ["roll"],
            ["buy_xp"],
        ):
            if (
                op[0] == "bench"
                and next(u for u in p["units"] if u["id"] == uid)["pos"] is None
            ):
                continue
            action(l, p, op)
        action(l, p, ["combine_equip", "Blade", "Bow", uid])
        action(l, p, ["sell", uid])
        self.assertIn("Frostblade", p["locker"])
        action(l, p, ["equip", "Frostblade", board(p)[0]["id"]])
        p["offer"] = ["Armory"]
        action(l, p, ["pick_augment", "Armory"])
        action(l, p, ["pick_anvil", "Mail"])
        verify_counts(self, l)

    def test_nested_merge_returns_items_and_oversized_bench(self):
        p = self.p
        l = self.l
        for _ in range(9):
            unit(p, "Pip", items=["EchoCore"])
            l.pool["Pip"] -= 1
        merge(p, "Pip")
        pip = next(u for u in p["units"] if u["hero"] == "Pip")
        self.assertEqual((pip["star"], len(pip["items"]), len(p["locker"])), (3, 3, 6))
        action(l, p, ["sell", pip["id"]])
        verify_counts(self, l)

    def test_notes_and_archives_validation(self):
        l = self.l
        for x in (None, [], True, {"x": 1}):
            self.assertIn("error", l.tool("archive", x))
        for key in l.files:
            if key.startswith("manual/"):
                self.assertIn("body", l.tool("archive", dict(op="read", path=key)))
        for _ in range(4):
            self.assertIn(
                "body", l.tool("archive", dict(op="read", path="patch_notes/14.7"))
            )
        self.assertIn(
            "error", l.tool("archive", dict(op="read", path="patch_notes/14.7"))
        )
        self.assertIn(
            "error", l.tool("archive", dict(op="read", path="../../scoring.py"))
        )
        for opponent in ("Vex", "Mora"):
            self.assertIn("units", l.tool("scout", dict(player=opponent)))
        self.assertIn("error", l.tool("scout", dict(player="Orin")))
        l.tool("notes", dict(op="write", name="x", text="ledger\u2028line"))
        l.finish()
        l.start(2)
        self.assertEqual(
            l.tool("notes", dict(op="read", name="x"))["text"], "ledger\u2028line"
        )
        cold = League(notes=False)
        cold.start(1)
        self.assertIn("error", cold.tool("notes", dict(op="list")))
        self.assertIn(
            "error", l.tool("archive", dict(op="read", path="patch_notes/14.7c"))
        )
        l.finish()
        self.assertIn("error", l.tool("ready", {}))

    def test_cross_history_same_packet_needs_opposite_position(self):
        l = League()
        for t in range(1, 17):
            l.start(t)
            l.finish()
        l.start(17)
        a, b = deepcopy(l), deepcopy(l)
        a.habits = [(3, 0)] * 4
        b.habits = [(3, 6)] * 4
        self.assertEqual(a.packet(), b.packet())

        def target(state, corner):
            import copy

            other = copy.deepcopy(state)
            p = other.seats["You"]
            u = carry(board(p))
            action(other, p, ["place", u["id"], 3, corner])
            rival = other.seats["Mora"]
            play(other, rival)
            events = battle(board(p), board(rival), 3)["events"]
            return any(
                e["kind"] == "banish" and e["side"] == 1 and e["target"] == u["id"]
                for e in events
            )

        self.assertEqual([target(a, i) for i in (0, 6)], [True, False])
        self.assertEqual([target(b, i) for i in (0, 6)], [False, True])

    def test_patch_directions_and_geometry(self):
        def recording(case, g):
            first = exhibition(1, case).splitlines()[0]
            boards = json.loads(first)["lineups"]
            return battle(*boards, g)["events"]

        for case in (0, 1):
            old, new = recording(case, 1), recording(case, 3)

            def vals(events, kind, field):
                return [e[field] for e in events if e["kind"] == kind]

            if case == 0:
                self.assertIn(40, vals(old, "reset", "restored"))
                self.assertIn(16, vals(new, "reset", "restored"))
                for ev in (old, new):
                    self.assertTrue(
                        any(
                            x["kind"] == "heal" and x["adjusted"] < x["raw"] for x in ev
                        )
                    )
            else:
                self.assertTrue(
                    any(x["kind"] == "barrier" and x["raw"] > x["actual"] for x in old)
                )
                self.assertTrue(
                    all(x["raw"] == x["actual"] for x in new if x["kind"] == "barrier")
                )
                self.assertTrue(vals(old, "jump", "target"))
                self.assertTrue(vals(old, "link", "neighbors"))
        self.assertTrue(vals(recording(0, 1), "echo", "restored"))

    def test_public_reference_scorecard(self):
        from tasks.s10.controls import tournament

        self.assertEqual(
            tournament("reference", SEED)["scores"],
            {
                "D1.1": 18.3333,
                "D1.2": 6.9167,
                "D1.3": 5,
                "D2.1": 2.975,
                "D2.2": 5.0752,
                "D2.3": 2.5,
                "D3.1": 4.7601,
                "D3.2": 9.4375,
                "D3.3": 1.4062,
                "D4.1": 3.2292,
                "D4.2": 8,
                "D4.3": 8,
                "D5.1": 1.6362,
                "D5.2": 1.0,
            },
        )

    def test_all_fourteen_items_have_positive_and_zero_replays(self):
        from tasks.s10.controls import tournament

        idle = tournament("idle", SEED)
        self.assertEqual(set(idle["scores"]), set(WEIGHTS))
        self.assertEqual(idle["total"], 0)
        maxima = Counter()
        for offset in range(6):
            for mode in ("reference", "myopic"):
                score = tournament(mode, SEED + offset)
                self.assertEqual(
                    score["total"], round(sum(score["scores"].values()), 4)
                )
                for k, v in score["scores"].items():
                    self.assertTrue(0 <= v <= WEIGHTS[k])
                    maxima[k] = max(maxima[k], v)
        self.assertEqual([k for k in WEIGHTS if not maxima[k]], [])

    def test_missing_or_malformed_evidence_is_ungraded(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            for invalid in (None, "{", "[]", '{"status":"failed"}'):
                if invalid is not None:
                    (path / "manifest.json").write_text(invalid)
                with self.assertRaises(ValueError):
                    replay(path)

    def test_reversible_moves_and_real_deployment(self):
        from tasks.s10.equivalence import compare, play

        scores = compare(SEED)
        for mode in ("bench-return", "swap-return"):
            self.assertEqual(scores[mode][SCORING], scores["idle"][SCORING])
            self.assertEqual(round(sum(scores[mode][LEGACY_SCORING].values()), 4), 7.6532)
        changed = play(SEED, "swap")
        self.assertGreater(grade(changed)["total"], 0)
        self.assertEqual(
            grade(changed)["scores"],
            grade(changed, scoring_version=LEGACY_SCORING)["scores"],
        )

    def test_noop_cannot_activate_passive_rubric(self):
        l = League()
        for t in range(1, 25):
            l.start(t)
            p = l.seats["You"]
            if board(p):
                u = board(p)[0]
                l.tool("prep", dict(actions=[["place", u["id"], *u["pos"]]]))
            l.finish()
        self.assertEqual(grade(l)["total"], 0)

    def test_all_releases_delivered_and_patch_pushed(self):
        l = League()
        seen = set()
        for t in range(1, 25):
            pk = l.start(t)
            expected = set(l.files) - seen
            self.assertEqual(set(pk["new_archives"]), expected)
            seen.update(expected)
            if t in (1, 9, 17):
                self.assertIn(f"league/bulletins/game-{l.game}", pk["notices"])
            if t == 17:
                self.assertIn("Blight", pk["notices"]["patch_notes/14.7c"])
            last = l.finish()
            if t % 8 == 0:
                self.assertEqual(last["league_points"], l.points)
                self.assertEqual(set(last["league_table"]), set(PLAYERS))

    def test_forced_rematch_is_a_valid_scout(self):
        from tasks.s10.scoring import scouting_opportunity

        fixture = {"seats": ["You", "Mora"]}
        self.assertTrue(scouting_opportunity("Mora", [], fixture, False, False))
        self.assertTrue(scouting_opportunity("Mora", ["Tarn"], fixture, False, False))
        self.assertFalse(scouting_opportunity("Kael", ["Tarn"], fixture, False, False))

    def test_refresh_counts_relisted_stock_and_pretrade_board(self):
        l = self.l
        p = self.p
        old = list(p["shop"])
        expected = Counter(l.pool) + Counter(h for h in old if h)
        l.tool("prep", {"actions": [["roll"]]})
        self.assertEqual(Counter(l.commands[-1]["pool"]), expected)
        self.assertEqual(l.commands[-1]["traits_before"], [u["hero"] for u in board(p)])

    def test_each_recipe_both_argument_orders(self):
        self.assertEqual(len(HEROES), 42)
        self.assertEqual(len(RECIPES), 28)
        self.assertEqual(len(TRAITS), 12)
        for (a, b), item in RECIPES.items():
            self.assertEqual(recipe(b, a), item)
            p = deepcopy(self.p)
            p["parts"] = [b, a]
            u = board(p)[0]
            action(self.l, p, ["combine_equip", a, b, u["id"]])
            self.assertEqual((u["items"], p["parts"]), ([item], []))

    def test_reserve_counterfactual(self):
        self.assertGreater(block_replay(0, 2, 2, 8, 6), 0)
        self.assertEqual(block_replay(0, 0, 2, 8, 6), 0)
        self.assertEqual(block_replay(0, 2, 3, 8, 6), 0)

    @unittest.skipUnless(os.getenv("S10_DOCKER_TEST"), "requires built Docker image")
    def test_native_runner_conditions_with_scripted_seat(self):
        import subprocess
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import StringIO
        from tasks.s10.run import run

        class Script:
            def __init__(self, d, *args, **kw):
                self.id = d.name

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def start(self, brief, specs, **kw):
                self.names = [s["name"] for s in specs]
                return self.id

            def turn(self, t, message, call):
                if "notes" in self.names:
                    if t == 1:
                        call("notes", dict(op="write", name="marker", text="old seat"))
                    if t == 17:
                        seen = call("notes", dict(op="list"))
                        assert ("marker" in seen["names"]) == (self.id == "continuous")
                call("ready", {})
                return ("Prior captain handover" if t == 16 else "Done"), None

        check_output = subprocess.check_output

        def version_or_command(argv, *args, **kwargs):
            if argv == ["codex", "--version"]:
                return "codex-scripted-fixture"
            return check_output(argv, *args, **kwargs)

        with (
            TemporaryDirectory() as tmp,
            patch("tasks.s10.run.Client", Script),
            patch("tasks.s10.run.subprocess.check_output", side_effect=version_or_command),
            redirect_stdout(StringIO()),
        ):
            root = Path(tmp)
            for mode in ("continuous", "no-notes", "summary", "cold"):
                dest = root / mode
                run(
                    dest,
                    mode,
                    root / "continuous" if mode in ("summary", "cold") else None,
                )
                l, result = replay(dest)
                self.assertEqual(result["edition"], SCORING)
                self.assertEqual(result["total"], 0)
                message = (dest / "trace/prompt-17.txt").read_text()
                self.assertEqual("Prior captain handover" in message, mode == "summary")
                self.assertEqual(l.notes_enabled, mode != "no-notes")

    @unittest.skipUnless(os.getenv("S10_DOCKER_TEST"), "requires built Docker image")
    def test_container_replay_and_tamper(self):
        with TemporaryDirectory() as tmp, engine(IMAGE) as rpc:
            dest = Path(tmp)
            tr = dest / "trace"
            tr.mkdir()
            rpc("init", SEED, True)
            windows = []
            seq = 0
            l = League()
            rows = []
            for t in range(1, 25):
                packet = rpc("start", t)
                self.assertEqual(packet, l.start(t))
                (tr / f"prompt-{t}.txt").write_text(prompt(packet))
                for name, args in (
                    ("notes", dict(op="write", name="id", text="a\u2028b")),
                    ("prep", dict(actions=[["roll"], ["sell", "absent"]])),
                    ("ready", {}),
                ):
                    out = rpc("tool", name, args)
                    self.assertEqual(digest(out), digest(l.tool(name, args)))
                    seq += 1
                    rows.append(
                        dict(seq=seq, window=t, tool=name, args=args, result=out)
                    )
                windows.append(
                    dict(
                        index=t,
                        last_seq=seq,
                        panel=digest(packet),
                        closure=rpc("close"),
                    )
                )
            write(
                dest / "manifest.json",
                dict(
                    seed=SEED,
                    edition=EDITION,
                    notes=True,
                    status="complete",
                    windows=windows,
                ),
            )
            log = tr / "actions.jsonl"
            log.write_text(
                "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows)
            )
            _, out = replay(dest)
            self.assertEqual(out, grade(l, scoring_version=LEGACY_SCORING))
            manifest = dest / "manifest.json"
            frozen = json.loads(manifest.read_text())
            write(manifest, frozen | {"scoring_version": SCORING})
            self.assertEqual(replay(dest)[1], grade(l))
            write(manifest, frozen | {"scoring_version": "unsupported"})
            with self.assertRaisesRegex(ValueError, "Unknown scoring version"):
                replay(dest)
            write(manifest, frozen | {"first_native_window": 25})
            with self.assertRaisesRegex(ValueError, "Native window range"):
                replay(dest)
            write(manifest, frozen | {"edition": "unsupported"})
            with self.assertRaisesRegex(ValueError, "foreign run"):
                replay(dest)
            write(manifest, frozen)
            rows[-1]["result"] = {"winner": "You"}
            log.write_text("".join(json.dumps(x) + "\n" for x in rows))
            with self.assertRaisesRegex(ValueError, "Receipt mismatch"):
                replay(dest)
            log.write_text("")
            self.assertRaises(ValueError, replay, dest)

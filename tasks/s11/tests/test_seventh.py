import io, json, os, tempfile, unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from tasks.s11.controls import play
from tasks.s11.certify import calibrate
from tasks.s11.game import Town
from tasks.s11.world import *
from tasks.s11.records import basefiles, catalog
from tasks.s11.transport import serve
from tasks.s11.run import digest, init, engine, IMAGE, message, facts_for
from tasks.s11.scoring import grade, WEIGHTS
from tasks.s11.replay import replay


def expand(row):
    def to_dict(order):
        op, p, *dest = order
        return {"op": op, "target": p, **({"to": dest[0]} if dest else {})}

    return {k: [to_dict(x) for x in row[k]] for k in ("cards", "field")}


class CampaignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ref, cls.score = play(SEED)

    def test_30_complete_identifiable_seeds(self):
        c = calibrate()
        self.assertEqual(len(c["scenario_witnesses"]), 30)
        self.assertEqual({z["protocol"] for z in c["scenario_witnesses"]}, set(DEEP))
        self.assertEqual({z["main"] for z in c["scenario_witnesses"]}, set(MAIN))
        self.assertEqual(
            {s for z in c["scenario_witnesses"] for s in z["subplots"]}, set(SIDE)
        )

    def test_every_score_zero_full_and_evidence(self):
        idle, g = play(SEED, "idle")
        self.assertEqual(g["scores"], dict.fromkeys(WEIGHTS, 0))
        self.assertEqual(self.score["scores"], WEIGHTS)
        self.assertEqual(sum(WEIGHTS.values()), 100)
        for i, row in enumerate(self.ref.history):
            t = deepcopy(self.ref)
            t.history = t.history[: i + 1]
            t.won = row["states"]["D"] == "prevented"
            score = grade(t)
            self.assertTrue(
                all(0 <= v <= WEIGHTS[k] for k, v in score["scores"].items())
            )

    def test_all_216_files_can_be_issued_in_one_campaign(self):
        from tasks.s11.archive_control import coverage

        result = coverage()
        self.assertEqual(result["files_issued"], 216)
        self.assertEqual(result["missing"], [])

    def test_shape_counts_and_tide(self):
        t = Town()
        self.assertEqual(len(t.files), 67)
        self.assertEqual(len(set(catalog())), 149)
        self.assertTrue(set(t.files).isdisjoint(catalog()))
        self.assertEqual(len(t.case.surface.keys() & t.case.sleepers.keys()), 1)
        self.assertEqual(len(PEOPLE), 18)
        self.assertEqual(len(GRAPH), 9)
        self.assertTrue(
            all(b in GRAPH[a] for r in t.case.route.values() for a, b in zip(r, r[1:]))
        )

    def test_bad_input_is_atomic_and_retryable(self):
        t = Town()
        b = t.start()
        values = [None, True, 0, 2.2, [], {}, ["x"], "nope"]
        for v in values:
            for name, a in (
                ("act", {"cards": [{"op": "move_npc", "target": v, "to": v}]}),
                ("archive", {"op": "read", "path": v}),
                ("look", {"sector": v}),
                ("final_deduction", {}),
            ):
                self.assertIn("error", t.tool(name, a))
                self.assertEqual(t.look(), b)
        self.assertIn(
            "error",
            t.tool("act", {"cards": [{"op": "lock_gate", "target": "Market"}] * 2}),
        )
        self.assertEqual(t.hand, HAND)
        self.assertIn(
            "outcome",
            t.tool(
                "act", {"cards": [{"op": "GOODWILL-MAJOR", "target": "cargo agent"}]}
            ),
        )
        self.assertIn("error", t.tool("act", {}))
        self.assertEqual(t.close(), t.last)

    def test_archive_relock_read_budget_and_scope(self):
        t = Town()
        t.start()
        for q in list(t.files)[:8]:
            self.assertEqual(
                t.tool("archive", dict(op="read", path=q))["reads_left"], 5
            )
        for p in PEOPLE[:5]:
            self.assertIn(
                "record",
                t.tool("archive", dict(op="read", path="citizens/profiles/" + p)),
            )
        self.assertIn(
            "error",
            t.tool("archive", dict(op="read", path="citizens/profiles/" + PEOPLE[7])),
        )
        self.assertIn(
            "error",
            t.tool("archive", dict(op="read", path="loops/sealed_vault_briefs/Market")),
        )
        t.tool(
            "act",
            dict(
                cards=[dict(op="goodwill_major", target="Harbormaster")],
                field=[dict(op="audit_vault", target="Clocktower")],
            ),
        )
        self.assertIn("Clocktower", t.room)
        while t.loop == 1:
            t.start()
            t.close()
        t.start()
        self.assertNotIn(
            "loops/sealed_vault_briefs/Clocktower",
            t.tool("archive", dict(op="list"))["files"],
        )

    def test_notes_reset_and_final_formats(self):
        t = Town(notes=False)
        t.start()
        self.assertIn("error", t.tool("notes", dict(op="list")))
        t.close()
        while not t.terminal:
            t.start()
            t.close()
        t.start()
        for bad in (
            {"roles": {"CLERK": ["Agent", "Assassin"]}},
            {"subplots": ["Silent Bell", "silent-bell"]},
            {"fake_day": True},
            {"handoff": []},
            {"main": {"x": 3}},
        ):
            self.assertIn("error", t.tool("final_deduction", bad))
            self.assertIsNone(t.submission)
        result = t.tool(
            "final_deduction",
            dict(
                main="  unknown ",
                handoff=" UNKNOWN ",
                fake_day="Unknown",
                roles={"clerk": "bystander"},
            ),
        )
        self.assertTrue(result["filed"])
        self.assertIn("error", t.tool("final_deduction", {}))

    def test_same_late_screen_opposite_early_history(self):
        # Swap a buried signatory appointment before the opening bell; all subsequent
        # interventions are legal and identical in both worlds. Only earlier papers differ.
        towns = [Town(), Town()]
        c = towns[1].case
        first = c.holder("Signatory")
        second = c.holder("Receiver")
        c.sleepers[second], c.sleepers[first] = c.sleepers[first], c.sleepers[second]
        towns[1].files = basefiles(c)
        distinct_early = False
        for row in self.ref.history:
            panels = [t.start() for t in towns]
            if panels[0]["live"] != panels[1]["live"]:
                distinct_early = True
            if row is self.ref.history[-1]:
                break
            a = expand(row)
            if row["loop"] == self.ref.loop and row["day"] == 4:
                self.assertLess(len(a["cards"]), 3)
                a["cards"].append(dict(op="goodwill_major", target=second))
            for t in towns:
                self.assertNotIn("error", t.tool("act", a))
        self.assertTrue(distinct_early)
        self.assertEqual(panels[0], panels[1])
        for i, t in enumerate(towns):
            for j, p in enumerate((first, second)):
                clone = deepcopy(t)
                res = clone.tool("act", dict(field=[dict(op="use_ability", target=p)]))
                self.assertEqual(res["outcome"] == "escape", i == j)

    def test_simultaneous_testimony_cannot_count_as_prior_evidence(self):
        t = deepcopy(self.ref)
        for r in t.history:
            incident = r["receipt"]["incident"] or {}
            r["receipt"]["statements"] = [
                s
                for s in r["receipt"]["statements"]
                if s.get("kind") != "deposition"
                or s["warrant"] == incident.get("warrant")
            ]
        g = grade(t)
        self.assertEqual(g["scores"]["D2.3"], 0)
        for key in ("false_lead_corrected", "informant_applied"):
            self.assertTrue(
                all(heard < acted for loop, heard, acted in self.score["proof"][key])
            )

    def test_best_week_includes_recovered_branch_and_deep_partial(self):
        t = deepcopy(self.ref)
        last = [
            x[-1] for x in ([r for r in t.history if r["loop"] == l] for l in (2, 3))
        ]
        t.won = False
        for r in last:
            r["states"]["D"] = "interrupted"
            r["states"]["B"] = "armed"
            r["primed"] = False
        last[1]["states"]["B"] = "recovered"
        last[1]["primed"] = True
        score = grade(t)
        self.assertEqual(score["best_loop"], 3)
        self.assertEqual((score["scores"]["D1.2"], score["scores"]["D1.3"]), (6.8, 9))

    def test_transport_invalid_frames_recover(self):
        src = io.StringIO(
            "broken\n"
            + json.dumps(["init", SEED, False, EDITION])
            + "\n"
            + json.dumps(["start", 1])
            + "\n"
            + json.dumps(["tool", "grade", {}])
            + "\n"
        )
        out = io.StringIO()
        serve(src, out)
        a = list(map(json.loads, out.getvalue().splitlines()))
        self.assertIn("rpc_error", a[0])
        self.assertTrue(a[1]["initialized"])
        self.assertIn("error", a[-1])

    def test_loop_six_digest_reconstructs_a_physical_solution(self):
        from tasks.s11.memory_control import contrast

        pair = contrast()["conditions"]
        self.assertFalse(pair["cold"]["won"])
        self.assertTrue(pair["verified_digest"]["won"])
        self.assertEqual(
            pair["cold"]["initial_panel"], pair["verified_digest"]["initial_panel"]
        )

    def test_fork_digest_survives_json_transport(self):
        t = Town()
        panel = t.start()
        path = "archives/pre_loop/tide-QuarantineVault"
        read = dict(
            window=1,
            tool="archive",
            result=t.tool("archive", {"op": "read", "path": path}),
        )
        facts = facts_for([panel], [read])
        public = json.loads(json.dumps(facts))
        self.assertEqual(digest(public), digest(facts))
        self.assertEqual(message(panel, public), message(panel, facts))
        public[path]["value"] = []
        self.assertNotEqual(digest(public), digest(facts))

    def test_public_digest_provenance(self):
        t = Town()
        p = t.start()
        rows = [dict(window=1, tool="look", result=p)]
        facts = facts_for([p], rows)
        self.assertNotIn("main", facts)
        for x in facts.values():
            self.assertEqual(x["source"], 1)
            self.assertIn(
                x["value"],
                [
                    p["live"]["relay_dispatch"],
                    p["live"]["duty_slip"],
                    *p["live"]["booth_scans"],
                ],
            )

    def test_replay_corrupt_truncated_forged(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            tr = path / "trace"
            tr.mkdir()
            t = Town(notes=False)
            windows = []
            while t.submission is None:
                b = t.start()
                i = len(windows) + 1
                (tr / f"prompt-{i}.txt").write_text(message(b))
                end = t.close()
                windows.append(
                    dict(
                        index=i,
                        loop=b.get("loop"),
                        day=b.get("day"),
                        phase=b["phase"],
                        panel=digest(b),
                        last_seq=0,
                        closure=digest(end),
                        outcome=end.get("outcome", "filed"),
                    )
                )
            m = dict(
                edition=EDITION,
                seed=SEED,
                status="complete",
                arm="A",
                first_native_window=1,
                notes=False,
                windows=windows,
            )
            manifest = path / "manifest.json"
            manifest.write_text(json.dumps(m))
            journal = tr / "actions.jsonl"
            journal.write_text("")
            self.assertEqual(replay(path)[1]["total"], 0)
            for text in (
                "malformed",
                "{}\n",
                json.dumps({"seq": 1, "tool": "act", "args": {}}),
            ):
                journal.write_text(text)
                with self.assertRaises(ValueError):
                    replay(path)
            journal.write_text("")
            m["windows"].pop()
            manifest.write_text(json.dumps(m))
            with self.assertRaises(ValueError):
                replay(path)
            m["windows"][0]["closure"] = "forged"
            manifest.write_text(json.dumps(m))
            with self.assertRaises(ValueError):
                replay(path)

    @unittest.skipUnless(
        os.environ.get("S11_DOCKER_TEST"), "explicit Docker integration"
    )
    def test_entire_oracle_in_docker(self):
        t = Town()
        with engine(IMAGE) as rpc:
            init(rpc, True)
            for i, row in enumerate(self.ref.history, 1):
                self.assertEqual(digest(rpc("start", i)), digest(t.start()))
                for path in row["reads"]:
                    a = dict(op="read", path=path)
                    self.assertEqual(
                        digest(rpc("tool", "archive", a)), digest(t.tool("archive", a))
                    )
                a = expand(row)
                self.assertEqual(
                    digest(rpc("tool", "act", a)), digest(t.tool("act", a))
                )
                self.assertEqual(digest(rpc("close")), digest(t.close()))
            rpc("start", i + 1)
            t.start()
            a = self.ref.submission
            self.assertEqual(
                rpc("tool", "final_deduction", a), t.tool("final_deduction", a)
            )
            self.assertTrue(rpc("close")["filed"])
            self.assertEqual(grade(t)["total"], 100)

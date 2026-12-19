import json
from collections import Counter
import unittest

from abc_v9.worlds import OUT, read, tickets, solve, execute, alter, witness, prompt
from abc_v9.outcomes import answer, evaluate
from abc_v9.domains import enumerate_states
from abc_v9.truncated import extra


class HistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = read(OUT / "cases.json")

    def test_independent_blind_marks(self):
        blind = [
            "RXESXRES RXESXXES 6 8",
            "XXXSXXSE XRXSXXSE 2 7",
            "SERRRRSE SEXRRRSE 3 1",
            "SRRRRXSE SRRRRXSS 8 7",
            "SESEXSXS SESSXSXS 4 2",
            "ERRXESRX ERRRESRX 4 5",
        ]
        chars = dict(retain="R", recover="X", confirm_empty="E", supply="S")
        for i, case in enumerate(self.ds):
            jobs = case["jobs"]
            self.assertEqual(jobs, tickets(case["key"], case["rows"]))
            a, b, x, y = blind[i].split()
            for slot, expected in enumerate([a, b]):
                rows = case["rows"]
                if (i + slot) % 2:
                    rows = alter(rows, case["twin"])
                result = solve(jobs, rows)["operations"]
                self.assertEqual("".join(chars[result[j[0]]] for j in jobs), expected)
            pair = witness(case, case["twin"])
            self.assertEqual(
                [jobs[int(z) - 1][0] for z in (x, y)], [pair["flips"], pair["same"]]
            )

    def test_entire_domain(self):
        states = enumerate_states(self.ds)
        self.assertEqual(states, read(OUT / "domains.json"))
        for entry in states:
            self.assertEqual(len(entry["outcomes"]), 16)
            self.assertEqual(len(set(entry["stable"] + entry["depends"])), 8)

    def test_exclusion_and_pairing(self):
        for d in self.ds:
            self.assertGreaterEqual(d["compaction"]["pre_tokens"], 272000)
            self.assertFalse(any(j[0] in d["summary"] for j in d["jobs"]))
            self.assertEqual(
                len(prompt(d, "neutral").encode()), len(prompt(d, "restore").encode())
            )
            self.assertTrue(
                all(
                    j[1]
                    not in prompt(d, "neutral")
                    .split("</archive>")[0]
                    .split("Ledger\n")[-1]
                    for j in d["jobs"]
                )
            )

    def test_wrong_action_despite_unchanged_tray(self):
        d = self.ds[0]
        oracle = solve(d["jobs"], d["rows"])
        effects = execute(d["jobs"], oracle["operations"], {})
        self.assertEqual(sum(t["ok"] for t in effects.values()), 0)
        self.assertTrue(any(t["held"] == t["required"] for t in effects.values()))

    def test_duplicate_keys_abstain_and_technical_loss(self):
        self.assertEqual(answer('{"operations":{"a":"retain"," A ":null}}'), {})
        self.assertEqual(
            answer('```json\n{"operations":{" a ":null}}\n```'),
            {"operations": {"A": None}},
        )
        self.assertEqual(
            evaluate(self.ds[0], "original", dict(valid=False)), dict(valid=False)
        )
        self.assertEqual(
            evaluate(self.ds[0], "summary", dict(valid=True, reply="<DSML>"))[
                "missing"
            ],
            8,
        )

    def test_oracle_and_wrong_world(self):
        for d in self.ds:
            sr = dict(valid=True, reply=json.dumps(solve(d["jobs"], d["rows"])))
            self.assertEqual(evaluate(d, "original", sr)["joint"], 4)
            result = evaluate(d, "twin", sr)
            self.assertEqual(
                (result["flips"], result["same"], result["balances"]), (3, 4, 3)
            )

    def test_partial_output(self):
        b = dict(
            type="tool_result",
            content=json.dumps(dict(exit_code=None, output="received", truncated=True)),
        )
        data = dict(
            messages=[
                dict(
                    content=[
                        dict(b, type="text"),
                        b,
                        dict(b, content='{"exit_code":0,"output":"other"}'),
                    ]
                )
            ]
        )
        found = list(extra(data))
        self.assertEqual(
            [(f["text"], f["position"]) for f in found], [("received", [0, 1])]
        )
        self.assertEqual(
            sum(
                q["after"] > q["before"]
                for p in read(OUT / "capped.json")
                for q in p["changes"]
            ),
            5,
        )

    def test_census(self):
        rows = read(OUT / "diagnosis.json")
        self.assertEqual(
            Counter(d["group"] for d in rows),
            dict(unknown=42, alternate=41, inactive=12, necessary=3),
        )
        self.assertEqual(len({(d["run"], d["id"]) for d in rows}), 98)
        self.assertEqual(len({d["sha"] for d in rows}), 26)
        self.assertEqual(
            {d["id"] for d in rows if d["group"] == "necessary"},
            {d["id"] for d in read(OUT / "witness.json")},
        )

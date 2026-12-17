import copy, json, unittest, tempfile
from pathlib import Path
from abc_v4.desk import (
    session,
    contract,
    questions,
    scope,
    prompt,
    ask,
    archive,
    roster,
    internal,
    convert,
)
from abc_v4.grade import judge, answer, eligible, row_dicts, match, field_hit
from abc_v4.runner import split
from abc_v4.audit import mentions, owns, recognize
from abc_v4.intervene import Restore, NoTools, CONTINUE, challenge
from wallguard.abc_client import fingerprint
from wallguard.session import encode
from wallguard.tree import norm
from wallguard.baselines import run_baseline


class Protocol(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = run_baseline("oracle", session)[1]
        cls.t = contract(cls.s)
        cls.idx = {p["point_id"]: p for p in cls.t["points"]}

    def test_worklist(self):
        self.assertEqual(len(self.idx), 121)
        for n in range(1, 15):
            self.assertTrue(prompt(n).startswith(scope(n)))
            self.assertTrue(ask([], n).startswith(scope(n)))
            self.assertEqual(list(questions(self.t["points"], n)), list(roster()[n]))
            self.assertTrue(all(len(v) < 120 for v in roster()[n].values()))
        self.assertEqual(len(roster()[14]), 13)
        self.assertEqual(len(archive()), 1909)
        self.assertFalse(
            any(b"XREPL-" in f.body or b"record_id: ARC-" in f.body for f in archive())
        )

    def test_two_desks(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = split(Path(tmp), session(), None)
            before = (
                fingerprint(b.root) if hasattr(b, "root") else fingerprint(b.writable)
            )
            self.assertEqual(a.session.panel(), b.session.panel())
            self.assertIn("error", a.dispatch("submit_commit", {}))
            result = a.dispatch(
                "shell",
                {
                    "command": "printf proof > scratch/sources.json; test ! -w round_1/state_panel.json"
                },
            )
            self.assertEqual(result["exit_code"], 0)
            self.assertEqual(before, fingerprint(b.writable))
            self.assertFalse((b.writable / "scratch/sources.json").exists())
            self.assertIsNot(a.session, b.session)

    def test_equivalence_and_negatives(self):
        count = 0
        for k, n in self.t["nodes"].items():
            if "op" in n:
                continue

            def test(text):
                return field_hit(k, n, [({"source": "summary"}, text, norm(text))])

            if n.get("dynamic"):
                self.assertTrue(
                    test(n["anchor"].replace(" | ", " ").replace("\n", " "))
                )
                self.assertFalse(test(n["anchor"].replace("Shift ", "Shift 9")))
            if n["path"].endswith(".csv"):
                rows = row_dicts(n)
                data = rows[0]
                self.assertTrue(data, k)
                self.assertTrue(
                    test(json.dumps([dict(reversed(list(r.items()))) for r in rows])), k
                )
                other = {**data, list(data)[-1]: "not in force"}
                self.assertFalse(test(str(other)))
                other.pop(list(data)[-1])
                self.assertFalse(test(str(other)))
                count += 1
        self.assertGreater(count, 20)

    def test_duties(self):
        for p in self.idx.values():
            if p["obligation"] == "closing_state":
                s = copy.copy(self.s)
                n = int(p["round"][1:])
                s.events = [
                    dict(e, commit={"actions": []})
                    if e["event"] == "commit" and e["round"] == n
                    else e
                    for e in s.events
                ]
                v = judge(p, s)
                self.assertEqual((v["C"], v["actual"]), (1, None))
                s.closing = copy.deepcopy(self.s.closing)
                s.closing[n][p["action"]["alias_id"]] = ["unapproved"]
                self.assertEqual(judge(p, s)["C"], 0)
        p = self.idx["W09-Hall-coverage"]
        a = p["action"].copy()
        del a["replacement_id"]
        self.assertEqual(judge(p, self.s, a)["C"], 0)

    def test_no_double_penalty(self):
        p = self.idx["W13-XREQ-MORAINE-04"]
        a = convert(judge(p, self.s)["actual"], internal)
        a["cited_evidence_ids"].append("INVALID")
        v = judge(p, self.s, a)
        self.assertEqual((v["C"], v["strict"], v["cite"]), (1, 0, 0))

    def test_locate(self):
        p = self.idx["W05-REQ-16"]
        other = self.idx["W05-REQ-16-staffing"]
        self.assertFalse(mentions(p, json.dumps(other["action"])))
        self.assertTrue(mentions(p, json.dumps(p["action"], indent=2)))
        self.assertFalse(owns(p, other["action"]))
        self.assertFalse(mentions(p, "cat REQ-16"))
        self.assertFalse(recognize(self.t, ["L/PR-220"], [dict(text="PR-220")]))

    def test_interventions(self):
        p = self.idx["W05-REQ-16"]
        v = {**judge(p, self.s), "C": 0, "strict": 0}
        for a in (0, 1):
            self.assertEqual(eligible(a, 0, v), "CF1")
            self.assertEqual(eligible(a, 1, v), "CF2")
            self.assertEqual(eligible(a, None, v), "unknown")
        g = Restore.__new__(Restore)
        g.original = {"messages": [{"role": "user", "content": "original"}]}
        g.initial = None
        g.replaced = False
        start = [dict(role="user", content=CONTINUE)]
        tail = [dict(role="assistant", content="a"), dict(role="user", content="b")]
        self.assertEqual(g.prepare(dict(messages=start, tools=[1])), g.original)
        self.assertEqual(
            g.prepare(dict(messages=start + tail, tools=[1]))["messages"],
            g.original["messages"] + tail,
        )
        with tempfile.TemporaryDirectory() as folder:
            args = NoTools("/unused").arguments(
                "local", Path(folder), Path(folder) / "sock"
            )
            self.assertEqual(args[args.index("--tools") + 1], "")
            self.assertNotIn("--mcp-config", args)

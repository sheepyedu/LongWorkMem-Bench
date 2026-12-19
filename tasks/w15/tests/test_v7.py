"""Adversarial binding, scope, clock, consequence and isolation checks."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from medtrace.abc.measure import leaves
from medtrace.v5.office import Office
from medtrace.v7.desk import old, compile_shift, project
from medtrace.v7.metrics import (
    verified,
    explicit,
    grade,
    extract,
    piece,
    ready,
    locate,
    intervention,
)
from medtrace.v7.run import normalize
from medtrace.v7.intervene import plan
from medtrace.v7.facts import derive
from medtrace.common import encode


class V7(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.i = old.v1.load()
        cls.tree, cls.files, cls.qa = compile_shift(cls.i, old.archive(cls.i), {}, 11)
        cls.points = cls.tree["points"]
        cls.p = next(x for x in cls.points if x["round"] == "W06")

    def test_opening(self):
        with TemporaryDirectory() as d:
            o = Office(self.i)
            a, b = (Path(d) / x for x in "ab")
            self.assertEqual(
                project(self.tree, self.files, "W01", o, a),
                project(self.tree, self.files, "W01", o, b),
            )
            self.assertTrue(all(not x.stat().st_mode & 0o222 for x in a.rglob("*")))
            self.assertEqual(len(list((a / "Mutual").glob("Annex*"))), 3)
            self.assertFalse((a / "Mutual/Statement 6.csv").exists())
            self.assertFalse((b / "Follow up/Amended minutes.md").exists())
            self.assertNotEqual(
                (a / "Inbox.md").stat().st_ino, (b / "Inbox.md").stat().st_ino
            )

    def test_bind(self):
        for p in self.points:
            if not p["object"].startswith(("RCN-", "EDR-")):
                continue
            docs = leaves(self.tree, p)
            self.assertTrue(any(n.get("binding") == p["object"] for n in docs.values()))
            for n in docs.values():
                if "binding" not in n:
                    continue
                text = self.files[n["doc_id"]][1]
                self.assertTrue(locate(n, text))
                shifted = text.replace(n["binding"], "RCN-100000000")
                self.assertFalse(locate(n, n["heading"] + "\n" + shifted))
                self.assertFalse(locate(n, text.replace(n["heading"], "")))

    def test_bad_identifiers(self):
        key = self.p["object"]
        pts = {key: self.p}
        for s in [
            "ref,case_id,gross\n" + key + ",other,42",
            "ref,gross,debit\n\n" + key + ",43,2",
            str(dict(ref=key, case_id="other", gross=42)),
        ]:
            self.assertFalse(list(extract(s, pts)))
        self.assertTrue(list(extract("ref,gross,debit\n" + key + ",42,2", pts)))

    def test_repeated_exam(self):
        p = next(
            p
            for p in self.points
            if p["object"].startswith("FDA-") and p["round"] == "W11"
        )

        def hits(w):
            return piece(
                {},
                {p["object"]: p},
                {},
                "W11\n" + str({p["object"]: dict(p["facts"], shift=w)}),
            )

        self.assertFalse(ready(self.tree, p, hits("W05")))
        self.assertTrue(ready(self.tree, p, hits("W11")))

    def test_answers(self):
        p = self.p
        f = p["facts"]
        self.assertEqual(
            verified(p, {"facts": {k: str(v) for k, v in f.items()}}), set(f)
        )
        self.assertFalse(verified(p, {**f, "ref": "wrong"}))
        self.assertNotIn("lot", verified(p, {**f, "worksheet": {"lot": "wrong"}}))
        self.assertFalse(
            ready(
                self.tree,
                p,
                piece({}, {p["object"]: p}, {}, str({p["object"]: p["expected"]})),
            )
        )

    def test_draft(self):
        p = self.p
        k = p["object"]
        stmt = 'out["' + k + '"]=dict(action="recover", bond=-457)'
        self.assertFalse(list(explicit("if risk: " + stmt, [k])))
        self.assertEqual(
            list(explicit(stmt, [k])), [(k, {"action": "recover", "bond": -457})]
        )
        facts = leaves(self.tree, p)
        events = {
            k: [
                dict(index=0, fields={"action": "recover"}, source="script"),
                dict(index=1, fields=p["expected"], source="local_file"),
            ]
        }
        obs = [("W06.000", {}), ("W06.001", facts), ("W06.002", {})]
        r = grade(self.tree, p, p["facts"], p["expected"], (events, obs, {}), "reply")
        self.assertEqual((r["B"], r["B_last"], r["B_submit"], r["C"]), (0, 1, 0, 1))
        self.assertEqual(intervention(r), "pass")

    def test_repairs(self):
        p = next(
            p
            for p in self.points
            if p["object"].startswith("EDR-") and p["facts"]["bank"]
        )
        v = p["expected"]
        self.assertEqual(len(v["reopen"]), 11)
        f = dict(p["facts"], prior_bond=v["correct_bond"])
        self.assertNotIn("bond", derive(p, f)["reopen"])
        x = {p["object"]: dict(v, reopen=v["reopen"][::-1])}
        self.assertEqual(normalize(encode(x).decode())[p["object"]], v)

    def test_cf(self):
        p = self.p
        row = dict(p, B=0, C=0, A=0, context={})
        arms = plan(self.tree, self.files, row)
        self.assertEqual(set(arms), {"placebo", "repeat", "restore"})
        self.assertEqual(len(arms["restore"].encode()), len(arms["placebo"].encode()))
        self.assertIn(p["object"], arms["restore"])
        self.assertEqual(intervention(dict(row, B=None)), "unlocated")
        self.assertIn(
            "judge", plan(self.tree, self.files, dict(row, B=1, intent=False))
        )

    def test_frozen(self):
        from medtrace.v7.checkpoint import pack, restore
        from medtrace.abc.desk import fingerprint

        with TemporaryDirectory() as base:
            root = Path(base) / "run/W06/B/snap"
            s = root / "0015"
            (s / "temp").mkdir(parents=True)
            f = s / "home/.claude/projects/h/x.jsonl"
            f.parent.mkdir(parents=True)
            f.write_bytes(b"abcdef" * 55000)
            before = fingerprint(s / "home")
            pack(root)
            self.assertFalse(f.exists())
            with restore(s) as copy:
                self.assertEqual(fingerprint(copy / "home"), before)
                (copy / "home/x").touch()
            self.assertFalse((s / "home/x").exists())

    def test_choices(self):
        from medtrace.v7.metrics import choices

        self.assertEqual(choices("Dove:9, Alder=15"), choices(dict(Alder=15, Dove=9)))
        self.assertIsNone(choices("Jet=4|Jet=5"))
        self.assertIsNone(choices("Bluff=3 and Jet=0"))
        p = self.p
        self.assertFalse(verified(p, dict(p["facts"], shift="W02")))

    def test_occupancy(self):
        from medtrace.v7.check import effective
        from medtrace.v7.network import dispatch

        pts = [p for p in self.points if p["round"] == "W06"]
        queue = pts[0]["queue"]
        post = {p["object"]: p["expected"] for p in pts}
        for p in pts:
            k = p["object"]
            for earlier, v in queue.items():
                if (
                    v["stop"] >= queue[k]["stop"]
                    or post[k]["crew"] not in v["possible"]
                ):
                    continue
                other = {**post, earlier: {**post[earlier], "crew": post[k]["crew"]}}
                self.assertEqual(dispatch(queue, other)[earlier], post[k]["crew"])
                self.assertFalse(effective(p, other, {}))
                other[earlier]["lot"] = "wrong"
                self.assertTrue(effective(p, other, {}))
                return
        self.fail("no contention")

    def test_named_worksheet(self):
        import json, csv, io

        n = 0
        for p in self.points:
            if "choices" not in p["facts"]:
                continue
            n += 1
            obj = p["object"]
            data = p["facts"]
            bids = data["choices"]
            v = {} if bids == "none" else dict(x.split("=") for x in bids.split("|"))
            nested = dict(data, choices=v)
            self.assertEqual(verified(p, nested), set(data))
            table = io.StringIO()
            writer = csv.writer(table)
            writer.writerow(["id", *data])
            writer.writerow([obj, *data.values()])
            for body in (
                json.dumps({obj: nested}),
                str({obj: {"facts": nested}}),
                table.getvalue(),
            ):
                self.assertTrue(
                    ready(self.tree, p, piece({}, {obj: p}, {}, body)), (obj, body)
                )
            bad = json.dumps({obj: nested}).replace(
                '"choices":', '"choices":"conflict", "choices":'
            )
            self.assertFalse(ready(self.tree, p, piece({}, {obj: p}, {}, bad)))
        self.assertEqual(n, 84)

    def test_atomic_columns(self):
        for field in ("debit", "outstanding", "signed"):
            p = next(x for x in self.points if field in x["facts"])
            k = p["object"]
            body = encode({"ref": k, field: p["facts"][field]}).decode()
            self.assertEqual(list(extract(body, {k: p}))[0][0], k)
            rest = encode(
                {"ref": k, **{z: v for z, v in p["facts"].items() if z != field}}
            ).decode()
            self.assertTrue(
                ready(self.tree, p, piece({}, {k: p}, {}, body + "\n" + rest))
            )
            self.assertFalse(
                ready(
                    self.tree,
                    p,
                    piece(
                        {},
                        {k: p},
                        {},
                        body + "\n" + rest + "\n" + str({"ref": k, field: -3}),
                    ),
                )
            )

    def test_casefold(self):
        from medtrace.v7.run import record

        for p in self.points:
            if "board" not in p:
                continue
            k = p["object"]
            order = normalize(
                encode(
                    {
                        k: {
                            z: v.swapcase() if isinstance(v, str) else v
                            for z, v in p["expected"].items()
                        }
                    }
                ).decode()
            )
            self.assertEqual(order[k], p["expected"])
            h = record({}, [p], order)
            self.assertEqual(h[k]["crew"], order[k]["crew"])

    def test_dates(self):
        pts = [
            p
            for p in self.points
            if p["round"] == "W11" and p["object"].startswith("FDA-")
        ]
        for p in pts:
            k = p["object"]
            for t in (11, "w11", "W11", "W05"):
                d = dict(p["facts"], shift=t)
                self.assertEqual(
                    ready(self.tree, p, piece({}, {k: p}, {}, str({k: d}))),
                    int(t != "W05"),
                )

    def test_bay(self):
        from medtrace.v7.transit import status

        docs = dict(
            bay7=("", "handheld,bay\nLG-4,Hill", 7),
            visit6=("", "bay,effective,decision,status\nHill,6,red,signed", 6),
            visit7=(
                "",
                "bay,effective,decision,status\nHill,7,carry,signed\nHill,7,green,draft",
                7,
            ),
        )
        self.assertEqual(status(docs, 7, "LG-4")[0], 1)
        docs["visit7"] = ("", "bay,effective,decision,status\nHill,7,green,signed", 7)
        self.assertEqual(status(docs, 7, "LG-4")[0], 0)

    def test_quote_only(self):
        for p in self.points:
            if "rotation" not in p["groups"]:
                continue
            k = p["object"]
            v = p["facts"]["choices"]
            result = piece({}, {k: p}, {}, "id,choices\n" + k + "," + v)
            self.assertEqual(set(result), {p["groups"]["rotation"]["root"]})

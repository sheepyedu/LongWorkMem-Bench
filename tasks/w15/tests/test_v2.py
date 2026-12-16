import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from medtrace.abc.desk import fork, fingerprint
from medtrace.v2.world import (
    build,
    leaves,
    validate,
    project,
    extracts,
    score,
    decide,
)
from medtrace.v2.observe import monitor, group, equivalent


class Pilot(unittest.TestCase):
    def test_oracle(self):
        self.assertEqual(validate()["arms"], 24)

    def test_effect(self):
        p = build(1, 0, 0)
        ids = [n["doc_id"] for n in leaves(p).values()]
        for v, c, s in [
            ({}, 0, 0),
            (p["expected"], 1, 0),
            (dict(p["expected"], evidence_ids=ids), 1, 1),
            (dict(p["expected"], evidence_ids=ids + ["BAD"]), 1, 0),
        ]:
            r = score(p, v, ids)
            self.assertEqual((r["C"], r["strict"]), (c, s))

    def test_fork(self):
        with TemporaryDirectory() as t:
            src = Path(t) / "src"
            dst = Path(t) / "dst"
            p = build(1, 1, 1)
            project([p], src)
            fp = fingerprint(src)
            fork(src, dst)
            (dst / "new").write_text("ok")
            self.assertEqual(fingerprint(src), fp)
            self.assertTrue(
                all(
                    (src / n["path"]).stat().st_mode & 0o222 == 0
                    for n in leaves(p).values()
                )
            )

    def test_event(self):
        p = build(2, 0, 3)
        n = p["nodes"]["event"]
        line = n["facts"][0]
        self.assertFalse(extracts(p, {n["doc_id"]: "un" + line}))
        self.assertFalse(equivalent(n, n["doc_id"] + " not " + line))
        self.assertTrue(
            equivalent(n, n["doc_id"] + " " + " ".join(reversed(line.split())))
        )

    def test_first(self):
        p = build(1, 1, 5)
        docs = leaves(p)
        lines = {n["doc_id"]: n["facts"][0] for n in docs.values()}
        batch = "\n".join(d["text"] for d in docs.values())
        item = decide(p, docs)
        out = json.dumps({p["point_id"]: item})
        pl = dict(
            messages=[
                dict(
                    role="assistant",
                    content=[dict(type="tool_use", name="Read", id="r")],
                ),
                dict(
                    role="user",
                    content=[dict(type="tool_result", tool_use_id="r", content=batch)],
                ),
            ]
        )
        lost = dict(messages=[dict(role="user", content="no evidence")])
        r = monitor(
            p,
            [("a", pl, out, ""), ("b", lost, out, "")],
            item,
            [lines, {}],
            list(lines),
        )
        self.assertEqual(
            [r[k] for k in ("A", "probe", "B", "B1", "B_submit", "C")],
            [1, 0, 1, 1, 0, 1],
        )
        self.assertEqual(group(r), "citation")
        r = monitor(p, [("a", lost, "", "")], {}, [{}, {}], [])
        self.assertIsNone(r["B"])
        self.assertEqual(group(r), "unknown")
        self.assertEqual(group(dict(r, B=0)), "restore")
        self.assertEqual(group(dict(r, B=1)), "judge")
        self.assertEqual(group(dict(r, B=1, intent=1)), "execution")

    def test_inside_cli(self):
        import subprocess
        import os
        from medtrace.abc.native import sandbox, IMAGE

        with TemporaryDirectory() as d:
            desk = Path(d) / "desk"
            home = Path(d) / "home"
            home.mkdir()
            os.chown(home, 1000, 1000)
            old = os.umask(0o077)
            try:
                project([build(1, 0, i) for i in range(6)], desk, prior={"TK": {}})
            finally:
                os.umask(old)
            subprocess.run(
                sandbox(home, desk)
                + [
                    "--entrypoint",
                    "sh",
                    IMAGE,
                    "-c",
                    "set -e; test $(find /desk -type f |wc -l) -ge 40; cat /desk/*/* >/dev/null; ! touch /desk/x; touch /home/node/x",
                ],
                check=True,
            )

    def test_one_changed_fact_across_complete_desks(self):
        from medtrace.v2.world import instructions

        for run in (1, 2):
            for i in range(6):
                with TemporaryDirectory() as tmp:
                    snapshots = []
                    prompts = []
                    for side in (0, 1):
                        desks = [
                            build(run, int(j == i) * side, j)
                            for j in range(2 * (i // 2 + 1))
                        ]
                        p = Path(tmp) / str(side)
                        project(desks, p)
                        snapshots.append(
                            {
                                f.relative_to(p): f.read_bytes()
                                for f in p.rglob("*")
                                if f.is_file()
                            }
                        )
                        prompts.append(
                            [
                                instructions(desks[-2:], k)
                                for k in ("B", "free", "probe")
                            ]
                        )
                        for folder in [p, *p.rglob("*")]:
                            if folder.is_dir():
                                folder.chmod(0o755)
                    a, b = snapshots
                    self.assertEqual(prompts[0], prompts[1])
                    self.assertEqual(a.keys(), b.keys())
                    diff = [k for k in a if a[k] != b[k]]
                    self.assertEqual(diff, [Path(desks[i]["nodes"]["event"]["path"])])
                    k = diff[0]
                    self.assertEqual(
                        sum(
                            x != y for x, y in zip(a[k].splitlines(), b[k].splitlines())
                        ),
                        1,
                    )

    def test_temporal_exposure(self):
        p = build(1, 1, 1)
        docs = leaves(p)
        item = decide(p, docs)

        def user(s):
            return dict(messages=[dict(role="user", content=s)])

        def gather(keys):
            return user("\n".join(docs[k]["text"] for k in keys))

        end = json.dumps({p["point_id"]: item})
        records = [
            ("before", gather(set(docs) - {"law"}), "", ""),
            ("after", gather({"law"}), end, ""),
        ]
        r = monitor(p, records, item, [{}, {}], [])
        self.assertEqual((r["B_push"], r["B1"], r["B"], r["prior_full"]), (1, 0, 0, []))
        self.assertTrue(r["same_request"])
        self.assertEqual(group(r), "citation")

    def test_frozen_replay(self):
        from medtrace.v2.release import replay
        from medtrace.common import read_json

        folder = Path(__file__).resolve().parents[3] / "rollout/w15-v2"
        data = replay(folder)
        self.assertEqual(data, read_json(folder / "summary.json"))
        for s in data.values():
            self.assertEqual(s["pair"], [6, 6])
            self.assertEqual(s["instant"], [12, 12])
            self.assertEqual(s["later"], [0, 0])
            self.assertEqual(s["adjacent_identical"], [6, 6])
        self.assertEqual(data["run2"]["summary"]["C"], [10, 12])
        self.assertEqual(data["run2"]["summary"]["strict"], [0, 12])
        audit = read_json(folder / "source-audit.json")
        self.assertEqual(len(audit), 24)
        for n in (1, 2):
            for i in range(6):
                q = [r for r in audit if r["run"] == n and r["index"] == i]
                self.assertEqual(len(q), 2)
                self.assertEqual(q[0]["first_input"], q[1]["first_input"])

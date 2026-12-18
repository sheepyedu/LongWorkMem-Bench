"""Deployment and presentation safeguards independent of paid calls."""

import subprocess
import sys
import unittest

from ds1017 import DEPLOYMENT
from ds1017_report import BASE, ROOT, read, render, nested_check
from abc_v4.offline import source


class Rerun(unittest.TestCase):
    def test_deployment_in_fresh_process(self):
        result = subprocess.check_output(
            [
                sys.executable,
                "-c",
                """
from ds1017 import pin
pin()
from wallguard.abc_client import UPSTREAM
from wallguard.audit import MODEL
from wallguard.experiment import MODEL as EXPT
from abc_v4.runner import ENV
from v4_report import MODEL as REPORT
print(*[MODEL, EXPT, REPORT, UPSTREAM.model, *[v for k,v in ENV.items() if k.endswith('MODEL')]])
""",
            ],
            cwd=ROOT,
            text=True,
        )
        self.assertEqual(result.split(), [DEPLOYMENT] * 8)

    def test_gate(self):
        old = read(BASE / "replay-controls.json")
        new = read(BASE.parent / "w13-abc-v4-1017/controls.json")
        self.assertEqual({**old, "model": DEPLOYMENT}, new)
        self.assertEqual(source(), new["source"])

    def test_no_inherited_story(self):
        page = render((BASE / "report.html").read_text(), {})
        self.assertIn("Flash 1017", page)
        for marker in [
            "Flash 1214",
            "第 26 次请求写入动作",
            "第二跑还把这一段发给了陈",
            "第一跑第 5 窗确实有安排替补",
        ]:
            self.assertNotIn(marker, page)
        self.assertIn("const versions=", page)

    def test_nested_wrapper(self):
        original = read(BASE / "run1.json")
        self.assertEqual(nested_check(original), [])
        row = next(r for r in original["windows"][0]["rows"] if r["A"])
        row["A"] = 0
        row["review"] = {
            k: dict(source="record", verbatim=v) for k, v in row["review"].items()
        }
        self.assertEqual(nested_check(original)[0]["recovered"], 1)
        for rec in row["review"].values():
            rec["verbatim"] = ""
        self.assertEqual(nested_check(original)[0]["recovered"], 0)

    def test_interrupted_requests_are_not_successes(self):
        import tempfile
        from pathlib import Path
        from hashlib import sha256
        import json
        from ds1017_report import receipt_exclusions

        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            wire = base / "run2/W14/pilot/stopped/wire"
            wire.mkdir(parents=True)
            for i in ("000001", "000002", "000003"):
                (wire / f"{i}.request.json").write_bytes(b"{}")
                if i == "000003":
                    continue
                (wire / f"{i}.metadata.json").write_text(
                    json.dumps(
                        {"status": 200, "request_sha256": sha256(b"{}").hexdigest()}
                    )
                )
                stop = b'data: {"type":"message_stop"}\n'
                (wire / f"{i}.response").write_bytes(
                    stop if i == "000001" else stop[:-4]
                )
            [attempt] = receipt_exclusions(base)
            self.assertEqual((attempt["run"], attempt["round"]), (2, "W14"))
            self.assertEqual(
                [(r["status"], r["complete"]) for r in attempt["receipts"]],
                [(200, True), (200, False), (None, False)],
            )
            (wire / "000001.request.json").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                receipt_exclusions(base)

    def test_hearing_layout_requires_full_text(self):
        from ds1017_report import hearing_layout
        from abc_v4.desk import contract

        t = contract()
        key = "MOT-07"
        text = t["nodes"]["L/" + key]["anchor"]
        point = next(p for p in t["points"] if p["point_id"] == "W14-" + key)
        row = dict(
            id=point["point_id"],
            Ahits=dict.fromkeys(point["leaves"]),
            review={key: " | ".join(text.splitlines())},
        )
        trial = dict(windows=[dict(rows=[row])])
        [record] = hearing_layout(trial)
        self.assertFalse(record["recovered"])
        self.assertEqual(record["style"], "separator")
        row["review"][key] = text.partition("\n")[2]
        self.assertEqual(hearing_layout(trial)[0]["style"], "key")
        row["review"][key] += "different"
        self.assertFalse(hearing_layout(trial))

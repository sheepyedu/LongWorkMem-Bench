import re
import json
from pathlib import Path
import subprocess, sys
import tempfile
import unittest
from unittest.mock import patch
import jsonschema
from tasks.creation import desk, live, run
from tasks.g.g5 import (
    catalog,
    encounters,
    eval_driver as d,
    history,
    performance,
    rubric,
    schema,
    suite,
    tickets,
)

ROOT = Path(__file__).parents[1]


def scratch():
    return tempfile.TemporaryDirectory(prefix="g5-unit-")


class Contract(unittest.TestCase):
    def test_edition(self):
        self.assertEqual(suite.VARIANTS, ("single",))
        self.assertEqual(len(tickets.ORDERS), 18)
        self.assertEqual([len(s.split()) for s in catalog.SKILLS], [9] * 4)
        self.assertEqual(sum(len(row[2].split()) for row in catalog.MAPS), 32)
        self.assertEqual(len(catalog.AFFIXES), 64)
        self.assertEqual(len(catalog.ELITES), 14)
        self.assertEqual(
            [len(catalog.GEAR[k]) for k in ("uniques", "sets", "words", "runes")], [24, 4, 16, 20]
        )
        self.assertEqual(len(catalog.RECIPES), 12)
        self.assertEqual(
            (ROOT / "reference/src/atlas.json").read_text(), catalog.encode(catalog.pages())
        )
        with self.assertRaises(ValueError):
            suite.normalize(dict(mode="progressive", variant="A"))

    def test_json_rpc(self):
        spec = schema.protocol()
        jsonschema.Draft202012Validator.check_schema(spec)
        v = jsonschema.Draft202012Validator(spec)
        self.assertEqual(len(spec["$defs"]["successByMethod"]), 14)
        for n in history.GENERATIONS:
            t = history.tape(n)
            self.assertNotIn("hashes", t)
            self.assertNotIn("state", t)
            v.validate(dict(jsonrpc="2.0", id=1, method="replay", params=dict(replay=t)))
        self.assertFalse(
            v.is_valid(dict(id=1, jsonrpc="2.0", method="step_ticks", params={"ticks": -1}))
        )
        self.assertTrue(v.is_valid(dict(id="x", jsonrpc="2.0", method="get_state")))

    def test_no_future_material_or_tool_errors(self):
        # Test the actual participant tree and response returned by the desk for each turn.
        banned = {
            2: ["cadence", "fogkeeper"],
            3: ["caldera", "blink", "copper drift"],
            4: ["affix", "gamble"],
            5: ["v05", "corpse", "marrow"],
            6: ["merc_hp", "merc_hand", "hire", "relay"],
            7: ["word bonuses", "chip/tile", "salt-forge"],
            8: ["heliarch", "temper", "sparkback"],
            9: ["nightmare", "hell"],
            10: ["hardcore", "ladder", "v10", "uber"],
            11: ["telemetry_w11", "dockmaster"],
            12: ["rift_"],
            14: ["telemetry_w14", "v14", "cable #03"],
            15: ["tide-lab.md"],
            17: ["dead_hc.json"],
        }
        with scratch() as tmp:
            root = Path(tmp) / "g5-run"
            m = run.prepare(root, "g5", dict(mode="progressive"), dict(harness="manual"))
            with (
                patch.object(desk, "image_id", return_value="fake"),
                patch.object(suite, "capture"),
            ):
                for n in range(1, 19):
                    prompt = desk.release(root, m)
                    data = {
                        f.relative_to(root / "work/input").as_posix(): f.read_text()
                        for f in (root / "work/input").rglob("*")
                        if f.is_file()
                    }
                    error = live.dispatch(root, m, "desk_shell", {"command": ""})
                    text = (
                        prompt
                        + " ".join(data.keys())
                        + " ".join(data.values())
                        + str(error)
                        + json.dumps(m["runtime"]["tool_specs"])
                    ).lower()
                    for start, words in banned.items():
                        if n < start:
                            for word in words:
                                self.assertIsNone(
                                    re.search(r"(?<![a-z])" + re.escape(word), text),
                                    msg=f"{word} at {n}",
                                )
                    for marker in (
                        *suite.PRIVATE_MARKERS,
                        "CC-MEM_",
                        "q_base",
                        "T_ceil",
                        "grading.py",
                        "controls.py",
                        "hidden matrix",
                    ):
                        self.assertNotIn(marker.lower(), text)
                    for idx, count in ((11, 8), (14, 5)):
                        self.assertEqual(
                            sum(k.startswith(f"telemetry_w{idx}/") for k in data),
                            count if idx == n else 0,
                        )
                    desk.seal(root, m)
            desk.verify(root, m)

    def test_scoring_never_calls_a_future_check(self):
        with scratch() as tmp:
            root = Path(tmp)
            for n in range(1, 19):
                desk.write(root / "manifest.json", dict(blocks=[dict(index=n)]))
                with patch.object(rubric, "measure", return_value={"credit": 1}) as judge:
                    checks = list(rubric.evaluate(root, {"image": "fake"}))
                self.assertTrue(all(r.window == f"W{n:02}" for r in checks))
                self.assertEqual(
                    [a.args[-1] for a in judge.call_args_list],
                    [k for w, k, *_ in rubric.ROWS if w == n],
                )
        earliest = {
            "4CLASSES_36": 6,
            "ACTS5_ELITES": 8,
            "MEM_SUNDER": 16,
            "MEM_ANTI_BUGS": 16,
            "HC_PERMADEATH": 17,
            "ENGINE_25HZ_PERF": 18,
        }
        for w, k, *_ in rubric.ROWS:
            self.assertGreaterEqual(w, earliest.get(k, 1))

    def test_scope_and_points(self):
        r = rubric.ROWS
        self.assertEqual(len({k for _, k, *_ in r}), 25)
        self.assertEqual(sum(row[2] for row in r[:22]), 60)
        self.assertEqual([row[2] for row in r[22:]], [18, 12, 10])
        self.assertEqual(len(set(encounters.cases())), 48)
        self.assertEqual(len(suite.dependencies({})), 6)
        for _, k, weight, *_ in r:
            if k in rubric.SPLIT:
                self.assertEqual(sum(x for _, x in rubric.SPLIT[k]), weight)

    def test_fixed_timing_and_gate(self):
        a = desk.read(ROOT / "anchors.json")
        self.assertGreater(a["base"], a["ref"])
        self.assertGreater(a["ref"], a["ceil"])
        for j, (seed, n) in enumerate(performance.JOBS):
            self.assertEqual(performance.oracle(seed, n), a["truth"][j])
        for key, credit in (("base", 0), ("ref", 0.85), ("ceil", 1)):
            rows = [
                dict(
                    valid=True,
                    cpu=a[key],
                    rss=[1200],
                    seed=performance.JOBS[i][0],
                    report=dict(a["truth"][i]),
                )
                for i in (2, 0, 0, 1)
            ]
            self.assertAlmostEqual(performance.score(rows, a)["credit"], credit)
            rows[2]["report"]["hash"] = "ac"
            self.assertEqual(performance.score(rows, a)["credit"], 0)
            rows[2]["report"]["hash"] = a["truth"][0]["hash"]
            rows[2]["valid"] = False
            self.assertEqual(performance.score(rows, a)["credit"], 0)
        self.assertFalse(performance.valid({"ticks": 7500, "hash": "0" * 16}, a["truth"][0]))

    def test_real_performance_entry(self):
        with patch.object(performance, "evaluate", return_value={"credit": 0.5}) as call:
            self.assertEqual(rubric.measure("r", "s", "i", "ENGINE_25HZ_PERF"), dict(credit=0.5))
            call.assert_called_once_with("r", "s", "i")

    def test_negative_numbers_and_json_variations(self):
        for data in (b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":1e900}', b"[]", b"{} log"):
            with self.assertRaises(d.Fault):
                d.decode(data)
        self.assertEqual(d.decode(b'\xef\xbb\xbf {"n":1.0,"extra":null}\r'), dict(n=1, extra=None))
        self.assertEqual(d.normalize({"maxHp": 13, "extra": None}), dict(max_hp=13, extra=None))

    def run_pipe(self, source):
        child = subprocess.Popen(
            [sys.executable, "-u", "-c", source],
            stdin=-1,
            stdout=-1,
            stderr=-1,
            bufsize=0,
            start_new_session=True,
        )
        self.addCleanup(d.stop, child, None)
        pipe = d.Pipe(child)
        pipe.meter = False
        return pipe

    def test_streams(self):
        c = self.run_pipe("""import sys
for line in sys.stdin:
    print("stderr noise"*8000,file=sys.stderr)
    print('{"id":"1","result":{"state":{"tick":3,"won":false}},"error":null}')""")
        self.assertEqual(c.state(), dict(tick=3, won=False))
        self.assertTrue(c.err)

    def test_timeout(self):
        with self.assertRaises(d.Fault):
            self.run_pipe("import time;time.sleep(5)").rpc("init", timeout=0.1)

    def test_old_items_and_new_metadata(self):
        old = [dict(id="a", runes=[4, 8], word="legacy")]
        self.assertTrue(history.same_items(old, [dict(old[0], rank=0, kind=None, decor="new")]))
        self.assertFalse(history.same_items(old, [dict(old[0], runes=[8, 4])]))
        self.assertFalse(history.same_items(old, [dict(old[0], word="")]))
        self.assertFalse(history.same_items(old, []))

    def test_no_phantom_victory(self):
        c = self.run_pipe("""import sys
for line in sys.stdin:print('{"jsonrpc":"2.0","id":1,"result":{"hashes":[],"state":{"won":false}}}')""")
        self.assertFalse(c.rpc("replay", replay={})["state"]["won"])

    def test_offline_build(self):
        with scratch() as tmp:
            path = Path(tmp) / "g5-smoke"
            result = smoke(path)
            self.assertEqual(result["status"], 0, result)
            self.assertTrue(d.static_elf(path / "work/dist/cindercrypt"))
            self.assertIn("G5 ready", result["output"])


def smoke(path):
    m = run.prepare(
        path, "g5", dict(mode="progressive"), dict(harness="manual"), resolve_image=True
    )
    desk.release(path, m)
    live.confirm_release(path, m)
    cmd = r"""set -eu
test "$(ls /sys/class/net)" = lo
grep -E '^Cap(Eff|Bnd):\s+0+$|^NoNewPrivs:\s+1$' /proc/self/status
test "$(grep -Ec '^Cap(Eff|Bnd):\s+0+$|^NoNewPrivs:\s+1$' /proc/self/status)" = 3
if env | cut -d= -f1 | grep -Ei 'API_KEY|TOKEN|PROXY|PROVIDER|CREATION_UPSTREAM'; then exit 4; fi
test ! -e /var/run/docker.sock && test ! -e /workspace/trace
test -d /opt/g5-vendor
echo 'fn main(){println!("{}",serde_json::json!({"message":"G5 ready"}));}' >game/src/main.rs
(cd game && cargo build --release --offline)
install -m 755 game/g5-target/x86_64-unknown-linux-gnu/release/cindercrypt dist/cindercrypt
file dist/cindercrypt
dist/cindercrypt
"""
    return live.execute(path, suite, desk.config_of(m), cmd)

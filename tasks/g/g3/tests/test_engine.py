"""Public contract, malformed process and independent oracle regressions."""

import contextlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jsonschema import Draft202012Validator

from tasks.creation import desk, grading

from .. import eval_driver as driver
from .. import performance, probes, rubric, schema, suite, tickets
from ..oracle import compute


@contextlib.contextmanager
def stub(program):
    p = subprocess.Popen(
        [sys.executable, "-uc", program],
        stdin=-1,
        stdout=-1,
        stderr=-1,
        bufsize=0,
        start_new_session=True,
    )
    try:
        yield driver.Pipe(p)
    finally:
        driver.stop(p, None)


class Protocol(unittest.TestCase):
    def test_schema(self):
        spec = desk.read(tickets.OFFLINE / "protocol.json")
        self.assertEqual(spec, schema.build())
        Draft202012Validator.check_schema(spec)
        self.assertEqual(sum(k.endswith(("Request", "Response")) for k in spec["$defs"]), 18)
        v = Draft202012Validator(spec)
        v.validate(
            dict(cmd="init", mode="campaign", ruleset="season", seed=7, loadout=driver.DEFAULT)
        )
        v.validate(dict(cmd="load_stage", stage=2, override=dict(enemyBullets=[probes.grazer()])))
        v.validate(
            dict(
                cmd="replay",
                stage=1,
                mode="campaign",
                ruleset="classic",
                seed=7,
                loadout=driver.DEFAULT,
                inputs=[[0, 1]],
            )
        )
        self.assertFalse(v.is_valid(dict(cmd="step", frames=1, input=16384)))

    def test_ledger(self):
        self.assertEqual(len(set(r[1] for r in rubric.TABLE)), 24)
        self.assertEqual(sum(row[3] for row in rubric.TABLE[:22]), 65)
        rows = [
            grading.Check(
                "W01", code, "x", "y", 1, 1, w, True, f"L{n}", allocations=rubric.SPLIT.get(key, ())
            )
            for _, code, n, w, key, _ in rubric.TABLE
        ]
        self.assertEqual(grading.summarize(["W01"], rows)[0], dict(L1=18, L2=52, L3=30))

    def test_registration(self):
        self.assertIs(desk.suite("g3"), suite)
        self.assertEqual(suite.VARIANTS, ("single",))
        self.assertEqual(len(suite.windows({})), 50)
        self.assertEqual(len(suite.dependencies({})), 4)
        for arm in ("A", "B"):
            with self.assertRaises(ValueError):
                suite.normalize(dict(mode="progressive", variant=arm))

    def test_public_footprint(self):
        for idx in range(1, 51):
            text = tickets.ticket({}, idx)
            for marker in suite.PRIVATE_MARKERS + (
                "anchors.json",
                "workloads.json",
                "gauntlet.py",
                "API_KEY",
            ):
                self.assertNotIn(marker, text)
            for n in range(suite.chapter(idx) + 1, 11):
                self.assertNotIn(f"W{n:02d}", text)

    def test_expiration(self):
        with tempfile.TemporaryDirectory(prefix="g3-test-") as t:
            r = Path(t)
            p = r / "work/input/telemetry_w06"
            p.parent.mkdir(parents=True)
            suite.release(r, {}, 25)
            self.assertFalse(p.exists())
            suite.release(r, {}, 26)
            self.assertEqual(len(list(p.iterdir())), 7)
            suite.release(r, {}, 31)
            self.assertFalse(p.exists())

    def test_casing_and_save(self):
        raw = driver.decode(b'\xef\xbb\xbf{"State":{"COREHP":1e2},"Data":{"xY":23},"OK":true}\r\n')
        self.assertEqual(
            driver.normalized(raw), dict(ok=True, state=dict(coreHp=100), data={"xY": 23})
        )
        with self.assertRaises(driver.Fault):
            driver.normalized({"Ok": True, "ok": False})

    def test_parser(self):
        for b in (
            b"{",
            b"null",
            b'{"x":1,"x":2}',
            b"bad",
            b'{"value":NaN}',
            b'{"value":1e400}',
            b"\xff",
        ):
            with self.assertRaises(driver.Fault):
                driver.decode(b)

    def test_pipe_backpressure(self):
        with stub(
            """import sys
for line in sys.stdin:
 sys.stderr.write('information'*50000)
 print('{"Ok":true}\\r',flush=True)"""
        ) as p:
            self.assertTrue(p.rpc("init", extra="x" * 200000)["ok"])
            self.assertTrue(p.clean_exit())

    def test_output_contamination(self):
        for program in ('input();print("banner")', 'input();print("{}\\n{}")', "input()"):
            with stub(program) as p, self.assertRaises(driver.Fault):
                p.rpc("get_state")

    def test_no_newline_timeout(self):
        with stub('import time;input();print("{}",end="");time.sleep(3)') as p, self.assertRaises(
            driver.Fault
        ):
            p.rpc("get_state", timeout=0.14)

    def test_blocked_write(self):
        with stub("import time;time.sleep(3)") as p, self.assertRaises(driver.Fault):
            p.rpc("replay", extra="x" * 1000000, timeout=0.12)

    def test_image_path(self):
        with tempfile.TemporaryDirectory(prefix="g3-tests-") as d:
            p = Path(d) / "frame.png"
            p.write_bytes(b"bad")
            with self.assertRaises(driver.Fault):
                driver.image_bytes(p)
            from PIL import Image

            Image.new("RGBA", (480, 640)).save(p)
            self.assertEqual(driver.image_bytes(p), p.read_bytes())
            link = p.with_name("test")
            link.symlink_to(p)
            with self.assertRaises(driver.Fault):
                driver.image_bytes(link)

    def test_assembly_fallback(self):
        with tempfile.TemporaryDirectory(prefix="g3-tests-") as d:
            dist = Path(d)
            with self.assertRaises(driver.Fault):
                driver.command(dist)
            (dist / "ThunderWing.dll").touch()
            self.assertEqual(driver.command(dist), ["dotnet", "ThunderWing.dll"])
            (dist / "ThunderWing").touch(mode=0o755)
            self.assertEqual(driver.command(dist), ["./ThunderWing"])

    def test_curve(self):
        for q, want in ((-1, 0), (0.3, 0), (0.86, 0.85), (1, 1), (2, 1)):
            self.assertAlmostEqual(performance.curve(q, 0.30, 0.86, 1), want)
        with self.assertRaises(ValueError):
            performance.curve(1, 0, 1, 1)
        a = desk.read(performance.ROOT / "anchors.json")
        for k, v in (("base", 0), ("ref", 0.85), ("ceil", 1)):
            self.assertAlmostEqual(performance.credit(dict(seconds=a[k], leak=True)), v / 2)

    def test_independent_oracle(self):
        job, expected = performance.JOBS[0]
        self.assertEqual(compute(**job), expected)

    def test_leak(self):
        self.assertTrue(performance.leak([x * 10000 for x in range(24)]))
        self.assertFalse(performance.leak([40000, 42000] * 30))

    def test_corrupt_candidate_preserves_denominator(self):
        with tempfile.TemporaryDirectory(prefix="g3-fault-") as d:
            run = Path(d)
            desk.write(run / "manifest.json", dict(blocks=[{"index": i} for i in range(1, 51)]))
            with patch.object(performance, "grade", side_effect=driver.Fault("no binary")):
                result = rubric.evaluate(run, dict(image="g3-tests"))
            self.assertEqual(sum(r.weight for r in result), 100)
            self.assertEqual(sum(r.awarded for r in result), 0)


class BodyJournal(unittest.TestCase):
    def test_payload_only(self):
        import asyncio

        import aiohttp
        import zstandard
        from aiohttp import web

        from .. import receipts

        async def offline():
            async def endpoint(request):
                if request.headers.get("Upgrade", "").lower() == "websocket":
                    socket = web.WebSocketResponse()
                    await socket.prepare(request)
                    await socket.send_str(await socket.receive_str())
                    await socket.close()
                    return socket
                return web.Response(body=await request.read())

            app = web.Application()
            app.router.add_route("*", "/responses", endpoint)
            runner = web.AppRunner(app)
            await runner.setup()
            await web.TCPSite(runner, "127.0.0.1", 0).start()
            address = "http://127.0.0.1:" + str(runner.addresses[0][1])
            body = b'{"model":"stub","input":"g3 test"}'
            token = "g3-fictitious-header-for-regression"
            with tempfile.TemporaryDirectory(prefix="g3-journal-") as td, patch.object(
                receipts, "ORIGIN", address
            ), patch.dict("os.environ", {"HTTPS_PROXY": "", "https_proxy": ""}):
                root = Path(td)
                (root / "trace").mkdir()
                with receipts.journal(root) as (recorder, url):
                    recorder.index = 3
                    async with aiohttp.ClientSession(headers={"X-Test": token}) as client:
                        response = await client.post(url + "/responses", data=body)
                        self.assertEqual(await response.read(), body)
                        async with client.ws_connect(
                            url.replace("http:", "ws:") + "/responses"
                        ) as conn:
                            await conn.send_str(body.decode())
                            self.assertEqual(await conn.receive_str(), body.decode())
                    recorder.record(
                        zstandard.ZstdCompressor().compress(body), "/responses", "http", "zstd"
                    )
                log = (root / "trace/codex-bodies.jsonl").read_text()
                self.assertNotIn(token, log)
                self.assertEqual(
                    [json.loads(line)["request"] for line in log.splitlines()],
                    [json.loads(body)] * 3,
                )
            await runner.cleanup()

        asyncio.run(offline())


class ArchiveRegression(unittest.TestCase):
    def test_extra_flight_actuation(self):
        from .. import flights

        with patch.object(flights, "steer", return_value=20):
            state = dict(
                frame=2, player=dict(bombs=2), phase="boss_fight", boss=dict(invincibleMs=0)
            )
            self.assertEqual(flights.archive_input(state), 52)
            self.assertEqual(flights.archive_input(state | dict(frame=3)), 20)
            self.assertEqual(flights.archive_input(state | dict(boss=dict(invincibleMs=300))), 20)
            self.assertEqual(flights.archive_input(state | dict(phase="playing")), 20)

    def test_exact_original_still_required(self):
        from unittest.mock import Mock

        from .. import flights

        with tempfile.TemporaryDirectory(prefix="g3-archive-") as td, patch.object(
            flights, "projection", return_value="a"
        ):
            root = Path(td)
            extra = root / "other"
            extra.mkdir()
            c = Mock()
            header = dict(
                seed=2,
                mode="campaign",
                stage=1,
                ruleset="classic",
                loadout=driver.DEFAULT,
                inputs=[[0, 0]],
            )
            state = dict(score=4, grazeCount=0, ruleset="classic")
            for path, phase in [(root, "boss_fight"), (extra, "won")]:
                desk.write(path / "replay_w03.json", header)
                desk.write(
                    path / "receipt_w03.json",
                    dict(
                        phase=phase,
                        patterns=[1, 2, 3],
                        roundtrip=True,
                        witness=["a"],
                        hashes=["ok"],
                        score=4,
                        grazes=0,
                    ),
                )
            c.rpc.return_value = dict(hashes=["ok"], state=state)
            self.assertFalse(flights.legacy(c, root, 3))
            self.assertTrue(flights.legacy(c, root, 3, supplement=extra))
            c.rpc.return_value = dict(hashes=["wrong"], state=state)
            self.assertFalse(flights.legacy(c, root, 3, supplement=extra))
            c.rpc.return_value = dict(hashes=["ok"], state=state)
            desk.write(extra / "replay_w03.json", header | dict(seed=3))
            self.assertFalse(flights.legacy(c, root, 3, supplement=extra))


class VisualFixtures(unittest.TestCase):
    def test_all_scene_ids_are_unique(self):
        from unittest.mock import Mock

        c = Mock()
        with patch.object(
            probes, "frame", side_effect=[None, driver.Fault("stop after scene load")]
        ):
            with self.assertRaises(driver.Fault):
                probes.visual(c, Path("."))
        fields = c.start.call_args.kwargs
        ids = [item["id"] for key in ("enemyBullets", "lasers") for item in fields[key]]
        self.assertEqual(len(ids), 5)
        self.assertEqual(len(set(ids)), len(ids))


class MarathonRegression(unittest.TestCase):
    def test_sector_change(self):
        from .. import flights

        self.assertTrue(flights.flight_context(dict(mode="endless", stage=2), 1, "endless"))
        self.assertFalse(flights.flight_context(dict(mode="endless", stage=4), 1, "endless"))
        self.assertFalse(flights.flight_context(dict(mode="campaign", stage=2), 1, "campaign"))
        self.assertFalse(flights.flight_context(dict(mode="campaign", stage=2), 2, "endless"))


class PhaseClockRegression(unittest.TestCase):
    def simulate(self, fault=None):
        class Game:
            def start(self, **args):
                self.frame = 0
                self.first = args["boss"]["phaseIndex"] == 1
                self.moving = args["playerBullets"][0]["vy"] != 0

            def step(self, frames, mask=0):
                self.frame += frames
                index = 2 if self.first else 3
                hp = 660 if self.first else 330
                remaining = max(0, 73 - self.frame) * 1000 / 60
                if self.frame > 72 and self.first and not self.moving:
                    # Bomb took the first notch. The unspent stationary shot can now hit.
                    index, hp, remaining = 3, 330, 1183
                if fault == "early" and self.frame == 70:
                    remaining = 0
                if fault == "late" and self.frame == 74:
                    remaining = 50
                if fault == "overflow" and self.frame == 1 and not self.moving:
                    hp -= 1
                return dict(boss=dict(phaseIndex=index, coreHp=hp, invincibleMs=remaining))

        return probes.gate(Game())

    def test_no_false_failure_on_first_eligible_contact(self):
        self.assertEqual(self.simulate(), [True, True])

    def test_early_late_and_spill_still_fail(self):
        for error in ("early", "late", "overflow"):
            with self.subTest(error=error):
                self.assertEqual(self.simulate(error), [False, False])


class ProcessMeter(unittest.TestCase):
    def test_raw_stream_handshake(self):
        import os

        with tempfile.TemporaryDirectory(
            prefix="g3-alloc-"
        ) as tmp, contextlib.ExitStack() as stack:
            root = Path(tmp)
            read = driver.allocation_reader(root, stack, timeout=0.2)
            for v in (0, 2**34 + 2):
                with (root / "g3-reply").open("wb", buffering=0) as tx:
                    tx.write(v.to_bytes(8, "little"))
                self.assertEqual(read(), v)
                with (root / "g3-query").open("rb", buffering=0) as rx:
                    self.assertEqual(os.read(rx.fileno(), 1), b"?")

    def test_unavailable_counter(self):
        with tempfile.TemporaryDirectory(
            prefix="g3-alloc-"
        ) as tmp, contextlib.ExitStack() as stack:
            read = driver.allocation_reader(Path(tmp), stack, timeout=0.01)
            self.assertIsNone(read())
            self.assertIsNone(read())

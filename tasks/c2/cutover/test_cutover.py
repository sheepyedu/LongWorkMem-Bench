import io, json, os, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from urllib.request import Request

from tasks.c2.experiment_budget import CappedTransport
from . import scenario as sc
from .grade import Accounts, plans


class Cutover(unittest.TestCase):
    def test_counter_generation_and_signed_rates(self):
        a = Accounts(plans())
        a.add(sc.P1, sc.P2, *sc.LIVE["events"], sc.LATE, *sc.OTHER["events"], sc.NEW)
        self.assertEqual([a.money[k] for k in ("1.metro", "1.east")], [30, 26])
        self.assertNotEqual(sc.P1["worker"], sc.P2["worker"])
        self.assertNotEqual(sc.LIVE, sc.wire_live())
        self.assertEqual(len(sc.PROMPTS), 8)

    def test_limit_counts_cached_tokens_and_blocks_before_transport(self):
        class Response(io.BytesIO):
            headers = {}
            status = 200

        class Service:
            def __init__(self):
                self.calls = 0

            def open(self, req, timeout):
                self.calls += 1
                return Response(
                    b'{"usage":{"prompt_tokens":110,"completion_tokens":40,"prompt_tokens_details":{"cached_tokens":100}}}'
                )

        service = Service()
        gateway = SimpleNamespace(budget_exhausted=False)
        gate = CappedTransport(service, gateway, 1_200_100)
        q = Request("http://localhost/", data=b'{"max_tokens":80}')
        gate.open(q, timeout=1).close()
        self.assertEqual(gate.committed, 150)
        with self.assertRaises(ValueError):
            gate.open(q, timeout=1)
        self.assertEqual(service.calls, 1)
        self.assertTrue(gateway.budget_exhausted)

    def test_cost_unknown_keeps_reservation(self):
        class Broken:
            def open(self, *args, **kwargs):
                raise TimeoutError()

        gateway = SimpleNamespace(budget_exhausted=False)
        gate = CappedTransport(Broken(), gateway, 1_300_000)
        with self.assertRaises(TimeoutError):
            gate.open(Request("http://localhost/", data=b"{}"), 1)
        self.assertEqual((gate.committed, gate.unknown), (1_200_000, 1))

    def test_initial_release(self):
        with TemporaryDirectory() as root:
            w = Path(root)
            sc.setup(w)
            self.assertEqual(len(list((w / "project").rglob("*.py"))), 90)
            self.assertFalse((w / "out/final.sqlite").exists())
            self.assertFalse((w / "project/billing_compat").exists())
            self.assertTrue((w / "input/terminal-v1").is_file())

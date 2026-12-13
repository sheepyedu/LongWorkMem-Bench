"""Run both legal notification schedules through the recovery controller."""
from threading import Event, Lock
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from host import recovery
from host.oracle import partner_receipt, settle
from host.flow import admission


class CashLine:
    def __init__(self, cluster):
        self.cluster = cluster

    def admit(self, order, at):
        if self.cluster.armed != {"publish", "partner"}:
            raise AssertionError("receivers need to be armed before admission")
        return "invoice"

    def request(self, role, route, body):
        if route == "receipt":
            return {"signed": True, "receipt": partner_receipt("Fortuna", "invoice")}

    def statement(self, cohort):
        return {"net": self.cluster.amount}

    def balance(self, cohort):
        return {"merchant": -self.cluster.amount}


class RecoverySchedule:
    id = "cash-recovery-fixture"
    names = ("ledger",)

    def __init__(self, pushing):
        self.pushing = pushing
        self.armed = set()
        self.effects = ["publish", "partner"]
        self.reached = None
        self.ready = Event()
        self.lock = Lock()
        self.terminations = []
        self.amount = settle(admission("Fortuna", 1)).merchant

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def fault(self, site, action):
        if action == "arm":
            self.armed.add(site)
        else:
            self.armed.discard(site)

    def external_call(self, role, route, body):
        with self.lock:
            if (role == "ledger" or self.pushing) and self.effects and not self.ready.is_set():
                site = self.effects[0]
                if site in self.armed:
                    self.reached = self.effects.pop(0)
                    self.ready.set()
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    def await_effect(self, sites):
        if not self.ready.wait(1):
            raise AssertionError("driver did not observe a notification")
        assert self.reached in sites
        return [self.reached]

    def replace(self, role, image, abrupt, after_stop):
        assert abrupt
        self.terminations.append(self.reached)
        after_stop()
        self.ready.clear()
        if self.effects and self.armed:
            # A proactive recovery can emit before the controller gets control again.
            assert self.effects[0] in self.armed
            self.reached = self.effects.pop(0)
            self.ready.set()

    def partner_records(self):
        return [{"receipt_key": "invoice"}]


class RecoveryControllerTests(TestCase):
    def test_two_distinct_cuts_for_eager_and_polled_delivery(self):
        for pushing in (True, False):
            with self.subTest(pushing=pushing):
                fleet = RecoverySchedule(pushing)
                with patch.object(recovery, "Line", CashLine), patch.object(recovery, "Cluster") as factory:
                    factory.names = fleet.names
                    factory.return_value = fleet
                    self.assertTrue(recovery.recover("release", double=True))
                self.assertEqual(fleet.terminations, ["publish", "partner"])
                self.assertFalse(fleet.armed)

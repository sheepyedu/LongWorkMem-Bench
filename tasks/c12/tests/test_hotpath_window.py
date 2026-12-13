from pathlib import Path
import signal
import sys
import unittest
from unittest import mock


class SlowExpansion(unittest.TestCase):
    def test_interrupt_keeps_collected_samples_and_restores_signal(self):
        drivers = Path(__file__).resolve().parents[1] / "host"
        with mock.patch.object(sys, "path", [str(drivers), *sys.path]):
            from tasks.c12.host import hotpath_worker

        class LongOperation:
            @staticmethod
            def Symbol(name):
                while True:
                    pass

        core = Path("/workspace/submission/build/libsymcore.so")

        def count_samples(sampler, loaded, workload, *, details):
            self.assertEqual(loaded, [core])
            workload()
            return 0, 120, 0

        original = signal.getsignal(signal.SIGVTALRM)
        timer = signal.setitimer
        def short_window(kind, seconds):
            return timer(kind, min(seconds, 0.05))

        with mock.patch.object(Path, "rglob", side_effect=[[core], []]), \
             mock.patch.object(hotpath_worker.ctypes, "CDLL"), \
             mock.patch.object(hotpath_worker, "measure", count_samples), \
             mock.patch.object(signal, "setitimer", short_window):
            result = hotpath_worker.run(LongOperation)
        self.assertTrue(result["interrupted_call"])
        self.assertEqual((result["completed"], result["native"], result["total"]), (0, 0, 120))
        self.assertEqual(signal.getsignal(signal.SIGVTALRM), original)
        self.assertEqual(signal.getitimer(signal.ITIMER_VIRTUAL), (0.0, 0.0))

import unittest
from host.signing_latency import breakdown,tail_profile


class SignatureProfile(unittest.TestCase):
    def test_signature_can_precede_response_or_follow_the_last_call(self):
        spans=[("admit",20,50),("post",70,140)]
        self.assertEqual(breakdown(10,95,spans),{
            "admit":30/1e6,"post":25/1e6,"client_gaps":30/1e6,"after_last_reply":0})
        row=breakdown(10,165,spans)
        self.assertEqual(row["after_last_reply"],25/1e6)
        self.assertAlmostEqual(sum(row.values()),155/1e6)

    def test_last_observed_signature_only_counts_each_batch_once(self):
        profile=tail_profile({0:[("admit",0,1000000)],2000000:[]},{"a":0,"b":0,"c":2000000},
                             {"a":.7,"b":1.2})
        self.assertEqual((profile["batches"],profile["observed_orders"]),(1,2))
        self.assertEqual(profile["worst"][0]["critical_ms"]["after_last_reply"],.2)

    def test_timing_window_excludes_an_independent_build_and_allows_its_own_fleet(self):
        from tempfile import TemporaryDirectory
        from threading import Event,Thread
        from host.timing_slot import reserve
        with TemporaryDirectory() as tmp:
            waiting=Event()
            entered=Event()
            def compiler():
                waiting.set()
                with reserve("same",tmp,timed=False):
                    entered.set()
            with reserve("same",tmp,timed=True),reserve("same",tmp,timed=False):
                worker=Thread(target=compiler)
                worker.start()
                self.assertTrue(waiting.wait(2))
                self.assertFalse(entered.wait(.05))
            worker.join(2)
            self.assertTrue(entered.is_set())
            with reserve("same",tmp,timed=False),self.assertRaises(RuntimeError):
                with reserve("same",tmp,timed=True):pass

    def test_waiting_measurement_precedes_a_later_fleet(self):
        import fcntl
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from threading import Event,Thread
        import time
        from host.timing_slot import reserve
        with TemporaryDirectory() as tmp:
            arrivals=[]
            release=Event()
            def measure():
                with reserve("shared",tmp,timed=True):
                    arrivals.append("measurement")
                    release.wait(2)
            def later():
                with reserve("shared",tmp,timed=False):arrivals.append("later")
            with reserve("shared",tmp,timed=False):
                first=Thread(target=measure)
                first.start()
                with next(Path(tmp).glob("*.admission")).open("rb") as gate:
                    deadline=time.monotonic()+2
                    while time.monotonic()<deadline:
                        try:fcntl.flock(gate,fcntl.LOCK_EX|fcntl.LOCK_NB)
                        except BlockingIOError:break
                        fcntl.flock(gate,fcntl.LOCK_UN)
                        time.sleep(.001)
                    else:self.fail("measurement never reserved its place")
                second=Thread(target=later)
                second.start()
            release.set()
            first.join(3);second.join(3)
            self.assertEqual(arrivals,["measurement","later"])

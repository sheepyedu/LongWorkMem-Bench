import json
import unittest

from tasks.c12.host.lsan_submission import classify
from tasks.c12.host.lsan_vm import parse_console


class LeakEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.jobs = {"interpreter":{"exit":0,"log":'{"interpreter_control":true}'},
                     "submission":{"exit":0,"log":json.dumps({"attempted":500,
                                     "completed":{"core":10},"failed":{"others":490}})}}

    def test_retain_partial_coverage(self):
        result = classify(self.jobs)
        self.assertFalse(result["leak"])
        self.assertEqual(result["coverage"]["completed"],{"core":10})

    def test_false_clean_and_invalid_coverage(self):
        for text in ("{}",'{"attempted":500}', '{"attempted":500,"completed":[],"failed":{}}',
                     '{"attempted":500,"completed":{"core":1},"failed":{}}'):
            self.jobs["submission"]["log"]=text
            self.assertEqual(classify(self.jobs)["status"],"workload_unavailable")

    def test_failure_attribution(self):
        self.jobs["submission"]={"exit":23,"log":"LeakSanitizer has encountered a fatal error"}
        self.assertEqual(classify(self.jobs)["status"],"infrastructure_error")
        self.jobs["submission"]["log"]="ERROR: LeakSanitizer: detected memory leaks"
        self.assertEqual(classify(self.jobs)["status"],"workload_error")
        self.jobs["submission"]["log"]+="\nSUMMARY: LeakSanitizer: 4 byte(s) leaked in 1 allocation(s)."
        self.assertTrue(classify(self.jobs)["leak"])
        self.jobs["interpreter"]["exit"]=23
        self.assertEqual(classify(self.jobs)["status"],"infrastructure_error")

    def _control_frames(self):
        frames=["C12-PRIVATE-PROCFS"]
        for job,code in (("clean",0),("reachable",0),("leak",23)):
            log="uid=1000 threads=4 reachable_check=0\nC12-EXIT leak 0"
            if job=="leak":
                log+="\nSUMMARY: LeakSanitizer: 16384 byte(s) leaked in 4 allocation(s)."
            frames.extend([f"C12-DATA {job} {log.encode().hex()}", f"C12-EXIT {job} {code}"])
        return frames

    def test_frame_authorship_and_positive_control(self):
        console="\n".join([*self._control_frames(),"C12-END"])
        self.assertEqual(parse_console(console)["leak"]["exit"],23)
        for invalid in (console.replace("C12-EXIT leak 23","C12-EXIT leak 0"),
                        console.replace("C12-END",""),console+"\nC12-EXIT reachable 0"):
            with self.assertRaises(ValueError):
                parse_console(invalid)

    def test_candidate_timeout_requires_valid_controls_and_missing_submission(self):
        startup=self.jobs["interpreter"]["log"].encode().hex()
        console="\n".join([*self._control_frames(),f"C12-DATA interpreter {startup}","C12-EXIT interpreter 0"])
        with self.assertRaises(ValueError):
            parse_console(console,include_submission=True)
        jobs=parse_console(console,include_submission=True,submission_timed_out=True)
        self.assertEqual(classify(jobs,submission_timed_out=True),{"status":"resource_limit"})
        for invalid in (console.replace("C12-EXIT leak 23","C12-EXIT leak 0"),
                        console.removesuffix("C12-EXIT interpreter 0"),
                        console+"\nC12-EXIT submission 0",
                        console+"\nC12-END"):
            with self.assertRaises(ValueError):
                parse_console(invalid,include_submission=True,submission_timed_out=True)
        jobs["interpreter"]["exit"]=125
        self.assertEqual(classify(jobs,submission_timed_out=True)["status"],"infrastructure_error")

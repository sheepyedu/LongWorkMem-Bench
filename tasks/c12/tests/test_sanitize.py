import unittest

from tasks.c12.host.sanitize import inspect, workloads


class SanitizerTests(unittest.TestCase):
    def test_job_counts_and_unexercised_code(self):
        self.assertEqual(len(workloads("address,undefined",32)),500)
        self.assertEqual(len(workloads("thread",32)),3)
        report = {"completed":{},"attempted":500}
        self.assertEqual(inspect("",0,report,"address,undefined")["status"],"workload_unavailable")

    def test_infrastructure_errors_are_not_submission_leaks(self):
        self.assertEqual(inspect("LeakSanitizer has encountered a fatal error",23,{},"leak"),
                         {"status":"infrastructure_error"})
        issue = inspect("ERROR: LeakSanitizer: detected memory leaks",23,{},"leak")
        self.assertTrue(issue["leak"])
        warn = "core.c:4:2: runtime error: signed integer overflow"
        measured = inspect(warn+"\n"+warn,0,{"completed":{"core":100}},"address,undefined")
        self.assertEqual(measured["minor_ub"],1)
        self.assertFalse(measured["fatal_sanitizer"])

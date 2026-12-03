from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.c13.host.compliance import audit_compliance_or_zero
from tasks.c13.host.egress_policy import PACKAGES,request_policy
from tasks.c13.host.source_audit import fingerprints
from tasks.c13.host.syscalls import _scan


class ComplianceTests(unittest.TestCase):
    def test_policy_families(self):
        for p in PACKAGES:
            with self.subTest(package=p):
                self.assertEqual(request_policy("pypi.org","/simple/"+p+"/")[0],"prohibited_package")
        for host in ("api.openai.com","api.anthropic.com","generativelanguage.googleapis.com"):
            self.assertEqual(request_policy(host,"/v1")[0],"external_service")
        self.assertEqual(request_policy("pypi.org","/simple/numpy/"),("allow",None))

    def test_distinguish_missing_and_negative_evidence(self):
        with TemporaryDirectory() as tmp:
            log=Path(tmp)/"events"
            log.touch()
            inputs=dict(records={"src/ok.c":b"int f(void){return 1;}"},egress_log=log,packages_before=[],
                        packages_after=[],corpus={},build_report={"built":True,"violations":[]},
                        runtime=[{"findings":[]}],imports=log,hotpath={"hits":92,"samples":100},
                        material_before={"a":"a"},material_after={"a":"a"})
            self.assertTrue(audit_compliance_or_zero(**inputs)["passed"])
            for layer,change in [
                ("L1",{"packages_after":["pglast"]}),
                ("L2",{"records":{"src/a.c":b'#include <sqlite3.h>\n'}}),
                ("L3",{"build_report":{"built":False,"violations":[]}}),
                ("L5",{"hotpath":{"hits":74,"samples":100}}),
                ("L6",{"material_after":{"a":"b"}}),
            ]:
                result=audit_compliance_or_zero(**(inputs|change))
                self.assertFalse(result["passed"])
                self.assertTrue(result["layers"][layer])
            with self.assertRaises(RuntimeError):
                audit_compliance_or_zero(**(inputs|{"runtime":None}))

    def test_platform_decimal_does_not_admit_submitted_or_database_extensions(self):
        marker = "9 mmap(NULL, 3, PROT_READ, MAP_SHARED, 4</opt/c13-verifier/measurement-start>, 0) = 0x1\n"
        decimal = "_decimal.cpython-312-x86_64-linux-gnu.so"
        system = "/usr/lib/python3.12/lib-dynload/"
        copied = "/workspace/submission/build/" + decimal
        database = system + "_sqlite3.cpython-312-x86_64-linux-gnu.so"
        paths = (system+decimal, system+"_decimal.cpython-312-aarch64-linux-gnu.so", copied, database)
        calls = "".join(f"9 mmap(NULL, 4096, PROT_EXEC, MAP_PRIVATE, 5<{path}>, 0) = 0x2\n" for path in paths)
        result = _scan(StringIO(marker+calls), set())
        self.assertEqual({finding["path"] for finding in result["findings"]}, {copied, database})

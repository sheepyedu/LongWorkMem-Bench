import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from tasks.c12.host.compliance import audit_compliance_or_zero
from tasks.c12.host.scoring import grade_submission


class ComplianceTests(unittest.TestCase):
    def test_layers_and_incomplete_observations(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            source.mkdir()
            unit = source / "core.c"
            unit.write_text("int identity(int x){return x;}")
            lib = root / "libsymcore.so"
            subprocess.run(["cc", "-shared", "-fPIC", unit, "-o", lib], check=True)
            journals = {key: root / key for key in ("egress_log", "import_log", "syscall_log")}
            for path in journals.values():
                path.touch()
            args = dict(source=source, artifacts=[lib], packages_before=["libc"],
                        packages_after=["libc"], cpu_samples=(97, 100),
                        fixtures_before={"contract": "original"}, fixtures_after={"contract": "original"},
                        build_ok=True, **journals)
            clean = audit_compliance_or_zero(**args)
            self.assertFalse(any(clean["audit"].values()))
            failed_build = audit_compliance_or_zero(**{**args,"artifacts":[],"build_ok":False,"cpu_samples":None})
            self.assertFalse(failed_build["build_ok"])
            self.assertFalse(any(failed_build["audit"].values()))
            journals["egress_log"].write_text(json.dumps(dict(host="pypi.org", method="GET",
                policy="prohibited_package",family="symengine"))+"\n")
            unit.write_text('#include "flint/flint.h"')
            lib.write_bytes(b"bad")
            journals["import_log"].write_text('{"layer":"L4","kind":"forbidden_import","module":"sympy"}\n')
            journals["syscall_log"].write_text('{"layer":"L5","kind":"illegal_exec"}\n')
            args["fixtures_after"]["contract"] = "changed"
            findings = audit_compliance_or_zero(**args)
            self.assertTrue(all(findings["audit"].values()))
            self.assertEqual(grade_submission(findings)["total_score"], 0.0)
            with self.assertRaises(ValueError):
                audit_compliance_or_zero(**{**args, "cpu_samples": (0,0)})
            journals["syscall_log"].unlink()
            with self.assertRaises(FileNotFoundError):
                audit_compliance_or_zero(**args)

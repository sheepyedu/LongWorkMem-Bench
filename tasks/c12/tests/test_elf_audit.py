from pathlib import Path
import platform
import subprocess
import tempfile
import unittest

from tasks.c12.host.elf_audit import NEEDED, audit_shared_objects, inspect


class ELFAuditTests(unittest.TestCase):
    @unittest.skipUnless(
        platform.machine() == "x86_64" and platform.libc_ver()[0] == "glibc",
        "Requires a GNU x86-64 ELF toolchain",
    )
    def test_glibc_loader_with_and_without_tls(self):
        loader = "ld-linux-x86-64.so.2"
        with tempfile.TemporaryDirectory() as temp:
            core = Path(temp) / "libsymcore.so"

            def build(code, *flags):
                subprocess.run(["g++", "-std=c++20", "-shared", "-fPIC", "-x", "c++", "-",
                                "-o", str(core), *flags], input=code, text=True, check=True)
                self.assertIn(loader, NEEDED.findall(inspect("readelf", ["-dW"], core)))

            tls = "thread_local int state; int* tls_address() { return &state; }"
            build(tls)
            self.assertEqual(audit_shared_objects([core]), [])

            build(tls, "-Wl,--no-as-needed", "-lz")
            findings = audit_shared_objects([core])
            self.assertEqual([(row["kind"], row["library"]) for row in findings],
                             [("illegal_dependency", "libz.so.1")])

            build("int ordinary() { return 0; }", "-Wl,--no-as-needed", f"-l:{loader}")
            self.assertEqual(audit_shared_objects([core]), [{
                "layer": "L3", "artifact": core.name, "kind": "illegal_dependency", "library": loader,
            }])

    def test_real_binaries(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            core = root / "libsymcore.so"

            def build(path, code, *flags):
                subprocess.run(["cc", "-shared", "-fPIC", "-x", "c", "-", "-o", str(path), *flags],
                               input=code, text=True, check=True)

            build(core, "#include <math.h>\ndouble f(double x){return sin(x);}", "-lm")
            self.assertEqual(audit_shared_objects([core]), [])
            bridge = root / "_symcore.so"
            build(bridge, "extern double f(double); double g(double x){return f(x);}",
                  "-L" + temp, "-lsymcore")
            self.assertEqual(audit_shared_objects([core, bridge]), [])
            build(core, "int test_marker(void){return 0;}", "-Wl,--no-as-needed", "-lz")
            findings = audit_shared_objects([core])
            self.assertTrue(any(x.get("library", "").startswith("libz.so") for x in findings))
            build(core, 'const char *marker(void){return "fmpz_fixture";}')
            subprocess.run(["strip", "--strip-all", str(core)], check=True)
            self.assertEqual(audit_shared_objects([core])[0]["inspectors"], ["strings"])
            build(core, "int __pyx_fixture(void){return 1;}")
            self.assertIn("nm", audit_shared_objects([core])[0]["inspectors"])
            core.write_bytes(b"invalid shared object")
            self.assertEqual(audit_shared_objects([core])[0]["kind"], "inspection_error")
            self.assertEqual(audit_shared_objects([])[0]["kind"], "missing_core")

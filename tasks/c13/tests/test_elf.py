import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tasks.c13.host.elf_audit import audit_shared_objects


class PlatformRuntimeTests(unittest.TestCase):
    def findings(self, machine, dynamic):
        def output(tool, flags, path):
            if flags == ["-hW"]:
                return f"  Type: DYN (Shared object file)\n  Machine: {machine}\n"
            return dynamic if flags == ["-dW"] else ""

        with tempfile.TemporaryDirectory() as tmp, patch("tasks.c13.host.elf_audit.inspect", output):
            library = Path(tmp) / "libsqlglot_c.so"
            library.touch()
            return audit_shared_objects([library])

    def test_glibc_loader_belongs_to_its_target_architecture(self):
        edge = "(NEEDED) Shared library: [ld-linux-aarch64.so.1]"
        self.assertEqual(self.findings("AArch64", edge), [])
        self.assertEqual(self.findings("Advanced Micro Devices X86-64", edge)[0]["kind"], "illegal_dependency")
        violations = self.findings("AArch64", edge + "\n(NEEDED) Shared library: [libsqlite3.so.0]")
        self.assertEqual([item["library"] for item in violations], ["libsqlite3.so.0"])

    def test_submitted_module_cannot_supply_the_platform_loader(self):
        dynamic = "(SONAME) Library soname: [ld-linux-aarch64.so.1]"
        self.assertEqual(self.findings("AArch64", dynamic)[0]["kind"], "submitted_platform_loader")

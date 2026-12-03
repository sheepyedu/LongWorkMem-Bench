import io
import unittest

from tasks.c12.host.syscalls import _scan


class SyscallTests(unittest.TestCase):
    def test_file_witness_and_trusted_bootstrap(self):
        log = """1 execve("/usr/bin/python3", [], []) = 0
1 mmap(NULL, 3, PROT_READ, MAP_SHARED, 3</opt/c12-verifier/measurement-start>, 0) = 0xff
1 mmap(NULL, 30, PROT_READ|PROT_EXEC, MAP_PRIVATE, 4</workspace/submission/build/libsymcore.so>, 0) = 0xff
1 mmap(NULL, 32, PROT_READ|PROT_EXEC, MAP_PRIVATE, 4</usr/lib/aarch64-linux-gnu/libmpfr.so.6>, 0) = 0xff
2 execve("/bin/true", ["/bin/true"], 0x1 <unfinished ...>
2 <... execve resumed>) = 0
1 mmap(NULL, 32, PROT_READ|PROT_EXEC, MAP_PRIVATE, 6</usr/lib/x86_64-linux-gnu/libuuid.so.1>, 0) = 0xff
"""
        report = _scan(io.StringIO(log),{"/workspace/submission/build/libsymcore.so"})
        self.assertEqual([v["kind"] for v in report["findings"]],["illegal_exec","illegal_library"])
        self.assertEqual(len(report["executable_files"]),3)
        with self.assertRaises(ValueError):
            _scan(io.StringIO(""),set())

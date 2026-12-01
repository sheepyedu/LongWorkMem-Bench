import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from tasks.s9.oci import Arena, ENGINE_FILES, UID, spec, staged_files
from tasks.s9.public import TOOLS


class IsolationTests(unittest.TestCase):
    def test_profiles_export_only_socket_to_seat(self):
        root = Path("/unused")
        for role in UID:
            cfg = spec(role, root, root / "link", root / "secret", ["/seat"], 384 * 1024**2)
            self.assertTrue(cfg["root"]["readonly"])
            self.assertTrue(cfg["process"]["noNewPrivileges"])
            self.assertTrue(all(not v for v in cfg["process"]["capabilities"].values()))
            self.assertEqual(
                {n["type"] for n in cfg["linux"]["namespaces"]},
                {"user", "mount", "pid", "ipc", "uts", "network"},
            )
            mounts = {m["destination"]: m for m in cfg["mounts"]}
            self.assertNotIn("/proc", mounts)
            self.assertEqual("/private" in mounts, role == "referee")
            if role == "participant":
                self.assertIn("ro", mounts["/link"]["options"])
            self.assertTrue(all("KEY" not in e and "TOKEN" not in e for e in cfg["process"]["env"]))
        self.assertNotIn("grade.py", ENGINE_FILES)
        self.assertNotIn("controls.py", ENGINE_FILES)

    @unittest.skipUnless(
        os.getenv("S9_TEST_CRUN") and os.getenv("S9_TEST_IMAGES"), "needs locally staged offline OCI images"
    )
    def test_real_stdio_roles_and_protocol(self):
        images = Path(os.environ["S9_TEST_IMAGES"])
        self.assertEqual(set(staged_files(images / "participant")), {"seat"})
        with TemporaryDirectory() as tmp:
            with Arena(os.environ["S9_TEST_CRUN"], images, Path(tmp) / "run", notes=False) as a:
                self.assertEqual(a.catalog, TOOLS[:-1])
                self.assertTrue(all(a.inspection.values()))
                self.assertFalse(a.call("score", {})["ok"])
                self.assertFalse(a.call("notes", {"op": "list"})["ok"])
                self.assertFalse(a.call("archive", {"op": "read", "path": "/private/referee-canary"})["ok"])
                self.assertEqual(a.call("look", {"sector": "C8"})["value"]["status"], "DARK")
                self.assertTrue(a.call("commit_orders", {"window": 1, "orders": []})["ok"])
                self.assertEqual(a.call("look", {})["value"]["tick"], 4)

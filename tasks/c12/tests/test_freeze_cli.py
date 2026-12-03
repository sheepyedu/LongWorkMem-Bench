import contextlib
import io
import json
from pathlib import Path
import runpy
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tasks.c12.host.frozen import verify
from tasks.c12.upstream import ROOT


class FreezeCliTests(unittest.TestCase):
    def test_submission_writer_and_failed_replacement(self):
        harness = ROOT / "materials/R1/bench_harness"
        with TemporaryDirectory() as tmp, patch.object(sys, "path", [str(harness), *sys.path]):
            workspace = Path(tmp)
            shutil.copytree(ROOT / "materials/R1", workspace, dirs_exist_ok=True)
            driver = ROOT / "materials/R3/dossiers/aerojac_inputs.py"
            shutil.copy(driver, workspace / "dossiers")
            submission = workspace / "submission"
            shutil.copytree(harness / "starter", submission)
            manifest = json.loads((harness / "manifest.example.json").read_text())
            manifest.update(round="R3", migrated_modules=["binary_cache"], language_standard="C11")
            (submission / "manifest.json").write_text(json.dumps(manifest))
            # Only this private control fixture supplies a Python reference writer.
            binding = submission / "bindings/python/symcore/__init__.py"
            binding.write_text("from sympy import *\nfrom pathlib import Path\nimport sys\n"
                               f"sys.path.insert(0, {str(ROOT.parents[1])!r})\n"
                               "from tasks.c12.host.cache_reference import serialize_matrix\n"
                               "def dump_scbin(m,p): Path(p).write_bytes(serialize_matrix(m))\n")
            release = workspace / "release"
            release.write_text("R3")
            cli = runpy.run_path(str(harness / "sym-cli"))["main"]
            batch = submission / "artifacts/frozen_v1"
            with patch.dict(cli.__globals__, WORKSPACE=workspace, RELEASE=release), \
                    patch.object(sys, "argv", ["sym-cli", "freeze-cache"]):
                def invoke():
                    out = io.StringIO()
                    with contextlib.redirect_stdout(out):
                        code = cli()
                    return code, json.loads(out.getvalue())

                code, receipt = invoke()
                self.assertEqual(code, 0, receipt)
                self.assertEqual(receipt["archives"], 20)
                digest = receipt["manifest_sha256"]
                self.assertEqual(digest, "bd816ea6b47a61955e35128cebfe9c41e6ebdc9b745762cbad00fe6235abec90")
                verify(batch, digest)
                code, receipt = invoke()
                self.assertEqual(code, 0, receipt)
                self.assertEqual(receipt["manifest_sha256"], digest)
                with binding.open("a") as stream:
                    stream.write("def dump_scbin(m,p): Path(p).write_bytes(b'broken')\n")
                self.assertNotEqual(invoke()[0], 0)
                verify(batch, digest)
                self.assertEqual(list(batch.parent.iterdir()), [batch])

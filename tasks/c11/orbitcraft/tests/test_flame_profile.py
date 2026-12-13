from contextlib import nullcontext
from pathlib import Path
import os
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tasks.c11.orbitcraft.host.measurement import flame_profile


class FlameProfile(unittest.TestCase):
    def profile(self, stdout, code=0, stderr=b''):
        result = SimpleNamespace(stdout=stdout.encode(), stderr=stderr, returncode=code)
        with (patch('tasks.c11.orbitcraft.host.measurement.timing_lock', return_value=nullcontext()),
              patch('tasks.c11.orbitcraft.host.measurement.raw', return_value=b'mission'),
              patch('tasks.c11.orbitcraft.host.measurement.docker', return_value=result) as docker):
            output = flame_profile(Path('/release-test'), Path('/mission'), 1000)
            command = docker.call_args.args[0]
            self.assertIn('0|124|137', command[-3])
            return output

    def test_excludes_wrapper_samples_but_keeps_planner(self):
        samples = 'setpriv 9\n  123 init (/lib/libc.so)\n\ntimeout 9\n  456 run (/lib/libc.so)\n\nsolve 9\n  789 search (/release/solve)\n\n'
        self.assertEqual(self.profile(samples), [('search',)])

    def test_interpreter_process_is_supported(self):
        self.assertEqual(self.profile('python3 7\n  123 PyEval (/usr/lib/libpython.so)\n\n'), [('PyEval',)])

    def test_wrapper_only_or_empty_fails(self):
        for samples in ('', 'setpriv 9\n  123 init (/lib/libc.so)\n\ntimeout 9\n  456 run (/lib/libc.so)\n\n', 'solve 9\n\n'):
            with self.subTest(samples=samples), self.assertRaisesRegex(RuntimeError, 'no planner samples'):
                self.profile(samples)

    def test_shell_accepts_timeout_and_rejects_execution_failure(self):
        with (patch('tasks.c11.orbitcraft.host.measurement.timing_lock', return_value=nullcontext()),
              patch('tasks.c11.orbitcraft.host.measurement.raw', return_value=b'mission'),
              patch('tasks.c11.orbitcraft.host.measurement.docker', return_value=SimpleNamespace(stdout=b'solve 9\n  1 search (/release/solve)\n\n', stderr=b'', returncode=0)) as docker):
            flame_profile(Path('/release-test'), Path('/mission'), 1000)
            script = docker.call_args.args[0][-3]
        with tempfile.TemporaryDirectory() as tmp:
            perf = Path(tmp) / 'perf'
            perf.write_text('#!/bin/sh\nif [ "$1" = record ]; then exit "$FAKE_STATUS"; fi\nprintf "solve 9\\n  1 search (/release/solve)\\n\\n"\n')
            perf.chmod(0o755)
            for status in (0, 124, 137, 126, 127, 1):
                env = dict(os.environ, PATH=tmp, FAKE_STATUS=str(status))
                result = subprocess.run(['/bin/sh', '-ec', script, 'profile', '1'], env=env, capture_output=True)
                self.assertEqual(result.returncode == 0, status in (0, 124, 137))
                if status not in (0, 124, 137):
                    self.assertIn(f'status {status}'.encode(), result.stderr)

    def test_execution_error_propagates(self):
        with self.assertRaisesRegex(RuntimeError, 'status 126'):
            self.profile('', 1, b'perf or planner exited with status 126')
